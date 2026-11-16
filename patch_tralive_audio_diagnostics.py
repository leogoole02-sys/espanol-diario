#!/usr/bin/env python3
"""Tralive v3 milestone 1: classroom audio timeline diagnostics, no new model/runtime."""
from pathlib import Path
import sys
root=Path(sys.argv[1] if len(sys.argv)>1 else 'upstream')

def replace(rel, old, new):
    path=root/rel
    s=path.read_text(encoding='utf-8')
    assert s.count(old)==1, f'{rel}: anchor count {s.count(old)}: {old[:110]!r}'
    path.write_text(s.replace(old,new,1),encoding='utf-8')

archive='app/src/main/java/com/example/lecture/LectureArchive.kt'
replace(archive,
 '''    private var current: Recording? = null''',
 '''    private var current: Recording? = null
    private var recentlyFinishedDir: File? = null
    private var lastStoppedAtMs = 0L''')
replace(archive,
 '''                current = Recording(dir, wav, pendingProject, pendingMinutes)''',
 '''                current = Recording(dir, wav, pendingProject, pendingMinutes)
                recentlyFinishedDir = null''')
replace(archive,
 '''    fun stop() {
        synchronized(lock) { safelyFinish() }
    }''',
 r'''    /** Audio statistics are sampled at ~5-second intervals, with timestamps and audio cursor. */
    fun appendAudioDiagnostic(
        audioCursorMs: Long, rawDbfs: Double, processedDbfs: Double,
        backlogMs: Long, lastDecodeMs: Long, droppedChunks: Long,
        primaryModel: String, secondaryActive: Boolean
    ) {
        synchronized(lock) {
            val session = current?.takeUnless { it.isPaused } ?: return
            try {
                val file = File(session.dir, "audio_diagnostics.csv")
                if (!file.exists()) file.writeText(
                    "wall_time_ms,audio_cursor_ms,raw_dbfs,asr_dbfs,asr_backlog_ms,decode_wall_ms,dropped_chunks,primary_model,secondary_active\n",
                    Charsets.UTF_8
                )
                val model = primaryModel.replace(Regex("[^a-zA-Z0-9_-]"), "_")
                file.appendText(
                    "${System.currentTimeMillis()},$audioCursorMs,$rawDbfs,$processedDbfs,$backlogMs,$lastDecodeMs,$droppedChunks,$model,$secondaryActive\n",
                    Charsets.UTF_8
                )
            } catch (e: Exception) { Log.w(TAG, "Audio diagnostics write failed", e) }
        }
    }

    /** Store confirmed ASR events with approximate decoded-audio cursor, not fake word timestamps. */
    fun appendRecognitionEvent(
        timestampMs: Long, audioCursorMs: Long, epochId: Long,
        kind: String, text: String
    ) {
        synchronized(lock) {
            val dir = current?.dir ?: recentlyFinishedDir?.takeIf {
                System.currentTimeMillis() - lastStoppedAtMs in 0L..15_000L
            } ?: return
            try {
                val file = File(dir, "asr_events.csv")
                if (!file.exists()) file.writeText(
                    "wall_time_ms,decoded_audio_cursor_ms,utterance_id,type,text\n", Charsets.UTF_8
                )
                val safeText = text.take(4000).replace("\"", "\"\"")
                    .replace("\r", " ").replace("\n", " ")
                file.appendText("$timestampMs,$audioCursorMs,$epochId,$kind,\"$safeText\"\n", Charsets.UTF_8)
            } catch (e: Exception) { Log.w(TAG, "ASR event diagnostics write failed", e) }
        }
    }

    fun stop() {
        synchronized(lock) { safelyFinish() }
    }''')
replace(archive,
 '''        current = null
        if (s.isPaused) recordPause''',
 '''        current = null
        recentlyFinishedDir = s.dir
        lastStoppedAtMs = System.currentTimeMillis()
        if (s.isPaused) recordPause''')
replace(archive,
 '''                    val pauseCsv = File(folder, "pauses.csv")''',
 '''                    for ((fileName, zipName) in listOf(
                        "audio_diagnostics.csv" to "音频诊断.csv",
                        "asr_events.csv" to "识别事件时间轴.csv"
                    )) {
                        val report = File(folder, fileName)
                        if (report.isFile) putText(zip, "$name/$zipName", report.readText(Charsets.UTF_8))
                    }
                    val pauseCsv = File(folder, "pauses.csv")''')
