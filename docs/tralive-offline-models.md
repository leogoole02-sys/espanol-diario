# Tralive 离线翻译与模型复用方案

## 组件和接入顺序

| 组件 | 用途 | 实现与交付范围 |
| --- | --- | --- |
| MADLAD-400 3B int4 | 西语到中文的离线文字翻译 | 优先接入 RTranslator 的量化 ONNX 布局、SentencePiece 与自回归 KV cache。首次运行执行固定西中样例，保留 ML Kit 回退。以小米 17 上的延迟和内存决定是否用于实时课堂。 |
| HY-MT 1.5 1.8B int8 | 另一套离线文字翻译后端 | 仅在拥有适用于实际使用地和分发方式的授权后启用对应资产。腾讯公开许可的适用地域排除欧盟，西班牙构建的模型目录不提供下载或执行入口。 |
| Tatoeba | 平行句检索 | 从磁盘以只读索引按需查询西中句对。精确命中或经验证的近似结果才能作为建议，保留来源、句子 ID、署名、许可证，以西中子集控制体积。 |
| 翻译词典 | 课堂词汇和固定译法 | 支持用户导入 UTF-8 TSV 术语表，以词边界和最长匹配限制命中。保留西语原文，按需查询磁盘索引。接入第三方词典包前核验各来源许可和署名。 |

