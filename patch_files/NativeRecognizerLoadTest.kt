package com.example

import ai.moonshine.voice.JNI
import ai.djl.huggingface.tokenizers.HuggingFaceTokenizer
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
        context.assets.open("madlad-google-tokenizer.json").use { asset ->
            HuggingFaceTokenizer.newInstance(asset, emptyMap()).use { tokenizer ->
                assertTrue(tokenizer.encode("<2zh> La clase empieza a las cuatro.", false, false).ids.isNotEmpty())
            }
        }
    }
}
