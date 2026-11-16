package com.example.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.CloudDownload
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material.icons.filled.Storage
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.example.asr.AsrModelConfig
import com.example.asr.ModelDownloadState
import com.example.asr.RecognitionMode
import com.example.translate.SupportedLanguage

private val TraliveRound = RoundedCornerShape(18.dp)

/** Compact, task-first model manager: recommended -> all speech -> languages. */
@Composable
fun ModelManagementScreen(viewModel: AudioTranslatorViewModel, modifier: Modifier = Modifier) {
    val downloadState by viewModel.asrDownloadState.collectAsStateWithLifecycle()
    val activeDownloadId by viewModel.activeAsrDownloadId.collectAsStateWithLifecycle()
    val selectedModel by viewModel.selectedAsrModel.collectAsStateWithLifecycle()
    val readyIds by viewModel.readyModelIds.collectAsStateWithLifecycle()
    val mode by viewModel.recognitionMode.collectAsStateWithLifecycle()
    val freeMb by viewModel.availableStorageMb.collectAsStateWithLifecycle()
    val lastDownloadId by viewModel.lastAsrDownloadId.collectAsStateWithLifecycle()
    val downloadedLanguages by viewModel.downloadedLanguages.collectAsStateWithLifecycle()
    val downloadingPacks by viewModel.downloadingPacks.collectAsStateWithLifecycle()
    val downloadingRequired by viewModel.isDownloadingRequiredPacks.collectAsStateWithLifecycle()
    val isCapturing by viewModel.isCapturing.collectAsStateWithLifecycle()
    val context = LocalContext.current
    var tab by rememberSaveable { mutableIntStateOf(0) }
    var search by rememberSaveable { mutableStateOf("") }
    var showMoreLanguages by rememberSaveable { mutableStateOf(false) }
    val candidates = viewModel.availableAsrModels
    val popularIds = setOf("kroko_es", "moonshine_es", "whisper_base")
    val recommended = candidates.filter { it.id in popularIds }
    val speechModels = if (tab == 0) recommended else candidates
        .filter { search.isBlank() || it.name.contains(search, true) || it.id.contains(search, true) ||
            it.languages.any { language -> language.contains(search, true) } }
        .sortedWith(compareByDescending<AsrModelConfig> { it.id == selectedModel.id }
            .thenByDescending { it.id in readyIds }
            .thenByDescending { it.languageCode == "es" }
            .thenBy { it.name })
    val allLanguages = viewModel.targetAvailableLanguages
    val mainLanguageCodes = listOf("es", "en", "zh")
    val pinnedLanguages = mainLanguageCodes.mapNotNull { code -> allLanguages.firstOrNull { it.code == code } }
    val visibleLanguages = if (tab == 0 || !showMoreLanguages) pinnedLanguages
        else pinnedLanguages + allLanguages.filter { it.code !in mainLanguageCodes }

    LazyColumn(
        modifier = modifier.fillMaxSize().padding(horizontal = 12.dp).testTag("model_management_screen"),
        contentPadding = PaddingValues(top = 8.dp, bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        item(key = "summary") {
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.weight(1f)) {
                    Text("模型中心", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                    Text("按需下载 · 已装 ${readyIds.size} 个语音模型",
                        style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                Surface(color = MaterialTheme.colorScheme.surfaceVariant, shape = RoundedCornerShape(12.dp)) {
                    Row(Modifier.padding(horizontal = 10.dp, vertical = 7.dp), verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Default.Storage, null, Modifier.size(16.dp))
                        Spacer(Modifier.width(5.dp))
                        Text(if (freeMb > 0) compactSize(freeMb) else "--",
                            style = MaterialTheme.typography.labelMedium)
                    }
                }
            }
        }
        item(key = "tabs") {
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.fillMaxWidth()) {
                listOf("西语推荐", "语音模型", "翻译包").forEachIndexed { index, text ->
                    FilterChip(
                        selected = tab == index,
                        onClick = { tab = index },
                        modifier = Modifier.weight(1f).testTag("model_tab_$index"),
                        label = { Text(text, maxLines = 1) },
                        shape = RoundedCornerShape(14.dp)
                    )
                }
            }
        }
        if (tab == 1) {
            item(key = "search") {
                OutlinedTextField(
                    value = search,
                    onValueChange = { search = it },
                    modifier = Modifier.fillMaxWidth().testTag("model_search"),
                    singleLine = true,
                    placeholder = { Text("搜索语种、模型名称…") },
                    shape = RoundedCornerShape(16.dp)
                )
            }
        }
        if (tab == 0 || tab == 1) {
            item(key = "speech_header") {
                Text(if (tab == 0) "课堂西语 · 推荐组合" else "全部语音模型（${speechModels.size}）",
                    style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.Bold)
                if (tab == 0) Text("Kroko 实时字幕＋Moonshine 句子复核，两者均需下载；Whisper 供单独对比。",
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            items(speechModels, key = { "speech_${it.id}" }) { model ->
                val isInstalled = model.id in readyIds
                val isDownloading = activeDownloadId == model.id
                CompactSpeechRow(
                    model = model,
                    installed = isInstalled,
                    active = isInstalled && model.id == selectedModel.id && model.mode == mode,
                    downloading = isDownloading,
                    downloadState = if (isDownloading) downloadState else null,
                    downloadBlocked = activeDownloadId != null && !isDownloading,
                    error = (downloadState as? ModelDownloadState.Error)?.errorMsg
                        ?.takeIf { model.id == lastDownloadId && !isDownloading },
                    onDownload = { viewModel.downloadAsrModel(model) },
                    onSelect = {
                        viewModel.selectAsrModel(model)
                        android.widget.Toast.makeText(context,
                            if (isCapturing) "下次录音将使用 ${model.chineseModelName()}" else "已选择 ${model.chineseModelName()}",
                            android.widget.Toast.LENGTH_SHORT).show()
                    },
                    onDelete = { viewModel.deleteAsrModel(model) }
                )
            }
        }
        if (tab == 0 || tab == 2) {
            item(key = "language_header") {
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                    Column(Modifier.weight(1f)) {
                        Text("翻译语言包", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.Bold)
                        Text("西语→中文需要西语、英语、中文；首次联网下载后可离线使用",
                            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    TextButton(onClick = { viewModel.downloadRequiredTranslationPacks() }, enabled = !downloadingRequired,
                        modifier = Modifier.testTag("download_required_translation")) {
                        Text(if (downloadingRequired) "正在准备" else "一键准备")
                    }
                }
            }
            items(visibleLanguages, key = { "language_${it.code}" }) { lang ->
                CompactLanguageRow(
                    lang = lang,
                    installed = lang.code in downloadedLanguages,
                    progress = downloadingPacks[lang.code],
                    onDownload = { viewModel.downloadSingleLanguagePack(lang.code) },
                    onDelete = { viewModel.deleteLanguageModel(lang.code) }
                )
            }
            if (tab == 2) {
                item(key = "language_more") {
                    OutlinedButton(onClick = { showMoreLanguages = !showMoreLanguages }, modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(16.dp)) {
                        Text(if (showMoreLanguages) "收起其他语言" else "展开其他语言（${allLanguages.size - pinnedLanguages.size}）")
                    }
                }
            }
        }
    }
}

@Composable
private fun CompactSpeechRow(
    model: AsrModelConfig, installed: Boolean, active: Boolean,
    downloading: Boolean, downloadState: ModelDownloadState?, downloadBlocked: Boolean,
    error: String?, onDownload: () -> Unit, onSelect: () -> Unit, onDelete: () -> Unit
) {
    var expanded by rememberSaveable(model.id) { mutableStateOf(false) }
    Surface(
        modifier = Modifier.fillMaxWidth().testTag("asr_card_${model.id}"),
        shape = TraliveRound,
        color = if (active) MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.38f)
            else MaterialTheme.colorScheme.surface,
        border = BorderStroke(1.dp, if (active) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outlineVariant)
    ) {
        Column(Modifier.padding(horizontal = 11.dp, vertical = 8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Surface(color = MaterialTheme.colorScheme.secondaryContainer, shape = RoundedCornerShape(10.dp)) {
                    Text(if (model.isMultilingual) "多语" else model.languageCode.uppercase(),
                        modifier = Modifier.padding(horizontal = 7.dp, vertical = 8.dp),
                        style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.Bold)
                }
                Spacer(Modifier.width(9.dp))
                Column(Modifier.weight(1f)) {
                    Text(model.chineseModelName(), style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text("${if (model.mode == RecognitionMode.SPEED) "实时" else "整句"} · " +
                        "${compactSize(model.totalSizeBytes / (1024L * 1024L))} 下载 · ${model.memoryMb}MB 内存",
                        style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                when {
                    downloading -> CircularProgressIndicator(Modifier.size(24.dp), strokeWidth = 2.dp)
                    active -> Text("使用中", color = MaterialTheme.colorScheme.primary, style = MaterialTheme.typography.labelSmall)
                    installed -> TextButton(onClick = onSelect, modifier = Modifier.testTag("select_asr_${model.id}")) { Text("使用") }
                    else -> Button(onClick = onDownload, enabled = !downloadBlocked, shape = RoundedCornerShape(12.dp),
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 0.dp),
                        modifier = Modifier.height(36.dp).testTag("download_asr_${model.id}")) { Text("下载") }
                }
                TextButton(onClick = { expanded = !expanded }, contentPadding = PaddingValues(horizontal = 2.dp)) {
                    Text(if (expanded) "收起" else "详情", style = MaterialTheme.typography.labelSmall)
                }
            }
            if (downloading && downloadState is ModelDownloadState.Downloading) {
                LinearProgressIndicator(progress = { downloadState.progress }, modifier = Modifier.fillMaxWidth().padding(top = 5.dp))
            } else if (downloading && downloadState is ModelDownloadState.Extracting) {
                LinearProgressIndicator(modifier = Modifier.fillMaxWidth().padding(top = 5.dp))
            }
            if (expanded || error != null) {
                if (expanded) {
                    Text(model.chineseModelDescription(), style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 5.dp))
                    Text("许可：${model.license}", style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                    if (installed) TextButton(onClick = onDelete, modifier = Modifier.testTag("delete_asr_${model.id}")) {
                        Icon(Icons.Default.DeleteOutline, null, Modifier.size(16.dp))
                        Spacer(Modifier.width(4.dp))
                        Text("删除此模型")
                    }
                }
                if (error != null) Text("下载失败：$error", style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.error)
            }
        }
    }
}

@Composable
private fun CompactLanguageRow(lang: SupportedLanguage, installed: Boolean, progress: Int?,
    onDownload: () -> Unit, onDelete: () -> Unit) {
    Surface(shape = RoundedCornerShape(16.dp), border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
        modifier = Modifier.fillMaxWidth().testTag("lang_pack_${lang.code}")) {
        Column(Modifier.padding(horizontal = 12.dp, vertical = 5.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.heightIn(min = 41.dp)) {
                Text(lang.flagEmoji, style = MaterialTheme.typography.titleSmall)
                Spacer(Modifier.width(9.dp))
                Text(lang.chineseUiName(), modifier = Modifier.weight(1f), fontWeight = FontWeight.Medium)
                when {
                    progress != null -> CircularProgressIndicator(Modifier.size(22.dp), strokeWidth = 2.dp)
                    installed -> {
                        Text("已安装", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.primary)
                        IconButton(onClick = onDelete, modifier = Modifier.testTag("delete_lang_${lang.code}")) {
                            Icon(Icons.Default.DeleteOutline, "删除${lang.chineseUiName()}", Modifier.size(18.dp))
                        }
                    }
                    else -> TextButton(onClick = onDownload, modifier = Modifier.testTag("download_lang_${lang.code}")) { Text("下载") }
                }
            }
            if (progress != null) LinearProgressIndicator(progress = { (progress / 100f).coerceIn(0f, 1f) },
                modifier = Modifier.fillMaxWidth().padding(bottom = 5.dp))
        }
    }
}

/** Kept as the settings screen's public latency selector API. */
@Composable
fun LatencyPreference(
    mode: RecognitionMode, modelName: String, isModelInstalled: Boolean,
    onSelect: (RecognitionMode) -> Unit, onOpenModels: (() -> Unit)? = null,
    modifier: Modifier = Modifier
) {
    Column(modifier.fillMaxWidth()) {
        Text("优先延迟模式", style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.Medium)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
            listOf(RecognitionMode.SPEED to "即时", RecognitionMode.ACCURACY to "整句（约1秒）")
                .forEach { (option, label) ->
                    FilterChip(selected = mode == option, onClick = { onSelect(option) },
                        label = { Text(label) }, modifier = Modifier.weight(1f)
                            .testTag("latency_${option.name.lowercase()}"))
                }
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(if (isModelInstalled) Icons.Default.CheckCircle else Icons.Default.CloudDownload,
                contentDescription = null, modifier = Modifier.size(16.dp),
                tint = if (isModelInstalled) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.error)
            Spacer(Modifier.width(6.dp))
            Text(if (isModelInstalled) "当前模型：$modelName" else "模型未安装：$modelName",
                modifier = Modifier.weight(1f), style = MaterialTheme.typography.bodySmall)
            if (!isModelInstalled && onOpenModels != null) TextButton(onClick = onOpenModels) { Text("去下载") }
        }
    }
}

private fun compactSize(mb: Long): String =
    if (mb >= 1024) String.format(java.util.Locale.US, "%.1fGB", mb / 1024f) else "${mb}MB"