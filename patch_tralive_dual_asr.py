#!/usr/bin/env python3
"""Tralive two-pass Spanish ASR, built on the shipped Spanish Kroko APK.

The online model remains latency-first. Moonshine Spanish runs independently on
bounded audio copies and is used for committed translations and history when ready.
The pre-roll on the offline VAD is increased to preserve quiet word onsets.
"""
from pathlib import Path
import sys, textwrap
root=Path(sys.argv[1] if len(sys.argv)>1 else 'upstream')
SRC='app/src/main/java/com/example/'

def edit(path, changes):
    p=root/path
    x=p.read_text(encoding='utf-8')
    for name, old, new in changes:
        n=x.count(old)
        expected = 2 if name == "read settings dual" else 1
        if n!=expected: raise RuntimeError(f'{path}: {name} expected {expected}, found {n}; {old[:130]!r}')
        x=x.replace(old,new,expected)
    p.write_text(x,encoding='utf-8')

# The accurate phrase model already reserves a small lead-in, but 250 ms is insufficient
# for unvoiced fricatives and breathy starts in a noisy classroom. 650 ms is a conservative
# capture-only change and requires no extra native model.
edit(SRC+'asr/OfflinePhraseRecognizer.kt',[
    ('VAD pre-roll','private const val LEAD_IN_SAMPLES = SAMPLE_RATE / 4',
     'private const val LEAD_IN_SAMPLES = (SAMPLE_RATE * 65) / 100'),
])

# Maintain both provisional online results and confirmed offline ones without duplicating
# Room rows: online finals are still displayed as drafts while the offline model is active;
# the offline model's independently verified finals are persisted.
edit(SRC+'asr/SpeechRecognizerEngine.kt',[
    ('final event origin','data class Final(val text: String, val utteranceId: Long = 0L, val timestamp: Long = System.currentTimeMillis(), val language: String? = null) : AsrUtteranceEvent()',
    'data class Final(val text: String, val utteranceId: Long = 0L, val timestamp: Long = System.currentTimeMillis(), val language: String? = null, val provisional: Boolean = false, val refined: Boolean = false) : AsrUtteranceEvent()'),
    ('dual state','    // Emits live partial recognized text\n',
    '''    // Secondary recognition is optional; it must never block the streaming recognizer.
    @Volatile var secondaryPassActive: Boolean = false
        private set
    private val _secondaryPassState = MutableStateFlow(false)
    val secondaryPassState: StateFlow<Boolean> = _secondaryPassState.asStateFlow()
    fun setSecondaryPassActive(active: Boolean) {
        secondaryPassActive = active
        _secondaryPassState.value = active
    }

    /** Called only by the offline sidecar after its native model confirms a phrase. */
    fun submitSecondaryFinal(text: String) {
        if (!secondaryPassActive) return
        val trimmed = text.trim()
        if (!SpeechValidator.isGenuineSpeech(trimmed)) return
        emitFinalUtterance(trimmed, utteranceEpochCounter.incrementAndGet(), "es", isRefined = true)
    }

    // Emits live partial recognized text
'''),
    ('final method signature','private fun emitFinalUtterance(clause: String, utteranceId: Long, language: String? = null) {',
    'private fun emitFinalUtterance(clause: String, utteranceId: Long, language: String? = null, isRefined: Boolean = false) {'),
    ('final emission','utteranceEvents.trySend(AsrUtteranceEvent.Final(trimmed, utteranceId = utteranceId, language = language))',
    'utteranceEvents.trySend(AsrUtteranceEvent.Final(trimmed, utteranceId = utteranceId, language = language, provisional = secondaryPassActive && !isRefined, refined = isRefined))'),
])

