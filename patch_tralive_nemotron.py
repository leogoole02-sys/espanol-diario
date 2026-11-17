#!/usr/bin/env python3
"""Add the opt-in Nemotron Labs Unified Spanish recognizer to the Android trial."""
from pathlib import Path
import sys

root = Path(sys.argv[1] if len(sys.argv) > 1 else "upstream")
source = root / "app/src/main/java/com/example"

def replace(path, old, new):
    data = path.read_text(encoding="utf-8")
    assert data.count(old) == 1, (path, old[:100], data.count(old))
    path.write_text(data.replace(old, new, 1), encoding="utf-8")

models = source / "asr/ModelManager.kt"
replace(models, '        const val DEFAULT_MODEL_ID =', '        const val NEMOTRON_ES_ID = "nemotron_labs_unified_es"\n        const val DEFAULT_MODEL_ID =')
replace(models, '        AsrModelConfig(\n            id = "kroko_fr",', '''        AsrModelConfig(
            id = NEMOTRON_ES_ID,
            name = "Nemotron 西语 INT8",
            languageCode = "es",
            languages = listOf("Spanish"),
            description = "NVIDIA Nemotron Labs Unified ASR 0.6B。边说边出西语字幕，语言提示为西语。请导入单独提供的模型 ZIP。",
            downloadUrl = "",
            totalSizeBytes = 0L,
            memoryMb = 900,
            encoderFilename = "encoder.int8.onnx",
            decoderFilename = "decoder.onnx",
            joinerFilename = "joiner.onnx",
            hasPunctuation = true,
            license = "OpenMDW 1.1"
        ),
        AsrModelConfig(
            id = "kroko_fr",''')
replace(models, '        val model = availableModels.firstOrNull { it.id == crashedId } ?: return null\n', '''        if (crashedId == NEMOTRON_ES_ID) {
            Log.e(TAG, "Nemotron failed during native initialization; its imported weights were retained")
            val fallback = availableModels.first { it.id == "kroko_es" }
            if (_selectedModel.value.id == crashedId) selectModel(fallback)
            NotificationHelper.showErrorNotification(context, "Nemotron 启动失败", "已保留模型文件，请尝试 Kroko。")
            return null
        }
        val model = availableModels.firstOrNull { it.id == crashedId } ?: return null
''')
replace(models, '    val languageHints: List<String> = emptyList()\n)', '''    val languageHints: List<String> = emptyList()
) {
    val importOnly: Boolean get() = downloadUrl.isBlank()
}''')
replace(models, '    suspend fun downloadModel(model: AsrModelConfig = _selectedModel.value) = withContext(Dispatchers.IO) {',
        '''    suspend fun downloadModel(model: AsrModelConfig = _selectedModel.value) = withContext(Dispatchers.IO) {
        if (model.importOnly) {
            _lastDownloadId.value = model.id
            _downloadState.value = ModelDownloadState.Error("请在模型管理中导入此模型的 ZIP")
            return@withContext
        }''')
engine = source / "asr/SpeechRecognizerEngine.kt"
replace(engine, 'featConfig = FeatureConfig(sampleRate = 16000, featureDim = 80),',
        'featConfig = FeatureConfig(sampleRate = 16000, featureDim = if (resolved.modelId == ModelManager.NEMOTRON_ES_ID) 128 else 80),')
replace(engine, '''                val recognizer = loadNative(resolved.modelId) { OnlineRecognizer(config = recognizerConfig) }
                val stream = recognizer.createStream()''', '''                val (recognizer, stream) = loadNative(resolved.modelId) {
                    val created = OnlineRecognizer(config = recognizerConfig)
                    try {
                        created to createOnlineStream(created, resolved.modelId)
                    } catch (t: Throwable) {
                        created.release()
                        throw t
                    }
                }''')
replace(engine, '''    private fun finishUtterance(recognizer: OnlineRecognizer, stream: OnlineStream, now: Long): OnlineStream {''', '''    private fun createOnlineStream(recognizer: OnlineRecognizer, modelId: String?): OnlineStream {
        val stream = recognizer.createStream()
        try {
            if (modelId == ModelManager.NEMOTRON_ES_ID) stream.setOption("language", "es")
        } catch (t: Throwable) {
            stream.release()
            throw t
        }
        return stream
    }

    private fun finishUtterance(recognizer: OnlineRecognizer, stream: OnlineStream, now: Long): OnlineStream {''')
replace(engine, '''        val next = recognizer.createStream()
        onlineStream = next
        try {
            stream.release()
        } catch (t: Throwable) {
            Log.w(TAG, "Failed releasing finished stream: ${t.message}")
        }
        lastOutputOrResetTime = now''', '''        val next = if (loadedConfig?.modelId == ModelManager.NEMOTRON_ES_ID) {
            // Unified ASR retains the encoder and predictor context across subtitle boundaries.
            recognizer.reset(stream)
            stream
        } else {
            createOnlineStream(recognizer, loadedConfig?.modelId).also { replacement ->
                onlineStream = replacement
                try {
                    stream.release()
                } catch (t: Throwable) {
                    Log.w(TAG, "Failed releasing finished stream: ${t.message}")
                }
            }
        }
        lastOutputOrResetTime = now''')
