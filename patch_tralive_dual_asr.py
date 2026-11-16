#!/usr/bin/env python3
"""Offline Spanish dual-pass add-on. Run after existing Tralive bundled-model patch."""
from pathlib import Path
import sys
root = Path(sys.argv[1] if len(sys.argv)>1 else "upstream")
base = "app/src/main/java/com/example/"
def replace(path, before, after, count=1):
    p=root/path
    s=p.read_text(encoding="utf-8")
    actual=s.count(before)
    if actual!=count:
        raise RuntimeError(f"{path}: expected {count} occurrences, got {actual}: {before[:100]}")
    p.write_text(s.replace(before,after,count),encoding="utf-8")
def edit(rel,before,after,count=1):
    replace(base+rel,before,after,count)

edit("asr/OfflinePhraseRecognizer.kt",
     "private const val LEAD_IN_SAMPLES = SAMPLE_RATE / 4",
     "private const val LEAD_IN_SAMPLES = (SAMPLE_RATE * 65) / 100")
edit("asr/SpeechRecognizerEngine.kt",
     "val language: String? = null) : AsrUtteranceEvent()\n}",
     "val language: String? = null, val provisional: Boolean = false, val refined: Boolean = false) : AsrUtteranceEvent()\n}")
edit("asr/SpeechRecognizerEngine.kt",
     "    // Emits live partial recognized text\n",
     """    @Volatile var secondaryPassActive: Boolean = false
        private set
    private val _secondaryPassState = MutableStateFlow(false)
    val secondaryPassState: StateFlow<Boolean> = _secondaryPassState.asStateFlow()
    fun setSecondaryPassActive(active: Boolean) {
        secondaryPassActive = active
        _secondaryPassState.value = active
    }
    fun submitSecondaryFinal(text: String) {
        if (!secondaryPassActive) return
        val verified = text.trim()
        if (!SpeechValidator.isGenuineSpeech(verified)) return
        emitFinalUtterance(verified, utteranceEpochCounter.incrementAndGet(), "es", isRefined = true)
    }

    // Emits live partial recognized text
""")
edit("asr/SpeechRecognizerEngine.kt",
     "private fun emitFinalUtterance(clause: String, utteranceId: Long, language: String? = null) {",
     "private fun emitFinalUtterance(clause: String, utteranceId: Long, language: String? = null, isRefined: Boolean = false) {")
edit("asr/SpeechRecognizerEngine.kt",
     "AsrUtteranceEvent.Final(trimmed, utteranceId = utteranceId, language = language)",
     "AsrUtteranceEvent.Final(trimmed, utteranceId = utteranceId, language = language, provisional = secondaryPassActive && !isRefined, refined = isRefined)")

edit("service/AudioCaptureService.kt",
     "import com.example.asr.SpeechRecognizerEngine",
     "import com.example.asr.SpeechRecognizerEngine\nimport com.example.asr.DualSpanishRecognizer")
edit("service/AudioCaptureService.kt",
     "translatorEngine.translateText(event.text, isFinal = true, utteranceId = event.utteranceId, languageHint = event.language)",
     "translatorEngine.translateText(event.text, isFinal = !event.provisional, utteranceId = event.utteranceId, languageHint = event.language)")
edit("service/AudioCaptureService.kt",
     "    @Volatile private var isDebugRecordingActive = false",
     """    @Volatile private var isDebugRecordingActive = false
    @Volatile private var enableDualSpanish = true
    @Volatile private var activeDualSpanish: DualSpanishRecognizer? = null""")
edit("service/AudioCaptureService.kt",
     "                isDebugRecordingActive = settings.isDebugAudioRecordingEnabled\n                noiseGateLevel = settings.noiseGateThreshold",
     "                isDebugRecordingActive = settings.isDebugAudioRecordingEnabled\n                enableDualSpanish = settings.isDualSpanishEnabled\n                noiseGateLevel = settings.noiseGateThreshold",2)
edit("service/AudioCaptureService.kt",
     "                    com.example.lecture.LectureArchive.pause()",
     "                    com.example.lecture.LectureArchive.pause()\n                    activeDualSpanish?.flushOnPause()")
