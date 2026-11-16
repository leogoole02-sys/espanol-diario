package com.example.translate

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.net.Uri
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import java.io.File
import java.text.Normalizer
import java.util.Locale
import kotlin.coroutines.coroutineContext

/** Indexed Spanish/Chinese phrase pairs. Only a few rows are read for a confirmed sentence. */
object OfflineClassroomPhrases {
    enum class Resource(val filename: String, val columns: Int) {
        GLOSSARY("glossary-es-zh.db", 2),
        TATOEBA("tatoeba-es-zh.db", 4),
    }

    private const val ROW_LIMIT = 2_000_000
    private val writeLock = kotlinx.coroutines.sync.Mutex()
    private val whitespace = Regex("\\s+")
    private val endMarks = setOf('.', '!', '?', '¡', '¿', '。', '！', '？')
    private val linkId = Regex("[1-9][0-9]{0,11}")

    fun normalizeSpanish(text: String): String =
        Normalizer.normalize(text, Normalizer.Form.NFC)
            .trim().trim { it in endMarks }.trim().lowercase(Locale.ROOT).replace(whitespace, " ")

    fun isInstalled(context: Context, resource: Resource): Boolean = file(context, resource).isFile

    private fun file(context: Context, resource: Resource) =
        File(File(context.filesDir, "offline-translation"), resource.filename)

    suspend fun install(context: Context, resource: Resource, uri: Uri): Int =
        withContext(Dispatchers.IO) {
            writeLock.lock()
            try {
                installLocked(context, resource, uri)
            } finally {
                writeLock.unlock()
            }
        }

    private suspend fun installLocked(context: Context, resource: Resource, uri: Uri): Int {
        val target = file(context, resource)
        val directory = checkNotNull(target.parentFile)
        if (!directory.isDirectory) check(directory.mkdirs()) { "无法创建离线翻译目录" }
        val staging = File.createTempFile("phrases-", ".db", directory)
        try {
            var count = 0
            val stream = checkNotNull(context.contentResolver.openInputStream(uri)) { "无法打开词句文件" }
            stream.bufferedReader(Charsets.UTF_8).useLines { lines ->
                SQLiteDatabase.openOrCreateDatabase(staging, null).use { db ->
                    db.execSQL("""
                        CREATE TABLE phrase (
                            source TEXT NOT NULL, target TEXT NOT NULL,
                            source_id TEXT NOT NULL, target_id TEXT NOT NULL,
                            PRIMARY KEY(source, target)
                        ) WITHOUT ROWID
                    """.trimIndent())
                    db.beginTransaction()
                    try {
                        db.compileStatement("INSERT OR IGNORE INTO phrase VALUES (?, ?, ?, ?)").use { insert ->
                            for ((index, rawLine) in lines.withIndex()) {
                                coroutineContext.ensureActive()
                                val line = if (index == 0) rawLine.removePrefix("\uFEFF") else rawLine
                                if (line.isBlank() || line.startsWith('#')) continue
                                check(count < ROW_LIMIT && line.length <= 4096) { "词句文件超过大小限制" }
                                val values = line.split('\t')
                                check(values.size == resource.columns) { "第 ${index + 1} 行的列数不正确" }
                                val source = normalizeSpanish(values[0])
                                val translation = values[1].trim()
                                check(source.isNotEmpty() && translation.isNotEmpty()) { "第 ${index + 1} 行缺少原文或译文" }
                                val ids = if (resource == Resource.TATOEBA) values.subList(2, 4) else listOf("", "")
                                check(resource != Resource.TATOEBA || ids.all { it.matches(linkId) }) { "Tatoeba 句子 ID 无效" }
                                insert.bindString(1, source)
                                insert.bindString(2, translation)
                                insert.bindString(3, ids[0])
                                insert.bindString(4, ids[1])
                                insert.executeInsert()
                                count++
                            }
                        }
                        check(count > 0) { "文件没有词句" }
                        db.setTransactionSuccessful()
                    } finally {
                        db.endTransaction()
                    }
                }
            }
            coroutineContext.ensureActive()
            check(staging.renameTo(target)) { "无法保存词句索引" }
            return count
        } finally {
            staging.delete()
        }
    }

    data class Match(val translation: String, val sourceId: String?, val targetId: String?)

    suspend fun match(context: Context, text: String): Match? = withContext(Dispatchers.IO) {
        val key = normalizeSpanish(text)
        if (key.isBlank()) return@withContext null
        for (resource in Resource.entries) {
            val source = file(context, resource)
            if (!source.isFile) continue
            val match = try {
                SQLiteDatabase.openDatabase(source.path, null, SQLiteDatabase.OPEN_READONLY).use { db ->
                    db.rawQuery("SELECT target, source_id, target_id FROM phrase WHERE source = ? LIMIT 2", arrayOf(key)).use { row ->
                        if (!row.moveToNext()) null
                        else {
                            val first = Match(row.getString(0), row.getString(1).ifEmpty { null }, row.getString(2).ifEmpty { null })
                            if (row.moveToNext()) null else first
                        }
                    }
                }
            } catch (e: android.database.sqlite.SQLiteException) {
                android.util.Log.w("ClassroomPhrases", "Cannot read ${resource.filename}", e)
                null
            }
            if (match != null) return@withContext match
        }
        null
    }
}
