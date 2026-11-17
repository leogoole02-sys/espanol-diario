package com.example

import ai.moonshine.voice.JNI
import com.example.translate.NativeSentencePiece
import java.io.File
import ai.onnxruntime.OrtEnvironment
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.k2fsa.sherpa.onnx.OnlineRecognizer
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class NativeRecognizerLoadTest {
    @Test
    fun sherpaAndMoonshineLoadInTheSameProcess() {
        // Force class initialization so the Sherpa JNI loader runs.
        Class.forName(OnlineRecognizer::class.java.name)
        JNI.ensureLibraryLoaded()
        assertTrue("Moonshine JNI must return a valid version", JNI.moonshineGetVersion() > 0)
        assertTrue("Full ONNX Runtime must initialize", OrtEnvironment.getEnvironment().version.startsWith("1.30."))
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val fixture = File.createTempFile("madlad-tokenizer-", ".model", context.cacheDir)
        try {
            context.assets.open("madlad-sentencepiece.model").use { asset ->
                fixture.outputStream().use { asset.copyTo(it) }
            }
            NativeSentencePiece(fixture).use { tokenizer ->
                assertTrue("The pinned MADLAD tokenizer must expose EOS ID 2", tokenizer.endOfSentenceId() == 2)
                val ids = tokenizer.encode("<2zh> La clase empieza a las cuatro.")
                assertTrue(ids.isNotEmpty())
                assertTrue(tokenizer.decode(ids).contains("clase"))
            }
        } finally {
            fixture.delete()
        }
    }
}
