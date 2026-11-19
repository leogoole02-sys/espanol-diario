#!/usr/bin/env python3
"""Add the published Nemotron 3.5 streaming model for Spanish classrooms."""

from pathlib import Path
import shutil
import sys

root = Path(sys.argv[1] if len(sys.argv) > 1 else "upstream")
source = root / "app/src/main/java/com/example"


def replace(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, (path, old, text.count(old))
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


models = source / "asr/ModelManager.kt"
replace(models, '        const val NEMOTRON_ES_ID =', '''        const val NEMOTRON_35_ES_ID = "nemotron_35_es_es"
        const val NEMOTRON_ES_ID =''')
replace(models, '    val importOnly: Boolean get() = downloadUrl.isBlank()', '''    val importOnly: Boolean get() = downloadUrl.isBlank()
    val streamLocale: String? get() = when (id) {
        ModelManager.NEMOTRON_35_ES_ID -> "es-ES"
        ModelManager.NEMOTRON_ES_ID -> "es"
        else -> null
    }''')
replace(models, '    val languageHints: List<String> = emptyList()\n', '''    val languageHints: List<String> = emptyList(),
    val downloadSha256: String? = null
''')
replace(models, '        AsrModelConfig(\n            id = NEMOTRON_ES_ID,', '''        AsrModelConfig(
            id = NEMOTRON_35_ES_ID,
            name = "Nemotron 3.5 西语 INT8",
            languageCode = "es",
            languages = listOf("Spanish"),
            description = "NVIDIA Nemotron 3.5 ASR Streaming 0.6B。使用西班牙西语（es-ES）离线识别，1120 毫秒分块。",
            downloadUrl = "$RELEASE_URL/sherpa-onnx-nemotron-3.5-asr-streaming-0.6b-1120ms-int8-2026-06-11.tar.bz2",
            totalSizeBytes = 475_276_334L,
            memoryMb = 1200,
            encoderFilename = "encoder.int8.onnx",
            decoderFilename = "decoder.int8.onnx",
            joinerFilename = "joiner.int8.onnx",
            hasPunctuation = true,
            license = "OpenMDW 1.1",
            downloadSha256 = "adbdd5e9fef87300c37cebfcfc4f1ebe56845c860c8a760af0a1dd65ce9beed3"
        ),
        AsrModelConfig(
            id = NEMOTRON_ES_ID,''')
replace(models, '        if (crashedId == NEMOTRON_ES_ID) {', '''        if (crashedId == NEMOTRON_ES_ID || crashedId == NEMOTRON_35_ES_ID) {''')
replace(models, '            // Extract the downloaded model', '''            model.downloadSha256?.let { expected ->
                if (!expected.equals(sha256Of(tempArchiveFile), ignoreCase = true)) {
                    throw IOException("模型下载校验失败，请重新下载")
                }
            }

            // Extract the downloaded model''')

engine = source / "asr/SpeechRecognizerEngine.kt"
replace(engine,
        'featureDim = if (resolved.modelId == ModelManager.NEMOTRON_ES_ID) 128 else 80',
        'featureDim = if (resolved.model.streamLocale != null) 128 else 80')
replace(engine,
        '            if (modelId == ModelManager.NEMOTRON_ES_ID) stream.setOption("language", "es")',
        '''            val model = modelManager.availableModels.firstOrNull { it.id == modelId }
            model?.streamLocale?.let { stream.setOption("language", it) }''')
replace(engine, '''        val next = if (loadedConfig?.modelId == ModelManager.NEMOTRON_ES_ID) {
            // Unified ASR retains the encoder and predictor context across subtitle boundaries.''',
        '''        val modelId = loadedConfig?.modelId
        val next = if (modelId == ModelManager.NEMOTRON_ES_ID || modelId == ModelManager.NEMOTRON_35_ES_ID) {
            // Reset the current stream so audio queued beyond the subtitle endpoint stays available.''')
replace(engine, '            val isNemotron = loadedConfig?.modelId == ModelManager.NEMOTRON_ES_ID && recognizer != null && stream != null',
        '''            val modelId = loadedConfig?.modelId
            val isNemotron = modelId == ModelManager.NEMOTRON_ES_ID || modelId == ModelManager.NEMOTRON_35_ES_ID''')
replace(engine, '                val replacement = createOnlineStream(recognizer, ModelManager.NEMOTRON_ES_ID)',
        '                val replacement = createOnlineStream(recognizer, modelId)')
replace(engine, '                        stream.inputFinished()',
        '''                        if (modelId == ModelManager.NEMOTRON_35_ES_ID) {
                            // Sherpa requires a complete chunk to decode; drain partial audio at EOF.
                            stream.acceptWaveform(FloatArray(20_800), 16000)
                        }
                        stream.inputFinished()''')

service = source / "service/AudioCaptureService.kt"
replace(service, '            val streamingProbe = if (streamComparisonEnabled && modelId != ModelManager.NEMOTRON_ES_ID)',
        '''            val streamingProbe = if (streamComparisonEnabled &&
                modelId != ModelManager.NEMOTRON_ES_ID && modelId != ModelManager.NEMOTRON_35_ES_ID)''')

screen = source / "ui/ModelManagementScreen.kt"
replace(screen, 'val popularIds = setOf("kroko_es", ModelManager.NEMOTRON_ES_ID, "moonshine_es", "whisper_base")',
        '''val popularIds = setOf("kroko_es", ModelManager.NEMOTRON_35_ES_ID,
                    ModelManager.NEMOTRON_ES_ID, "moonshine_es", "whisper_base")''')
replace(screen, '可选 Kroko 或 Nemotron 生成西语字幕。Nemotron 需导入独立模型包。',
        '可下载 Nemotron 3.5 西语 INT8 或 Kroko。Nemotron Labs Unified 需导入模型包。')
replace(screen, '                        (isCapturing && model.id == ModelManager.NEMOTRON_ES_ID),',
        '                        (isCapturing && model.streamLocale != null),')

gradle = root / "app/build.gradle.kts"
replace(gradle, 'applicationId = "app.tralive.nemotron"', 'applicationId = "app.tralive.nemotron.es"')
replace(gradle, 'versionCode = 33001', 'versionCode = 33101')
replace(gradle, 'versionName = "3.3.0-nemotron-test"', 'versionName = "3.3.1-nemotron35-es"')

test = root / "app/src/test/java/com/example/ModelSelectionTest.kt"
replace(test, 'val single = streaming.filter { !it.isMultilingual }', '''val spanishTrial = streaming.single { it.id == ModelManager.NEMOTRON_35_ES_ID }
        assertEquals("es-ES", spanishTrial.streamLocale)
        assertEquals("es", spanishTrial.languageCode)
        assertEquals("decoder.int8.onnx", spanishTrial.decoderFilename)
        assertEquals(64, spanishTrial.downloadSha256?.length)
        val single = streaming.filter { !it.isMultilingual && it.id != spanishTrial.id }''')

fixture = Path(__file__).resolve().parent / "patch_files/Nemotron35AndroidTest.kt"
shutil.copyfile(fixture, root / "app/src/androidTest/java/com/example" / fixture.name)
