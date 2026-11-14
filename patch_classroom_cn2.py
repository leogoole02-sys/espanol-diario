#!/usr/bin/env python3
"""LiveSub CN v1.3.0-cn2: translation packs + large subtitles. Run AFTER patch_livesub.py."""
from pathlib import Path
import sys
root = Path(sys.argv[1]).resolve()
base = root / "app/src/main/java/com/example"

def rep(s, a, b, name):
    n=s.count(a)
    if n!=1: raise RuntimeError(name+" match="+str(n)+" "+a[:60])
    return s.replace(a,b,1)

vm=base/"ui/AudioTranslatorViewModel.kt"
v=vm.read_text()
v=rep(v,"    // Translation of the sentence still being spoken",'''    // Speech recognition and ML Kit translation models are separate per Android app.
    val requiredTranslationPacksMissing: StateFlow<Boolean> = translatorEngine.isModelMissing
    private val _downloadingRequiredPacks = MutableStateFlow(false)
    val downloadingRequiredPacks: StateFlow<Boolean> = _downloadingRequiredPacks.asStateFlow()

    fun installRequiredTranslationPacks() {
        if (_downloadingRequiredPacks.value) return
        if (getAvailableStorageMb() < 150L) {
            showError("空间不足：建议留出至少150 MB用于离线翻译包")
            return
        }
        _downloadingRequiredPacks.value=true
        viewModelScope.launch {
            try {
                val from = sourceLanguage.value.code.takeUnless { sourceLanguage.value.isAutoDetect } ?: "es"
                val to = targetLanguage.value.code
                val needed = translatorEngine.getRequiredLanguageCodes(from,to)
                val failed = mutableListOf<String>()
                for (code in needed.sorted()) {
                    if (!translatorEngine.isModelDownloadedOnDisk(code)) {
                        if (!translatorEngine.downloadSingleLanguagePack(code)) failed.add(code)
                    }
                }
                translatorEngine.refreshDownloadedLanguages()
                translatorEngine.checkAndPrepareTranslator()
                if (failed.isEmpty()) _packMissingMessage.value = null
                else showError("翻译包下载失败：" + failed.joinToString("、") + "，请检查网络并重试")
            } catch(e: Exception) {
                showError("翻译语言包安装失败：" + (e.localizedMessage ?: "未知错误"))
            } finally {
                _downloadingRequiredPacks.value=false
            }
        }
    }

    // Translation of the sentence still being spoken''',"    // Translation of the sentence still being spoken","viewmodel install packs")
vm.write_text(v)

ui=base/"ui/MainScreen.kt"
s=ui.read_text()
s=rep(s,"import androidx.compose.runtime.mutableStateOf\n",
      "import androidx.compose.runtime.mutableStateOf\nimport androidx.compose.runtime.mutableFloatStateOf\nimport androidx.compose.runtime.saveable.rememberSaveable\n","imports")
s=rep(s,"import androidx.compose.ui.unit.dp\n","import androidx.compose.ui.unit.dp\nimport androidx.compose.ui.unit.sp\n","sp import")

a=s.index("/** A translation pack is missing:")
b=s.index("@Composable\nprivate fun SetupCard(",a)
s=s[:a]+'''/** Offline translation packs are distinct from the Spanish speech recognizer. */
@Composable
private fun PackMissingCard(isDownloading: Boolean, onDownload: () -> Unit, onOpenModels: () -> Unit) {
    Card(
        modifier=Modifier.fillMaxWidth().testTag("translation_pack_missing_card"),
        shape=RoundedCornerShape(16.dp),
        colors=CardDefaults.cardColors(containerColor=MaterialTheme.colorScheme.errorContainer)
    ) {
        Column(modifier=Modifier.padding(horizontal=12.dp,vertical=8.dp)) {
            Text("缺少离线翻译语言包", style=MaterialTheme.typography.titleSmall,
                fontWeight=FontWeight.Bold, color=MaterialTheme.colorScheme.onErrorContainer)
            Text("西语识别模型和翻译包不同。西语→中文需另装西班牙语、英语、中文翻译包。",
                style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onErrorContainer)
            Row(verticalAlignment=Alignment.CenterVertically) {
                Button(onClick=onDownload, enabled=!isDownloading,
                    modifier=Modifier.testTag("install_translation_packs")) {
                    Text(if(isDownloading) "正在下载…" else "一键下载翻译包")
                }
                TextButton(onClick=onOpenModels) { Text("模型管理") }
            }
        }
    }
}

'''+s[b:]
s=rep(s,"    val packWarning by viewModel.translationPackWarning.collectAsStateWithLifecycle()\n",
"""    val packWarning by viewModel.translationPackWarning.collectAsStateWithLifecycle()
    val packsMissing by viewModel.requiredTranslationPacksMissing.collectAsStateWithLifecycle()
    val downloadingPacks by viewModel.downloadingRequiredPacks.collectAsStateWithLifecycle()
    var focusSubtitles by rememberSaveable { mutableStateOf(false) }
    var subtitleTextScale by rememberSaveable { mutableFloatStateOf(1f) }
""","tab state")
s=rep(s,'''        packWarning?.let { warning ->
            PackMissingCard(message = warning, onOpenModels = onOpenModels)
            Spacer(modifier = Modifier.height(10.dp))
        }
''', '''        if (packWarning != null || packsMissing) {
            PackMissingCard(
                isDownloading=downloadingPacks,
                onDownload={ viewModel.installRequiredTranslationPacks() },
                onOpenModels=onOpenModels
            )
            Spacer(modifier=Modifier.height(8.dp))
        }
''',"missing card call")