edit("service/AudioCaptureService.kt",
     "            // Dedicated High-Priority Audio Buffer:",
     """            // Kroko continues showing live words, while Moonshine reviews the raw speech.
            val dualSpanish = if (enableDualSpanish &&
                speechEngine.spokenLanguageHint == "es" &&
                getModelManager(this@AudioCaptureService).selectedModel.value.id == "kroko_es") {
                DualSpanishRecognizer.create(getModelManager(this@AudioCaptureService), speechEngine)
            } else null
            activeDualSpanish = dualSpanish

            // Dedicated High-Priority Audio Buffer:""")
edit("service/AudioCaptureService.kt",
     "                            if (floatSamples.isEmpty()) continue",
     """                            if (floatSamples.isEmpty()) continue
                            // Second pass receives pre-denoise audio so quiet word onsets survive.
                            dualSpanish?.offer(floatSamples)""")
edit("service/AudioCaptureService.kt",
     "                    speechEngine.endCapture()",
     "                    dualSpanish?.finish()\n                    activeDualSpanish = null\n                    speechEngine.endCapture()")

edit("data/SettingsRepository.kt",
     "    val isDebugAudioRecordingEnabled: Boolean = false, // saves recognizer input to files/debug",
     "    val isDebugAudioRecordingEnabled: Boolean = false, // saves recognizer input to files/debug\n    val isDualSpanishEnabled: Boolean = true,")
edit("data/SettingsRepository.kt",
     '        val KEY_DEBUG_RECORD = booleanPreferencesKey("pref_debug_record_audio")',
     '        val KEY_DEBUG_RECORD = booleanPreferencesKey("pref_debug_record_audio")\n        val KEY_DUAL_SPANISH = booleanPreferencesKey("pref_dual_spanish_review")')
edit("data/SettingsRepository.kt",
     "            isDebugAudioRecordingEnabled = preferences[PreferencesKeys.KEY_DEBUG_RECORD] ?: d.isDebugAudioRecordingEnabled,",
     "            isDebugAudioRecordingEnabled = preferences[PreferencesKeys.KEY_DEBUG_RECORD] ?: d.isDebugAudioRecordingEnabled,\n            isDualSpanishEnabled = preferences[PreferencesKeys.KEY_DUAL_SPANISH] ?: d.isDualSpanishEnabled,")
edit("data/SettingsRepository.kt",
     "    suspend fun updateDebugAudioRecording(enabled: Boolean) {",
     """    suspend fun updateDualSpanish(enabled: Boolean) {
        appContext.dataStore.edit { it[PreferencesKeys.KEY_DUAL_SPANISH] = enabled }
    }
    suspend fun updateDebugAudioRecording(enabled: Boolean) {""")
edit("ui/SettingsScreen.kt",
     '            ChoiceSetting(\n                title = "背景降噪",',
     '''            SwitchSetting(
                title = "双模型复核（西语）",
                subtitle = "Kroko 实时识别，Moonshine 分句复核并保存。占用更多内存，卡顿时自动退回单模型。",
                checked = settings.isDualSpanishEnabled,
                tag = "toggle_dual_spanish_review"
            ) { scope.launch { repo.updateDualSpanish(it) } }

            ChoiceSetting(
                title = "背景降噪",''')
edit("ui/MainScreen.kt",
     "    val modelTooSlow by viewModel.isSpeechModelTooSlow.collectAsStateWithLifecycle()",
     "    val modelTooSlow by viewModel.isSpeechModelTooSlow.collectAsStateWithLifecycle()\n    val dualActive by viewModel.speechEngine.secondaryPassState.collectAsStateWithLifecycle()")
edit("ui/MainScreen.kt",
     "                translatedSpeech = translatedSpeech,\n                textScale = mainTextScale,",
     "                translatedSpeech = translatedSpeech,\n                dualActive = dualActive,\n                textScale = mainTextScale,")
edit("ui/MainScreen.kt",
     "            translatedSpeech = translatedSpeech,\n            textScale = mainTextScale,",
     "            translatedSpeech = translatedSpeech,\n            dualActive = dualActive,\n            textScale = mainTextScale,")
edit("ui/MainScreen.kt",
     "    translatedSpeech: String,\n    textScale: Float = 1f,",
     "    translatedSpeech: String,\n    dualActive: Boolean = false,\n    textScale: Float = 1f,")
edit("ui/MainScreen.kt",
     "                if (isCapturing) ListeningPill()",
     '''                if (isCapturing) {
                    if (dualActive) Text("双模型复核", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.primary)
                    else ListeningPill()
                }''')

