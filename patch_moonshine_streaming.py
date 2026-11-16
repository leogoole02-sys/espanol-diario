#!/usr/bin/env python3
"""Wire Moonshine Spanish Streaming as an opt-in shared-PCM comparison ASR."""
from pathlib import Path
import sys

root=Path(sys.argv[1] if len(sys.argv)>1 else "upstream")

def edit(path,old,new,count=1):
    p=root/path
    s=p.read_text(encoding="utf-8")
    assert s.count(old)==count, (path,old[:70],s.count(old))
    p.write_text(s.replace(old,new,count),encoding="utf-8")

src=root/"app/src/main/java/com/example/asr/MoonshineStreamingProbe.kt"
assert not src.exists()
src.write_text((Path(__file__).resolve().parent/"patch_files"/"MoonshineStreamingProbe.kt").read_text(encoding="utf-8"),encoding="utf-8")

edit("gradle/libs.versions.toml",'sherpaOnnx = "8.6.10"','sherpaOnnx = "8.6.10"\nmoonshineVoice = "0.1.6"')
edit("gradle/libs.versions.toml",
 'mlkit-translate = { group = "com.google.mlkit", name = "translate", version.ref = "mlkitTranslate" }',
 'mlkit-translate = { group = "com.google.mlkit", name = "translate", version.ref = "mlkitTranslate" }\nmoonshine-voice = { group = "ai.moonshine", name = "moonshine-voice", version.ref = "moonshineVoice" }')
# Moonshine's AAR is repackaged below before being added to the app.
p="app/src/main/java/com/example/data/SettingsRepository.kt"
edit(p,'    val isDualSpanishEnabled: Boolean = true, // Kroko real-time + Moonshine sentence review',
       '    val isDualSpanishEnabled: Boolean = true, // Kroko real-time + Moonshine sentence review\n    val isMoonshineStreamingCompareEnabled: Boolean = false,')
edit(p,'        val KEY_DUAL_SPANISH = booleanPreferencesKey("pref_dual_es_asr")',
       '        val KEY_DUAL_SPANISH = booleanPreferencesKey("pref_dual_es_asr")\n        val KEY_MOONSHINE_COMPARE = booleanPreferencesKey("pref_moonshine_stream_compare")')
edit(p,'            isDualSpanishEnabled = preferences[PreferencesKeys.KEY_DUAL_SPANISH] ?: d.isDualSpanishEnabled,',
       '            isDualSpanishEnabled = preferences[PreferencesKeys.KEY_DUAL_SPANISH] ?: d.isDualSpanishEnabled,\n            isMoonshineStreamingCompareEnabled = preferences[PreferencesKeys.KEY_MOONSHINE_COMPARE] ?: d.isMoonshineStreamingCompareEnabled,')
edit(p,"    suspend fun updateDualSpanish(enabled: Boolean) {",
       '    suspend fun updateMoonshineStreamingCompare(enabled: Boolean) {\n        appContext.dataStore.edit { it[PreferencesKeys.KEY_MOONSHINE_COMPARE] = enabled }\n    }\n\n    suspend fun updateDualSpanish(enabled: Boolean) {')
p="app/src/main/java/com/example/service/AudioCaptureService.kt"
edit(p,"import com.example.asr.DualSpanishRecognizer",
       "import com.example.asr.DualSpanishRecognizer\nimport com.example.asr.MoonshineStreamingProbe")
edit(p,"    @Volatile private var activeDualSpanish: DualSpanishRecognizer? = null",
       "    @Volatile private var activeDualSpanish: DualSpanishRecognizer? = null\n    @Volatile private var streamComparisonEnabled = false")
edit(p,"                enableDualSpanish = settings.isDualSpanishEnabled",
       "                enableDualSpanish = settings.isDualSpanishEnabled\n                streamComparisonEnabled = settings.isMoonshineStreamingCompareEnabled",count=2)