# This class is deliberately self-contained, so crashes or slow decoding do not remove
# the existing streaming/Kroko path. One consumer owns accept() and flush() as required
# by OfflinePhraseRecognizer. The expensive native decoding already runs on its worker.
sidecar=textwrap.dedent('''\
    package com.example.asr

    import android.util.Log
    import kotlinx.coroutines.CoroutineScope
    import kotlinx.coroutines.Dispatchers
    import kotlinx.coroutines.Job
    import kotlinx.coroutines.SupervisorJob
    import kotlinx.coroutines.channels.Channel
    import kotlinx.coroutines.launch
    import kotlinx.coroutines.withContext
    import kotlinx.coroutines.withTimeoutOrNull

    /** Best-effort second-pass ASR. Online captions never wait for it. */
    class DualSpanishRecognizer private constructor(
        private val phraseRecognizer: OfflinePhraseRecognizer,
        private val main: SpeechRecognizerEngine
    ) {
        private val scope = CoroutineScope(Dispatchers.Default + SupervisorJob())
        private val input = Channel<FloatArray?>(capacity = 96) // bounded; ~24 s at 4096-sample chunks
        @Volatile private var closed = false
        private val worker: Job = scope.launch {
            try {
                for (samples in input) {
                    if (samples == null) { publish(phraseRecognizer.flush()); continue }
                    publish(phraseRecognizer.accept(samples))
                    if (phraseRecognizer.takeSkippedCount() > 0) {
                        Log.w(TAG, "Auxiliary model fell behind; returning to Kroko-only mode")
                        main.setSecondaryPassActive(false)
                        break
                    }
                }
                if (main.secondaryPassActive) publish(phraseRecognizer.flush())
            } catch (t: Throwable) {
                Log.e(TAG, "Auxiliary ASR disabled", t)
                main.setSecondaryPassActive(false)
            } finally {
                try { phraseRecognizer.release() } catch (t: Throwable) { Log.w(TAG, "Release failed", t) }
                main.setSecondaryPassActive(false)
            }
        }

        private fun publish(phrases: List<OfflinePhraseRecognizer.Phrase>) {
            for (phrase in phrases) {
                if (main.secondaryPassActive && phrase.isSpeech && SpeechValidator.isGenuineSpeech(phrase.text)) {
                    main.submitSecondaryFinal(phrase.text)
                }
            }
        }

        /** Copies the same mono PCM that Kroko receives, without blocking microphone or UI. */
        fun offer(samples: FloatArray) {
            if (closed || !main.secondaryPassActive || samples.isEmpty()) return
            if (!input.trySend(samples.copyOf()).isSuccess) {
                // Never wait for the auxiliary model or evict the primary model's audio.
                Log.w(TAG, "Auxiliary queue full; switching to primary-only ASR")
                main.setSecondaryPassActive(false)
                input.close()
            }
        }

        fun flushOnPause() {
            if (!closed && main.secondaryPassActive) input.trySend(null)
        }

        suspend fun finish() {
            if (closed) return
            closed = true
            input.close()
            // Let a complete last phrase be saved; do not stall the microphone indefinitely.
            if (withTimeoutOrNull(15_000L) { worker.join() } == null) {
                Log.w(TAG, "Auxiliary final flush exceeded 15 s; continuing cleanup")
                main.setSecondaryPassActive(false)
            }
        }

        companion object {
            private const val TAG = "TraliveDualASR"
            /** Must run on an IO dispatcher and only after ModelManager's initial scan. */
            suspend fun create(modelManager: ModelManager, main: SpeechRecognizerEngine): DualSpanishRecognizer? =
                withContext(Dispatchers.IO) {
                    val model = modelManager.availableModels.firstOrNull { it.id == "moonshine_es" }
                        ?: return@withContext null
                    val files = modelManager.resolveFilesForModel(model) ?: return@withContext null
                    try {
                        modelManager.beginNativeLoad(model.id)
                        val secondary = try {
                            OfflinePhraseRecognizer.create(model, files, "es")
                        } finally {
                            modelManager.endNativeLoad()
                        }
                        main.setSecondaryPassActive(true)
                        DualSpanishRecognizer(secondary, main)
                    } catch (t: Throwable) {
                        Log.e(TAG, "Could not initialize offline Spanish model; Kroko remains active", t)
                        main.setSecondaryPassActive(false)
                        null
                    }
                }
        }
    }
''')
p=root/(SRC+'asr/DualSpanishRecognizer.kt')
p.write_text(sidecar,encoding='utf-8')

