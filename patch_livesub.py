#!/usr/bin/env python3
"""为 MIT 许可的 LiveSub v1.3.0 源码应用中文界面、全程录音与 ZIP 导出补丁。

用法: python3 patch_livesub.py /path/to/LiveSub-Offline-Translator
本脚本不执行下载，不需要开发者签名密钥；原仓库可通过 git clone 获取。
"""
from __future__ import annotations
import argparse
import shutil
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = "app/src/main/java/com/example"

# Only change UI-facing literal strings, not model keys, enum values, URLs or test tags.
# Literal matching (rather than broad word replacement) preserves program structure.
CN = {
  "LiveSub": "LiveSub 中文课堂版",
  "Live subtitles for any app": "安卓实时翻译字幕",
  "Speech models and language packs": "语音模型与翻译语言包",
  "How subtitles look and behave": "字幕显示与设置",
  "History": "课堂历史",
  "Translate": "实时翻译",
  "Models": "模型管理",
  "Settings": "设置",
  "Dismiss": "关闭",
  "Change": "更换",
  "Subtitles fall behind and some speech is skipped. Try a faster model ": "字幕有延迟，部分语音可能遗漏。请尝试更快的模型 ",
  "Speech is heard but can't be translated. Download the pack in Models.": "已识别语音但缺少翻译包，请在模型管理中下载。",
  "Get set up": "开始配置",
  "Download a speech model for the language you'll listen to. It runs on your phone.": "请先下载对应语言的语音模型，模型会在手机本地运行。",
  "Phone audio": "手机内部声音",
  "Microphone": "麦克风录音",
  "Listens to people talking around you": "聆听老师及周围人的讲话",
  "Listens to videos, games and other apps on this phone": "识别本机视频、游戏和其他应用的声音",
  "Subtitles": "实时字幕",
  "Translation": "中文翻译",
  "Copied": "已复制",
  "Now": "刚刚",
  "Listening…": "正在聆听…",
  "No subtitles yet": "暂时没有字幕",
  "ALL": "全部",
  " (not downloaded)": "（尚未下载）",
  "(Whisper Base, SenseVoice or Moonshine) or the Instant latency.": "可尝试 Whisper Base、SenseVoice、Moonshine 或即时模式。",
  "2 s": "2 秒",
  "4 s": "4 秒",
  "7 s": "7 秒",
  "Play a video or start talking. Subtitles appear here and over your other apps.": "播放视频或开始说话，字幕将显示在这里或其他应用上方。",
  "Press Start, then open any video or game. Tap a line later to copy it.": "点击开始后可打开视频或游戏，之后点按字幕即可复制。",
  "Listening": "正在识别",
  "Stop": "停止录音",
  "Start subtitles": "开始翻译并录音",
  "Hide floating subtitles": "隐藏悬浮字幕",
  "Show floating subtitles": "显示悬浮字幕",
  "Subtitles float over your other apps once you start": "开始后字幕会悬浮显示在其他应用上方",
  "Use the subtitles button to float them over other apps": "使用字幕按钮即可在其他应用上方显示",
  "Recognition": "语音识别",
  "Background noise removal": "背景降噪",
  "Cleans crowd, street and other background sound out of the audio before speech is recognized. ": "识别前去除人群、街道等背景噪声。",
  "Strong removes the most, but can blur soft words. Default: Normal": "强降噪可能让轻声单词不清晰，默认：普通",
  "Text size": "字幕字体大小",
  "Lines shown": "字幕行数",
  "You can also drag the corner of the floating subtitles: sideways for width, up or down for lines.": "也可拖动悬浮窗角落调整宽度和行数。",
  "Scroll-back limit": "回看条数",
  "Roll-up style: how many past subtitles you can scroll back to.": "滚动字幕最多可以回看多少条。",
  "Subtitle style": "字幕样式",
  "Roll-up: lines stack and roll up, scroll back to reread. Movie: whole cards that hold. Live: one line rewritten as words arrive.": "滚动：字幕逐行上移；卡片：整句保留；实时：随说话更新。",
  "Roll-up": "滚动",
  "Movie": "卡片",
  "Live": "实时",
  "Keep subtitles on screen": "字幕停留时间",
  "Until next": "直到下一句",
  "Background": "背景透明度",
  "Open subtitles when starting": "启动时打开悬浮字幕",
  "Show the floating subtitles over other apps as soon as you press Start": "点击开始后立即显示悬浮字幕。",
  "Show original speech": "显示西语原文",
  "Show what was said above the translation": "在中文译文上方显示原文。",
  "Reset to defaults": "恢复默认设置",
  "Developer settings": "高级设置",
  "Audio and recognition tuning. The defaults work for most audio.": "音频处理与识别调节，通常使用默认值即可。",
  "Back": "返回",
  "Changes apply the next time subtitles start.": "下次开始翻译时生效。",
  "Audio": "音频",
  "Boost quiet voices": "增强小声讲话",
  "Raises soft, breathy or husky speech to a normal level (up to +18 dB). Default: on": "增强轻声、气声讲话，最高 +18 dB，默认开启。",
  "Remove low rumble": "消除低频杂音",
  "Filters hum and deep bass below 80 Hz. Speech is not affected. Default: on": "过滤 80Hz 以下的嗡嗡声与低音，默认开启。",
  "Background noise gate": "背景噪声门限",
  "Turns down quiet sound between sentences. Can cut soft speakers. Default: off": "减少句子间的微弱杂音，可能误删轻声讲话，默认关闭。",
  "Off": "关闭",
  "Recognition and translation": "识别与翻译",
  "Pause that ends a sentence": "句子结束停顿",
  "Restart after no words": "无新词时重新识别",
  "Shortest sentence": "最短句子长度",
  "A pause only ends a sentence once it is at least this long, so short fragments are not translated on their own. Default: off": "只有达到最短长度的句子才按停顿结束，避免单独翻译过短片段。",
  "One-character lines": "单字字幕处理",
  "Join next": "合并下一句",
  "Drop": "丢弃",
  "Keep": "保留",
  "Translate whole sentences": "整句翻译",
  "Filter music and noise": "过滤音乐与噪声",
  "Longest sentence": "最长句子时长",
  "Auto-detect certainty": "自动检测语言置信度",
  "Recover from stalls": "识别中断自动恢复",
  "Restart recognition if audio flows but no new words appear for 8 s. Default: on": "持续有声音但 8 秒没有新词时自动恢复识别，默认开启。",
  "Save recognizer audio": "保存识别器调试音频",
  "Records up to 2 minutes of the audio the speech engine receives, for troubleshooting. Default: off": "额外保存最多 2 分钟调试录音，默认关闭；课堂录音由中文版单独保存。",
  "Subtitle rendering": "字幕显示",
  "Text shadow": "文字阴影",
  "Keeps text readable over bright video. Default: on": "提高浅色背景上的可读性，默认开启。",
  "Shadow softness": "阴影柔和度",
  "Reset developer settings": "重置高级设置",
  "Speech recognition": "语音识别模型",
  "The app transcribes with one model at a time: the one marked In use. ": "每次只使用一个模型，正在使用的模型会显示标记。",
  "Each latency keeps its own model. Downloading a model doesn't switch to it.": "不同延迟模式分别保存模型选择；下载后不会自动切换。",
  "Instant (live words)": "即时模式（逐词显示）",
  "About 1 second (whole phrases, most accurate)": "整句模式（较准确）",
  "Instant": "即时",
  "About 1 second": "整句（约1秒）",
  "Translation packs": "翻译语言包",
  "Google ML Kit, about 30 MB each. Download the language you listen to and the one you read.": "Google ML Kit 语言包，每种约 30MB；需要下载西语与中文语言包。",
  "Preferred latency": "优先延迟模式",
  "Words appear while they are spoken. Quickest, but mishears more.": "讲话时即显示词语，速度最快但误识别更多。",
  "Text appears sentence by sentence, usually within a few seconds, with punctuation and far fewer mistakes.": "按句显示文本，通常数秒后出现，标点较完整且错误更少。",
  "Checking free space…": "正在检查剩余空间…",
  "In use": "正在使用",
  "Punctuation": "标点符号",
  "Unpacking…": "正在解压…",
  "Installed": "已安装",
  "Use this model": "使用这个模型",
  "Another download is running": "已有下载任务进行中",
  "Download": "下载",
  "Clear": "清空",
  "No saved transcripts yet": "还没有保存的字幕",
  "Start audio capture to record live translations": "开始课堂翻译后将自动保存双语文字及录音",
  "Transcript": "文字记录",
  "Copy": "复制",
  "Delete": "删除",
  "Spoken language": "讲话语言",
  "Subtitles in": "翻译成",
  "Select Source": "选择讲话语言",
  "Select Target": "选择翻译语言",
  "Swap Languages": "交换语言",
  "Double-tap to hide controls": "双击隐藏控件",
  "Double-tap to show controls": "双击显示控件",
  "Resize: drag sideways for width, up or down for lines": "拖动调整宽度和行数",
  "Not listening": "尚未开始识别",
  "Paused": "已暂停",
  "Unlock position": "解锁位置",
  "Lock position": "锁定位置",
  "Resume": "继续",
  "Pause": "暂停",
  "Subtitle settings": "字幕设置",
  "Stop and close": "停止并关闭",
  "Press Start in LiveSub": "请在主界面点击开始",
  "Subtitles will stream": "字幕将实时显示",
  "Translation will appear": "此处显示中文翻译",
  "Waiting": "等待语音",
  "Lines": "字幕行数",
  "Scroll back": "回看",
  "Style": "样式",
  "Always": "始终显示",
  "Original speech": "原文",
  "Theme": "主题",
  "Tip: double-tap the subtitles to hide the controls. Drag the corner to resize.": "提示：双击字幕隐藏控件；拖动角落调整大小。",
  "Back to live subtitles": "返回实时字幕",
  "Waiting for live speech...": "等待西班牙语语音…",
  "Subtitles will stream here...": "字幕将在这里显示…",
  "Cinema Dark": "影院深色",
  "OLED Black": "纯黑",
  "Frost Clean": "清爽磨砂",
  "Neon Cyber": "霓虹",
  "Anime Amber": "琥珀",
  "Audio capture permission was denied or cancelled.": "音频采集权限被拒绝或取消。",
  "Audio recording permission is required to capture sound.": "需要麦克风权限才能识别和录音。",
  "Permission denied: Audio Recording": "未获得麦克风权限",
  "Floating subtitles on": "悬浮字幕已开启",
  "Floating window overlay permission was not granted.": "未获得悬浮窗权限。",
  "Allow 'Display over other apps' so subtitles can float over videos and games.": "请允许‘显示在其他应用上层’，才能展示悬浮字幕。",
  "MediaProjection service unavailable on this device.": "此设备无法使用系统音频采集服务。",
  "and 15 more": "等其他15种",
  "99 languages": "99种语言",
  "more": "更多",
  "languages": "语言",
}

