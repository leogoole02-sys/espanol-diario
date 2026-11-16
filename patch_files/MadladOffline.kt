package com.example.translate

import android.app.ActivityManager
import android.content.Context
import android.net.Uri
import android.util.Log
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File
import java.io.InputStream
import java.io.OutputStream
import java.nio.file.Files
import java.security.MessageDigest
import java.util.zip.ZipFile
import kotlin.coroutines.coroutineContext

object MadladOffline {
    const val DOWNLOAD = "https://github.com/niedev/OnnxModelsEnhancer/releases/download/v1.0.0-beta/Madlad.zip"
    private const val PACK_SIZE = 1_482_639_037L
    private const val SHA256 = "ec3183e6106182938fe095d8e48057e2412ded278b560c2dc818c72cfedd682d"
    private const val LOAD_HEADROOM = 3L * 1024L * 1024L * 1024L
    private const val TOKENIZER = "madlad-sentencepiece.model"
    private val required = listOf(
        "madlad_embed_8bit.onnx",
        "Int4Acc4/madlad_encoder_4bit.onnx",
        "Int4Acc4/madlad_decoder_4bit.onnx",
        "Int4Acc4/madlad_cache_initializer_4bit.onnx",
    )
    private val lock = Mutex()
    private val _status = MutableStateFlow("")
    val status = _status.asStateFlow()
    private var session: MadladEngine? = null
    private var initializationFailed = false

    private fun files(context: Context) = File(context.filesDir, "offline-translation")
    private fun model(context: Context) = File(files(context), "madlad-int4-v1")
    private fun prefs(context: Context) = context.getSharedPreferences("tralive_translation_backends", Context.MODE_PRIVATE)

    fun enabled(context: Context): Boolean = prefs(context).getBoolean("madlad", false)

    fun isInstalled(context: Context): Boolean {
        val path = model(context)
        return File(path, "installed").isFile && required.all { File(path, it).isFile }
    }

    suspend fun setEnabled(context: Context, enabled: Boolean) = withContext(Dispatchers.IO) {
        lock.withLock {
            prefs(context).edit().putBoolean("madlad", enabled).apply()
            initializationFailed = false
            if (!enabled) release()
            _status.value = if (enabled) "将在下一句确认的西语字幕上运行" else ""
        }
    }

    suspend fun importPack(context: Context, uri: Uri) = withContext(Dispatchers.IO) {
        lock.withLock {
            if (isInstalled(context)) return@withLock
            val parent = files(context)
            check(parent.isDirectory || parent.mkdirs()) { "无法创建模型目录" }
            check(parent.usableSpace > PACK_SIZE) { "手机空间不足，无法复制 MADLAD 模型包" }
            val work = Files.createTempDirectory(parent.toPath(), "madlad-import-").toFile()
            try {
                val archive = File(work, "Madlad.zip")
                _status.value = "正在校验模型包…"
                val sha = MessageDigest.getInstance("SHA-256")
                checkNotNull(context.contentResolver.openInputStream(uri)) { "无法打开模型包" }.use { input ->
                    archive.outputStream().use { out -> copy(input, out, PACK_SIZE, sha) }
                }
                check(sha.digest().joinToString("") { "%02x".format(it.toInt() and 255) } == SHA256) { "MADLAD 模型包校验失败" }

                val staging = File(work, "unpacked").apply { mkdirs() }
                _status.value = "正在安装本地模型…"
                ZipFile(archive).use { zip ->
                    val members = zip.entries().asSequence().toList()
                    val encoder = members.single { it.name.endsWith(required[1]) }
                    val root = encoder.name.removeSuffix(required[1])
                    val selected = members.filter { !it.isDirectory && it.name.startsWith(root) }.filter { entry ->
                        val relative = entry.name.removePrefix(root)
                        relative.startsWith("Int4Acc4/") ||
                            relative == required.first() || relative == "spiece.model" ||
                            relative.startsWith(required.first() + ".")
                    }
                    val expandedBytes = selected.sumOf { it.size }
                    check(expandedBytes > 0 && expandedBytes <= parent.usableSpace) { "手机空间不足，无法解压 MADLAD" }
                    for (entry in selected) {
                        val name = entry.name.removePrefix(root)
                        check(!name.contains('\\') && name.split('/').none { it.isBlank() || it == "." || it == ".." })
                        val target = File(staging, name)
                        target.parentFile?.mkdirs()
                        zip.getInputStream(entry).use { input ->
                            target.outputStream().use { out -> copy(input, out, entry.size) }
                        }
                    }
                }
                check(required.all { File(staging, it).isFile }) { "模型包缺少 MADLAD 组件" }
                File(staging, "installed").writeText(SHA256)
                val destination = model(context)
                check(!destination.exists()) { "请从模型管理移除损坏的本地模型后再导入" }
                Files.move(staging.toPath(), destination.toPath())
                _status.value = "模型已安装，以后可直接使用"
                initializationFailed = false
            } finally {
                work.deleteRecursively()
            }
        }
    }