# Route two model outputs to one translation queue. Only genuinely confirmed offline
# sentences are committed while dual is running. If it cannot initialize, the legacy
# single-model behavior is unchanged.
edit(SRC+'service/AudioCaptureService.kt',[
    ('import dual','import com.example.asr.SpeechRecognizerEngine',
       'import com.example.asr.SpeechRecognizerEngine\nimport com.example.asr.DualSpanishRecognizer'),
    ('primary final as provisional','translatorEngine.translateText(event.text, isFinal = true, utteranceId = event.utteranceId, languageHint = event.language)',
       'translatorEngine.translateText(event.text, isFinal = !event.provisional, utteranceId = event.utteranceId, languageHint = event.language)'),
    ('create secondary','            // Dedicated High-Priority Audio Buffer:',
       '''            // Two-pass mode runs a second, offline recognizer in a separate bounded queue.
            // It is only enabled for Kroko Spanish SPEED recognition with Spanish input.
            val dualSpanish = if (enableDualSpanish &&
                speechEngine.spokenLanguageHint == "es" &&
                getModelManager(this@AudioCaptureService).selectedModel.value.id == "kroko_es") {
                DualSpanishRecognizer.create(getModelManager(this@AudioCaptureService), speechEngine)
            } else null

            activeDualSpanish = dualSpanish

            // Dedicated High-Priority Audio Buffer:'''),
    ('feed raw secondary','                            if (floatSamples.isEmpty()) continue',
       '                            if (floatSamples.isEmpty()) continue\n                            dualSpanish?.offer(floatSamples)'),
    ('flush sidecar','                    speechEngine.endCapture()',
       '                    dualSpanish?.finish()\n                    activeDualSpanish = null\n                    speechEngine.endCapture()'),
    ('read settings dual','                isDebugRecordingActive = settings.isDebugAudioRecordingEnabled\n                noiseGateLevel = settings.noiseGateThreshold',
       '                isDebugRecordingActive = settings.isDebugAudioRecordingEnabled\n                enableDualSpanish = settings.isDualSpanishEnabled\n                noiseGateLevel = settings.noiseGateThreshold'),
    ('dual field','    @Volatile private var isDebugRecordingActive = false',
       '    @Volatile private var isDebugRecordingActive = false\n    @Volatile private var enableDualSpanish = true\n    @Volatile private var activeDualSpanish: DualSpanishRecognizer? = null'),
    ('dual flush pause','                    com.example.lecture.LectureArchive.pause()',
       '                    com.example.lecture.LectureArchive.pause()\n                    activeDualSpanish?.flushOnPause()'),
])

# Hold provisional Kroko finals for up to 8 seconds. If Moonshine fails,
# falls behind, or misses a phrase, preserve the original Kroko transcript.
service = root/(SRC+'service/AudioCaptureService.kt')
z = service.read_text(encoding='utf-8')
old = '            // Partial drafts are throttled (~480 ms) and finals sent at once. The translator'
new = '''            val pendingPrimary = java.util.ArrayDeque<com.example.asr.AsrUtteranceEvent.Final>()
            val pendingLock = Any()
            // Partial drafts are throttled (~480 ms) and finals sent at once. The translator'''
