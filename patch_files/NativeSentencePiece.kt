package com.example.translate

import java.io.Closeable
import java.io.File

/** SentencePiece instance owned by a single MADLAD session. */
class NativeSentencePiece(file: File) : Closeable {
    private var handle = createNative(file.absolutePath)

    fun encode(text: String): LongArray =
        encodeNative(handle, text.toByteArray(Charsets.UTF_8)).toLongArray()

    fun decode(ids: LongArray): String =
        decodeNative(handle, IntArray(ids.size) { ids[it].toInt() }).toString(Charsets.UTF_8)

    override fun close() {
        if (handle == 0L) return
        closeNative(handle)
        handle = 0L
    }

    private external fun createNative(path: String): Long
    private external fun encodeNative(handle: Long, text: ByteArray): IntArray
    private external fun decodeNative(handle: Long, ids: IntArray): ByteArray
    private external fun closeNative(handle: Long)

    companion object {
        init { System.loadLibrary("tralive_sentencepiece") }
    }
}