# Installer runs in ModelManager's IO init coroutine, before the ready-model scan.
edit("asr/ModelManager.kt",
     '            if (damagedModel?.id != "kroko_es") installBundledSpanishModelIfPresent()',
     '''            if (damagedModel?.id != "kroko_es") installBundledSpanishModelIfPresent()
            if (damagedModel?.id != "moonshine_es") installBundledSecondaryIfPresent()''')
install='''    /** Extracts complete Moonshine ES + Silero VAD from APK assets, without network. */
    private fun installBundledSecondaryIfPresent() {
        val model = availableModels.firstOrNull { it.id == "moonshine_es" } ?: return
        val vadFile = vadModelFile()
        try {
            if (!isVadInstalled()) {
                vadFile.parentFile?.mkdirs()
                val temp = File(vadFile.parentFile, VAD_FILENAME + ".installing")
                context.assets.open("model_packs/silero_vad.onnx").use { source ->
                    FileOutputStream(temp).use { target -> source.copyTo(target) }
                }
                if (temp.length() < 100_000L || !temp.renameTo(vadFile))
                    throw IOException("Bundled VAD file invalid")
            }
        } catch (e: Exception) {
            Log.e(TAG, "Cannot install bundled VAD", e)
            return
        }
        if (resolveFilesInModelDir(model) != null) return
        val target = getModelDirectory(model)
        val stage = File(getModelsDirectory(), model.id + STAGING_SUFFIX)
        try {
            stage.deleteRecursively()
            if (!stage.mkdirs()) throw IOException("Auxiliary model staging failed")
            val names = setOf(model.encoderFilename, model.decoderFilename, model.tokensFilename)
            var total = 0L
            context.assets.open("model_packs/moonshine_es.tar.bz2").use { raw ->
                BZip2CompressorInputStream(BufferedInputStream(raw, 65536)).use { bz ->
                    TarArchiveInputStream(bz).use { tar ->
                        var entry = tar.nextEntry
                        while (entry != null) {
                            if (entry.isFile && !entry.isLink && !entry.isSymbolicLink) {
                                val name = entry.name.substringAfterLast('/')
                                if (name in names) {
                                    FileOutputStream(File(stage, name)).use { out ->
                                        val buffer = ByteArray(65536)
                                        while (true) {
                                            val n = tar.read(buffer)
                                            if (n < 0) break
                                            total += n
                                            if (total > 350L * 1024 * 1024)
                                                throw IOException("Moonshine model too large")
                                            out.write(buffer, 0, n)
                                        }
                                    }
                                }
                            }
                            entry = tar.nextEntry
                        }
                    }
                }
            }
            if (resolveFilesInModelDir(model, stage) == null)
                throw IOException("Bundled Moonshine model failed verification")
            if (target.exists()) target.deleteRecursively()
            if (!stage.renameTo(target)) throw IOException("Cannot finalize Moonshine model")
            Log.i(TAG, "Bundled offline Spanish reviewer installed")
        } catch (e: Exception) {
            stage.deleteRecursively()
            Log.e(TAG, "Moonshine reviewer install failed; Kroko stays active", e)
        }
    }

'''
edit("asr/ModelManager.kt",
     "    // ---- Crash guard for native model loading ----",
     install+"    // ---- Crash guard for native model loading ----")

# Reuse all existing functions and the unchanged user's 2.0 product version.
replace("app/build.gradle.kts","versionCode = 20001","versionCode = 20010")
replace("app/build.gradle.kts",'applicationId = "app.livesub.cn"','applicationId = "app.tralive.dual"')
replace("app/src/main/res/values/strings.xml",
        '<string name="app_name">Tralive</string>',
        '<string name="app_name">Tralive 双模型版</string>')
dest=root/(base+"asr/DualSpanishRecognizer.kt")
dest.write_text((Path(__file__).resolve().parent/"dual"/"DualSpanishRecognizer.kt").read_text(encoding="utf-8"),encoding="utf-8")
notice=root/"app/src/main/assets/model_packs/DUAL_NOTICE.txt"
notice.parent.mkdir(parents=True,exist_ok=True)
notice.write_text(
  "Moonshine Spanish Base: Moonshine Community License (non-commercial). "+
  "https://github.com/moonshine-ai/moonshine/blob/main/LICENSE\n"+
  "Silero VAD from sherpa-onnx asr-models; existing Kroko model under CC-BY-SA.\n",encoding="utf-8")
print("Two-pass Spanish ASR patch complete")