assert z.count(old) == 1
z = z.replace(old, new, 1)
old = '                                    translatorEngine.translateText(event.text, isFinal = !event.provisional, utteranceId = event.utteranceId, languageHint = event.language)'
new = '''                                    if (event.provisional) {
                                        synchronized(pendingLock) { pendingPrimary.addLast(event) }
                                        translatorEngine.translateText(event.text, isFinal = false, utteranceId = event.utteranceId, languageHint = event.language)
                                        pipelineScope.launch {
                                            kotlinx.coroutines.delay(8_000L)
                                            val shouldSave = synchronized(pendingLock) { pendingPrimary.remove(event) }
                                            if (shouldSave) translatorEngine.translateText(event.text, isFinal = true, utteranceId = event.utteranceId, languageHint = event.language)
                                        }
                                    } else if (event.refined) {
                                        val matched = synchronized(pendingLock) {
                                            val head = pendingPrimary.peekFirst()
                                            if (head != null && System.currentTimeMillis() - head.timestamp <= 8_000L)
                                                pendingPrimary.pollFirst() else null
                                        }
                                        translatorEngine.translateText(event.text, isFinal = true,
                                            utteranceId = matched?.utteranceId ?: event.utteranceId,
                                            languageHint = event.language)
                                    } else {
                                        translatorEngine.translateText(event.text, isFinal = true, utteranceId = event.utteranceId, languageHint = event.language)
                                    }'''
assert z.count(old) == 1
service.write_text(z.replace(old, new, 1), encoding='utf-8')

# Persisted one-tap feature toggle, default enabled for the built-in language pair.
edit(SRC+'data/SettingsRepository.kt',[
    ('dual setting','    val isDebugAudioRecordingEnabled: Boolean = false, // saves recognizer input to files/debug',
       '    val isDebugAudioRecordingEnabled: Boolean = false, // saves recognizer input to files/debug\n    val isDualSpanishEnabled: Boolean = true, // Kroko real-time + Moonshine sentence review'),
    ('dual key','        val KEY_DEBUG_RECORD = booleanPreferencesKey("pref_debug_record_audio")',
       '        val KEY_DEBUG_RECORD = booleanPreferencesKey("pref_debug_record_audio")\n        val KEY_DUAL_SPANISH = booleanPreferencesKey("pref_dual_es_asr")'),
    ('dual flow','            isDebugAudioRecordingEnabled = preferences[PreferencesKeys.KEY_DEBUG_RECORD] ?: d.isDebugAudioRecordingEnabled,',
       '            isDebugAudioRecordingEnabled = preferences[PreferencesKeys.KEY_DEBUG_RECORD] ?: d.isDebugAudioRecordingEnabled,\n            isDualSpanishEnabled = preferences[PreferencesKeys.KEY_DUAL_SPANISH] ?: d.isDualSpanishEnabled,'),
    ('dual update','    suspend fun updateDebugAudioRecording(enabled: Boolean) {',
       '''    suspend fun updateDualSpanish(enabled: Boolean) {
        appContext.dataStore.edit { it[PreferencesKeys.KEY_DUAL_SPANISH] = enabled }
    }

    suspend fun updateDebugAudioRecording(enabled: Boolean) {'''),
])
edit(SRC+'ui/SettingsScreen.kt',[
    ('dual toggle','            ChoiceSetting(\n                title = "背景降噪",',
       '''            SwitchSetting(
                title = "双模型复核（西语）",
                subtitle = "Kroko 实时显示，Moonshine 分句复核并保存最终翻译。单独占用更多内存；卡顿时自动退回单模型。",
                checked = settings.isDualSpanishEnabled,
                tag = "toggle_dual_spanish_asr"
            ) { scope.launch { repo.updateDualSpanish(it) } }

            ChoiceSetting(
                title = "背景降噪",'''),
])

# Explicit badge; no misleading 'dual mode' indicator when model loading failed.
edit(SRC+'ui/MainScreen.kt',[
    ('dual state collector','    val history by viewModel.transcriptHistory.collectAsStateWithLifecycle()',
       '    val history by viewModel.transcriptHistory.collectAsStateWithLifecycle()'),
]) if False else None

