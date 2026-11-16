package com.example

import android.content.Context
import android.net.Uri
import androidx.test.core.app.ApplicationProvider
import com.example.translate.OfflineClassroomPhrases
import com.example.translate.OfflineClassroomPhrases.Resource
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class OfflineClassroomPhrasesTest {
    @get:Rule
    val temp = TemporaryFolder()

    @Test
    fun preferenceAndAmbiguityUseTheDiskIndex() = runBlocking {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val examples = temp.newFile("tatoeba.tsv").apply {
            writeText("¡Hola!\t你好\t101\t102\nVale\t行\t103\t104\nVale\t好吧\t103\t105\n")
        }
        val glossary = temp.newFile("glossary.tsv").apply { writeText("Hola\t您好\n") }
        assertEquals(3, OfflineClassroomPhrases.install(context, Resource.TATOEBA, Uri.fromFile(examples)))
        assertEquals("102", OfflineClassroomPhrases.match(context, "HOLA")?.targetId)
        assertNull(OfflineClassroomPhrases.match(context, "Vale."))
        assertEquals(1, OfflineClassroomPhrases.install(context, Resource.GLOSSARY, Uri.fromFile(glossary)))
        assertEquals("您好", OfflineClassroomPhrases.match(context, "¿Hola?")?.translation)
        assertNull(OfflineClassroomPhrases.match(context, "Dije hola ayer"))
    }
}
