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

/** Concurrent, bounded, optional Spanish sentence-review recognizer.
 *  Audio entering this sidecar is ORIGINAL 16-kHz mono, before noise gating.
 *  The main Kroko recognizer and Android's audio capture never await this worker.
 */
class DualSpanishRecognizer private constructor(
    private val phraseRecognizer: OfflinePhraseRecognizer,
    private val main: SpeechRecognizerEngine
) {
    private val scope = CoroutineScope(Dispatchers.Default + SupervisorJob())
    private val input = Channel<FloatArray?>(capacity = 96)
    @Volatile private var closed = false
    private val worker: Job = scope.launch {
        try {
            for (samples in input) {
                if (samples == null) {
                    publish(phraseRecognizer.flush())
                    continue
                }
                publish(phraseRecognizer.accept(samples))
                if (phraseRecognizer.takeSkippedCount() > 0) {
                    Log.w(TAG, "Secondary recognizer cannot keep up; return to primary only")
                    main.setSecondaryPassActive(false)
                    break
                }
            }
            if (main.secondaryPassActive) publish(phraseRecognizer.flush())
        } catch (t: Throwable) {
            Log.e(TAG, "Secondary Spanish recognition disabled", t)
            main.setSecondaryPassActive(false)
        } finally {
            try { phraseRecognizer.release() } catch (t: Throwable) {
                Log.w(TAG, "Failed to release auxiliary recognizer", t)
            }
            main.setSecondaryPassActive(false)
        }
    }

    private fun publish(phrases: List<OfflinePhraseRecognizer.Phrase>) {
        for (phrase in phrases) {
            if (main.secondaryPassActive && phrase.isSpeech &&
                SpeechValidator.isGenuineSpeech(phrase.text)) {
                main.submitSecondaryFinal(phrase.text)
            }
        }
    }

    fun offer(samples: FloatArray) {
        if (closed || !main.secondaryPassActive || samples.isEmpty()) return
        if (!input.trySend(samples.copyOf()).isSuccess) {
            // Backpressure never blocks the audio thread.
            Log.w(TAG, "Secondary PCM queue full; switching to fast model")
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
        if (withTimeoutOrNull(15_000L) { worker.join() } == null) {
            Log.w(TAG, "Secondary flush timed out; continuing primary cleanup")
            main.setSecondaryPassActive(false)
        }
    }

    companion object {
        private const val TAG = "TraliveDualASR"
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
                    Log.e(TAG, "Could not load Moonshine; Kroko remains available", t)
                    main.setSecondaryPassActive(false)
                    null
                }
            }
    }
}
