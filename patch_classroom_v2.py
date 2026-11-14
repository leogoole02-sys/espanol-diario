#!/usr/bin/env python3
"""Incremental LiveSub classroom UI fix, to run after patch_livesub.py for v1.3.0."""
from pathlib import Path
import sys

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('upstream')
base = root / 'app/src/main/java/com/example'
vm = base / 'ui/AudioTranslatorViewModel.kt'
ui = base / 'ui/MainScreen.kt'


def replace_one(text, before, after, where):
    n = text.count(before)
    if n != 1:
        raise RuntimeError(f'{where}: expected 1 match, got {n}: {before[:75]!r}')
    return text.replace(before, after, 1)

v = vm.read_text(encoding='utf-8')
v = replace_one(v, '    // Translation of the sentence still being spoken (empty once that sentence is final)', '''    // A speech recognition model does NOT contain ML Kit translation packs.
    // Spanish -> Chinese needs Spanish, English (pivot), and Chinese packages.
    val areRequiredPacksMissing: StateFlow<Boolean> = translatorEngine.isModelMissing
    private val _isDownloadingRequiredPacks = MutableStateFlow(false)
    val isDownloadingRequiredPacks: StateFlow<Boolean> = _isDownloadingRequiredPacks.asStateFlow()

    fun downloadRequiredTranslationPacks() {
        if (_isDownloadingRequiredPacks.value) return
        if (getAvailableStorageMb() < 150L) {
            showError("设备空间不足，安装西语、英语和中文翻译包建议至少保留 150 MB 空间。")
            return
        }
        _isDownloadingRequiredPacks.value = true
        viewModelScope.launch {
            try {
                val from = sourceLanguage.value.code.takeUnless { sourceLanguage.value.isAutoDetect } ?: "es"
                val to = targetLanguage.value.code
                val required = translatorEngine.getRequiredLanguageCodes(from, to)
                val failures = mutableListOf<String>()
                for (code in required.sorted()) {
                    if (!translatorEngine.isModelDownloadedOnDisk(code)) {
                        if (!translatorEngine.downloadSingleLanguagePack(code)) failures.add(code)
                    }
                }
                translatorEngine.refreshDownloadedLanguages()
                translatorEngine.checkAndPrepareTranslator()
                if (failures.isEmpty()) {
                    _packMissingMessage.value = null
                } else {
                    showError("翻译语言包下载失败：${failures.joinToString("、")}，请检查网络后重试。")
                }
            } catch (e: Exception) {
                showError("翻译语言包安装失败：${e.localizedMessage ?: "未知错误"}")
            } finally {
                _isDownloadingRequiredPacks.value = false
            }
        }
    }

    // Translation of the sentence still being spoken (empty once that sentence is final)''', 'ViewModel packs insertion')
vm.write_text(v, encoding='utf-8')

s = ui.read_text(encoding='utf-8')
s = replace_one(s, 'import androidx.compose.runtime.mutableStateOf\n', 'import androidx.compose.runtime.mutableStateOf\nimport androidx.compose.runtime.mutableFloatStateOf\nimport androidx.compose.runtime.saveable.rememberSaveable\n', 'MainScreen imports')
s = replace_one(s, 'import androidx.compose.ui.unit.dp\n', 'import androidx.compose.ui.unit.dp\nimport androidx.compose.ui.unit.sp\n', 'MainScreen sp import')

# Provide explicit download CTA and keep warning compact enough for small displays.
start = s.index('/** A translation pack is missing: subtitles can\'t appear until it is downloaded. */')
end = s.index('@Composable\nprivate fun SetupCard(', start)
s = s[:start] + '''/** Different from speech recognition models: ML Kit translation models are per app. */
@Composable
private fun PackMissingCard(
    isDownloading: Boolean,
    onDownload: () -> Unit,
    onOpenModels: () -> Unit
) {
    Card(
        modifier = Modifier.fillMaxWidth().testTag("translation_pack_missing_card"),
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.errorContainer)
    ) {
        Column(modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp)) {
            Text(
                "缺少离线翻译语言包",
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onErrorContainer
            )
            Text(
                "西语识别模型已安装，但西语→中文还需独立下载西班牙语、英语、中文翻译包。",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onErrorContainer
            )
            Row(verticalAlignment = Alignment.CenterVertically) {
                Button(
                    onClick = onDownload,
                    enabled = !isDownloading,
                    modifier = Modifier.testTag("download_required_translation_packs")
                ) {
                    Text(if (isDownloading) "下载中…" else "一键下载所需翻译包")
                }
                TextButton(onClick = onOpenModels) { Text("模型管理") }
            }
        }
    }
}

''' + s[end:]

s = replace_one(s, '''    val packWarning by viewModel.translationPackWarning.collectAsStateWithLifecycle()
''', '''    val packWarning by viewModel.translationPackWarning.collectAsStateWithLifecycle()
    val missingRequiredPacks by viewModel.areRequiredPacksMissing.collectAsStateWithLifecycle()
    val packsDownloading by viewModel.isDownloadingRequiredPacks.collectAsStateWithLifecycle()
    var subtitleExpanded by rememberSaveable { mutableStateOf(false) }
    var mainTextScale by rememberSaveable { mutableFloatStateOf(1f) }
''', 'TranslateTab state')