edit(p,"            val dualSpanish = if (enableDualSpanish &&",
       "            val streamingProbe = if (streamComparisonEnabled)\n                MoonshineStreamingProbe.createIfInstalled(this@AudioCaptureService) else null\n            val dualSpanish = if (enableDualSpanish && streamingProbe == null &&")
edit(p,"                            dualSpanish?.offer(floatSamples)",
       "                            streamingProbe?.offer(floatSamples)\n                            dualSpanish?.offer(floatSamples)")
edit(p,"                    dualSpanish?.finish()\n                    activeDualSpanish = null",
       "                    dualSpanish?.finish()\n                    activeDualSpanish = null\n                    streamingProbe?.finish()")
p="app/src/main/java/com/example/ui/SettingsScreen.kt"
edit(p,'            ChoiceSetting(\n                title = "麦克风采集模式",',
'''            val streamStatus by com.example.asr.MoonshineStreamingProbe.recordingStatus.collectAsStateWithLifecycle()
            SwitchSetting(
                title = "Moonshine Streaming 西语对照",
                subtitle = "共享录音PCM，不影响当前Kroko字幕；结果进入课堂ZIP。模型需先在模型中心下载。状态：" + streamStatus,
                checked = settings.isMoonshineStreamingCompareEnabled,
                tag = "toggle_streaming_asr_probe"
            ) { scope.launch { repo.updateMoonshineStreamingCompare(it) } }

            ChoiceSetting(
                title = "麦克风采集模式",''')
p="app/src/main/java/com/example/ui/ModelManagementScreen.kt"
edit(p,"import androidx.lifecycle.compose.collectAsStateWithLifecycle", "import androidx.lifecycle.compose.collectAsStateWithLifecycle\nimport kotlinx.coroutines.launch")
edit(p,"    val context = LocalContext.current",
'''    val context = LocalContext.current
    val moonshineStatus by com.example.asr.MoonshineStreamingProbe.installStatus.collectAsStateWithLifecycle()
    val moonshineScope = rememberCoroutineScope()
    LaunchedEffect(context) { com.example.asr.MoonshineStreamingProbe.refreshStatus(context) }''')
file=root/p
s=file.read_text(encoding="utf-8")
idx=s.index('            items(speechModels, key = ')
s=s[:idx]+'''            item(key = "moonshine_streaming_es") {
                Surface(shape = RoundedCornerShape(16.dp),
                        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)) {
                    Row(Modifier.fillMaxWidth().padding(10.dp), verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text("Moonshine Spanish Streaming", fontWeight = FontWeight.SemiBold,
                                style = MaterialTheme.typography.titleSmall)
                            Text("真实流式 · 模型按需下载 · 单麦克风共享",
                                style = MaterialTheme.typography.labelSmall)
                            Text(moonshineStatus, style = MaterialTheme.typography.labelSmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                        if (moonshineStatus.startsWith("已安装")) {
                            Text("已安装", color = MaterialTheme.colorScheme.primary)
                        } else {
                            OutlinedButton(
                                enabled = !moonshineStatus.startsWith("正在"),
                                modifier = Modifier.testTag("download_moonshine_streaming"),
                                onClick = { moonshineScope.launch {
                                    runCatching { com.example.asr.MoonshineStreamingProbe.downloadModel(context) }
                                } }
                            ) { Text(if (moonshineStatus.startsWith("正在")) "下载中" else "下载") }
                        }
                    }
                }
            }
'''+s[idx:]
file.write_text(s,encoding="utf-8")
# Keep Sherpa's ONNX Runtime as the only dependency providing that SONAME.
# Preserve Moonshine's manifest, classes, and JNI entry points in a local AAR.
edit("app/build.gradle.kts", 'plugins {',
     'import java.util.zip.ZipEntry\nimport java.util.zip.ZipFile\nimport java.util.zip.ZipOutputStream\n\nplugins {')
