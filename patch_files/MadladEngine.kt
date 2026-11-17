package com.example.translate

import ai.onnxruntime.OnnxJavaType
import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import ai.onnxruntime.TensorInfo
import kotlinx.coroutines.ensureActive
import java.io.Closeable
import java.io.File
import java.nio.FloatBuffer
import java.nio.IntBuffer
import java.nio.LongBuffer
import kotlin.coroutines.coroutineContext

/** Four ONNX graphs from the pinned RTranslator MADLAD int4 archive. */
internal class MadladEngine(model: File, tokenizerFile: File) : Closeable {
    private val environment = OrtEnvironment.getEnvironment()
    private val opened = mutableListOf<OrtSession>()
    private val tokenizer = NativeSentencePiece(tokenizerFile)
    private val endOfSentence: Long
    private val embed: OrtSession
    private val encoder: OrtSession
    private val decoder: OrtSession
    private val initializer: OrtSession
    private val fixedCache: List<String>
    private val growingCache: List<String>
    private val encoderMaskIsInt: Boolean
    private val decoderMaskIsInt: Boolean

    init {
        try {
            endOfSentence = tokenizer.endOfSentenceId().toLong()
            check(endOfSentence >= 0) { "MADLAD tokenizer is missing an end-of-sentence token" }
            embed = open(File(model, "madlad_embed_8bit.onnx"))
            encoder = open(File(model, "Int4Acc4/madlad_encoder_4bit.onnx"))
            decoder = open(File(model, "Int4Acc4/madlad_decoder_4bit.onnx"))
            initializer = open(File(model, "Int4Acc4/madlad_cache_initializer_4bit.onnx"))
            val cacheNames = decoder.inputNames.filter { it.startsWith("past_key_values.") }
            fixedCache = cacheNames.filter { ".encoder." in it }
            growingCache = cacheNames.filter { ".decoder." in it }
            check(fixedCache.size == 64 && growingCache.size == 64) { "Unexpected MADLAD cache layout" }
            encoderMaskIsInt = hasInt32Mask(encoder, "attention_mask")
            decoderMaskIsInt = hasInt32Mask(decoder, "encoder_attention_mask")
        } catch (e: Throwable) {
            close()
            throw e
        }
    }

    private fun open(file: File): OrtSession = OrtSession.SessionOptions().use { options ->
        options.setIntraOpNumThreads(2)
        options.setInterOpNumThreads(1)
        options.setCPUArenaAllocator(false)
        options.setMemoryPatternOptimization(false)
        options.setOptimizationLevel(OrtSession.SessionOptions.OptLevel.EXTENDED_OPT)
        environment.createSession(file.absolutePath, options).also { opened += it }
    }

    private fun hasInt32Mask(session: OrtSession, name: String): Boolean =
        (session.inputInfo.getValue(name).info as TensorInfo).type == OnnxJavaType.INT32

    suspend fun translateSpanish(text: String): String? {
        val encoded = tokenizer.encode("<2zh> $text")
        if (encoded.isEmpty() || encoded.size > 128) return null
        val length = encoded.size + 1
        val allIds = encoded + endOfSentence
        val fixed = tokens(allIds).use { source ->
            mask(length, encoderMaskIsInt).use { attention ->
                embed.run(mapOf("input_ids" to source)).use { embedding ->
                    val inputs = mapOf(
                        "input_ids" to source,
                        "attention_mask" to attention,
                        "embed_matrix" to (embedding.get("embed_matrix").orElseThrow() as OnnxTensor),
                    )
                    encoder.run(inputs, setOf("last_hidden_state")).use { result ->
                        initializer.run(mapOf("encoder_hidden_states" to (result.get("last_hidden_state").orElseThrow() as OnnxTensor)))
                    }
                }
            }
        }

        return fixed.use {
            mask(length, decoderMaskIsInt).use { attention ->
                OnnxTensor.createTensor(environment, FloatBuffer.allocate(0), longArrayOf(1, 16, 0, 128)).use { empty ->
                    decode(it, attention, empty)
                }
            }
        }
    }

    private suspend fun decode(
        fixed: OrtSession.Result,
        attention: OnnxTensor,
        emptyCache: OnnxTensor,
    ): String? {
        val output = ArrayList<Long>()
        val stable = fixedCache.associateWith { fixed.get(it.present()).orElseThrow() as OnnxTensor }
        val request = (growingCache.map { it.present() } + "logits").toSet()
        var previous: OrtSession.Result? = null
        var input = 0L
        try {
            repeat(80) {
                coroutineContext.ensureActive()
                val prior = previous
                val next = tokens(longArrayOf(input)).use { ids ->
                    embed.run(mapOf("input_ids" to ids)).use { embedding ->
                        val feed = HashMap<String, OnnxTensor>(stable)
                        feed["input_ids"] = ids
                        feed["encoder_attention_mask"] = attention
                        feed["embed_matrix"] = embedding.get("embed_matrix").orElseThrow() as OnnxTensor
                        for (name in growingCache) {
                            feed[name] = (prior?.get(name.present())?.orElseThrow() as OnnxTensor?) ?: emptyCache
                        }
                        decoder.run(feed, request)
                    }
                }
                previous = next
                prior?.close()
                val logits = checkNotNull((next.get("logits").orElseThrow() as OnnxTensor).floatBuffer)
                var best = 0
                for (index in 1 until logits.limit()) {
                    if (logits.get(index) > logits.get(best)) best = index
                }
                if (best.toLong() == endOfSentence) return tokenizer.decode(output.toLongArray()).takeIf { it.isNotBlank() }
                input = best.toLong()
                output += input
            }
            // A truncated translation is not committed as a complete classroom subtitle.
            return null
        } finally {
            previous?.close()
        }
    }

    private fun String.present() = replaceFirst("past_key_values.", "present.")

    private fun tokens(ids: LongArray) =
        OnnxTensor.createTensor(environment, LongBuffer.wrap(ids), longArrayOf(1, ids.size.toLong()))

    private fun mask(length: Int, int32: Boolean): OnnxTensor {
        val dimensions = longArrayOf(1, length.toLong())
        return if (int32) {
            OnnxTensor.createTensor(environment, IntBuffer.wrap(IntArray(length) { 1 }), dimensions)
        } else {
            OnnxTensor.createTensor(environment, LongBuffer.wrap(LongArray(length) { 1 }), dimensions)
        }
    }

    override fun close() {
        for (session in opened.asReversed()) runCatching { session.close() }
        opened.clear()
        runCatching { tokenizer.close() }
    }
}