# Strings that are display-only but include Kotlin interpolation; preserve expressions.
INTERPOLATED = {
  '"Transcript History (${transcripts.size})"': '"课堂历史（最近 ${transcripts.size} 条）"',
  '"${model.name} · ${latencyLabel(model.mode)} will be used the next time you press Start"': '"下次开始时将使用 ${model.name} · ${latencyLabel(model.mode)}"',
  '"${model.chineseModelName()} · ${latencyLabel(model.mode)} will be used the next time you press Start"': '"下次开始时将使用 ${model.chineseModelName()} · ${latencyLabel(model.mode)}"',
  '"Model: $modelName"': '"模型：$modelName"',
  '"Speech model · $latency"': '"语音识别模型 · $latency"',
  '"$modelName is too slow for this phone"': '"$modelName 在此手机上运行过慢"',
  '"Model: $modelName (not downloaded)"': '"模型：$modelName（尚未下载）"',
  '"${formatMb(freeMb)} free on this device"': '"设备可用空间：${formatMb(freeMb)}"',
  '"~${model.memoryMb} MB memory"': '"约 ${model.memoryMb} MB 内存"',
  '"Detected: $detectedLanguageHint"': '"识别到：$detectedLanguageHint"',
  '"Using one of these also switches Preferred latency to ${latencyLabel(groupMode)}."': '"选择这些模型后会切换到 ${latencyLabel(groupMode)} 模式。"',
  '"Now transcribing with ${model.name} · ${latencyLabel(model.mode)}"': '"正在使用：${model.name} · ${latencyLabel(model.mode)}"',
  '"Now transcribing with ${model.chineseModelName()} · ${latencyLabel(model.mode)}"': '"正在使用：${model.chineseModelName()} · ${latencyLabel(model.mode)}"',
  '"Installed · transcribing with this model"': '"已安装 · 当前识别模型"',
  '"Use this model (switches to $switchesLatencyTo)"': '"使用此模型（切换至 $switchesLatencyTo）"',
  '"Kept for $pickedForOtherLatency"': '"其他模式备用：$pickedForOtherLatency"',
  '"Delete ${model.name} model"': '"删除 ${model.name} 模型"',
  '"Delete ${model.chineseModelName()} model"': '"删除 ${model.chineseModelName()} 模型"',
  '"Delete ${language.displayName} pack"': '"删除 ${language.displayName} 语言包"',
  '"Delete ${language.chineseUiName()} pack"': '"删除 ${language.chineseUiName()} 语言包"',
  '"Download ${formatMb(model.totalSizeBytes / (1024L * 1024L))}"': '"下载 ${formatMb(model.totalSizeBytes / (1024L * 1024L))}"',
  '"Longer keeps sentences together; shorter shows translations sooner. Default: ${format1(defaults.silenceEndpointDelay)} s"': '"停顿越长，句子越完整；停顿越短，翻译越快。默认：${format1(defaults.silenceEndpointDelay)} 秒"',
  '"Non-stop speech is split after this long. Default: ${defaults.maxUtteranceWindow.toInt()} s"': '"连续讲话达到这个时长后会切句。默认：${defaults.maxUtteranceWindow.toInt()} 秒"',
  '"How sure language detection must be before switching language. Default: ${(defaults.languageIdConfidence * 100).toInt()}%"': '"检测语言需要达到的置信度，默认：${(defaults.languageIdConfidence * 100).toInt()}%"',
}