原始资产来自 [OnnxModelsEnhancer v1.0.0-beta](https://github.com/niedev/OnnxModelsEnhancer/releases/tag/v1.0.0-beta)。下列散列为 GitHub 发布资产记录，应在支持下载后用于校验完整 ZIP。转换后的子集和解包后的模型文件需要各自的清单。

| 发布资产 | 字节数 | SHA-256 |
| --- | ---: | --- |
| Madlad.zip | 1482639037 | ec3183e6106182938fe095d8e48057e2412ded278b560c2dc818c72cfedd682d |
| HY-MT.zip | 1926506894 | 15d5dd9b0634fa0daac27fd50a06ec46c940eaadac2409d51361d3aa0ce3aff8 |
| Tatoeba.zip | 625386360 | 6bb6f6054ee4870c8f6bc9de43fedfe7b62a7e368c50dc765f0a7a28512f9dd5 |
| TranslationDictionaries.zip | 113506724 | 250d00e1ae22a6b1e7ea999a5b1dc3746d37e0ef1eba6b884895dc5e7b458477 |

## 一次下载后复用

语音模型备份使用模型中心的系统文件选择器。导出的 ZIP 仅含本地 Sherpa 语音模型及其 VAD、降噪资源。恢复时验证 SHA-256，并为尚未安装的模型创建目录。已存在的模型、录音、ML Kit 语言包及 Moonshine SDK 的独立流式缓存均由原各自路径管理。

- 同包升级固定应用 ID 和签名证书，用递增版本号更新。模型安装在内部 files 目录；安装索引落盘并与课堂数据库独立。启动仅校验目录与清单，发现兼容的本地版本即复用。CI 当前的临时 debug 签名不能保证覆盖已经装好的测试包。
- 从模型中心允许用户用系统文件选择器授权共享目录，例如 Documents/Tralive/Models。首次下载可在该目录保留校验过的模型包，用户可以移除该副本。换包、卸载重装或换手机后，重新授权同一目录并离线导入。Android 原生推理需要普通文件路径时，将资产流式复制到内部安装目录，预检共享副本、解包和临时文件占用。不同包不能直接复用另一个包的私有文件；跨包复用要求用户在旧版导出模型或已经有共享副本。记录与模型分别导出。
- 保存模型 ID、格式版本、所需运行时版本、来源、大小及 SHA-256。持久化部分下载和 ETag，续传必须验证 HTTP 206、Content-Range 及资源版本，服务端变化时重启该文件。下载校验结束后在临时目录解包，拒绝越界路径和超额解包。完成后提交安装记录；断网、取消、空间不足和校验失败时保留上一可用版本。
- 关闭翻译引擎只释放运行会话与内存，不影响模型缓存和课堂记录。删除按钮区分已安装副本与共享备份。

## 课堂内存和工作调度

1. 每次只保留一个实时 ASR 和一个选定的翻译引擎。开始录音后尽快运行 ASR，翻译在后台按需加载。翻译模型切换先停止旧输入并关闭旧会话，再启用新会话。内存偏紧时先释放翻译推理资源并回退，原始录音和西语字幕持续运行。
2. 对确认字幕设置有界队列，同一语句 ID 的旧修订可合并，确认西语原文持久化后可延后补译。Tatoeba 和词典以只读 SQLite 索引按需查，限制缓存，保留来源，禁止整库装入内存。课堂过程中默认不加载 Whisper Small，课后或用户主动复核时再启用。
3. 记录 PSS、native heap、可用内存、系统内存压力、热状态、队列延迟与丢块。模型发布前测冷启动和首句延迟、20–30 分钟同音频对比及四小时锁屏录音，包含暂停继续、剩余空间、ZIP 导出和同证书覆盖升级。另测飞行模式从共享目录恢复模型。

## 资料

- [RTranslator 3.0 模型与词典设计](https://github.com/niedev/RTranslator/discussions/201)
- [MADLAD-400 3B 官方模型卡](https://huggingface.co/google/madlad400-3b-mt)
- [腾讯 HY-MT 1.5 许可](https://huggingface.co/tencent/HY-MT1.5-1.8B/blob/main/License.txt)
- [Tatoeba 语料使用与署名](https://en.wiki.tatoeba.org/articles/show/using-the-tatoeba-corpus)
- [Android 共享目录访问](https://developer.android.com/training/data-storage/shared/documents-files)
- [Android 应用专属存储](https://developer.android.com/training/data-storage/app-specific)

## 西中词典与 Tatoeba 本地索引

翻译包页可从同一个共享文件导入两类 UTF-8 TSV。词典每行是西语、制表符、中文。Tatoeba 每行是西语、中文、西语句子 ID、中文句子 ID，列之间用制表符分隔。开头为 # 的行可用于记录来源。导入后，中间草稿沿用实时翻译，确认后的西语文本先作精确匹配。有多种译法的词句回退到原翻译引擎。当前支持自己维护的西中词典及下述带署名的句对索引。

从 [Tatoeba 下载页](https://tatoeba.org/en/downloads)取得 Detailed Sentences 和 Links 后生成西中子集。TSV 附有 CC BY 2.0 FR 许可、句子链接及贡献者署名，保留 TSV 在手机的 Documents 目录。重新安装或换包后，通过同一文件离线导入。

```sh
python3 scripts/build_tralive_tatoeba.py --sentences sentences_detailed.tar.bz2 --links links.tar.bz2 --output tatoeba-es-zh.tsv
```

## Android MADLAD 实验版

v3.2.4 修复包使用独立包名 app.tralive.madlad.repair，可以保留已经安装的 Tralive 及课堂记录。模型中心的翻译包页下载并导入 Madlad.zip。原始压缩包可留在共享目录，后续换包可继续使用该下载文件。导入会核验发布资产的 SHA-256，并在安装阶段解包本版本的四个图。关闭 MADLAD 会释放会话，模型仍保存在手机上。

实验版在西语确认字幕上运行 MADLAD，已有词句精确匹配优先，其他语言和草稿使用现有翻译流程。MADLAD 默认关闭，首次加载检查系统可用内存并预留约 3 GiB。此值来自云端 CPU 验证的约 2.3 GiB 进程峰值，真机测量后再校准。MADLAD 使用官方 ONNX Runtime 1.30.0。Sherpa 和 Moonshine 保留各自发行包的原生运行库，通过不同的 ELF SONAME 解析各自的依赖。安装测试在同一进程检查两个 ASR SDK、ONNX Java 接口和分词器的初始化。大模型权重独立下载。

MADLAD 使用 RTranslator 同类型的 SentencePiece 分词。APK 用当前 Android NDK 编译静态链接的 JNI 包装库并设置 16 KiB ELF 对齐。新导入优先使用模型包自带的 spiece.model，保留旧版已导入的 ONNX 权重时使用 APK 内的小型兼容分词文件。

MADLAD 的句末标记由实际 SentencePiece 模型提供。本版本固定资产的标记是 2。Android 安装测试用完整模型检查断网翻译，另验证关闭翻译后本地权重可继续使用。