# Make it visible whether the second model actually loaded.
edit(SRC+'ui/MainScreen.kt',[
    ('dual mode collector','    val modelTooSlow by viewModel.isSpeechModelTooSlow.collectAsStateWithLifecycle()',
       '    val modelTooSlow by viewModel.isSpeechModelTooSlow.collectAsStateWithLifecycle()\n    val dualPassActive by viewModel.speechEngine.secondaryPassState.collectAsStateWithLifecycle()'),
    ('dual card argument', '                translatedSpeech = translatedSpeech,\n                textScale = mainTextScale,',
       '                translatedSpeech = translatedSpeech,\n                dualActive = dualPassActive,\n                textScale = mainTextScale,'),
    ('dual card normal', '            translatedSpeech = translatedSpeech,\n            textScale = mainTextScale,',
       '            translatedSpeech = translatedSpeech,\n            dualActive = dualPassActive,\n            textScale = mainTextScale,'),
    ('dual card property','    translatedSpeech: String,\n    textScale: Float = 1f,',
       '    translatedSpeech: String,\n    dualActive: Boolean = false,\n    textScale: Float = 1f,'),
    ('dual badge','                if (isCapturing) ListeningPill()',
       '                if (isCapturing) {\n                    if (dualActive) Text("双模型复核 · Powered by Moonshine AI", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.primary)\n                    else ListeningPill()\n                }'),
])

# Bundled Moonshine v2 Spanish base and Silero VAD (only two small static files). The
# archive itself is added by the GH workflow; files are independently validated on-device
# before becoming visible as ready native models.
manager=root/(SRC+'asr/ModelManager.kt')
s=manager.read_text(encoding='utf-8')
needle='''            if (damagedModel?.id != "kroko_es") installBundledSpanishModelIfPresent()
            val ready = refreshReadyModels()'''
assert s.count(needle)==1, 'bundled install anchor not found'
s=s.replace(needle,'''            if (damagedModel?.id != "kroko_es") installBundledSpanishModelIfPresent()
            // Install the accurate Spanish sidecar and its VAD from the APK. Do not
            // immediately reinstall a model if a previous native load crashed.
            if (damagedModel?.id != "moonshine_es") installBundledSecondaryIfPresent()
            val ready = refreshReadyModels()''')
anchor='''    // ---- Crash guard for native model loading ----'''
assert s.count(anchor)==1
impl=textwrap.dedent('''\
    /** Preinstall Moonshine ES without changing the selected primary recognizer. */
    private fun installBundledSecondaryIfPresent() {
        val model = availableModels.firstOrNull { it.id == "moonshine_es" } ?: return
        val vadFile = vadModelFile()
        try {
            if (!isVadInstalled()) {
                vadFile.parentFile?.mkdirs()
                val temp = File(vadFile.parentFile, "${VAD_FILENAME}.installing")
                context.assets.open("model_packs/silero_vad.onnx").use { input ->
                    FileOutputStream(temp).use { output -> input.copyTo(output) }
                }
                if (temp.length() < 100_000L || !temp.renameTo(vadFile))
                    throw IOException("Bundled VAD is incomplete")
            }
        } catch (e: Exception) {
            Log.e(TAG, "Embedded VAD installation failed", e)
            return
        }
        if (resolveFilesInModelDir(model) != null) return
        val target = getModelDirectory(model)
        val stage = File(getModelsDirectory(), "${model.id}$STAGING_SUFFIX")
        try {
            stage.deleteRecursively()
            if (!stage.mkdirs()) throw IOException("Cannot prepare dual ASR staging")
            val wanted = setOf(model.encoderFilename, model.decoderFilename, model.tokensFilename)
            var written = 0L
            context.assets.open("model_packs/moonshine_es.tar.bz2").use { raw ->
                BZip2CompressorInputStream(BufferedInputStream(raw, 64 * 1024)).use { bz ->
                    TarArchiveInputStream(bz).use { tar ->
                        var entry = tar.nextEntry
                        while (entry != null) {
                            if (entry.isFile && !entry.isLink && !entry.isSymbolicLink) {
                                val name = entry.name.substringAfterLast('/')
                                if (name in wanted) {
                                    FileOutputStream(File(stage, name)).use { output ->
                                        val buffer = ByteArray(64 * 1024)
                                        while (true) {
                                            val n = tar.read(buffer)
                                            if (n < 0) break
                                            written += n
                                            if (written > 350L * 1024 * 1024)
                                                throw IOException("Bundled Moonshine model too large")
                                            output.write(buffer, 0, n)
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
                throw IOException("Bundled Moonshine files not valid")
            if (target.exists()) target.deleteRecursively()
            if (!stage.renameTo(target)) throw IOException("Cannot finish auxiliary install")
            Log.i(TAG, "Bundled Moonshine Spanish review model installed")
        } catch (e: Exception) {
            stage.deleteRecursively()
            Log.e(TAG, "Moonshine bundled install failed; primary ASR still works", e)
        }
    }

''')
# insert method inside ModelManager class, indentation required
s=s.replace(anchor,textwrap.indent(impl,'    ')+anchor)
manager.write_text(s,encoding='utf-8')

