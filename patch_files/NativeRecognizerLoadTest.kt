package com.example

import ai.moonshine.voice.JNI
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
    }
}