build_file = root / "app/build.gradle.kts"
moonshine_runtime = r'''

abstract class PrepareTraliveMoonshineAar : DefaultTask() {
  @get:InputFile
  @get:PathSensitive(PathSensitivity.NONE)
  abstract val originalAar: RegularFileProperty

  @get:OutputFile
  abstract val preparedAar: RegularFileProperty

  @TaskAction
  fun prepare() {
    val target = preparedAar.get().asFile
    target.parentFile.mkdirs()
    val removed = mutableSetOf<String>()
    ZipFile(originalAar.get().asFile).use { input ->
      ZipOutputStream(target.outputStream().buffered()).use { output ->
        for (entry in input.entries()) {
          if (entry.name.startsWith("jni/") && entry.name.endsWith("/libonnxruntime.so")) {
            removed.add(entry.name)
            continue
          }
          output.putNextEntry(ZipEntry(entry.name))
          if (!entry.isDirectory) input.getInputStream(entry).use { it.copyTo(output) }
          output.closeEntry()
        }
      }
    }
    check("jni/arm64-v8a/libonnxruntime.so" in removed) {
      "The Moonshine Android AAR packaging changed"
    }
    logger.lifecycle("Removed Moonshine's duplicate ONNX Runtime: ${removed.sorted().joinToString()}")
  }
}

val traliveMoonshineOriginal by configurations.creating {
  isCanBeConsumed = false
  isCanBeResolved = true
  isTransitive = false
}
val prepareTraliveMoonshineAar by tasks.registering(PrepareTraliveMoonshineAar::class) {
  originalAar.set(layout.file(traliveMoonshineOriginal.elements.map { it.single().asFile }))
  preparedAar.set(layout.buildDirectory.file("generated/tralive/moonshine-voice-0.1.6.aar"))
}
dependencies {
  traliveMoonshineOriginal("ai.moonshine:moonshine-voice:0.1.6@aar")
  implementation(files(prepareTraliveMoonshineAar.flatMap { it.preparedAar }).builtBy(prepareTraliveMoonshineAar))
  // Runtime dependencies declared by Moonshine Voice 0.1.6's Android library.
  implementation("androidx.appcompat:appcompat:1.6.1")
  implementation("com.google.android.material:material:1.10.0")
  implementation("com.squareup.okhttp3:okhttp:4.12.0")
  implementation("androidx.work:work-runtime:2.9.1")
}
'''
build_file.write_text(build_file.read_text(encoding="utf-8") + moonshine_runtime, encoding="utf-8")
edit("app/src/main/java/com/example/asr/SpeechRecognizerEngine.kt",
     '                val error = "Failed to initialize ASR engine: ${t.localizedMessage}"',
     '''                val detail = t.cause?.message ?: t.message.orEmpty()
                val error = if (t is LinkageError)
                    "离线识别组件加载失败（${t.javaClass.simpleName}）：$detail"
                else
                    "无法初始化语音识别（${t.javaClass.simpleName}）：$detail"''')
# Portable backups use the native model directory and the system file picker.
backup_source = root / "app/src/main/java/com/example/asr/SpeechModelBackup.kt"
backup_source.write_text((Path(__file__).resolve().parent / "patch_files" / "SpeechModelBackup.kt").read_text(encoding="utf-8"), encoding="utf-8")
backup_test = root / "app/src/test/java/com/example/SpeechModelBackupTest.kt"
backup_test.write_text((Path(__file__).resolve().parent / "patch_files" / "SpeechModelBackupTest.kt").read_text(encoding="utf-8"), encoding="utf-8")
smoke_test = root / "app/src/androidTest/java/com/example/NativeRecognizerLoadTest.kt"
smoke_test.write_text((Path(__file__).resolve().parent / "patch_files" / "NativeRecognizerLoadTest.kt").read_text(encoding="utf-8"), encoding="utf-8")
manager = "app/src/main/java/com/example/asr/ModelManager.kt"
edit(manager, "import android.content.Context", "import android.content.Context\nimport kotlinx.coroutines.sync.Mutex\nimport kotlinx.coroutines.sync.withLock")
edit(manager, '    private val _activeDownloadId = MutableStateFlow<String?>(null)', '''    private val portableFileLock = Mutex()
    private var workingOnBackup = false
    private val _activeDownloadId = MutableStateFlow<String?>(null)

    internal suspend fun <T> withPortableModelOperation(work: suspend () -> T): T = withContext(Dispatchers.IO) {
        portableFileLock.withLock {
            synchronized(this@ModelManager) {
                check(_activeDownloadId.value == null) { "请等待当前模型下载完成" }
                workingOnBackup = true
            }
            try {
                work()
            } finally {
                synchronized(this@ModelManager) { workingOnBackup = false }
            }
        }
    }''')
