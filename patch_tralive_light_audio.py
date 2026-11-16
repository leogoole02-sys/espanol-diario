#!/usr/bin/env python3
"""Tralive 2.0 no-bundle/audio diagnostics/compact downloads patch.

Apply AFTER the existing dual ASR patch (which expects the bundled-model setup
as its base). This removes all bundled model activation and APK weight assets.
"""
from pathlib import Path
import sys, shutil

root=Path(sys.argv[1] if len(sys.argv)>1 else 'upstream')
base=root/'app/src/main/java/com/example'


def replace_once(file, old, new, label=''):
    path=root/file
    text=path.read_text(encoding='utf-8')
    if text.count(old)!=1:
        raise RuntimeError(f'{label or file}: expected exactly one anchor, got {text.count(old)}: {old[:130]!r}')
    path.write_text(text.replace(old,new,1),encoding='utf-8')

# 1. Remove voice-recognition archives and all APK auto-installer calls.
manager='app/src/main/java/com/example/asr/ModelManager.kt'
p=root/manager
s=p.read_text(encoding='utf-8')
start=s.index('            val damagedModel = removeModelThatCrashedOnLoad()') + len('            val damagedModel = removeModelThatCrashedOnLoad()')
end=s.index('            val ready = refreshReadyModels()',start)
s=s[:start]+'            // Models are user-installed through Model Center; no bundled weights.\n'+s[end:]
start=s.index('    /**\n     * Install the pinned Spanish ASR archive from APK assets')
end=s.index('    // ---- Crash guard for native model loading ----',start)
s=s[:start]+s[end:]
p.write_text(s,encoding='utf-8')
model_assets=root/'app/src/main/assets/model_packs'
if model_assets.exists():
    for pattern in ('*.tar.bz2','*.onnx','*.ort'):
        for asset in model_assets.glob(pattern): asset.unlink()
    # Keep notices only if relevant; do not claim the model is bundled.
    notice=model_assets/'DUAL_NOTICE.txt'
    if notice.exists(): notice.unlink()

# 2. Slim the build without changing feature architecture. New package identifier
#    avoids debug signing conflicts and protects existing classroom history.
gradle='app/build.gradle.kts'
replace_once(gradle,'versionCode = 20010','versionCode = 20011')
replace_once(gradle,'applicationId = "app.tralive.dual"', 'applicationId = "app.tralive.audio"')
replace_once('app/src/main/res/values/strings.xml',
             '<string name="app_name">Tralive 双模型版</string>',
             '<string name="app_name">Tralive 轻量版</string>')
replace_once('app/src/test/java/com/example/ExampleRobolectricTest.kt',
             'assertEquals("Tralive 双模型版", appName)',
             'assertEquals("Tralive 轻量版", appName)')
# The APK doesn't need to flag BZ2 archives as uncompressed any more.
g=root/gradle
s=g.read_text(encoding='utf-8')
s=s.replace('  androidResources {\n    noCompress += "bz2"\n  }\n','')
g.write_text(s,encoding='utf-8')

# 3. Persist three capture sources and optional microphone direction.
settings='app/src/main/java/com/example/data/SettingsRepository.kt'
replace_once(settings,
             '    val noiseReduction: Int = com.example.audio.NoiseReduction.DEFAULT.code,',
             '    val noiseReduction: Int = com.example.audio.NoiseReduction.DEFAULT.code,\n'
             '    val microphoneSource: Int = 6, // Android VOICE_RECOGNITION (6), MIC (1), UNPROCESSED (9)\n'
             '    val microphoneDirection: Int = 0, // 0 default, 1 towards user, 2 away from user')
replace_once(settings,'        val KEY_NOISE_REDUCTION = intPreferencesKey("pref_noise_reduction")',
             '        val KEY_NOISE_REDUCTION = intPreferencesKey("pref_noise_reduction")\n'
             '        val KEY_MIC_SOURCE = intPreferencesKey("pref_microphone_source")\n'
             '        val KEY_MIC_DIRECTION = intPreferencesKey("pref_microphone_direction")')
replace_once(settings,'            noiseReduction = preferences[PreferencesKeys.KEY_NOISE_REDUCTION] ?: d.noiseReduction,',
             '            noiseReduction = preferences[PreferencesKeys.KEY_NOISE_REDUCTION] ?: d.noiseReduction,\n'
             '            microphoneSource = preferences[PreferencesKeys.KEY_MIC_SOURCE] ?: d.microphoneSource,\n'
             '            microphoneDirection = preferences[PreferencesKeys.KEY_MIC_DIRECTION] ?: d.microphoneDirection,')
