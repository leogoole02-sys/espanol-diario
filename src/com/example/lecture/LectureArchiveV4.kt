package com.example.lecture

import android.content.Context
import android.net.Uri
import android.util.Log
import com.example.audio.WavRecorder
import com.example.data.AppDatabase
import com.example.data.TranscriptEntity
import java.io.File
import kotlinx.coroutines.delay
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

/**
 * 每次点击「开始」都创建一个独立的课堂会话。
 * 录音是设备送入识别前的单声道 16 kHz PCM WAV；绝不上传服务器。
 * 仅管理会话的声音文件，不会限制或删除 Room 保存的文字历史。
 */
object LectureArchive {
    private const val TAG = "LectureArchive"
    private val lock = Any()
    private var current: Recording? = null

    private data class Recording(
        val dir: File,
        val recorder: WavRecorder,
        val project: String,
        val plannedMinutes: Int,
        var isPaused: Boolean = false,
        var pausedAt: Long = 0L
    )

    @Volatile private var pendingProject: String = "西语课堂"
    @Volatile private var pendingMinutes: Int = 0

    /** Start button sets the next session's project and optional ACTIVE recording limit. */
    fun prepare(project: String, minutes: Int) {
        synchronized(lock) {
            pendingProject = project.trim().take(70).ifBlank { "西语课堂" }
            pendingMinutes = minutes.coerceIn(0, 360)
        }
    }

    fun currentPlannedMinutes(): Int = synchronized(lock) { current?.plannedMinutes ?: 0 }
    fun isRecording(): Boolean = synchronized(lock) { current != null }
    fun debugAudioFile(): File? = synchronized(lock) { current?.let { File(it.dir, "debug_recognizer.wav") } }

    /** Pausing excludes the interval from both classroom WAV and recognized captions. */
    fun pause() {
        synchronized(lock) {
            val session = current ?: return
            if (!session.isPaused) {
                session.isPaused = true
                session.pausedAt = System.currentTimeMillis()
            }
        }
    }

    fun resume() {
        synchronized(lock) {
            val session = current ?: return
            if (session.isPaused) {
                recordPause(session, System.currentTimeMillis())
                session.isPaused = false
            }
        }
    }

    private fun recordPause(session: Recording, endMs: Long) {
        if (session.pausedAt > 0L) {
            try {
                File(session.dir, "pauses.csv").appendText("${session.pausedAt},$endMs\n", Charsets.UTF_8)
            } catch (e: Exception) { Log.w(TAG, "Pause metadata failed", e) }
            session.pausedAt = 0L
        }
    }

    fun start(context: Context) {
        synchronized(lock) {
            if (current != null) return
            val now = System.currentTimeMillis()
            val dir = File(File(context.filesDir, "lectures"), "lecture_$now")
            try {
                check(dir.mkdirs()) { "Could not create session folder" }
                File(dir, "start_ms.txt").writeText(now.toString(), Charsets.UTF_8)
                File(dir, "project_name.txt").writeText(pendingProject, Charsets.UTF_8)
                File(dir, "planned_minutes.txt").writeText(pendingMinutes.toString(), Charsets.UTF_8)
                val wav = WavRecorder(File(dir, "recording.wav"), sampleRate = 16000, maxSeconds = 6 * 3600)
                current = Recording(dir, wav, pendingProject, pendingMinutes)
            } catch (e: Exception) {
                Log.e(TAG, "创建课堂录音失败", e)
                current = null
            }
        }
    }

    /** 在已有音频线程中同步写入，保持录音时序不被异步队列丢包影响。 */
    fun append(originalResampledPcm: FloatArray) {
        synchronized(lock) {
            try {
                current?.takeUnless { it.isPaused }?.recorder?.write(originalResampledPcm)
            } catch (e: Exception) {
                Log.e(TAG, "课堂录音写入失败", e)
                safelyFinish()
            }
        }
    }

    fun stop() {
        synchronized(lock) { safelyFinish() }
    }

    private fun safelyFinish() {
        val s = current ?: return
        current = null
        if (s.isPaused) recordPause(s, System.currentTimeMillis())
        try { s.recorder.close() } catch (e: Exception) { Log.e(TAG, "WAV 关闭失败", e) }
        try { File(s.dir, "end_ms.txt").writeText(System.currentTimeMillis().toString(), Charsets.UTF_8) }
        catch (e: Exception) { Log.e(TAG, "结束时间写入失败", e) }
    }