UI_FILES = [
  "ui/MainScreen.kt", "ui/SettingsScreen.kt", "ui/ModelManagementScreen.kt",
  "ui/ModelHelp.kt", "ui/components/HistoryBottomSheet.kt",
  "ui/components/LanguageSelectorRow.kt", "ui/components/SubtitleOverlay.kt",
  "overlay/FloatingSubtitleService.kt", "overlay/OverlayConfig.kt", "MainActivity.kt",
]


def edit_file(file: Path, old: str, new: str, *, expected: int | None = 1):
    content = file.read_text(encoding="utf-8")
    found = content.count(old)
    if expected is not None and found != expected:
        raise RuntimeError(f"补丁匹配失败: {file.name} {old[:80]!r} 实际 {found} 次，期望 {expected} 次。请确保使用 v1.3.0。")
    file.write_text(content.replace(old, new), encoding="utf-8")


def patch_project(path: Path):
    path = path.resolve()
    manifest = path / "app/src/main/AndroidManifest.xml"
    if not manifest.exists():
        raise RuntimeError(f"没有找到 AndroidManifest.xml：{path}")
    service = path / SRC / "service/AudioCaptureService.kt"
    dao = path / SRC / "data/TranscriptDao.kt"
    sheet = path / SRC / "ui/components/HistoryBottomSheet.kt"
    loc = path / SRC / "translate/LocalTranslatorEngine.kt"
    gradle = path / "app/build.gradle.kts"
    if "versionName = \"1.3.0\"" not in gradle.read_text(encoding="utf-8"):
        raise RuntimeError("当前不是 LiveSub v1.3.0；停止以防损坏其他版本的源码。")

    # A completely separate app ID so debug signature cannot conflict with the user's installed LiveSub.
    edit_file(gradle, 'applicationId = "io.github.rdilipkumar.livesub"', 'applicationId = "app.livesub.cn"')
    edit_file(gradle, 'versionName = "1.3.0"', 'versionName = "1.3.0-cn1"')
    edit_file(gradle, 'versionCode = 5', 'versionCode = 10005')

    edit_file(dao,
              '    @Query("DELETE FROM transcripts")\n    suspend fun clearAll()',
              '    @Query("SELECT * FROM transcripts ORDER BY timestamp ASC")\n'
              '    suspend fun getAllForExport(): List<TranscriptEntity>\n\n'
              '    @Query("DELETE FROM transcripts")\n    suspend fun clearAll()')

    edit_file(service,
              '                    record.startRecording()\n',
              '                    com.example.lecture.LectureArchive.start(this@AudioCaptureService)\n'
              '                    record.startRecording()\n')
    edit_file(service,
              '                            if (floatSamples.isEmpty()) continue\n',
              '                            if (floatSamples.isEmpty()) continue\n'
              '                            com.example.lecture.LectureArchive.append(floatSamples)\n')
    edit_file(service,
              '                    try { debugRecorder?.close() } catch (_: Exception) {}\n',
              '                    try { debugRecorder?.close() } catch (_: Exception) {}\n'
              '                    com.example.lecture.LectureArchive.stop()\n')

    # Storage Access Framework: no broad storage permission required, user chooses the destination.
    s = sheet.read_text(encoding="utf-8")
    assert 'val context = LocalContext.current' in s
    s = s.replace('import androidx.compose.runtime.Composable\n',
       'import androidx.compose.runtime.Composable\n'
       'import androidx.compose.runtime.rememberCoroutineScope\n'
       'import androidx.activity.compose.rememberLauncherForActivityResult\n'
       'import androidx.activity.result.contract.ActivityResultContracts\n'
       'import android.widget.Toast\n'
       'import com.example.lecture.LectureArchive\n'
       'import kotlinx.coroutines.Dispatchers\n'
       'import kotlinx.coroutines.launch\n'
       'import kotlinx.coroutines.withContext\n',1)
    marker = '    val context = LocalContext.current\n'
    insert = '''    val exportScope = rememberCoroutineScope()
    val exportLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.CreateDocument("application/zip")
    ) { uri ->
        if (uri != null) exportScope.launch {
            try {
                val count = withContext(Dispatchers.IO) { LectureArchive.exportAll(context, uri) }
                Toast.makeText(context, "已导出所有课堂录音和 $count 条双语记录", Toast.LENGTH_LONG).show()
            } catch (e: Exception) {
                Toast.makeText(context, "导出失败：${e.message}", Toast.LENGTH_LONG).show()
            }
        }
    }
'''
    s = s.replace(marker, marker+insert,1)
    marker2='            HorizontalDivider()\n'
    block = '''            Spacer(modifier = Modifier.height(8.dp))
            OutlinedButton(
                onClick = { exportLauncher.launch("LiveSub_课堂记录_${System.currentTimeMillis()}.zip") },
                modifier = Modifier.fillMaxWidth().testTag("export_all_lectures_button")
            ) {
                Text("导出全部课堂录音＋西语原文＋中文译文（ZIP）")
            }
            Text(
                "结束录音后导出。包含全部历史文字，不受列表500条限制。",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Spacer(modifier = Modifier.height(8.dp))
'''
    assert marker2 in s
    s=s.replace(marker2,marker2+block,1)
    sheet.write_text(s, encoding="utf-8")

    # Default speaking/target languages on first launch: Spanish -> Simplified Chinese.
    edit_file(loc, 'MutableStateFlow(availableLanguages[0]) // Auto-Detect by default',
                   'MutableStateFlow(availableLanguages.first { it.code == "es" }) // Spanish classroom default')
    edit_file(loc, 'targetAvailableLanguages.first { it.code == TranslateLanguage.ENGLISH }',
                   'targetAvailableLanguages.first { it.code == TranslateLanguage.CHINESE }')

    labels=path / SRC / "ui/ChineseLabels.kt"
    labels.write_text('''package com.example.ui

import com.example.asr.AsrModelConfig
import com.example.translate.SupportedLanguage
import java.util.Locale

/** Labels only: do NOT change language codes or matching logic in LocalTranslatorEngine. */
fun SupportedLanguage.chineseUiName(): String =
    if (isAutoDetect) "自动检测"
    else Locale.forLanguageTag(code).getDisplayLanguage(Locale.SIMPLIFIED_CHINESE)
        .ifBlank { displayName }

fun String.chineseLanguageWord(): String = when (this) {
    "Spanish" -> "西班牙语"
    "Chinese" -> "中文"
    "English" -> "英语"
    "French" -> "法语"
    "German" -> "德语"
    "Japanese" -> "日语"
    "Russian" -> "俄语"
    "Korean" -> "韩语"
    "Cantonese" -> "粤语"
    "Bengali" -> "孟加拉语"
    "Italian" -> "意大利语"
    "Portuguese" -> "葡萄牙语"
    "Arabic" -> "阿拉伯语"
    "Thai" -> "泰语"
    "Vietnamese" -> "越南语"
    "Indonesian" -> "印尼语"
    "Hindi" -> "印地语"
    "Tamil" -> "泰米尔语"
    "Turkish" -> "土耳其语"
    "Dutch" -> "荷兰语"
    "Ukrainian" -> "乌克兰语"
    "Polish" -> "波兰语"
    "99 languages" -> "99种语言"
    "and 15 more" -> "等其他15种语言"
    else -> this
}

fun AsrModelConfig.chineseModelName(): String = when (name) {
    "Spanish" -> "西班牙语实时模型"
    "English" -> "英语实时模型"
    "Chinese" -> "中文实时模型"
    "French" -> "法语实时模型"
    "German" -> "德语实时模型"
    "Japanese" -> "日语实时模型"
    "Korean" -> "韩语实时模型"
    "Russian" -> "俄语实时模型"
    "Bengali" -> "孟加拉语实时模型"
    "Multilingual" -> "多语言实时模型"
    else -> name.replace("(Spanish)", "（西班牙语）")
        .replace("(Russian)", "（俄语）")
        .replace("(European)", "（欧洲语言）")
}

fun AsrModelConfig.chineseModelDescription(): String = when {
    name == "Spanish" -> "Kroko 西班牙语流式模型，支持自动标点和大小写。"
    name == "English" || name == "French" || name == "German" -> "Kroko 流式识别模型，支持自动标点和大小写。"
    name == "Multilingual" -> "支持8种语言、自动判断语言的流式语音识别模型。"
    name == "Chinese" -> "X-ASR 中英混合识别模型，支持自动标点。"
    name == "Korean" -> "基于韩语日常对话训练的识别模型。"
    name == "Russian" || name == "Bengali" -> "Vosk 流式语音识别模型。"
    name.startsWith("SenseVoice") -> "阿里巴巴 SenseVoice，擅长日韩中英等语言，能过滤音乐和笑声。"
    name.startsWith("Parakeet") -> "NVIDIA 欧洲多语言准确识别模型，文件较大，适合性能较强的手机。"
    name.startsWith("GigaAM") -> "GigaAM 俄语高准确度识别模型。"
    name == "Whisper Base" -> "Whisper 基础模型，覆盖多语言，能自动添加标点。"
    name == "Whisper Small" -> "Whisper 小模型，较准确但更慢；实时字幕可能有延迟。"
    name.startsWith("Moonshine") -> "Moonshine 轻量快速整句识别模型，支持标点。"
    else -> description
}
''',encoding="utf-8")

    langui=path / SRC / "ui/components/LanguageSelectorRow.kt"
    s=langui.read_text(encoding="utf-8")
    s=s.replace('import com.example.translate.SupportedLanguage',
                'import com.example.translate.SupportedLanguage\nimport com.example.ui.chineseUiName')
    s=s.replace('sourceLang.displayName', 'sourceLang.chineseUiName()')
    s=s.replace('targetLang.displayName', 'targetLang.chineseUiName()')
    s=s.replace('lang.displayName', 'lang.chineseUiName()')
    langui.write_text(s,encoding="utf-8")
    modelui=path / SRC / "ui/ModelManagementScreen.kt"
    s=modelui.read_text(encoding="utf-8")
    s=s.replace('language.displayName', 'language.chineseUiName()')
    s=s.replace('model.languages.joinToString(" · ")', 'model.languages.joinToString(" · ") { it.chineseLanguageWord() }')
    s=s.replace('model.description', 'model.chineseModelDescription()')
    s=s.replace('model.name', 'model.chineseModelName()')
    modelui.write_text(s,encoding="utf-8")

    # Translate directly visible page literals while leaving internals, keys and file paths alone.
    for relative in UI_FILES:
        f=path / SRC / relative
        s=f.read_text(encoding="utf-8")
        for old,new in INTERPOLATED.items():
            s=s.replace(old,new)
        for en,zh in CN.items():
            s=s.replace('"'+en+'"','"'+zh+'"')
        f.write_text(s,encoding="utf-8")

    # The model-help text is computed at runtime, so translate the display function
    # without touching the model language-matching logic above it.
    helpfile = path / SRC / 'ui/ModelHelp.kt'
    helptext = helpfile.read_text(encoding='utf-8')
    helptext = helptext.replace('RecognitionMode.SPEED -> "Instant"', 'RecognitionMode.SPEED -> "即时模式"')
    helptext = helptext.replace('RecognitionMode.ACCURACY -> "About 1 second"', 'RecognitionMode.ACCURACY -> "整句模式"')
    start_marker = '/** One line explaining what the spoken-language choice does with [model]. */'
    assert start_marker in helptext
    helptext = helptext[:helptext.index(start_marker)] + """/** 当前模型对所选语言的帮助提示，仅改变显示文案。 */
fun languageHelp(source: SupportedLanguage, model: AsrModelConfig): LanguageHelp {
    val name = model.chineseModelName()
    if (source.isAutoDetect) {
        return if (!model.isMultilingual) {
            LanguageHelp("$name 仅支持：${model.languages.joinToString("、") { it.chineseLanguageWord() }}。", isWarning = false)
        } else {
            LanguageHelp("$name 能自动检测语言；如有混淆，请手动选择讲话语言。", isWarning = false)
        }
    }
    val language = source.chineseUiName()
    return when {
        model.understands(source.code) == false ->
            LanguageHelp("$name 无法识别$language，请到模型管理选择对应模型。", isWarning = true)
        model.canLockTo(source.code) ->
            LanguageHelp("$name 已设为只识别$language，可减少语言混淆。", isWarning = false)
        model.isMultilingual ->
            LanguageHelp("翻译语言为$language；当前多语言模型仍可能误判所说语言。", isWarning = false)
        else -> LanguageHelp("$name 适合识别$language。", isWarning = false)
    }
}
"""
    helpfile.write_text(helptext, encoding='utf-8')

    # All locale selections show Chinese including when the device's language is Spanish.
    strings = path / 'app/src/main/res/values/strings.xml'
    s=strings.read_text(encoding='utf-8')
    res={
      'LiveAudio Translate':'LiveSub 中文课堂版',
      'Live Audio Capture Active':'正在翻译并录音',
      'Capturing and translating device internal audio':'正在采集音频并翻译为中文',
      'Stop':'停止',
      'Audio Capture Service':'录音与翻译服务',
      'Notifications for ongoing internal audio capture':'持续音频采集通知',
      'Audio Translation Alerts':'翻译通知',
      'Alerts for translation and capture errors':'音频识别与翻译错误通知',
      'Live Subtitles':'实时翻译字幕',
    }
    for en,zh in res.items():
        s=s.replace('>'+en+'</string>','>'+zh+'</string>')
    strings.write_text(s,encoding='utf-8')

    # Large, private classroom recordings must not be uploaded to Android cloud backups.
    for resfile in ('backup_rules.xml', 'data_extraction_rules.xml'):
        backup = path / 'app/src/main/res/xml' / resfile
        b = backup.read_text(encoding='utf-8')
        assert '<exclude domain="file" path="debug" />' in b
        b = b.replace('<exclude domain="file" path="debug" />',
                      '<exclude domain="file" path="debug" />\n        <exclude domain="file" path="lectures" />')
        backup.write_text(b, encoding='utf-8')

    target=path / SRC / 'lecture/LectureArchive.kt'
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT/'src/com/example/lecture/LectureArchive.kt',target)
    (path/'CHINESE_BUILD_NOTES.md').write_text('''# LiveSub 中文课堂版（基于 LiveSub v1.3.0）

- 修改 UI：中文文字、默认西语→中文；翻译、识别模型仍由原项目驱动。
- 新增每次开始至停止的 16kHz 单声道 WAV 自动录音，最多连续六小时。
- 历史界面新增 ZIP 一键导出；含所有会话录音、全量 TXT/CSV 双语记录。
- 为避免安装签名冲突，包名改为 `app.livesub.cn`，与原版并存；模型须重新下载。
- 完整版权与第三方许可仍见 `LICENSE`、`README.md`。
''',encoding='utf-8')
    print('完成补丁：',path)


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('source_dir',help='已克隆的 LiveSub v1.3.0 源代码目录')
    args=parser.parse_args()
    patch_project(Path(args.source_dir))