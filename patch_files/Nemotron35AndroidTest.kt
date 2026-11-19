package com.example

import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.asr.AsrUtteranceEvent
import com.example.asr.ModelManager
import com.example.asr.SpeechRecognizerEngine
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder

@RunWith(AndroidJUnit4::class)
class Nemotron35AndroidTest {
    @Test
    fun emitsSpanishFromTheAppEngineAfterAStopAndRestart() = runBlocking {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val manager = ModelManager(context)
        val model = manager.availableModels.single { it.id == ModelManager.NEMOTRON_35_ES_ID }
        manager.selectModel(model)
        val bytes = File(context.cacheDir, "spanish.pcm").readBytes()
        assertTrue("Expected a mono Spanish speech fixture", bytes.size > 32_000 && bytes.size % 2 == 0)
        val pcm = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer()
        val engine = SpeechRecognizerEngine(context, manager)
        val events = Channel<AsrUtteranceEvent>(Channel.UNLIMITED)
        val collector = launch(start = CoroutineStart.UNDISPATCHED) {
            engine.utteranceFlow.collect { events.send(it) }
        }
        try {
            engine.joinSentencePieces = false
            engine.filterNoiseText = false
            engine.silenceEndpointDelay = 3f
            engine.noSpeechRestartDelay = 5f
            engine.isAntiFreezeWatchdogEnabled = false
            val ready = engine.initEngine()
            assertTrue("Could not open Nemotron 3.5: ${engine.engineState.value}", ready)
            repeat(2) {
                pcm.rewind()
                while (pcm.hasRemaining()) {
                    engine.feedAudioSamples(FloatArray(minOf(1600, pcm.remaining())) { pcm.get() / 32768f })
                }
                engine.flushCurrentSegment()
                val final = withTimeout(10_000) {
                    var event = events.receive()
                    while (event !is AsrUtteranceEvent.Final) event = events.receive()
                    event
                }
                Log.i("TraliveSpanishCheck", final.text)
                assertTrue("Missing final Spanish words: ${final.text}",
                    Regex("por tu pa[ií]s", RegexOption.IGNORE_CASE).containsMatchIn(final.text))
            }
        } finally {
            collector.cancel()
            engine.release()
        }
    }
}