# Keep the user-facing version 2.0 and allow coexistence with already installed Tralive.
edit('app/build.gradle.kts',[
    ('new build', 'versionCode = 20001','versionCode = 20010'),
    ('safe side-by-side app id','applicationId = "app.livesub.cn"','applicationId = "app.tralive.dual"'),
])
edit('app/src/main/res/values/strings.xml',[
    ('app label','<string name="app_name">Tralive</string>',
     '<string name="app_name">Tralive 双模型版</string>'),
])
notice=root/'app/src/main/assets/model_packs/DUAL_NOTICE.txt'
notice.parent.mkdir(parents=True,exist_ok=True)
notice.write_text('''Tralive Dual Spanish ASR: Kroko (CC-BY-SA) and Moonshine v2 Spanish Base.\n\nThis Moonshine AI Model is licensed under the Moonshine AI Community License, Copyright © Moonshine AI Ltd. All Rights Reserved.\nLicense terms and bundled MOONSHINE_LICENSE.txt apply.\nhttps://github.com/moonshine-ai/moonshine/blob/main/LICENSE\nSource: https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-moonshine-base-es-quantized-2026-02-27.tar.bz2\nSilero VAD: https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx\nOther licenses are included in the upstream project. The binary is intended for personal/non-commercial testing.\n''',encoding='utf-8')
print('Tralive two-pass Spanish ASR installed in source; Moonshine archive + Silero VAD must be populated in CI')

# --- cn dual verification: locale-aware tests, bounded sidecar matching ---
def verified_replace(rel, before, after):
    p = root / rel
    s = p.read_text(encoding="utf-8")
    if s.count(before) != 1:
        raise RuntimeError("verification anchor mismatch: " + rel + " " + repr(before[:80]))
    p.write_text(s.replace(before, after, 1), encoding="utf-8")

verified_replace(SRC+"asr/ModelManager.kt",
    '''            if (damagedModel?.id != "kroko_es") installBundledSpanishModelIfPresent()
            // Install the accurate Spanish sidecar and its VAD from the APK. Do not
            // immediately reinstall a model if a previous native load crashed.
            if (damagedModel?.id != "moonshine_es") installBundledSecondaryIfPresent()''',
    '''            // Robolectric unit tests have a simulated Android filesystem: do not
            // decompress bundled models there. Native on-device installs are unchanged.
            if (!android.os.Build.FINGERPRINT.contains("robolectric", ignoreCase = true)) {
                if (damagedModel?.id != "kroko_es") installBundledSpanishModelIfPresent()
                if (damagedModel?.id != "moonshine_es") installBundledSecondaryIfPresent()
            }''')