replace(archive,
 '''                val pauses = File(folder, "pauses.csv")''',
 '''                for ((fileName, zipName) in listOf(
                    "audio_diagnostics.csv" to "音频诊断.csv",
                    "asr_events.csv" to "识别事件时间轴.csv"
                )) {
                    val report = File(folder, fileName)
                    if (report.isFile) putText(zip, "$name/$zipName", report.readText(Charsets.UTF_8))
                }
                val pauses = File(folder, "pauses.csv")''')

service='app/src/main/java/com/example/service/AudioCaptureService.kt'
replace(service,
 '''        val droppedAudioChunks: StateFlow<Long> = _droppedAudioChunks.asStateFlow()''',
 '''        val droppedAudioChunks: StateFlow<Long> = _droppedAudioChunks.asStateFlow()
        private val _asrBacklogMs = MutableStateFlow(0L)
        val asrBacklogMs: StateFlow<Long> = _asrBacklogMs.asStateFlow()
        private val _lastDecodeMs = MutableStateFlow(0L)
        val lastDecodeMs: StateFlow<Long> = _lastDecodeMs.asStateFlow()
        private val decodedAudioSamples = java.util.concurrent.atomic.AtomicLong(0L)''')
replace(service,
 '''                                    lastPartialDispatchTime = now
                                    Log.d(PIPELINE_TAG,''',
 '''                                    lastPartialDispatchTime = now
                                    com.example.lecture.LectureArchive.appendRecognitionEvent(
                                        event.timestamp, decodedAudioSamples.get() / 16L,
                                        event.utteranceId, "partial", event.text
                                    )
                                    Log.d(PIPELINE_TAG,''')
replace(service,
 '''                                    Log.d(PIPELINE_TAG, "Forwarding confirmed Final utterance''',
 '''                                    com.example.lecture.LectureArchive.appendRecognitionEvent(
                                        event.timestamp, decodedAudioSamples.get() / 16L,
                                        event.utteranceId,
                                        if (event.refined) "secondary" else "primary",
                                        event.text
                                    )
                                    Log.d(PIPELINE_TAG, "Forwarding confirmed Final utterance''')
replace(service,
 '''            var droppedAudioChunks = 0L
            _droppedAudioChunks.value = 0L''',
 '''            var droppedAudioChunks = 0L
            _droppedAudioChunks.value = 0L
            val pendingSamples = java.util.concurrent.atomic.AtomicLong(0L)
            val lastDecodeWallMs = java.util.concurrent.atomic.AtomicLong(0L)
            decodedAudioSamples.set(0L)
            _asrBacklogMs.value = 0L
            _lastDecodeMs.value = 0L''')
replace(service,
 '''                    speechEngine.feedAudioSamples(chunk)
                }
            }''',
 '''                    val startNs = System.nanoTime()
                    try {
                        speechEngine.feedAudioSamples(chunk)
                    } finally {
                        lastDecodeWallMs.set((System.nanoTime() - startNs) / 1_000_000L)
                        decodedAudioSamples.addAndGet(chunk.size.toLong())
                        val left = pendingSamples.addAndGet(-chunk.size.toLong())
                        _asrBacklogMs.value = (left.coerceAtLeast(0L) / 16L)
                        _lastDecodeMs.value = lastDecodeWallMs.get()
                    }
                }
            }''')
replace(service,
 '''com.example.audio.WavRecorder(target, maxSeconds = 2 * 60 * 60)''',
 '''com.example.audio.WavRecorder(target, maxSeconds = 4 * 60 * 60)''')
