#!/usr/bin/env python3
"""LiveSub cn4: named timed sessions, actual capture pause, stop/export,
2-hour per-session debug WAV, floating nav and visible Compose animations.
Apply after cn1+cn2+cn3 to upstream LiveSub v1.3.0.
"""
from pathlib import Path
import sys, shutil, re

root=Path(sys.argv[1] if len(sys.argv)>1 else 'upstream')
source_dir = Path(__file__).resolve().parent
base=root/'app/src/main/java/com/example'

def once(s, before, after, description):
    n=s.count(before)
    if n != 1: raise RuntimeError(f'{description}: expected one match, got {n}: {before[:125]!r}')
    return s.replace(before, after, 1)

def file_edit(path, func):
    s=path.read_text(encoding='utf-8')
    changed=func(s)
    assert changed != s, 'patch has no changes: '+str(path)
    path.write_text(changed,encoding='utf-8')

def add_import(s, after, new):
    # Insert only imports not already present; prior localized patches can reorder imports.
    existing = set(s.splitlines())
    missing = [line for line in new.splitlines() if line not in existing]
    if not missing: return s
    return once(s, 'package com.example.ui\n', 'package com.example.ui\n'+'\n'.join(missing)+'\n', 'package declaration')

# Session archive: one project per capture, per-session metadata, source WAV up to 6 h,
# independent optional debug WAV up to 2 h, and Stop & Export for only latest project.
archive = base/'lecture/LectureArchive.kt'
shutil.copyfile(source_dir/'src/com/example/lecture/LectureArchiveV4.kt', archive)

service=base/'service/AudioCaptureService.kt'
def patch_service(s):
    s=once(s,'    @Volatile private var isCapturing = false\n','    @Volatile private var isCapturing = false\n    @Volatile private var capturePaused = false\n','service private paused')
    s=once(s,'        const val ACTION_STOP_CAPTURE = "com.example.action.STOP_CAPTURE"', '''        const val ACTION_STOP_CAPTURE = "com.example.action.STOP_CAPTURE"
        const val ACTION_PAUSE_CAPTURE = "com.example.action.PAUSE_CAPTURE"
        const val ACTION_RESUME_CAPTURE = "com.example.action.RESUME_CAPTURE"''', 'service pause actions')
    s=once(s,'        val isServiceRunning: StateFlow<Boolean> = _isServiceRunning.asStateFlow()\n', '''        val isServiceRunning: StateFlow<Boolean> = _isServiceRunning.asStateFlow()
        private val _isCapturePaused = MutableStateFlow(false)
        val isCapturePaused: StateFlow<Boolean> = _isCapturePaused.asStateFlow()
''', 'pause state flow')
    s=once(s,'            ACTION_STOP_CAPTURE -> {', '''            ACTION_PAUSE_CAPTURE -> {
                if (isCapturing && !capturePaused) {
                    capturePaused = true
                    _isCapturePaused.value = true
                    com.example.lecture.LectureArchive.pause()
                    serviceScope.launch(Dispatchers.IO) {
                        try { getSpeechEngine(this@AudioCaptureService).flushCurrentSegment() }
                        catch (t: Throwable) { Log.w(TAG, "Could not flush segment on pause", t) }
                    }
                }
                return START_STICKY
            }
            ACTION_RESUME_CAPTURE -> {
                if (isCapturing && capturePaused) {
                    capturePaused = false
                    _isCapturePaused.value = false
                    com.example.lecture.LectureArchive.resume()
                }
                return START_STICKY
            }
            ACTION_STOP_CAPTURE -> {''', 'stop/pause action switch')
    s=once(s,'        isCapturing = true\n        val generation = ++captureGeneration', '''        isCapturing = true
        capturePaused = false
        _isCapturePaused.value = false
        val generation = ++captureGeneration''', 'new capture reset')
    # LectureArchive.start previously inserted before record.startRecording(); move it to
    # before debug WavRecorder initialization, so both WAV files belong to the same session.
    s=once(s,'                    com.example.lecture.LectureArchive.start(this@AudioCaptureService)\n                    record.startRecording()', '                    record.startRecording()', 'move archive start')
    s=once(s,'                // Developer option: save what the speech engine receives (files/debug/asr_input.wav)', '''                com.example.lecture.LectureArchive.start(this@AudioCaptureService)
                val plannedDurationMinutes = com.example.lecture.LectureArchive.currentPlannedMinutes()
                var activeReadMillis = 0L
                // Developer option: record the processed ASR input within this session (2 hours).''','create session before debug')
    s=once(s,'                        val dir = java.io.File(filesDir, "debug").apply { mkdirs() }\n                        com.example.audio.WavRecorder(java.io.File(dir, "asr_input.wav")).also {\n                            Log.i(TAG, "Recording recognizer input to ${dir.absolutePath}/asr_input.wav")', '''                        val target = com.example.lecture.LectureArchive.debugAudioFile()
                            ?: java.io.File(filesDir, "debug/asr_input.wav")
                        target.parentFile?.mkdirs()
                        com.example.audio.WavRecorder(target, maxSeconds = 2 * 60 * 60).also {
                            Log.i(TAG, "Recording up to two hours of recognizer audio to ${target.absolutePath}")''', 'debug audio 2 hour per session')
    s=once(s,'                        if (readShorts > 0) {\n                            // Downmix stereo', '''                        if (readShorts > 0) {
                            // Keep reading AudioRecord during Pause; discard samples without
                            // saving or recognizing. Pauses do not count toward the time limit.
                            if (capturePaused) {
                                _liveAudioDb.value = 0f
                                continue
                            }
                            activeReadMillis += readShorts.toLong() * 1000L / (sampleRate.toLong() * if (isStereo) 2L else 1L)
                            if (plannedDurationMinutes > 0 && activeReadMillis >= plannedDurationMinutes.toLong() * 60_000L) {
                                mainHandler.post {
                                    if (captureGeneration == generation && isCapturing) stopCapture()
                                }
                                break
                            }
                            // Downmix stereo''', 'audio loop pause and duration')
    s=once(s,'    private fun stopCapture(calledFromDestroy: Boolean = false) {\n        isCapturing = false', '''    private fun stopCapture(calledFromDestroy: Boolean = false) {
        isCapturing = false
        capturePaused = false
        _isCapturePaused.value = false''', 'stopping paused reset')
    return s