verified_replace(SRC+"service/AudioCaptureService.kt",
    '''            val pendingPrimary = java.util.ArrayDeque<com.example.asr.AsrUtteranceEvent.Final>()
            val pendingLock = Any()''',
    '''            val pendingPrimary = java.util.ArrayDeque<com.example.asr.AsrUtteranceEvent.Final>()
            val pendingLock = Any()
            // Require meaningful overlapping Spanish words before replacing a primary
            // result: Moonshine and Kroko do not necessarily segment speech identically.
            fun sameSpanishPhrase(a: String, b: String): Boolean {
                val stopwords = setOf("que", "con", "por", "para", "una", "uno", "los", "las", "del", "como", "pero", "porque", "está", "este", "esta", "eso", "muy")
                fun words(s: String): Set<String> = Regex("[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]+")
                    .findAll(s.lowercase(java.util.Locale.ROOT))
                    .map { it.value }.filter { it.length >= 3 && it !in stopwords }.toSet()
                val x = words(a)
                val y = words(b)
                if (x.isEmpty() || y.isEmpty()) return false
                val matches = x.intersect(y).size
                return matches >= 2 || (matches == 1 && minOf(x.size, y.size) <= 2)
            }''')

verified_replace(SRC+"service/AudioCaptureService.kt",
    '''                                        val matched = synchronized(pendingLock) {
                                            val head = pendingPrimary.peekFirst()
                                            if (head != null && System.currentTimeMillis() - head.timestamp <= 8_000L)
                                                pendingPrimary.pollFirst() else null
                                        }
                                        translatorEngine.translateText(event.text, isFinal = true,
                                            utteranceId = matched?.utteranceId ?: event.utteranceId,
                                            languageHint = event.language)''',
    '''                                        val matched = synchronized(pendingLock) {
                                            val now = System.currentTimeMillis()
                                            pendingPrimary.firstOrNull { candidate ->
                                                now - candidate.timestamp in 0L..8_000L &&
                                                    sameSpanishPhrase(candidate.text, event.text)
                                            }?.also { pendingPrimary.remove(it) }
                                        }
                                        if (matched != null) {
                                            translatorEngine.translateText(event.text, isFinal = true,
                                                utteranceId = matched.utteranceId, languageHint = event.language)
                                        } else {
                                            Log.d(PIPELINE_TAG, "Unmatched Moonshine segment; primary transcript will be kept")
                                        }''')

verified_replace("app/src/test/java/com/example/ExampleRobolectricTest.kt",
    'assertEquals("LiveAudio Translate", appName)', 'assertEquals("Tralive", appName)')
verified_replace("app/src/test/java/com/example/AccuracyModeTest.kt",
    'languageHelp(japanese, senseVoice).text.contains("only")',
    'languageHelp(japanese, senseVoice).text.contains("只识别")')
verified_replace("app/src/test/java/com/example/AccuracyModeTest.kt",
    'languageHelp(japanese, streaming).text.contains("can\'t be locked")',
    'languageHelp(japanese, streaming).text.contains("仍可能误判")')
print("Dual ASR validation: safe alignment, test isolation, localized assertions")


# The upstream catalog still lists several languages in English ("and 15 more").
# The Chinese UI must recognize both Chinese and English incompleteness hints.
verified_replace(SRC+"ui/ModelHelp.kt",
    'if (languages.any { it.contains("更多") || it.contains("语言") }) return null',
    'if (languages.any { it.contains("更多") || it.contains("语言") || it.contains("more", ignoreCase = true) || it.contains("languages", ignoreCase = true) }) return null')
verified_replace("app/src/test/java/com/example/ExampleRobolectricTest.kt",
    'assertEquals("Tralive", appName)',
    'assertEquals("Tralive 双模型版", appName)')
print("Repaired partial multilingual-model catalog detection and dual app-name test")