edit(manager, '            if (_activeDownloadId.value != null) {',
     '            if (workingOnBackup || _activeDownloadId.value != null) {')
edit(manager, '''    suspend fun deleteModel(model: AsrModelConfig = _selectedModel.value): Boolean = withContext(Dispatchers.IO) {
        migrateLegacyFlatInstall()''', '''    suspend fun deleteModel(model: AsrModelConfig = _selectedModel.value): Boolean = withContext(Dispatchers.IO) {
        portableFileLock.withLock { deleteModelFiles(model) }
    }

    private suspend fun deleteModelFiles(model: AsrModelConfig): Boolean {
        migrateLegacyFlatInstall()''')
edit(manager, '''        checkCurrentModelStatus()
        success
    }''', '''        checkCurrentModelStatus()
        return success
    }''')
edit("app/src/main/java/com/example/ui/ModelManagementScreen.kt",
     'import androidx.compose.foundation.BorderStroke',
     '''import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import com.example.asr.SpeechModelBackup
import kotlinx.coroutines.CancellationException''')
edit("app/src/main/java/com/example/ui/ModelManagementScreen.kt", '    var tab by rememberSaveable { mutableIntStateOf(0) }',
     '''    val backup = remember(context, viewModel) {
        SpeechModelBackup(viewModel.modelManager, context.applicationContext.contentResolver)
    }
    val backupScope = rememberCoroutineScope()
    var backupMessage by rememberSaveable { mutableStateOf("") }
    var backupBusy by remember { mutableStateOf(false) }

    fun transfer(work: suspend () -> String) {
        if (backupBusy || isCapturing || activeDownloadId != null) return
        backupBusy = true
        backupMessage = "正在处理模型文件…"
        backupScope.launch {
            try {
                backupMessage = work()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                backupMessage = "操作失败：${e.localizedMessage.orEmpty()}"
            } finally {
                backupBusy = false
            }
        }
    }

    val exportModels = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/zip")) { uri ->
        if (uri != null) transfer { "已备份 ${backup.export(uri)} 个语音模型" }
    }
    val importModels = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) transfer { "已恢复 ${backup.restore(uri)} 个语音模型，已安装模型已保留" }
    }

    var tab by rememberSaveable { mutableIntStateOf(0) }''')
edit("app/src/main/java/com/example/ui/ModelManagementScreen.kt", '        item(key = "tabs") {',
     '''        item(key = "speech_backup") {
            val canTransfer = !backupBusy && !isCapturing && activeDownloadId == null
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(enabled = canTransfer && readyIds.isNotEmpty(),
                    onClick = { exportModels.launch("Tralive-Speech-Models.zip") }) { Text("备份语音模型") }
                OutlinedButton(enabled = canTransfer,
                    onClick = { importModels.launch(arrayOf("application/zip", "application/octet-stream")) }) { Text("恢复模型") }
            }
            if (backupMessage.isNotBlank()) Text(backupMessage, style = MaterialTheme.typography.bodySmall)
        }
        item(key = "tabs") {''')


# Install Spanish/Chinese glossary and Tatoeba TSV files as local SQLite indexes.
for target in ("main/java/com/example/translate/OfflineClassroomPhrases.kt",
               "test/java/com/example/OfflineClassroomPhrasesTest.kt"):
    source = Path(__file__).resolve().parent / "patch_files" / Path(target).name
    (root / "app/src" / target).write_text(source.read_text(encoding="utf-8"), encoding="utf-8")

