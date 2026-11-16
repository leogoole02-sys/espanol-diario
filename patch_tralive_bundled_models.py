#!/usr/bin/env python3
"""Tralive 2.1: bundled Spanish ASR, and Wi-Fi first-run ML Kit setup."""
from pathlib import Path
import sys

root=Path(sys.argv[1] if len(sys.argv)>1 else 'upstream')
base=root/'app/src/main/java/com/example'

def patch_file(path, old, new):
    data=path.read_text(encoding='utf-8')
    count=data.count(old)
    if count!=1: raise RuntimeError(f'{path}: expected 1 match of {old[:75]!r}, got {count}')
    path.write_text(data.replace(old,new,1),encoding='utf-8')

manager=base/'asr/ModelManager.kt'
patch_file(manager,
'''            val damagedModel = removeModelThatCrashedOnLoad()
            val ready = refreshReadyModels()''',
'''            val damagedModel = removeModelThatCrashedOnLoad()
            // Ship the Spanish speech model in APK assets instead of downloading it.
            // After a native crash, never reinstall the same broken model this startup.
            if (damagedModel?.id != "kroko_es") installBundledSpanishModelIfPresent()
            val ready = refreshReadyModels()''')

patch_file(manager,
'''    // ---- Crash guard for native model loading ----''',
'''    /**
     * Install the pinned Spanish ASR archive from APK assets, entirely offline.
     * Extract only the required files and atomically move them into place.
     */
    private fun installBundledSpanishModelIfPresent() {
        val model = availableModels.firstOrNull { it.id == "kroko_es" } ?: return
        if (resolveFilesInModelDir(model) != null) return
        val target = getModelDirectory(model)
        val staging = File(getModelsDirectory(), model.id + STAGING_SUFFIX)
        try {
            if (staging.exists()) staging.deleteRecursively()
            if (!staging.mkdirs()) throw IOException("Cannot prepare bundled Spanish model directory")
            _downloadState.value = ModelDownloadState.Extracting("安装内置西班牙语模型…", 0.1f)
            val required = setOf(model.encoderFilename, model.decoderFilename, model.joinerFilename, model.tokensFilename)
            context.assets.open("model_packs/kroko_es.tar.bz2").use { input ->
                BZip2CompressorInputStream(BufferedInputStream(input, 64 * 1024)).use { bz ->
                    TarArchiveInputStream(bz).use { tar ->
                        var entry = tar.nextEntry
                        while (entry != null) {
                            // Only allow a small, fixed set of filenames; never follow tar paths/links.
                            if (entry.isFile && !entry.isSymbolicLink && !entry.isLink) {
                                val name = entry.name.substringAfterLast('/')
                                if (name in required) {
                                    BufferedOutputStream(FileOutputStream(File(staging, name)), 64 * 1024).use { out ->
                                        tar.copyTo(out, 64 * 1024)
                                    }
                                }
                            }
                            entry = tar.nextEntry
                        }
                    }
                }
            }
            if (resolveFilesInModelDir(model, staging) == null) {
                throw IOException("Bundled Spanish model missing required ONNX/token files")
            }
            if (target.exists() && !target.deleteRecursively()) throw IOException("Cannot replace incomplete model")
            if (!staging.renameTo(target)) throw IOException("Cannot finish bundled model installation")
            pruneUnusedFiles(model)
            Log.i(TAG, "Bundled Spanish ASR installed from local APK")
        } catch (e: Exception) {
            Log.e(TAG, "Bundled Spanish model installation failed", e)
            _downloadState.value = ModelDownloadState.Error("内置西语识别模型安装失败：" + (e.localizedMessage ?: "未知错误"))
        } finally {
            if (staging.exists()) staging.deleteRecursively()
        }
    }

    // ---- Crash guard for native model loading ----''')

viewmodel=base/'ui/AudioTranslatorViewModel.kt'
patch_file(viewmodel,
'''        viewModelScope.launch { settingsRepository.applyTunedDefaultsOnce() }''',
'''        viewModelScope.launch { settingsRepository.applyTunedDefaultsOnce() }
        // Google ML Kit translation models cannot be statically bundled in an APK.
        // Prepare missing ES/EN/ZH packs on Wi-Fi without silently using metered data.
        viewModelScope.launch {
            kotlinx.coroutines.delay(1200L)
            try {
                val cm = context.getSystemService(Context.CONNECTIVITY_SERVICE) as? android.net.ConnectivityManager
                val caps = cm?.getNetworkCapabilities(cm.activeNetwork)
                val onWifi = caps?.hasTransport(android.net.NetworkCapabilities.TRANSPORT_WIFI) == true
                if (onWifi) {
                    val required = setOf("es", "en", "zh")
                    var ready = true
                    for (code in required) if (!translatorEngine.isModelDownloadedOnDisk(code)) ready = false
                    if (!ready) downloadRequiredTranslationPacks()
                }
            } catch (error: Exception) {
                android.util.Log.w("Tralive", "Automatic translation setup unavailable", error)
            }
        }''')

gradle=root/'app/build.gradle.kts'
patch_file(gradle, '  packaging {\n    jniLibs {',
'''  androidResources {
    noCompress += "bz2"
  }
  packaging {
    jniLibs {''')
patch_file(gradle, 'versionCode = 20000', 'versionCode = 20100')
patch_file(gradle, 'versionName = "2.0"', 'versionName = "2.1"')
(root/'MODEL_ATTRIBUTION.md').write_text('''# Bundled Spanish speech model
Source: https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models
Filename: sherpa-onnx-streaming-zipformer-es-kroko-2025-08-06.tar.bz2
SHA256: 31b2230a95d23290b308b393da930015a4b2105cb3abb9367aed35f7fcf29cf1
Model: Banafo / Kroko community. Confirm redistribution terms before public distribution.
Runtime: sherpa-onnx, unchanged from upstream LiveSub.

Google ML Kit translation models (Spanish, English, Chinese) are dynamic-only.
The app does not ship ML Kit translation weights; missing models are prepared
automatically on Wi-Fi once and retained for subsequent offline translation.
''',encoding='utf-8')
print('Tralive 2.1: bundled Spanish ASR and Wi-Fi translation pack preparation')