file_edit(service,patch_service)

# ViewModel: persisted project name/duration, pause/resume service actions.
vm=base/'ui/AudioTranslatorViewModel.kt'
def patch_viewmodel(s):
    s=once(s,'    val audioLevelDb: StateFlow<Float> = AudioCaptureService.liveAudioDb\n', '''    val audioLevelDb: StateFlow<Float> = AudioCaptureService.liveAudioDb
    val isPaused: StateFlow<Boolean> = AudioCaptureService.isCapturePaused
    private val sessionPrefs = context.getSharedPreferences("livesub_classroom_project_v4", Context.MODE_PRIVATE)
    private val _projectName = MutableStateFlow(sessionPrefs.getString("project", "西语课堂") ?: "西语课堂")
    val projectName: StateFlow<String> = _projectName.asStateFlow()
    private val _plannedMinutes = MutableStateFlow(sessionPrefs.getInt("minutes", 0))
    val plannedMinutes: StateFlow<Int> = _plannedMinutes.asStateFlow()

    fun setProjectName(name: String) {
        if (isCapturing.value) return
        _projectName.value = name.take(70)
        sessionPrefs.edit().putString("project", _projectName.value).apply()
    }

    fun setPlannedMinutes(minutes: Int) {
        if (isCapturing.value) return
        _plannedMinutes.value = minutes.coerceIn(0, 360)
        sessionPrefs.edit().putInt("minutes", _plannedMinutes.value).apply()
    }

    fun prepareSession() {
        com.example.lecture.LectureArchive.prepare(_projectName.value, _plannedMinutes.value)
    }

    fun pauseCapture() {
        if (isCapturing.value && !isPaused.value) {
            context.startService(Intent(context, AudioCaptureService::class.java).apply {
                action = AudioCaptureService.ACTION_PAUSE_CAPTURE
            })
        }
    }

    fun resumeCapture() {
        if (isCapturing.value && isPaused.value) {
            context.startService(Intent(context, AudioCaptureService::class.java).apply {
                action = AudioCaptureService.ACTION_RESUME_CAPTURE
            })
        }
    }
''', 'viewmodel project state')
    return s
