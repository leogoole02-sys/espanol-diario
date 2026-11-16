#!/usr/bin/env python3
"""Tralive 2.0: embed Kroko Spanish ASR in APK and prefetch ML Kit packs on first launch."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
def edit(name,old,new):
    p=root/name; s=p.read_text(encoding="utf-8")
    count=s.count(old)
    if count!=1: raise RuntimeError(f"{name}: expected one occurrence, got {count}: {old[:60]!r}")
    p.write_text(s.replace(old,new,1),encoding="utf-8")
model="app/src/main/java/com/example/asr/ModelManager.kt"
edit(model,'const val DEFAULT_MODEL_ID = "zipformer_multilingual_universal"','const val DEFAULT_MODEL_ID = "kroko_es"')
edit(model,'''            cleanupOrphanedTempFiles()
            val damagedModel = removeModelThatCrashedOnLoad()
            val ready = refreshReadyModels()''','''            cleanupOrphanedTempFiles()
            val damagedModel = removeModelThatCrashedOnLoad()
            // A model that crashed native inference must not cause a reinstall/crash loop.
            if (damagedModel?.id == "kroko_es")
                prefs.edit().putBoolean("embedded_es_native_crash", true).apply()
            if (!prefs.getBoolean("embedded_es_native_crash", false))
                installBundledSpanishModel()
            val ready = refreshReadyModels()''')
edit(model,'if (saved != null && availableModels.any { it.id == saved && it.mode == mode }) return','if (saved != null && saved in ready && availableModels.any { it.id == saved && it.mode == mode }) return')
edit(model,'    suspend fun refreshReadyModels(): Set<String> = withContext(Dispatchers.IO) {','''    /** Install the genuine Kroko Spanish model from the APK, with no network. */
    private fun installBundledSpanishModel() {
        val model = availableModels.first { it.id == "kroko_es" }
        if (resolveFilesInModelDir(model) != null) return
        val target = getModelDirectory(model)
        val staging = File(getModelsDirectory(), "kroko_es" + STAGING_SUFFIX)
        try {
            if (getAvailableStorageMb() < 260L)
                throw IOException("需要至少 260MB 空闲空间来解压内置西语模型")
            staging.deleteRecursively()
            if (!staging.mkdirs()) throw IOException("Cannot create staging directory")
            val safePrefix = staging.canonicalPath + File.separator
            var written = 0L
            context.assets.open("preloaded/kroko_es.tar.bz2").use { packed ->
                BZip2CompressorInputStream(BufferedInputStream(packed)).use { uncompressed ->
                    TarArchiveInputStream(uncompressed).use { tar ->
                        var entry = tar.nextEntry
                        while (entry != null) {
                            if (entry.isFile) {
                                val dst = File(staging, entry.name).canonicalFile
                                if (!dst.path.startsWith(safePrefix))
                                    throw SecurityException("Unsafe model file path")
                                dst.parentFile?.mkdirs()
                                FileOutputStream(dst).use { output ->
                                    val buffer = ByteArray(65536)
                                    while (true) {
                                        val bytes = tar.read(buffer)
                                        if (bytes < 0) break
                                        written += bytes
                                        if (written > 650L * 1024L * 1024L)
                                            throw IOException("Oversized embedded model")
                                        output.write(buffer, 0, bytes)
                                    }
                                }
                            }
                            entry = tar.nextEntry
                        }
                    }
                }
            }
            if (resolveFilesInModelDir(model, staging) == null)
                throw IOException("Invalid bundled model: missing ONNX/tokens")
            pruneUnusedFiles(model, staging)
            if (target.exists()) target.deleteRecursively()
            if (!staging.renameTo(target)) throw IOException("Failed to finalize embedded model")
            Log.i(TAG, "Bundled Spanish model ready: " + written + " bytes")
        } catch (e: Exception) {
            staging.deleteRecursively()
            Log.e(TAG, "Unable to install embedded Spanish model", e)
            _downloadState.value = ModelDownloadState.Error("内置西语模型解压失败：" + e.localizedMessage)
        }
    }

    suspend fun refreshReadyModels(): Set<String> = withContext(Dispatchers.IO) {''')
const vm="app/src/main/java/com/example/ui/AudioTranslatorViewModel.kt"
edit(vm,"import kotlinx.coroutines.flow.map\n","import kotlinx.coroutines.flow.map\nimport kotlinx.coroutines.flow.first\n")
edit(vm,"    // Translation of the sentence still being spoken (empty once that sentence is final)",'''    // ML Kit translation models cannot be bundled through the official API.
    // Prepare ES/EN/ZH once when online, then translate entirely offline.
    init {
        viewModelScope.launch(Dispatchers.IO) {
            modelManager.hasScannedModels.first { it }
            if (sourceLanguage.value.code == "es" && targetLanguage.value.code == "zh") {
                translatorEngine.checkAndPrepareTranslator()
                val required = translatorEngine.getRequiredLanguageCodes("es", "zh")
                if (required.any { !translatorEngine.isModelDownloadedOnDisk(it) })
                    downloadRequiredTranslationPacks()
            }
        }
    }

    // Translation of the sentence still being spoken (empty once that sentence is final)''')
edit("app/build.gradle.kts","versionCode = 20000","versionCode = 20001")
notice=root/"app/src/main/assets/preloaded/NOTICE.txt"
notice.parent.mkdir(parents=True,exist_ok=True)
notice.write_text("""Tralive bundled Spanish ASR model
Model: sherpa-onnx-streaming-zipformer-es-kroko-2025-08-06
Source: https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-streaming-zipformer-es-kroko-2025-08-06.tar.bz2
Upstream catalog license: CC-BY-SA (Kroko community)
Attribution: Kroko community / sherpa-onnx distribution

Google ML Kit Translation models cannot be bundled through ML Kit's official API.
The application automatically downloads ES, EN (pivot), and ZH packs on first launch
when online and uses the cached models offline thereafter.
Official docs: https://developers.google.com/ml-kit/tips/installation-paths
""",encoding="utf-8")
print("Bundled Kroko Spanish ASR integration ready.")