# Expand the live subtitles into nearly the entire main panel. The stop button remains visible.
start=s.index('    Column(\n        modifier = Modifier\n            .fillMaxSize()\n            .padding(horizontal = 16.dp)\n    ) {',s.index('private fun TranslateTab('))
body_start=s.index('    ) {\n',start)+len('    ) {\n')
body_end=s.index('\n    }\n}\n\n/**\n * Which speech model',body_start)
regular=s[body_start:body_end]
regular=rep(regular,'''            translatedSpeech = translatedSpeech,
            modifier = Modifier.weight(1f)
''','''            translatedSpeech = translatedSpeech,
            textScale=subtitleTextScale,
            onExpand={ focusSubtitles=true },
            expandLabel="扩大字幕",
            modifier = Modifier.weight(1f)
''',"regular feed")
focus='''        if (focusSubtitles) {
            Row(modifier=Modifier.fillMaxWidth(), verticalAlignment=Alignment.CenterVertically) {
                Text("专注字幕", modifier=Modifier.weight(1f),fontWeight=FontWeight.Bold)
                TextButton(onClick={subtitleTextScale=(subtitleTextScale-0.1f).coerceAtLeast(0.8f)}) { Text("A−") }
                TextButton(onClick={subtitleTextScale=(subtitleTextScale+0.1f).coerceAtMost(1.8f)}) { Text("A+") }
                TextButton(onClick={focusSubtitles=false}) { Text("返回") }
            }
            LiveFeedCard(
                history=history,
                isCapturing=isCapturing,
                partialSpeech=partialSpeech,
                translatedSpeech=translatedSpeech,
                textScale=subtitleTextScale,
                onExpand={focusSubtitles=false},
                expandLabel="普通布局",
                modifier=Modifier.weight(1f)
            )
            Spacer(modifier=Modifier.height(8.dp))
            CaptureControls(
                isCapturing=isCapturing,
                isMicMode=isMicMode,
                isOverlayActive=isOverlayActive,
                opensOverlayOnStart=settings.isAutoOverlayEnabled,
                audioLevel=viewModel.audioLevelDb,
                onStart={onRequestCapturePermission(isMicMode)},
                onStop={viewModel.stopCapture()},
                onToggleOverlay={
                    if(isOverlayActive) viewModel.stopFloatingOverlay()
                    else onRequestOverlayPermission()
                }
            )
        } else {
'''
# Keep warnings inside regular layout to maximize focus height
s=s[:body_start]+focus+regular+'\n        }'+s[body_end:]

s=rep(s,'''    translatedSpeech: String,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current''','''    translatedSpeech: String,
    textScale: Float = 1f,
    onExpand: (() -> Unit)? = null,
    expandLabel: String = "扩大字幕",
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current''',"feed signature")
s=rep(s,'                if (isCapturing) ListeningPill()\n','''                if (isCapturing) ListeningPill()
                if (onExpand != null) TextButton(onClick=onExpand) { Text(expandLabel) }
''',"feed expand action")
s=rep(s,'''                            isLive = false,
                            onClick = {''','''                            isLive = false,
                            textScale = textScale,
                            onClick = {''',"history feed")
s=rep(s,'''                                isLive = true,
                                onClick = null,''','''                                isLive = true,
                                textScale = textScale,
                                onClick = null,''',"live feed")
s=rep(s,'''    isLive: Boolean,
    onClick: (() -> Unit)?,''','''    isLive: Boolean,
    textScale: Float = 1f,
    onClick: (() -> Unit)?,''',"feed item signature")
a=s.index("@Composable\nprivate fun FeedItem(")
b=s.index("@Composable\nprivate fun EmptyFeed(",a)
frag=s[a:b]
frag=rep(frag,"style = MaterialTheme.typography.bodyLarge,","style = MaterialTheme.typography.bodyLarge.copy(fontSize=(18f*textScale).sp),","Chinese text size")
frag=rep(frag,"style = MaterialTheme.typography.bodySmall,","style = MaterialTheme.typography.bodySmall.copy(fontSize=(14f*textScale).sp),","Spanish text size")
s=s[:a]+frag+s[b:]
ui.write_text(s)

gradle=root/"app/build.gradle.kts"
g=gradle.read_text()
g=rep(g,'versionCode = 10005','versionCode = 10006','version')
g=rep(g,'versionName = "1.3.0-cn1"','versionName = "1.3.0-cn2"','name')
gradle.write_text(g)
print("已应用 cn2 补丁：一键下载西/英/中翻译包；可扩展实时字幕和文字大小。")