file_edit(vm,patch_viewmodel)

# UI: floating bottom dock, visible horizontal slide/fade, editable project plan,
# Pause / Continue / Stop / Stop & Export. Never suppress original subtitle feed.
ui=base/'ui/MainScreen.kt'
def patch_main(s):
    s=add_import(s,'import androidx.compose.animation.AnimatedVisibility','import androidx.compose.animation.AnimatedContent\nimport androidx.compose.animation.fadeIn\nimport androidx.compose.animation.fadeOut\nimport androidx.compose.animation.togetherWith\nimport androidx.compose.animation.animateContentSize\nimport androidx.compose.animation.slideInHorizontally\nimport androidx.compose.animation.slideOutHorizontally\nimport androidx.compose.animation.expandVertically\nimport androidx.compose.animation.shrinkVertically')
    s=add_import(s,'import androidx.compose.foundation.background','import androidx.compose.foundation.border')
    s=add_import(s,'import androidx.compose.foundation.clickable','import androidx.compose.foundation.horizontalScroll\nimport androidx.compose.foundation.rememberScrollState')
    s=add_import(s,'import androidx.compose.material3.CardDefaults','import androidx.compose.material3.OutlinedButton\nimport androidx.compose.material3.OutlinedTextField\nimport androidx.compose.material3.FilterChip')
    s=add_import(s,'import androidx.compose.foundation.layout.width','import androidx.compose.foundation.layout.WindowInsets')
    s=add_import(s,'import androidx.compose.ui.draw.clip','import androidx.compose.ui.draw.shadow')
    s=add_import(s,'import androidx.compose.runtime.remember','import androidx.compose.runtime.rememberCoroutineScope')
    s=add_import(s,'import androidx.compose.ui.platform.LocalContext','import androidx.activity.compose.rememberLauncherForActivityResult\nimport androidx.activity.result.contract.ActivityResultContracts\nimport com.example.lecture.LectureArchive\nimport kotlinx.coroutines.Dispatchers\nimport kotlinx.coroutines.launch\nimport kotlinx.coroutines.withContext')
    # cn3 did not persist MainScreen changes; insert the slide/fade transition directly.
    s=once(s, "            when (selectedTab) {\n                TAB_TRANSLATE -> TranslateTab(", """            AnimatedContent(
                targetState = selectedTab,
                transitionSpec = {
                    (slideInHorizontally(initialOffsetX = { it / 5 }, animationSpec = tween(330)) + fadeIn(tween(260))) togetherWith
                        (slideOutHorizontally(targetOffsetX = { -it / 7 }, animationSpec = tween(220)) + fadeOut(tween(200)))
                },
                label = "主页面滑动切换"
            ) { currentTab ->
                when (currentTab) {
                TAB_TRANSLATE -> TranslateTab(""", 'visible slide transition')
    s=once(s, "                else -> SettingsScreen(viewModel = viewModel, onOpenModels = { selectedTab = TAB_MODELS })\n            }", "                else -> SettingsScreen(viewModel = viewModel, onOpenModels = { selectedTab = TAB_MODELS })\n                }\n            }", 'close animated content')
    # Float nav: elevation, translucent shape, gap from all edges.
    old='''        bottomBar = {
            NavigationBar(modifier = Modifier.testTag("main_navigation_bar")) {'''
    new='''        bottomBar = {
            Box(modifier = Modifier.fillMaxWidth().padding(start = 14.dp, end = 14.dp, top = 4.dp, bottom = 12.dp)) {
                NavigationBar(
                    modifier = Modifier.fillMaxWidth()
                        .shadow(16.dp, RoundedCornerShape(36.dp))
                        .clip(RoundedCornerShape(36.dp))
                        .border(1.dp, MaterialTheme.colorScheme.primary.copy(alpha = 0.13f), RoundedCornerShape(36.dp))
                        .height(78.dp)
                        .testTag("main_navigation_bar"),
                    containerColor = MaterialTheme.colorScheme.surface.copy(alpha = 0.97f),
                    tonalElevation = 1.dp,
                    windowInsets = WindowInsets(0, 0, 0, 0)
                ) {'''
    s=once(s,old,new,'floating nav start')
    old='''                NavTab(selectedTab == TAB_SETTINGS, Icons.Outlined.Settings, "设置", "tab_settings") { selectedTab = TAB_SETTINGS }
            }
        }'''
    new='''                NavTab(selectedTab == TAB_SETTINGS, Icons.Outlined.Settings, "设置", "tab_settings") { selectedTab = TAB_SETTINGS }
                }
            }
        }'''
    s=once(s,old,new,'floating nav end')
    # session state
    s=once(s,'    val isCapturing by viewModel.isCapturing.collectAsStateWithLifecycle()\n', '''    val isCapturing by viewModel.isCapturing.collectAsStateWithLifecycle()
    val isPaused by viewModel.isPaused.collectAsStateWithLifecycle()
    val projectName by viewModel.projectName.collectAsStateWithLifecycle()
    val plannedMinutes by viewModel.plannedMinutes.collectAsStateWithLifecycle()
    var editSession by rememberSaveable { mutableStateOf(false) }
    val context = LocalContext.current
    val exportScope = rememberCoroutineScope()
    val exportLauncher = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/zip")) { uri ->
        if (uri != null) exportScope.launch {
            try {
                val rows = withContext(Dispatchers.IO) { LectureArchive.exportLatest(context, uri) }
                android.widget.Toast.makeText(context, "课堂已导出：$rows 条双语记录", android.widget.Toast.LENGTH_LONG).show()
            } catch (e: Exception) {
                android.widget.Toast.makeText(context, "导出失败：${e.localizedMessage}", android.widget.Toast.LENGTH_LONG).show()
            }
        }
    }
''','translate session state')
    # Both normal and focused control calls; do not add editor to full-screen subtitle mode.
    cap_pattern = re.compile(
        r'(?m)^([ ]+)isCapturing = isCapturing,\n\1isMicMode = isMicMode,\n\1isOverlayActive = isOverlayActive,\n\1opensOverlayOnStart = settings.isAutoOverlayEnabled,'
    )
    s, cap_count = cap_pattern.subn(lambda m:
        m.group(1) + 'isCapturing = isCapturing,\n' +
        m.group(1) + 'isPaused = isPaused,\n' +
        m.group(1) + 'isMicMode = isMicMode,\n' +
        m.group(1) + 'isOverlayActive = isOverlayActive,\n' +
        m.group(1) + 'opensOverlayOnStart = settings.isAutoOverlayEnabled,', s)
    if cap_count != 2: raise RuntimeError(f'CaptureControls call count expected 2 got {cap_count}')
    start_pattern = re.compile(
        r'(?m)^([ ]+)onStart = \{ onRequestCapturePermission\(isMicMode\) \},\n\1onStop = \{ viewModel.stopCapture\(\) \},'
    )
    def replace_start_call(m):
        indent = m.group(1)
        lines = [
            'onStart = { viewModel.prepareSession(); onRequestCapturePermission(isMicMode) },',
            'onStop = { viewModel.stopCapture() },',
            'onPause = { viewModel.pauseCapture() },',
            'onResume = { viewModel.resumeCapture() },',
            'onStopAndExport = {',
            '    viewModel.stopCapture()',
            '    exportLauncher.launch("${projectName.ifBlank { "西语课堂" }}_${System.currentTimeMillis()}.zip")',
            '},'
        ]
        return ('\n' + indent).join(lines)
    s, start_count = start_pattern.subn(replace_start_call, s)
    if start_count != 2: raise RuntimeError(f'CaptureControl onStart count expected 2 got {start_count}')
    # normal editor UI before subtitles, collapsed by default to protect subtitle height
    s=once(s,'''        LiveFeedCard(
            history = history,
            isCapturing = isCapturing,''','''        SessionPlanner(
            title = projectName,
            minutes = plannedMinutes,
            isCapturing = isCapturing,
            expanded = editSession,
            onExpandedChange = { editSession = it },
            onTitle = { viewModel.setProjectName(it) },
            onMinutes = { viewModel.setPlannedMinutes(it) }
        )
        Spacer(modifier = Modifier.height(6.dp))

        LiveFeedCard(
            history = history,
            isCapturing = isCapturing,''','normal session planner insertion')
    # In case normal call has odd indent, fix after run.
    # All main UI card inner corners visually normalized (outer 28 / inner 22).
    s=s.replace('RoundedCornerShape(18.dp)','RoundedCornerShape(22.dp)')
    s=s.replace('RoundedCornerShape(24.dp)','RoundedCornerShape(28.dp)')
    s=s.replace('RoundedCornerShape(26.dp)','RoundedCornerShape(28.dp)')
    s=s.replace('RoundedCornerShape(16.dp)','RoundedCornerShape(20.dp)')
    # rewrite entire CaptureControls at end to provide pause/continue/stop/export + floating overlay.
    idx=s.index('@Composable\nprivate fun CaptureControls(')
    s=s[:idx]+'''@Composable
private fun SessionPlanner(
    title: String, minutes: Int, isCapturing: Boolean, expanded: Boolean,
    onExpandedChange: (Boolean) -> Unit,
    onTitle: (String) -> Unit, onMinutes: (Int) -> Unit
) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        shape = RoundedCornerShape(26.dp),
        modifier = Modifier.fillMaxWidth().animateContentSize(tween(300)).testTag("session_project_planner")
    ) {
        Column(modifier = Modifier.padding(horizontal = 14.dp, vertical = 5.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(title.ifBlank { "西语课堂" }, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold, maxLines = 1)
                    Text(if (minutes == 0) "按项目保存 · 不限时长" else "按项目保存 · 有效录音 $minutes 分钟自动停止",
                        style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                if (!isCapturing) {
                    TextButton(onClick = { onExpandedChange(!expanded) }) { Text(if (expanded) "收起" else "编辑计划") }
                } else {
                    Text("已开始", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.primary)
                }
            }
            AnimatedVisibility(
                visible = expanded && !isCapturing,
                enter = expandVertically(animationSpec = tween(300)) + fadeIn(tween(260)),
                exit = shrinkVertically(animationSpec = tween(220)) + fadeOut(tween(180))
            ) {
                Column(modifier = Modifier.fillMaxWidth()) {
                    Spacer(Modifier.height(6.dp))
                    OutlinedTextField(
                        value = title, onValueChange = onTitle,
                        label = { Text("项目或课程名称") },
                        singleLine = true, shape = RoundedCornerShape(20.dp),
                        modifier = Modifier.fillMaxWidth().testTag("session_project_name")
                    )
                    Spacer(Modifier.height(6.dp))
                    Text("有效录音时长（暂停不计时）", style = MaterialTheme.typography.labelMedium)
                    Row(modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(7.dp)) {
                        listOf(0, 30, 45, 60, 90, 120, 180).forEach { item ->
                            FilterChip(
                                selected = minutes == item, onClick = { onMinutes(item) },
                                label = { Text(if (item == 0) "不限" else "$item 分钟") },
                                modifier = Modifier.testTag("session_minutes_$item")
                            )
                        }
                    }
                    Text("点击“开始”时自动记录起始时间；每个项目独立保存。到达时长后自动停止，也可提前停止并导出。",
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
    }
}

@Composable
private fun CaptureControls(
    isCapturing: Boolean,
    isPaused: Boolean,
    isMicMode: Boolean,
    isOverlayActive: Boolean,
    opensOverlayOnStart: Boolean,
    audioLevel: StateFlow<Float>,
    onStart: () -> Unit,
    onStop: () -> Unit,
    onPause: () -> Unit,
    onResume: () -> Unit,
    onStopAndExport: () -> Unit,
    onToggleOverlay: () -> Unit
) {
    Column(modifier = Modifier.animateContentSize(tween(300))) {
        AnimatedVisibility(visible = isCapturing) {
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(bottom = 6.dp)) {
                Text(if (isPaused) "已暂停（未录音）" else if (isMicMode) "麦克风录音中" else "手机声音录音中",
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.width(112.dp))
                AudioVisualizer(isCapturing = isCapturing && !isPaused, audioDbFlow = audioLevel, modifier = Modifier.weight(1f))
            }
        }
        if (isCapturing) {
            Row(verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                OutlinedButton(
                    onClick = if (isPaused) onResume else onPause,
                    shape = RoundedCornerShape(28.dp),
                    modifier = Modifier.weight(1f).height(52.dp).testTag("capture_pause_resume")
                ) { Text(if (isPaused) "继续" else "暂停") }
                OutlinedButton(
                    onClick = onStop,
                    shape = RoundedCornerShape(28.dp),
                    modifier = Modifier.weight(1f).height(52.dp).testTag("stop_capture_button")
                ) { Text("停止") }
            }
            Spacer(Modifier.height(6.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Button(
                    onClick = onStopAndExport,
                    shape = RoundedCornerShape(30.dp),
                    modifier = Modifier.weight(1f).height(52.dp).testTag("stop_export_capture_button")
                ) {
                    Icon(Icons.Default.Download, contentDescription = null)
                    Spacer(Modifier.width(7.dp))
                    Text("停止并导出", fontWeight = FontWeight.Bold)
                }
                Spacer(Modifier.width(8.dp))
                FilledTonalIconToggleButton(
                    checked = isOverlayActive, onCheckedChange = { onToggleOverlay() },
                    modifier = Modifier.size(52.dp).testTag("toggle_floating_overlay_button")
                ) { Icon(Icons.Default.Subtitles, contentDescription = "显示或隐藏悬浮字幕") }
            }
        } else {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Button(
                    onClick = onStart,
                    shape = RoundedCornerShape(30.dp),
                    modifier = Modifier.weight(1f).height(56.dp).testTag("start_capture_button")
                ) {
                    Icon(Icons.Default.PlayArrow, contentDescription = null)
                    Spacer(Modifier.width(8.dp))
                    Text("开始翻译并录音", fontWeight = FontWeight.Bold)
                }
                Spacer(Modifier.width(10.dp))
                FilledTonalIconToggleButton(
                    checked = isOverlayActive, onCheckedChange = { onToggleOverlay() },
                    modifier = Modifier.size(56.dp).testTag("toggle_floating_overlay_button")
                ) { Icon(Icons.Default.Subtitles, contentDescription = "显示或隐藏悬浮字幕") }
            }
            Text(if (opensOverlayOnStart) "启动后自动显示悬浮字幕" else "按字幕按钮可开启悬浮字幕",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Center,
                modifier = Modifier.fillMaxWidth().padding(top = 4.dp))
        }
    }
}
'''
    return s
