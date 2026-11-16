package com.example

import android.content.Context
import android.content.ContextWrapper
import android.net.Uri
import androidx.test.core.app.ApplicationProvider
import com.example.asr.ModelManager
import com.example.asr.SpeechModelBackup
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import java.io.File
import java.io.RandomAccessFile
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class SpeechModelBackupTest {
    @get:Rule
    val temp = TemporaryFolder()

    private fun modelStorage(name: String): Pair<ModelManager, SpeechModelBackup> {
        val root = temp.newFolder(name)
        val context = object : ContextWrapper(ApplicationProvider.getApplicationContext<Context>()) {
            override fun getFilesDir(): File = root
        }
        val manager = ModelManager(context)
        return manager to SpeechModelBackup(manager, context.contentResolver)
    }

    @Test
    fun exportAndRestoreKrokoWithoutOverwritingInstalledModel() = runBlocking {
        val (source, export) = modelStorage("source")
        val model = source.availableModels.single { it.id == "kroko_es" }
        val sourceDir = source.getModelDirectory(model).apply { mkdirs() }
        listOf(model.encoderFilename to 1_000_000L, model.decoderFilename to 100_000L, model.joinerFilename to 10_000L)
            .forEach { (name, size) -> RandomAccessFile(File(sourceDir, name), "rw").use { it.setLength(size) } }
        val originalTokens = "<blk> 0\nhola 1\n"
        File(sourceDir, model.tokensFilename).writeText(originalTokens)
        val uri = Uri.fromFile(temp.newFile("speech.zip"))
        assertEquals(1, export.export(uri))

        val (destination, restore) = modelStorage("destination")
        assertEquals(1, restore.restore(uri))
        val tokens = File(destination.getModelDirectory(model), model.tokensFilename)
        assertEquals(originalTokens, tokens.readText())
        assertTrue(destination.isModelReady(model))
        tokens.writeText("local tokens\n")
        assertEquals(0, restore.restore(uri))
        assertEquals("local tokens\n", tokens.readText())
    }

    @Test
    fun rejectsWrongFileHashBeforeInstalling() = runBlocking {
        val archive = temp.newFile("wrong-hash.zip")
        ZipOutputStream(archive.outputStream()).use { zip ->
            zip.putNextEntry(ZipEntry("kroko_es/tokens.txt"))
            zip.write("hola".toByteArray())
            zip.closeEntry()
            zip.putNextEntry(ZipEntry("tralive-asr-models-v1.txt"))
            zip.write(("0".repeat(64) + "\t4\tkroko_es/tokens.txt\n").toByteArray())
            zip.closeEntry()
        }
        val (destination, restore) = modelStorage("failed")
        assertTrue(runCatching { restore.restore(Uri.fromFile(archive)) }.isFailure)
        assertFalse(File(destination.getModelsDirectory(), "kroko_es").exists())
    }
}