    /**
     * 由 Compose UI 的 IO coroutine 调用。
     * 所有文本来自不限制 500 条的数据库查询；所有课堂 WAV 一并打包。
     * 持续录音时不提供导出（WAV 头尚未最终写入）。
     */
    suspend fun exportAll(context: Context, destination: Uri): Int {
        synchronized(lock) { check(current == null) { "请先停止录音，再导出" } }
        val rows = AppDatabase.getInstance(context).transcriptDao().getAllForExport()
        val recordings = File(context.filesDir, "lectures").listFiles()
            ?.filter { it.isDirectory && it.name.startsWith("lecture_") }
            ?.sortedBy { it.name }
            .orEmpty()
        val output = context.contentResolver.openOutputStream(destination)
            ?: error("无法创建导出文件")
        output.use { stream ->
            ZipOutputStream(stream.buffered()).use { zip ->
                putText(zip, "全部双语文字.txt", renderTxt(rows))
                putText(zip, "全部双语文字.csv", renderCsv(rows))
                recordings.forEachIndexed { index, folder ->
                    val start = File(folder, "start_ms.txt").readTextOrNull()?.trim()?.toLongOrNull()
                        ?: folder.name.removePrefix("lecture_").toLongOrNull() ?: 0L
                    val end = File(folder, "end_ms.txt").readTextOrNull()?.trim()?.toLongOrNull()
                        ?: System.currentTimeMillis()
                    val project = File(folder, "project_name.txt").readTextOrNull()?.trim()?.take(40).orEmpty().ifBlank { "西语课堂" }
                    val safeProject = sanitizeName(project)
                    val name = "课堂_${index + 1}_${fileTime(start)}_$safeProject"
                    // 译文是异步写入，时间边界额外保留 10 秒，尽量覆盖最后一句。
                    val thisSessionRows = rows.filter { it.timestamp >= start && it.timestamp <= end + 10_000L }
                    putText(zip, "$name/中西双语记录.txt", renderTxt(thisSessionRows))
                    putText(zip, "$name/中西双语记录.csv", renderCsv(thisSessionRows))
                    val limit = File(folder, "planned_minutes.txt").readTextOrNull()?.trim().orEmpty()
                    putText(zip, "$name/会话信息.txt", "项目：$project\n开始：${formatTime(start)}\n结束：${formatTime(end)}\n计划时长（有效录音分钟）：$limit\n文本条数：${thisSessionRows.size}\n录音格式：WAV 16kHz 16bit 单声道\n")
                    val pauseCsv = File(folder, "pauses.csv")
                    if (pauseCsv.isFile) putText(zip, "$name/暂停区间.csv", "pause_start_ms,pause_end_ms\n" + pauseCsv.readText())
                    val wav = File(folder, "recording.wav")
                    if (wav.isFile && wav.length() > 44L) {
                        repairUnfinishedWav(wav)
                        zip.putNextEntry(ZipEntry("$name/原始课堂录音.wav"))
                        wav.inputStream().buffered().use { it.copyTo(zip) }
                        zip.closeEntry()
                    }
                    val debug = File(folder, "debug_recognizer.wav")
                    if (debug.isFile && debug.length() > 44L) {
                        repairUnfinishedWav(debug)
                        zip.putNextEntry(ZipEntry("$name/调试识别音频.wav"))
                        debug.inputStream().buffered().use { it.copyTo(zip) }
                        zip.closeEntry()
                    }
                }
                putText(zip, "使用说明.txt", "此文件由 LiveSub 中文课堂版生成。\n双语记录包含时间、西语原文、中文译文；录音为手机采集并重采样后的声音。\n请遵守授课场所对录音的规定，必要时先取得同意。\n原项目：R-Dilipkumar/LiveSub-Offline-Translator（MIT）\n")
            }
        }
        return rows.size
    }