file_edit(ui,patch_main)

# Set the developer debug audio setting label consistently.
settings=base/'ui/SettingsScreen.kt'
def patch_settings(s):
    return once(s, '额外保存最多 2 分钟调试录音，默认关闭；课堂录音由中文版单独保存。',
                '保存识别器收到的音频，单次最长 2 小时，默认关闭。开启后每小时约增加 115 MB 存储占用，停止后可随课堂 ZIP 一起导出。',
                'settings debug recording text')
file_edit(settings,patch_settings)

# Consistent corner system for ALL existing Kotlin UI pages. Avoid adjusting tiny icons.
for rel in ['MainScreen.kt','SettingsScreen.kt','ModelManagementScreen.kt',
            'components/HistoryBottomSheet.kt','components/LanguageSelectorRow.kt','components/SubtitleOverlay.kt']:
    p=base/'ui'/rel
    t=p.read_text(encoding='utf-8')
    # Composables with explicit corners. Keep small badges small and main surfaces rounded.
    t=t.replace('RoundedCornerShape(22.dp)', 'RoundedCornerShape(24.dp)')
    t=t.replace('RoundedCornerShape(20.dp)', 'RoundedCornerShape(24.dp)')
    t=t.replace('RoundedCornerShape(26.dp)', 'RoundedCornerShape(28.dp)')
    t=t.replace('RoundedCornerShape(18.dp)', 'RoundedCornerShape(20.dp)')
    # Intentionally keep pills (30/36) and chip-like 10/12 dp corners untouched.
    p.write_text(t,encoding='utf-8')

gradle=root/'app/build.gradle.kts'
def bump(s):
    s=once(s,'versionCode = 10007','versionCode = 10008','v4 versionCode')
    return once(s,'versionName = "1.3.0-cn3"','versionName = "1.3.0-cn4"','v4 versionName')
file_edit(gradle,bump)
print('cn4 修复完成：按项目/时长记录，暂停继续，停止并导出，两小时调试音频，悬浮底栏，滑动过渡动画。')