package com.example.asr

import android.content.Context
import android.util.Log
import ai.moonshine.voice.AssetDownloader
import ai.moonshine.voice.JNI
import ai.moonshine.voice.ModelCache
import ai.moonshine.voice.ModelSpec
import ai.moonshine.voice.Transcriber
import ai.moonshine.voice.TranscriptEvent
import com.example.lecture.LectureArchive
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.util.concurrent.atomic.AtomicLong

/**
 * Streaming Spanish comparison ASR; no extra microphone.
 * It reads the existing 16kHz PCM stream and records independently timestamped
 * partial/final text into the classroom ZIP. It never blocks the primary ASR.
 */
class MoonshineStreamingProbe private constructor(private val decoder: Transcriber) {
    companion object {
        private const val TAG = "MoonshineProbe"
        private const val RATE = 16000
        private const val ARCH = JNI.MOONSHINE_MODEL_ARCH_SMALL_STREAMING
        private fun spec() = ModelSpec.stt("es", ARCH, false)
        private fun dir(c: Context) = ModelCache.directoryFor(c.applicationContext, spec(), null)
        private val install = MutableStateFlow("模型未检查")
        val installStatus: StateFlow<String> = install.asStateFlow()
        private val running = MutableStateFlow("未开始")
        val recordingStatus: StateFlow<String> = running.asStateFlow()
        private val lost = MutableStateFlow(0L)
        val droppedSamples: StateFlow<Long> = lost.asStateFlow()

        fun isInstalled(c: Context): Boolean = try {
            AssetDownloader().isModelPresent(dir(c), spec())
        } catch (e: Throwable) {
            Log.w(TAG, "Check model failed", e)
            false
        }

        fun refreshStatus(c: Context) {
            install.value = if (isInstalled(c)) "已安装，可离线运行" else "未安装，请手动下载"
        }

        suspend fun downloadModel(c: Context) = withContext(Dispatchers.IO) {
            if (install.value.startsWith("正在")) return@withContext
            install.value = "正在准备…"
            try {
                AssetDownloader().ensureModelPresent(dir(c), spec()) { _, n, total, got, all ->
                    val p = if (all > 0) (got * 100L / all).coerceIn(0L, 100L).toString() + "%"
                            else (got / 1048576L).toString() + " MB"
                    install.value = "正在下载 " + n + "/" + total + " · " + p
                }
                check(isInstalled(c)) { "模型下载后仍缺少文件" }
                install.value = "已安装，可离线运行"
            } catch (t: Throwable) {
                install.value = "下载失败：" + (t.message ?: "未知")
                throw t
            }
        }

        suspend fun createIfInstalled(c: Context): MoonshineStreamingProbe? = withContext(Dispatchers.IO) {
            if (!isInstalled(c)) {
                running.value = "未安装，自动退回 Kroko"
                return@withContext null
            }
            try {
                val engine = Transcriber()
                engine.setUpdateInterval(0.7)
                engine.loadFromFiles(dir(c).absolutePath, ARCH)
                MoonshineStreamingProbe(engine).also { probe ->
                    engine.addListener { event -> probe.onEvent(event) }
                    probe.start()
                    running.value = "正在并行对比"
                    lost.value = 0
                }
            } catch (t: Throwable) {
                Log.e(TAG, "Moonshine could not start", t)
                running.value = "启动失败，主识别继续运行"
                null
            }
        }
    }

    private val scope = CoroutineScope(Dispatchers.IO + SupervisorJob())
    private val input = Channel<FloatArray>(24)
    private val audioSamples = AtomicLong(0L)
    private val skippedSamples = AtomicLong(0L)
    @Volatile private var closed = false
    private var worker: Job? = null
    private var lastDraft = ""

    private fun onEvent(event: TranscriptEvent) {
        val item = when (event) {
            is TranscriptEvent.LineTextChanged -> event.line
            is TranscriptEvent.LineCompleted -> event.line
            else -> return
        }
        val value = item.text?.trim().orEmpty()
        if (value.isBlank()) return
        val isFinal = event is TranscriptEvent.LineCompleted
        if (!isFinal && value == lastDraft) return
        if (!isFinal) lastDraft = value
        LectureArchive.appendRecognitionEvent(
            System.currentTimeMillis(), audioSamples.get() / 16L,
            item.id, if (isFinal) "moonshine_stream_final" else "moonshine_stream_draft",
            value
        )
    }

    private fun start() {
        worker = scope.launch {
            val stream = decoder.createStream()
            try {
                decoder.startStream(stream)
                for (samples in input) {
                    audioSamples.addAndGet(samples.size.toLong())
                    decoder.addAudioToStream(stream, samples, RATE)
                }
                decoder.stopStream(stream)
            } catch (t: Throwable) {
                Log.e(TAG, "Streaming probe failed, Kroko unaffected", t)
                running.value = "流式模型故障，主识别正常"
            } finally {
                runCatching { decoder.freeStream(stream) }
                runCatching { decoder.close() }
                running.value = "已结束；丢失 " + (skippedSamples.get() / 16L) + " ms"
            }
        }
    }

    fun offer(samples: FloatArray) {
        if (closed || samples.isEmpty()) return
        if (!input.trySend(samples).isSuccess) {
            val dropped = input.tryReceive().getOrNull()
            if (dropped != null) skippedSamples.addAndGet(dropped.size.toLong())
            if (!input.trySend(samples).isSuccess) skippedSamples.addAndGet(samples.size.toLong())
            lost.value = skippedSamples.get()
        }
    }

    suspend fun finish() {
        if (closed) return
        closed = true
        input.close()
        if (withTimeoutOrNull(8000L) { worker?.join() } == null) {
            worker?.cancel()
            running.value = "对照识别关闭超时，原始录音已保存"
        }
    }
}