    /** One-tap Stop & Export exports only the latest completed project, not unrelated classes. */
    suspend fun exportLatest(context: Context, destination: Uri): Int {
        for (attempt in 0 until 100) {
            if (!isRecording()) break
            delay(150)
        }
        check(!isRecording()) { "录音仍在结束处理中，请稍后导出" }
        // The final speech translation is emitted asynchronously after stop.
        delay(1200)
        val folder = File(context.filesDir, "lectures").listFiles()
            ?.filter { it.isDirectory && it.name.startsWith("lecture_") }
            ?.maxByOrNull { it.name } ?: error("没有可以导出的课堂会话")
        val start = File(folder, "start_ms.txt").readTextOrNull()?.trim()?.toLongOrNull()
            ?: folder.name.removePrefix("lecture_").toLongOrNull() ?: error("会话时间损坏")
        val end = File(folder, "end_ms.txt").readTextOrNull()?.trim()?.toLongOrNull()
            ?: System.currentTimeMillis()
        val project = File(folder, "project_name.txt").readTextOrNull()?.trim().orEmpty().ifBlank { "西语课堂" }
        val rows = AppDatabase.getInstance(context).transcriptDao().getAllForExport()
            .filter { it.timestamp >= start && it.timestamp <= end + 10_000L }
        val out = context.contentResolver.openOutputStream(destination) ?: error("无法创建导出 ZIP 文件")
        out.use { stream ->
            ZipOutputStream(stream.buffered()).use { zip ->
                val name = "${fileTime(start)}_${sanitizeName(project)}"
                putText(zip, "$name/西语中文记录.txt", renderTxt(rows))
                putText(zip, "$name/西语中文记录.csv", renderCsv(rows))
                putText(zip, "$name/会话信息.txt", "项目：$project\n开始：${formatTime(start)}\n结束：${formatTime(end)}\n条数：${rows.size}\n")
                val pauses = File(folder, "pauses.csv")
                if (pauses.isFile) putText(zip, "$name/暂停区间.csv", "pause_start_ms,pause_end_ms\n" + pauses.readText())
                for ((fileName, zipName) in listOf("recording.wav" to "课堂录音.wav", "debug_recognizer.wav" to "调试音频.wav")) {
                    val wav = File(folder, fileName)
                    if (wav.isFile && wav.length() > 44L) {
                        repairUnfinishedWav(wav)
                        zip.putNextEntry(ZipEntry("$name/$zipName"))
                        wav.inputStream().buffered().use { it.copyTo(zip) }
                        zip.closeEntry()
                    }
                }
                putText(zip, "$name/使用说明.txt", "由 LiveSub 中文课堂版生成，请遵守所在课堂的录音规定。\n")
            }
        }
        return rows.size
    }

    private fun sanitizeName(value: String): String = value
        .replace(Regex("[\\/:*?\"<>|\n\r]"), "_")
        .trim().take(40).ifBlank { "课堂" }

    /** 应用意外终止时，原 WavRecorder 尚未来得及写 WAV 头：导出前恢复它。 */
    private fun repairUnfinishedWav(wav: File) {
        try {
            java.io.RandomAccessFile(wav, "rw").use { raf ->
                if (raf.length() <= 44L) return
                val first = ByteArray(4)
                raf.readFully(first)
                if (String(first, Charsets.US_ASCII) == "RIFF") return
                val dataBytes = raf.length() - 44L
                val h = java.nio.ByteBuffer.allocate(44).order(java.nio.ByteOrder.LITTLE_ENDIAN)
                h.put("RIFF".toByteArray(Charsets.US_ASCII))
                    .putInt((36L + dataBytes).toInt())
                    .put("WAVE".toByteArray(Charsets.US_ASCII))
                h.put("fmt ".toByteArray(Charsets.US_ASCII))
                    .putInt(16).putShort(1.toShort()).putShort(1.toShort())
                h.putInt(16000).putInt(32000).putShort(2.toShort()).putShort(16.toShort())
                h.put("data".toByteArray(Charsets.US_ASCII)).putInt(dataBytes.toInt())
                raf.seek(0)
                raf.write(h.array())
            }
        } catch (e: Exception) { Log.e(TAG, "恢复异常中断的 WAV 失败", e) }
    }

    private fun File.readTextOrNull(): String? = try { if (isFile) readText(Charsets.UTF_8) else null } catch (_: Exception) { null }

    private fun formatTime(ms: Long) = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.CHINA).format(Date(ms))
    private fun fileTime(ms: Long) = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.CHINA).format(Date(ms))

    private fun renderTxt(rows: List<TranscriptEntity>): String = buildString {
        append("西班牙语 → 中文｜完整课堂文字记录\n\n")
        rows.forEach { r ->
            append('[').append(formatTime(r.timestamp)).append("]\n")
            append("原文（").append(r.sourceLanguage).append("）：").append(r.originalText).append('\n')
            append("译文（").append(r.targetLanguage).append("）：").append(r.translatedText).append("\n\n")
        }
    }

    private fun renderCsv(rows: List<TranscriptEntity>): String = buildString {
        append("\uFEFF时间,源语言,目标语言,西语原文,中文译文\r\n")
        rows.forEach { r ->
            append(listOf(formatTime(r.timestamp), r.sourceLanguage, r.targetLanguage, r.originalText, r.translatedText)
                .joinToString(",") { csv(it) }).append("\r\n")
        }
    }

    private fun csv(text: String) = "\"" + text.replace("\"", "\"\"") + "\""

    private fun putText(zip: ZipOutputStream, name: String, text: String) {
        zip.putNextEntry(ZipEntry(name))
        zip.write(text.toByteArray(Charsets.UTF_8))
        zip.closeEntry()
    }
}