edit("app/src/main/java/com/example/translate/LocalTranslatorEngine.kt",
     '        if (!hasRequiredPacks(detectedCode, tgtCode)) {',
     '''        if (request.isFinal && detectedCode == "es" && tgtCode == "zh") {
            val local = OfflineClassroomPhrases.match(context, text)
            if (local != null) {
                _isModelMissing.value = false
                return result(local.translation, TranslationStatus.TRANSLATED, srcCodeForEmission, detectedName)
            }
        }

        if (!hasRequiredPacks(detectedCode, tgtCode)) {''')
edit("app/src/main/java/com/example/ui/ModelManagementScreen.kt",
     "import com.example.asr.SpeechModelBackup",
     "import com.example.asr.SpeechModelBackup\nimport com.example.translate.OfflineClassroomPhrases")
edit("app/src/main/java/com/example/ui/ModelManagementScreen.kt",
     '    var tab by rememberSaveable { mutableIntStateOf(0) }',
     '''    var glossaryInstalled by remember {
        mutableStateOf(OfflineClassroomPhrases.isInstalled(context, OfflineClassroomPhrases.Resource.GLOSSARY))
    }
    var tatoebaInstalled by remember {
        mutableStateOf(OfflineClassroomPhrases.isInstalled(context, OfflineClassroomPhrases.Resource.TATOEBA))
    }
    val importGlossary = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) transfer {
            val count = OfflineClassroomPhrases.install(context, OfflineClassroomPhrases.Resource.GLOSSARY, uri)
            glossaryInstalled = true
            "已导入词典（$count 行）"
        }
    }
    val importTatoeba = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) transfer {
            val count = OfflineClassroomPhrases.install(context, OfflineClassroomPhrases.Resource.TATOEBA, uri)
            tatoebaInstalled = true
            "已导入 Tatoeba（$count 行）"
        }
    }
    val textFormats = arrayOf("text/*", "application/octet-stream")
    var tab by rememberSaveable { mutableIntStateOf(0) }''')
edit("app/src/main/java/com/example/ui/ModelManagementScreen.kt",
     '            item(key = "language_header") {',
     '''            if (tab == 2) item(key = "local_translation_resources") {
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    val canImport = !backupBusy && !isCapturing && activeDownloadId == null
                    Text("离线西中词句", style = MaterialTheme.typography.titleSmall)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(enabled = canImport, onClick = { importGlossary.launch(textFormats) }) {
                            Text(if (glossaryInstalled) "更新词典" else "导入词典")
                        }
                        OutlinedButton(enabled = canImport, onClick = { importTatoeba.launch(textFormats) }) {
                            Text(if (tatoebaInstalled) "更新 Tatoeba" else "导入 Tatoeba")
                        }
                    }
                    Text("UTF-8 TSV · 确认后的西语整句优先查询本地词句", style = MaterialTheme.typography.labelSmall)
                }
            }
            item(key = "language_header") {''')


