# LiveSub 中文课堂版 v1.3.0-cn1

基于作者 [R-Dilipkumar 的 LiveSub v1.3.0](https://github.com/R-Dilipkumar/LiveSub-Offline-Translator/releases/tag/v1.3.0)，原项目使用 MIT 许可。此工程是**中文化与课堂完整导出补丁包**，当前不是已经编译好的 APK。本压缩包包含中文化补丁、完整新增的 Kotlin 功能代码和 GitHub Actions 构建流程；编译时会获取原作者的完整开源代码并应用补丁。请保留原项目 `LICENSE`。

## 已实现的代码改动

- 主要页面、底部导航、模型管理、设置、历史、悬浮字幕控件翻译成简体中文，默认源语言为西班牙语、目标语言为中文。
- 点击“开始翻译并录音”时开始新的课堂会话，并将采集的 16kHz 单声道声音写入本地 WAV；停止时完成 WAV 文件头。
- 每个课堂会话分别保存；课堂录音目录不参与 Android 云备份；**最多连续录音 6 小时**（超过时 WAV 到 6 小时截断，识别和翻译继续运行）。
- 历史页增加“导出全部课堂录音＋西语原文＋中文译文（ZIP）”。导出文件内包含 `全部双语文字.txt`、`全部双语文字.csv` 及每次课堂对应的 `WAV`、单次课堂 TXT/CSV。
- DAO 新增不限制条数的数据库导出查询；**不会只导出 UI 中最近 500 条**。
- 新独立安装包名 `app.livesub.cn`，与原版并存，避免签名冲突。不读取原版历史、模型，需要重新下载。

## 最容易获得 APK 的方法：GitHub Actions

1. 用自己的 GitHub 账号创建**新的空仓库**，例如 `livesub-cn-build`。
2. 把本包解压后的**所有文件和 `.github/workflows/build-apk.yml`** 上传到仓库（务必保留 `.github` 隐藏文件夹）。
3. 在仓库的 **Actions** → **编译 LiveSub 中文课堂版 APK** → **Run workflow** 运行。
4. 在该次运行底部 **Artifacts** 下载两个文件：`LiveSub-CN-full-source`（补丁已应用的**完整上游+修改后源码**）和 `LiveSub-CN-v1.3.0-apk`（编译成功后的 APK）。后者解压得到 `app-debug.apk`，可在安卓手机上安装。
5. 后续需要在手机上升级同一 App 时，请固定签名密钥。默认 GitHub Actions 的 debug 签名可能每次不同，不能保证升级覆盖；卸载重装会清除应用内部的历史、模型与录音，先导出备份。

> 尚未在本执行环境中编译 APK，也未在实体手机中测试。GitHub Actions 构建结果才是是否通过编译的最终判据。此环境没有 Android SDK 且无法直接从 GitHub 下载构建依赖。

## 本地 Android Studio 构建

需要可联网电脑、JDK 21、Android SDK 平台 **36.1** 和构建工具 **36.1.0**（按原仓库要求）。

```bash
bash build_local.sh
```

或者：

```bash
git clone --depth 1 --branch v1.3.0 https://github.com/R-Dilipkumar/LiveSub-Offline-Translator.git upstream
python3 patch_livesub.py upstream
cd upstream
./gradlew :app:assembleDebug
```

编译输出 `upstream/app/build/outputs/apk/debug/app-debug.apk`。`patch_livesub.py` 是一次性补丁，不要在同一份已打补丁的目录上重复运行。

## 首次使用

1. 安装此中文版本，允许麦克风、通知与悬浮字幕权限。
2. 进入“模型管理”，下载 **Spanish** 语音模型、西语和中文翻译包。
3. 回到实时翻译，确保“讲话语言：西班牙语”“翻译成：中文”。
4. 课堂中选择**麦克风录音**并点击**开始翻译并录音**。
5. 课程结束点击**停止录音**，待最终识别结果保存完成，再进入右上角“课堂历史”，点击**导出全部课堂录音＋西语原文＋中文译文（ZIP）**，选择手机存储位置。
6. 可用 ZIP 中的 WAV 播放原声，TXT/CSV 查看双语文字；CSV 可以用 Excel 打开。

## 已知限制

- 实际录音时长仍受到安卓省电策略、存储空间和应用稳定性影响；首次正式上课前务必测试 20 分钟以上并检查导出文件。
- 录音使用 16kHz 单声道，旨在保存可听清的课堂讲话，不是无损高保真录音；一个小时约 115 MB。
- 有些设备长期锁屏会停止前台服务，建议将此应用的电池策略改为“不限制”。
- Room 历史暂时仍在原页面显示最近 500 条，但 ZIP 会导出数据库全部记录。清空历史会删掉文字库中的记录，不会删除之前保存的 WAV。
- 正在录音时无法可靠导出尚未关闭的 WAV，需先停止后导出。
- 部分动态异常消息、英文模型名称可能仍会显示英文。中文化优先覆盖主要操作页面；还需在实际手机检查长文本溢出与动态消息。
- 根据授课场所及当地法规，录制课堂时应征得相应同意，谨慎分享包含其他人声音的文件。

## 文件说明

- `patch_livesub.py`：对 v1.3.0 的原始源代码进行 UI 修改和功能接线。
- `src/com/example/lecture/LectureArchive.kt`：完整的录音会话管理和 ZIP/TXT/CSV 导出实现。
- `.github/workflows/build-apk.yml`：在 GitHub 服务器自动获取上游源码并编译 APK。
- `build_local.sh`：联网电脑本地构建入口。

原作者及第三方模型、ML Kit 的许可证及使用条款以原仓库为准。此补丁不包含或重新分发任何语音模型。