replace(engine, '''            val current = currentRawDraft.trim()
            if (current.isNotEmpty()) {''', '''            val isNemotron = loadedConfig?.modelId == ModelManager.NEMOTRON_ES_ID && recognizer != null && stream != null
            if (isNemotron && recognizer != null && stream != null) {
                val tail = synchronized(pcmChunkAccumulator) {
                    pcmChunkAccumulator.toFloatArray().also { pcmChunkAccumulator.clear() }
                }
                val replacement = createOnlineStream(recognizer, ModelManager.NEMOTRON_ES_ID)
                try {
                    if (tail.isNotEmpty()) stream.acceptWaveform(tail, 16000)
                    if (audioFeedingStarted || tail.isNotEmpty()) {
                        stream.inputFinished()
                        while (recognizer.isReady(stream)) recognizer.decode(stream)
                        val text = recognizer.getResult(stream).text.trim().ifBlank { currentRawDraft }
                        handleFinishedText(text, currentUtteranceId, System.currentTimeMillis())
                    }
                    currentRawDraft = ""
                } finally {
                    onlineStream = replacement
                    stream.release()
                    audioFeedingStarted = false
                    currentUtteranceId = utteranceEpochCounter.incrementAndGet()
                }
            }
            val current = currentRawDraft.trim()
            if (current.isNotEmpty()) {''')
screen = source / "ui/ModelManagementScreen.kt"
replace(screen, '''val popularIds = setOf("kroko_es", "moonshine_es", "whisper_base")''',
                '''val popularIds = setOf("kroko_es", ModelManager.NEMOTRON_ES_ID, "moonshine_es", "whisper_base")''')
if "import com.example.asr.ModelManager\n" not in screen.read_text(encoding="utf-8"):
    replace(screen, "import com.example.asr.ModelDownloadState\n", "import com.example.asr.ModelDownloadState\nimport com.example.asr.ModelManager\n")
replace(screen, '''                    downloadBlocked = activeDownloadId != null && !isDownloading,''',
                '''                    downloadBlocked = backupBusy || (activeDownloadId != null && !isDownloading) ||
                        (isCapturing && model.id == ModelManager.NEMOTRON_ES_ID),''')
replace(screen, '''                    onDownload = { viewModel.downloadAsrModel(model) },''', '''                    onDownload = {
                        if (model.importOnly) {
                            importModels.launch(arrayOf("application/zip", "application/octet-stream"))
                        } else {
                            viewModel.downloadAsrModel(model)
                        }
                    },''')
replace(screen, '''                        "${compactSize(model.totalSizeBytes / (1024L * 1024L))} 下载 · ${model.memoryMb}MB 内存",''',
                '''                        if (model.importOnly) "导入模型包 · 西语"
                        else "${compactSize(model.totalSizeBytes / (1024L * 1024L))} 下载 · ${model.memoryMb}MB 内存",''')
replace(screen, '''modifier = Modifier.height(36.dp).testTag("download_asr_${model.id}")) { Text("下载") }''',
                '''modifier = Modifier.height(36.dp).testTag("download_asr_${model.id}")) {
                        Text(if (model.importOnly) "导入" else "下载")
                    }''')
replace(screen, '''Kroko 实时字幕＋Moonshine 句子复核，两者均需下载；Whisper 供单独对比。''',
                '''可选 Kroko 或 Nemotron 生成西语字幕。Nemotron 需导入独立模型包。''')
service = source / "service/AudioCaptureService.kt"
replace(service, '''            val streamingProbe = if (streamComparisonEnabled)
                MoonshineStreamingProbe.createIfInstalled(this@AudioCaptureService) else null''', '''            val modelId = getModelManager(this@AudioCaptureService).selectedModel.value.id
            val streamingProbe = if (streamComparisonEnabled && modelId != ModelManager.NEMOTRON_ES_ID)
                MoonshineStreamingProbe.createIfInstalled(this@AudioCaptureService) else null''')
gradle = root / "app/build.gradle.kts"
replace(gradle, 'applicationId = "app.tralive.madlad.repair"', 'applicationId = "app.tralive.nemotron"')
replace(gradle, 'versionCode = 32005', 'versionCode = 33001')
replace(gradle, 'versionName = "3.2.4-madlad"', 'versionName = "3.3.0-nemotron-test"')
replace(gradle, 'listOf("arm64-v8a", "armeabi-v7a", "x86_64")', 'listOf("arm64-v8a", "x86_64")')
strings = root / "app/src/main/res/values/strings.xml"
replace(strings, '<string name="app_name">Tralive MADLAD 修复版</string>', '<string name="app_name">Tralive Nemotron 测试版</string>')
tests = root / "app/src/test/java/com/example"
replace(tests / "ModelSelectionTest.kt",
        "        val streaming = manager.modelsFor(com.example.asr.RecognitionMode.SPEED)",
        '''        val streaming = manager.modelsFor(com.example.asr.RecognitionMode.SPEED).filterNot { it.importOnly }
        val imported = manager.availableModels.filter { it.importOnly }
        assertEquals(listOf(ModelManager.NEMOTRON_ES_ID), imported.map { it.id })
        assertEquals("es", imported.single().languageCode)
        assertEquals(com.example.asr.RecognitionMode.SPEED, imported.single().mode)''')
replace(tests / "ModelSelectionTest.kt",
        "manager.availableModels.all { it.downloadUrl.startsWith(ModelManager.RELEASE_URL) }",
        "manager.availableModels.filterNot { it.importOnly }.all { it.downloadUrl.startsWith(ModelManager.RELEASE_URL) }")
replace(tests / "OfflineFallbackAndCatalogTest.kt",
        'models.all { it.downloadUrl.startsWith("https://") }',
        'models.filterNot { it.importOnly }.all { it.downloadUrl.startsWith("https://") }')
for test in (root / "app/src").rglob("*.kt"):
    if "test" not in test.relative_to(root).parts and "androidTest" not in test.relative_to(root).parts:
        continue
    text = test.read_text(encoding="utf-8")
    updated = text.replace('"Tralive MADLAD 修复版"', '"Tralive Nemotron 测试版"')
    if updated != text:
        test.write_text(updated, encoding="utf-8")