# The translated error text returned by ML Kit is in English. Do not display it verbatim.
s = replace_one(s, '''        packWarning?.let { warning ->
            PackMissingCard(message = warning, onOpenModels = onOpenModels)
            Spacer(modifier = Modifier.height(10.dp))
        }
''', '''        if ((packWarning != null || missingRequiredPacks) && !subtitleExpanded) {
            PackMissingCard(
                isDownloading = packsDownloading,
                onDownload = { viewModel.downloadRequiredTranslationPacks() },
                onOpenModels = onOpenModels
            )
            Spacer(modifier = Modifier.height(8.dp))
        }
''', 'TranslateTab pack warning')

# The regular layout and the expanded mode share LiveFeedCard and keep stop control accessible.
start = s.index('    Column(\n        modifier = Modifier\n            .fillMaxSize()\n            .padding(horizontal = 16.dp)\n    ) {', s.index('private fun TranslateTab('))
start_body = s.index('    ) {\n', start) + len('    ) {\n')
end = s.index('\n    }\n}\n\n/**\n * Which speech model', start_body)
regular = s[start_body:end]
# Need take the current call signature after CN substitutions
regular = replace_one(regular, '''            translatedSpeech = translatedSpeech,
            modifier = Modifier.weight(1f)
''', '''            translatedSpeech = translatedSpeech,
            textScale = mainTextScale,
            onExpand = { subtitleExpanded = true },
            expandLabel = "扩大字幕",
            modifier = Modifier.weight(1f)
''', 'normal LiveFeedCard call')
# Remove original pack check duplicated inside regular by moving it into normal branch (it is currently in regular)
# These are all normal UI controls; expanded mode deliberately hides them.
expanded = '''        if (subtitleExpanded) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text("专注字幕模式", fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                TextButton(onClick = { mainTextScale = (mainTextScale - 0.1f).coerceAtLeast(0.8f) }) { Text("A−") }
                TextButton(onClick = { mainTextScale = (mainTextScale + 0.1f).coerceAtMost(1.8f) }) { Text("A+") }
                TextButton(onClick = { subtitleExpanded = false }) { Text("收起") }
            }
            LiveFeedCard(
                history = history,
                isCapturing = isCapturing,
                partialSpeech = partialSpeech,
                translatedSpeech = translatedSpeech,
                textScale = mainTextScale,
                onExpand = { subtitleExpanded = false },
                expandLabel = "恢复普通布局",
                modifier = Modifier.weight(1f)
            )
            Spacer(modifier = Modifier.height(8.dp))
            CaptureControls(
                isCapturing = isCapturing,
                isMicMode = isMicMode,
                isOverlayActive = isOverlayActive,
                opensOverlayOnStart = settings.isAutoOverlayEnabled,
                audioLevel = viewModel.audioLevelDb,
                onStart = { onRequestCapturePermission(isMicMode) },
                onStop = { viewModel.stopCapture() },
                onToggleOverlay = {
                    if (isOverlayActive) viewModel.stopFloatingOverlay() else onRequestOverlayPermission()
                }
            )
            Spacer(modifier = Modifier.height(8.dp))
        } else {
'''
# The regular mode warnings should be hidden in expanded; they are inside else.
# The existing translated warning must be within regular UI block, not left outside it.
final = expanded + regular + '''\n        }'''
s = s[:start_body] + final + s[end:]

# main subtitle card header action and font scaling
s = replace_one(s, '''    translatedSpeech: String,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current''', '''    translatedSpeech: String,
    textScale: Float = 1f,
    onExpand: (() -> Unit)? = null,
    expandLabel: String = "扩大字幕",
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current''', 'LiveFeedCard declaration')
s = replace_one(s, '''                if (isCapturing) ListeningPill()
''', '''                if (isCapturing) ListeningPill()
                if (onExpand != null) {
                    TextButton(onClick = onExpand) { Text(expandLabel) }
                }
''', 'LiveFeedCard expand button')
s = replace_one(s, '''                            isLive = false,
                            onClick = {''', '''                            isLive = false,
                            textScale = textScale,
                            onClick = {''', 'saved subtitle text scaling')
s = replace_one(s, '''                                isLive = true,
                                onClick = null,''', '''                                isLive = true,
                                textScale = textScale,
                                onClick = null,''', 'live subtitle text scaling')
s = replace_one(s, '''    isLive: Boolean,
    onClick: (() -> Unit)?,''', '''    isLive: Boolean,
    textScale: Float = 1f,
    onClick: (() -> Unit)?,''', 'FeedItem signature')
start=s.index('@Composable\nprivate fun FeedItem(')
end=s.index('@Composable\nprivate fun EmptyFeed(',start)
segment=s[start:end]
segment=replace_one(segment, 'style = MaterialTheme.typography.bodyLarge,','style = MaterialTheme.typography.bodyLarge.copy(fontSize = (18f * textScale).sp),','translation text size')
segment=replace_one(segment, 'style = MaterialTheme.typography.bodySmall,','style = MaterialTheme.typography.bodySmall.copy(fontSize = (14f * textScale).sp),','original text size')
s=s[:start]+segment+s[end:]
ui.write_text(s,encoding='utf-8')

# Label this as a new build, with a safe upgrade path for the prior CN version.
gradle = root / 'app/build.gradle.kts'
g = gradle.read_text(encoding='utf-8')
g=replace_one(g,'versionCode = 10005', 'versionCode = 10006','version code')
g=replace_one(g,'versionName = "1.3.0-cn1"', 'versionName = "1.3.0-cn2"','version name')
gradle.write_text(g, encoding='utf-8')
print('应用中文版 cn2 修复：翻译包一键安装 + 专注字幕模式 + 字体缩放')