replace_once(settings,'    suspend fun updateNoiseReduction(code: Int) {',
             '    suspend fun updateMicrophoneSource(code: Int) {\n'
             '        appContext.dataStore.edit { it[PreferencesKeys.KEY_MIC_SOURCE] = code }\n'
             '    }\n'
             '    suspend fun updateMicrophoneDirection(direction: Int) {\n'
             '        appContext.dataStore.edit { it[PreferencesKeys.KEY_MIC_DIRECTION] = direction }\n'
             '    }\n\n'
             '    suspend fun updateNoiseReduction(code: Int) {')
replace_once(settings,
             '                PreferencesKeys.KEY_NOISE_REDUCTION,',
             '                PreferencesKeys.KEY_NOISE_REDUCTION,\n'
             '                PreferencesKeys.KEY_MIC_SOURCE,\n'
             '                PreferencesKeys.KEY_MIC_DIRECTION,')

# 4. AudioRecord: use chosen source, verify UNPROCESSED feature and automatically
#    fall back to recognition/MIC. No device-specific private Xiaomi APIs.
service='app/src/main/java/com/example/service/AudioCaptureService.kt'
replace_once(service, '        const val AUDIO_BUFFER_CAPACITY = 256',
             '        const val AUDIO_BUFFER_CAPACITY = 256\n'
             '        private val _micDiagnostic = MutableStateFlow("尚未开始麦克风录音")\n'
             '        val micDiagnostic: StateFlow<String> = _micDiagnostic.asStateFlow()\n'
             '        private val _droppedAudioChunks = MutableStateFlow(0L)\n'
             '        val droppedAudioChunks: StateFlow<Long> = _droppedAudioChunks.asStateFlow()')
replace_once(service,'    private fun startMicrophoneCapture() {',
             '''    private fun startMicrophoneCapture() {
        serviceScope.launch(Dispatchers.IO) {
            val settings = try { SettingsRepository(this@AudioCaptureService).settingsFlow.first() }
                catch (e: Exception) {
                    Log.w(TAG, "Could not load microphone settings", e)
                    com.example.data.AppSettings()
                }
            startMicrophoneCaptureWithSettings(settings)
        }
    }

    private fun startMicrophoneCaptureWithSettings(settings: com.example.data.AppSettings) {''')
old='''            @android.annotation.SuppressLint("MissingPermission")
            val record = AudioRecord(
                MediaRecorder.AudioSource.MIC,
                sampleRate,
                channelConfig,
                encoding,
                bufferSize
            )

            if (record.state != AudioRecord.STATE_INITIALIZED) {
                NotificationHelper.showErrorNotification(
                    this,
                    "Microphone Error",
                    "Could not initialize microphone audio record."
                )
                stopSelf()
                return
            }

            audioRecord = record
            startAudioReadingLoop(record, sampleRate, isStereo = false)'''
new='''            // Voice recognition is the preferred classroom default. Raw capture is used
            // only if the device declares support (some OEMs silently process it).
            val am = getSystemService(Context.AUDIO_SERVICE) as? android.media.AudioManager
            val rawSupported = am?.getProperty(android.media.AudioManager.PROPERTY_SUPPORT_AUDIO_SOURCE_UNPROCESSED)
                ?.equals("true", ignoreCase = true) == true
            val requested = settings.microphoneSource
            val preferred = if (requested == MediaRecorder.AudioSource.UNPROCESSED && !rawSupported)
                MediaRecorder.AudioSource.VOICE_RECOGNITION else requested
            val sourceCandidates = listOf(preferred, MediaRecorder.AudioSource.VOICE_RECOGNITION,
                MediaRecorder.AudioSource.MIC).distinct()
            var actualSource = preferred
            var record: AudioRecord? = null
            for (source in sourceCandidates) {
                try {
                    @android.annotation.SuppressLint("MissingPermission")
                    val candidate = AudioRecord(source, sampleRate, channelConfig, encoding, bufferSize)
                    if (candidate.state == AudioRecord.STATE_INITIALIZED) {
                        record = candidate
                        actualSource = source
                        break
                    }
                    candidate.release()
                } catch (e: Exception) { Log.w(TAG, "Audio input source $source unavailable", e) }
            }
            if (record == null) {
                _micDiagnostic.value = "麦克风初始化失败"
                NotificationHelper.showErrorNotification(this, "Microphone Error", "Unable to initialize microphone")
                stopSelf()
                return
            }
            if (settings.microphoneDirection != 0) {
                try {
                    val accepted = record.setPreferredMicrophoneDirection(settings.microphoneDirection)
                    Log.i(TAG, "Preferred microphone direction accepted: $accepted")
                } catch (e: Exception) { Log.w(TAG, "Microphone direction unsupported", e) }
            }
            val sourceLabel = when (actualSource) {
                MediaRecorder.AudioSource.UNPROCESSED -> "原始音频"
                MediaRecorder.AudioSource.VOICE_RECOGNITION -> "语音识别"
                else -> "普通麦克风"
            }
            _micDiagnostic.value = "$sourceLabel · 等待麦克风路由"
            audioRecord = record
            startAudioReadingLoop(record, sampleRate, isStereo = false)'''
