package com.example.asr

import android.content.ContentResolver
import android.net.Uri
import kotlinx.coroutines.ensureActive
import java.io.File
import java.io.InputStream
import java.io.OutputStream
import java.nio.file.Files
import java.security.MessageDigest
import java.util.zip.ZipEntry
import java.util.zip.ZipFile
import java.util.zip.ZipOutputStream
import kotlin.coroutines.coroutineContext

/** Portable backups of Tralive speech weights, kept independently of the APK and recordings. */
class SpeechModelBackup(
    private val models: ModelManager,
    private val resolver: ContentResolver,
) {
    companion object {
        private const val MANIFEST = "tralive-asr-models-v1.txt"
        private const val LIMIT = 16L * 1024L * 1024L * 1024L
        private const val MAX_ENTRIES = 512
        private val component = Regex("[A-Za-z0-9_][A-Za-z0-9._-]{0,127}")
    }

    private fun allowedFolders() =
        models.availableModels.map { it.id }.toSet() + setOf(ModelManager.VAD_DIR, ModelManager.DENOISER_DIR)

    suspend fun export(uri: Uri): Int = models.withPortableModelOperation {
        val root = models.getModelsDirectory()
        val folders = models.refreshReadyModels() + setOf(ModelManager.VAD_DIR, ModelManager.DENOISER_DIR)
        val weights = folders.flatMap { id ->
            val directory = File(root, id)
            directory.walkTopDown().filter { it.isFile }.toList()
        }.sortedBy { it.relativeTo(root).invariantSeparatorsPath }
        check(weights.isNotEmpty()) { "请先下载一个语音模型" }
        check(weights.size <= MAX_ENTRIES && weights.sumOf { it.length() } <= LIMIT) { "模型备份超出大小限制" }
        val stream = checkNotNull(resolver.openOutputStream(uri, "wt")) { "无法写入备份文件" }
        ZipOutputStream(stream.buffered()).use { zip ->
            // Most model weights are already quantized. Avoid holding up large backup writes.
            zip.setLevel(1)
            val manifest = buildString {
                for (file in weights) {
                    val name = file.relativeTo(root).invariantSeparatorsPath
                    check(validName(name, folders)) { "模型文件名不受支持" }
                    zip.putNextEntry(ZipEntry(name))
                    val size = file.length()
                    val sha = file.inputStream().use { copyChecked(it, zip, size) }
                    zip.closeEntry()
                    append(sha).append('\t').append(size).append('\t').append(name).append('\n')
                }
            }
            zip.putNextEntry(ZipEntry(MANIFEST))
            zip.write(manifest.toByteArray(Charsets.UTF_8))
            zip.closeEntry()
        }
        weights.map { it.relativeTo(root).invariantSeparatorsPath.substringBefore('/') }
            .filter { it != ModelManager.VAD_DIR && it != ModelManager.DENOISER_DIR }.distinct().size
    }

    suspend fun restore(uri: Uri): Int = models.withPortableModelOperation {
        val root = models.getModelsDirectory()
        val allowed = allowedFolders()
        val work = Files.createTempDirectory(root.toPath(), ".backup-").toFile()
        try {
            val archive = File(work, "backup.zip")
            checkNotNull(resolver.openInputStream(uri)) { "无法打开备份文件" }.use { input ->
                archive.outputStream().use { out -> copyChecked(input, out, LIMIT, exact = false) }
            }
            val staged = File(work, "staging")
            val restored = ZipFile(archive).use { zip ->
                check(zip.size() in 2..MAX_ENTRIES + 1) { "备份文件数量异常" }
                val header = checkNotNull(zip.getEntry(MANIFEST)) { "请选择由 Tralive 导出的模型备份" }
                check(header.size in 1L..131_072L) { "备份清单大小异常" }
                val entries = zip.getInputStream(header).bufferedReader(Charsets.UTF_8).useLines { lines ->
                    lines.map { line ->
                        val fields = line.split('\t', limit = 3)
                        check(fields.size == 3 && fields[0].matches(Regex("[0-9a-f]{64}"))) { "备份清单无效" }
                        val size = fields[1].toLongOrNull()
                        check(size != null && size in 0L..LIMIT && validName(fields[2], allowed)) { "备份条目不受支持" }
                        WeightEntry(fields[2], size, fields[0])
                    }.toList()
                }
                check(entries.size + 1 == zip.size() && entries.map { it.path }.distinct().size == entries.size) { "备份条目不一致" }
                val toInstall = entries.groupBy { it.path.substringBefore('/') }
                    .filterKeys { !File(root, it).exists() }
                val needed = toInstall.values.flatten().sumOf { it.size }
                check(needed <= LIMIT && needed <= root.usableSpace) { "手机空间不足，无法解包模型" }
                for (entry in toInstall.values.flatten()) {
                    val member = checkNotNull(zip.getEntry(entry.path)) { "备份缺少模型文件" }
                    check(member.size == entry.size) { "备份文件大小不匹配" }
                    val target = File(staged, entry.path)
                    target.parentFile?.mkdirs()
                    val digest = zip.getInputStream(member).use { input ->
                        target.outputStream().use { out -> copyChecked(input, out, entry.size) }
                    }
                    check(digest == entry.sha256) { "备份文件校验失败" }
                }
                coroutineContext.ensureActive()
                for (folder in toInstall.keys) {
                    Files.move(File(staged, folder).toPath(), File(root, folder).toPath())
                }
                toInstall.keys
            }
            models.refreshReadyModels().count { it in restored }
        } finally {
            work.deleteRecursively()
        }
    }

    private fun validName(path: String, folders: Set<String>): Boolean {
        val parts = path.split('/')
        return parts.size >= 2 && parts[0] in folders && parts.all { it.matches(component) }
    }

    private suspend fun copyChecked(
        input: InputStream,
        output: OutputStream,
        limit: Long,
        exact: Boolean = true,
    ): String {
        val sha = MessageDigest.getInstance("SHA-256")
        val buffer = ByteArray(128 * 1024)
        var total = 0L
        while (true) {
            coroutineContext.ensureActive()
            val count = input.read(buffer)
            if (count < 0) break
            total += count
            check(total <= limit) { "模型文件超过声明的大小" }
            output.write(buffer, 0, count)
            sha.update(buffer, 0, count)
        }
        check(!exact || total == limit) { "模型文件不完整" }
        return sha.digest().joinToString("") { "%02x".format(it.toInt() and 255) }
    }

    private data class WeightEntry(val path: String, val size: Long, val sha256: String)
}