replace(service,
 '''                            // Non-blocking push. If the recognizer has fallen behind and the buffer is full,
                            // drop the oldest chunk so the newest audio is kept, and count the drop.
                            if (processedSamples.isNotEmpty() && !audioBufferChannel.trySend(processedSamples).isSuccess) {
                                audioBufferChannel.tryReceive()
                                audioBufferChannel.trySend(processedSamples)
                                droppedAudioChunks++
                                _droppedAudioChunks.value = droppedAudioChunks
                                if (droppedAudioChunks == 1L || droppedAudioChunks % 50L == 0L) {
                                    Log.w(TAG, "Audio buffer full: dropped $droppedAudioChunks oldest chunk(s) so far; recognizer is falling behind")
                                }
                            }''',
 '''                            // Count actual queued samples; primary capture remains non-blocking.
                            if (processedSamples.isNotEmpty()) {
                                pendingSamples.addAndGet(processedSamples.size.toLong())
                                if (!audioBufferChannel.trySend(processedSamples).isSuccess) {
                                    pendingSamples.addAndGet(-processedSamples.size.toLong())
                                    val discarded = audioBufferChannel.tryReceive().getOrNull()
                                    if (discarded != null) {
                                        pendingSamples.addAndGet(-discarded.size.toLong())
                                        droppedAudioChunks++
                                        _droppedAudioChunks.value = droppedAudioChunks
                                        if (droppedAudioChunks == 1L || droppedAudioChunks % 50L == 0L) {
                                            Log.w(TAG, "ASR overloaded: dropped $droppedAudioChunks audio chunks")
                                        }
                                    }
                                    pendingSamples.addAndGet(processedSamples.size.toLong())
                                    if (!audioBufferChannel.trySend(processedSamples).isSuccess) {
                                        pendingSamples.addAndGet(-processedSamples.size.toLong())
                                        droppedAudioChunks++
                                        _droppedAudioChunks.value = droppedAudioChunks
                                    }
                                }
                            }''')
replace(service,
 '''                                Log.i(TAG, String.format(java.util.Locale.US,
                                    "Input level (5 s):''',
 '''                                com.example.lecture.LectureArchive.appendAudioDiagnostic(
                                    audioCursorMs = (decodedAudioSamples.get() / 16L),
                                    rawDbfs = dbfs(statRawSq, statRawSamples),
                                    processedDbfs = dbfs(statSentSq, statSentSamples),
                                    backlogMs = pendingSamples.get().coerceAtLeast(0L) / 16L,
                                    lastDecodeMs = lastDecodeWallMs.get(),
                                    droppedChunks = droppedAudioChunks,
                                    primaryModel = getModelManager(this@AudioCaptureService).selectedModel.value.id,
                                    secondaryActive = speechEngine.secondaryPassActive
                                )
                                Log.i(TAG, String.format(java.util.Locale.US,
                                    "Input level (5 s):''')

ui='app/src/main/java/com/example/ui/SettingsScreen.kt'
replace(ui,
 '''            Text("实际收音：$captureInfo · 丢音频块：$dropped",''',
 '''            val bufferedMs by com.example.service.AudioCaptureService.asrBacklogMs.collectAsStateWithLifecycle()
            val decodeMs by com.example.service.AudioCaptureService.lastDecodeMs.collectAsStateWithLifecycle()
            Text("实际收音：$captureInfo · 丢音频块：$dropped · 排队：${bufferedMs}ms · 最近解码：${decodeMs}ms",''')
replace(ui,
 '''title = "保留识别器输入音频（最多2小时）"''',
 '''title = "保留识别器输入音频（最多4小时）"''')
replace(ui,
 '''            ChoiceSetting(
                title = "背景降噪",''',
 '''            Text("停止并导出后，ZIP 包含原始WAV、可选识别WAV、每5秒音频诊断及西语识别时间轴。",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant)

            ChoiceSetting(
                title = "背景降噪",''')
# Give this diagnostic build its own app identity. CI debug signing keys can change;
# co-installation avoids overwriting and losing classroom data from Tralive Lite.
replace('app/build.gradle.kts', 'applicationId = "app.tralive.audio"',
        'applicationId = "app.tralive.diag"')
replace('app/build.gradle.kts', 'versionCode = 20011', 'versionCode = 30001')
replace('app/build.gradle.kts', 'versionName = "2.0"', 'versionName = "3.0-diagnostics"')
replace('app/src/main/res/values/strings.xml',
        '<string name="app_name">Tralive 轻量版</string>',
        '<string name="app_name">Tralive v3 诊断版</string>')
replace('app/src/test/java/com/example/ExampleRobolectricTest.kt',
        'assertEquals("Tralive 轻量版", appName)',
        'assertEquals("Tralive v3 诊断版", appName)')
print('Tralive v3 audio diagnosis: timestamped ASR events, audio backlog, decode durations, four-hour paired recordings')