replace_once(service,old,new,'AudioRecord mic source')
replace_once(service,'            var droppedAudioChunks = 0L',
             '            var droppedAudioChunks = 0L\n            _droppedAudioChunks.value = 0L')
replace_once(service,'                                droppedAudioChunks++',
             '                                droppedAudioChunks++\n                                _droppedAudioChunks.value = droppedAudioChunks')
replace_once(service,'                    record.startRecording()\n                    Log.i(TAG, "Audio capture loop started successfully on dedicated thread with initialized ASR engine")',
             '''                    record.startRecording()
                    if (!isStereo) {
                        try {
                            val physical = record.activeMicrophones.firstOrNull()?.description?.takeIf { it.isNotBlank() }
                            val route = record.routedDevice?.productName?.toString()?.takeIf { it.isNotBlank() }
                            val old = _micDiagnostic.value.substringBefore(" · ")
                            _micDiagnostic.value = old + " · " + (physical ?: route ?: "系统选择的麦克风")
                        } catch (e: Exception) { Log.d(TAG, "Microphone routing details unavailable: ${e.message}") }
                    }
                    Log.i(TAG, "Audio capture loop started successfully on dedicated thread with initialized ASR engine")''')

# 5. UI settings: direct diagnostic info and capture mode toggles.
ui_settings='app/src/main/java/com/example/ui/SettingsScreen.kt'
replace_once(ui_settings,'            ChoiceSetting(\n                title = "背景降噪",',
             '''            ChoiceSetting(
                title = "麦克风采集模式",
                subtitle = "小米17建议先比较语音识别与原始音频。仅下次开始录音时生效；不支持时自动回退。",
                options = listOf(6 to "语音识别", 9 to "原始音频", 1 to "普通麦克风"),
                selected = settings.microphoneSource,
                tagPrefix = "chip_mic_source_"
            ) { scope.launch { repo.updateMicrophoneSource(it) } }

            ChoiceSetting(
                title = "麦克风方向",
                subtitle = "系统可能忽略朝向请求；实测以本次麦克风为准。",
                options = listOf(0 to "默认", 2 to "朝向前方", 1 to "朝向用户"),
                selected = settings.microphoneDirection,
                tagPrefix = "chip_mic_direction_"
            ) { scope.launch { repo.updateMicrophoneDirection(it) } }

            val captureInfo by com.example.service.AudioCaptureService.micDiagnostic.collectAsStateWithLifecycle()
            val dropped by com.example.service.AudioCaptureService.droppedAudioChunks.collectAsStateWithLifecycle()
            Text("实际收音：$captureInfo · 丢音频块：$dropped",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant)

            SwitchSetting(
                title = "保留识别器输入音频（最多2小时）",
                subtitle = "与原始课堂WAV对比，帮助判断降噪是否误删句首；额外占用存储空间。",
                checked = settings.isDebugAudioRecordingEnabled,
                tag = "toggle_debug_recording_user"
            ) { scope.launch { repo.updateDebugAudioRecording(it) } }

            ChoiceSetting(
                title = "背景降噪",''')

# 6. Compact UI is authored separately, so no upstream download algorithms change.
shutil.copyfile(Path(__file__).resolve().parent/'ModelManagementScreen.kt',
                root/'app/src/main/java/com/example/ui/ModelManagementScreen.kt')
(root/'AUDIO_MODEL_LITE_NOTES.md').write_text('''# Tralive 2.0 Audio / Model Center (Lite)
- No speech-recognition weight archives are included in this APK.
- Kroko, Moonshine Spanish, other ASR models, and Silero VAD are downloaded on demand.
- Dual recognition requires Kroko + Moonshine; without Moonshine, normal Kroko is retained.
- Xiaomi 17: VOICE_RECOGNITION, UNPROCESSED (if supported), and MIC can be compared.
- App records original audio and optionally processed recognizer audio for diagnosis.
- Do not interpret system microphone direction preferences as a hardware guarantee.
- Package ID is isolated to prevent debug signing conflicts with earlier builds.
- ML Kit translation packs are still dynamic Google-managed downloads.
''',encoding='utf-8')
print('Tralive slim audio / compact model center applied; no bundled model weights.')