for name in ("MadladEngine.kt", "MadladOffline.kt"):
    source = Path(__file__).resolve().parent / "patch_files" / name
    (root / "app/src/main/java/com/example/translate" / name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8")

# Use a single complete ONNX Runtime in this experimental build. The emulator
# test loads Sherpa, Moonshine, and the Java ORT/DJL interfaces in one process.
edit("app/build.gradle.kts", "  implementation(libs.sherpa.onnx)", '''  implementation(libs.sherpa.onnx) {
    exclude(group = "com.bihe0832.android", module = "lib-onnx")
  }
  implementation("com.microsoft.onnxruntime:onnxruntime-android:1.30.0")
  implementation("ai.djl.android:core:0.33.0")
  implementation("ai.djl.huggingface:tokenizers:0.33.0")
  implementation("ai.djl.android:tokenizer-native:0.33.0")''')
edit("app/src/main/java/com/example/translate/LocalTranslatorEngine.kt",
     '''                return result(local.translation, TranslationStatus.TRANSLATED, srcCodeForEmission, detectedName)
            }
        }''',
     '''                return result(local.translation, TranslationStatus.TRANSLATED, srcCodeForEmission, detectedName)
            }
            val enhanced = MadladOffline.translate(context, text)
            if (enhanced != null) {
                _isModelMissing.value = false
                return result(enhanced, TranslationStatus.TRANSLATED, srcCodeForEmission, detectedName)
            }
        }''')
edit("app/src/main/java/com/example/ui/ModelManagementScreen.kt",
     "import com.example.translate.OfflineClassroomPhrases",
     "import com.example.translate.OfflineClassroomPhrases\nimport com.example.translate.MadladOffline")
edit("app/src/main/java/com/example/ui/ModelManagementScreen.kt",
     '    val textFormats = arrayOf("text/*", "application/octet-stream")',
     '''    val madladStatus by MadladOffline.status.collectAsStateWithLifecycle()
    var madladInstalled by remember { mutableStateOf(MadladOffline.isInstalled(context)) }
    var madladEnabled by remember { mutableStateOf(MadladOffline.enabled(context)) }
    val importMadlad = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) transfer {
            MadladOffline.importPack(context, uri)
            madladInstalled = true
            "MADLAD 已安装"
        }
    }
    val textFormats = arrayOf("text/*", "application/octet-stream")''')
edit("app/src/main/java/com/example/ui/ModelManagementScreen.kt",
     '            if (tab == 2) item(key = "local_translation_resources") {',
     '''            if (tab == 2) item(key = "madlad_translation_model") {
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    val canChange = !backupBusy && !isCapturing
                    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.weight(1f)) {
                            Text("MADLAD-400 3B int4", style = MaterialTheme.typography.titleSmall)
                            Text("西语→中文 · 确认字幕增强 · 模型包约 1.48 GB",
                                style = MaterialTheme.typography.labelSmall)
                        }
                        Switch(checked = madladEnabled, enabled = canChange && madladInstalled,
                            onCheckedChange = { checked ->
                                transfer {
                                    MadladOffline.setEnabled(context, checked)
                                    madladEnabled = checked
                                    if (checked) "已启用 MADLAD" else "已停用 MADLAD"
                                }
                            })
                    }
                    if (madladInstalled) {
                        TextButton(enabled = canChange, onClick = {
                            transfer {
                                MadladOffline.remove(context)
                                madladInstalled = false
                                madladEnabled = false
                                "已删除 MADLAD 的应用内副本"
                            }
                        }) { Text("移除模型") }
                    } else {
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedButton(enabled = canChange, onClick = {
                                val intent = android.content.Intent(android.content.Intent.ACTION_VIEW,
                                    android.net.Uri.parse(MadladOffline.DOWNLOAD))
                                runCatching { context.startActivity(intent) }
                                    .onFailure { backupMessage = "无法打开下载页面" }
                            }) { Text("下载模型包") }
                            OutlinedButton(enabled = canChange, onClick = {
                                importMadlad.launch(arrayOf("application/zip", "application/octet-stream"))
                            }) { Text("导入模型包") }
                        }
                    }
                    if (madladStatus.isNotBlank()) Text(madladStatus, style = MaterialTheme.typography.labelSmall)
                }
            }
            if (tab == 2) item(key = "local_translation_resources") {''')

edit("app/build.gradle.kts",'applicationId = "app.tralive.diag"','applicationId = "app.tralive.madlad"')
edit("app/build.gradle.kts",'versionCode = 30001','versionCode = 32001')
edit("app/build.gradle.kts",'versionName = "3.0-diagnostics"','versionName = "3.2.0-madlad"')
edit("app/src/main/res/values/strings.xml",
     '<string name="app_name">Tralive v3 诊断版</string>',
     '<string name="app_name">Tralive 流式实验版</string>')
edit("app/src/test/java/com/example/ExampleRobolectricTest.kt",
     'assertEquals("Tralive v3 诊断版", appName)',
     'assertEquals("Tralive 流式实验版", appName)')
print("Moonshine shared-PCM stream comparison integrated.")