    suspend fun remove(context: Context) = withContext(Dispatchers.IO) {
        lock.withLock {
            release()
            check(model(context).deleteRecursively()) { "无法删除 MADLAD" }
            prefs(context).edit().putBoolean("madlad", false).apply()
            _status.value = ""
            initializationFailed = false
        }
    }

    suspend fun translate(context: Context, text: String): String? {
        if (!enabled(context)) return null
        return withContext(Dispatchers.IO) {
            lock.withLock {
                if (!enabled(context) || initializationFailed || !isInstalled(context)) return@withLock null
                val memory = ActivityManager.MemoryInfo()
                context.getSystemService(ActivityManager::class.java)?.getMemoryInfo(memory)
                if (memory.lowMemory || (session == null && memory.availMem < LOAD_HEADROOM)) {
                    release()
                    _status.value = "当前可用内存不足，字幕继续使用标准翻译"
                    return@withLock null
                }
                try {
                    val active = session ?: open(context).also { session = it }
                    _status.value = "MADLAD 本地翻译"
                    active.translateSpanish(text)
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    fail(e)
                    null
                } catch (e: LinkageError) {
                    fail(e)
                    null
                } catch (e: OutOfMemoryError) {
                    fail(e)
                    null
                }
            }
        }
    }

    private fun open(context: Context): MadladEngine {
        val original = File(model(context), "spiece.model")
        if (original.isFile) return MadladEngine(model(context), original)
        val directory = files(context)
        val tokenizer = File(directory, TOKENIZER)
        if (!tokenizer.isFile) {
            val temp = File.createTempFile("tokenizer-", ".json", directory)
            try {
                context.assets.open(TOKENIZER).use { input ->
                    temp.outputStream().use { out -> input.copyTo(out) }
                }
                check(temp.renameTo(tokenizer)) { "无法保存 MADLAD 分词文件" }
            } finally {
                temp.delete()
            }
        }
        return MadladEngine(model(context), tokenizer)
    }

    private fun fail(error: Throwable) {
        Log.e("MadladOffline", "MADLAD failed", error)
        release()
        initializationFailed = true
        _status.value = "MADLAD 初始化或解码失败，已回退标准翻译"
    }

    private fun release() {
        session?.close()
        session = null
    }

    private suspend fun copy(input: InputStream, output: OutputStream, expected: Long, sha: MessageDigest? = null) {
        val buffer = ByteArray(128 * 1024)
        var size = 0L
        while (true) {
            coroutineContext.ensureActive()
            val amount = input.read(buffer)
            if (amount < 0) break
            size += amount
            check(size <= expected) { "模型文件大小与官方发布不符" }
            sha?.update(buffer, 0, amount)
            output.write(buffer, 0, amount)
        }
        check(size == expected) { "模型文件不完整" }
    }
}
