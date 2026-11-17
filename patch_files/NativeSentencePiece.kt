package com.example.translate

import java.io.Closeable
import java.io.File

/** SentencePiece instance owned by a single MADLAD session. */
class NativeSentencePiece(file: File) : Closeable {
    private var handle = createNative(file.absolutePath)

    fun encode(text: String): LongArray {
        val ids = encodeNative(handle, text.toByteArray(Charsets.UTF_8))
        return LongArray(ids.size) { ids[it].toLong() }
    }

    fun decode(ids: LongArray): String {
        val encoded = IntArray(ids.size) { ids[it].toInt() }
        return String(decodeNative(handle, encoded), Charsets.UTF_8)
    }

    fun endOfSentenceId(): Int = endOfSentenceNative(handle)

    override fun close() {
        if (handle == 0L) return
        closeNative(handle)
        handle = 0L
    }

    private external fun createNative(path: String): Long
    private external fun encodeNative(handle: Long, text: ByteArray): IntArray
    private external fun decodeNative(handle: Long, ids: IntArray): ByteArray
    private external fun endOfSentenceNative(handle: Long): Int
    private external fun closeNative(handle: Long)

    companion object {
        init { System.loadLibrary("tralive_sentencepiece") }
    }
}
