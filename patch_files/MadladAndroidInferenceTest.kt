package com.example

import android.net.Uri
import android.os.Debug
import android.os.SystemClock
import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.translate.MadladOffline
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File

@RunWith(AndroidJUnit4::class)
class MadladAndroidInferenceTest {
    @Test
    fun importsAndReusesThePinnedPackForOfflineSpanishToChinese() = runBlocking {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val archive = File(context.cacheDir, "Tralive-Madlad.zip")
        assertTrue("The app-private model fixture must exist", archive.isFile)
        val importedAt = SystemClock.elapsedRealtime()
        MadladOffline.importPack(context, Uri.fromFile(archive))
        assertTrue("The verified model was not installed", MadladOffline.isInstalled(context))
        assertTrue("The fixture input must be removed before testing reuse", archive.delete())
        Log.i("TraliveModelCheck", "Verified pack imported in " + (SystemClock.elapsedRealtime() - importedAt) + " ms")

        try {
            MadladOffline.setEnabled(context, true)
            assertChinese(context, "La clase empieza a las cuatro de la tarde.", listOf("四", "4"))
            MadladOffline.setEnabled(context, false)
            assertTrue("Disabling MADLAD must retain its model files", MadladOffline.isInstalled(context))
            MadladOffline.setEnabled(context, true)
            assertChinese(context, "El turismo de negocios incluye ferias y congresos.", listOf("旅游"))
        } finally {
            MadladOffline.setEnabled(context, false)
        }
    }

    private suspend fun assertChinese(context: android.content.Context, source: String, expected: List<String>) {
        val start = SystemClock.elapsedRealtime()
        val text = MadladOffline.translate(context, source)
        checkNotNull(text) { MadladOffline.status.value }
        assertTrue("Expected Chinese text, got $text", text.any { it in '\u3400'..'\u9fff' })
        assertTrue("Unexpected translation: $text", expected.any { text.contains(it) })
        val duration = SystemClock.elapsedRealtime() - start
        Log.i("TraliveModelCheck", "MADLAD translated in ${duration} ms; PSS ${Debug.getPss()} KiB: $text")
    }
}
