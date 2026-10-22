# 西语每日练习 · Español diario

面向中文使用者的个人西班牙语复习网站，重点练习动词变位、语法语境和中译西，并提供中文错因解析。

在线版本：https://espanol-diario-wang.quick-owl-2102.chatgpt.site/

在线版本使用私人访问权限，需登录获授权的 ChatGPT 账号。

## 已实现的功能

- 动态变位训练：基于 conjugate-esp 2.3.6，包含 14,456 个动词条目和 23 类形式；覆盖陈述式、虚拟式、条件式、肯定／否定命令式及非人称形式。
- 语境填空与中译西：根据动词、人称和语境生成组合题，保留多种合法参考答案。
- 严格判分：检查重音、自复代词、人称、词干、分词和部分时态混淆，并给出中文解释。
- 自适应训练：记录各时态、人称、动词类型的表现，为薄弱项增加训练；区分辨认练习、独立填写和语境迁移。
- 错题本、暂停续做、学习报告和 JSON 记录导出。
- 每日目标与打卡：当天完成并同步 12 道不同的已判分题目后手动打卡；服务器校验日期，过期不能补签。
- 离线变位练习页，联网缓存后可继续出题和判分。
- 按登录用户隔离的 Cloudflare D1 记录同步。
- RAE、Google 翻译等核验入口，以及变位引擎版本查询。

自由造句的 AI 批改目前未启用。无法通过已有规则确认的表达标记为“待复核”，不直接判错，也不计入打卡目标。

## 技术栈

React 19、TypeScript、Vinext / Vite、Cloudflare Workers、D1、Drizzle ORM、conjugate-esp 和 Service Worker。

本项目最初部署在 ChatGPT Sites。身份验证和托管依赖 Sites 的运行环境；部署到其他平台时，需要适配身份验证、Worker 环境和数据库绑定。仅把源码上传到 GitHub 不会自动部署网站。

## 本地开发与检查

需要 Node.js 22.13.0 或以上版本，以及 pnpm。

```bash
pnpm install
pnpm dev
```

学习逻辑测试、类型检查及离线练习构建：

```bash
node scripts/test-learning.mjs
pnpm exec tsc --noEmit
node scripts/build-offline.mjs
```

生产构建：

```bash
pnpm build
```

完整运行环境、身份验证和数据库说明见 [Sites 运行说明](docs/SITES_RUNTIME.md)。

## 主要目录

| 路径 | 内容 |
| --- | --- |
| `app/` | 页面、练习界面和服务端 API |
| `lib/morphology.ts` | 变位范围与动态题目生成 |
| `lib/adaptive.ts` | 技能统计和自适应选题 |
| `lib/engine.ts` | 判分与独立作答统计 |
| `lib/calendar.ts` | 日期、每日目标和连续打卡规则 |
| `db/`、`drizzle/` | 数据库定义和迁移 |
| `public/offline.html` | 离线练习入口 |
| `scripts/test-learning.mjs` | 判分、变位、自适应和日期边界回归检查 |
| `.openai/hosting.json` | 原 Sites 项目和数据库绑定配置 |

## 数据与依赖

本仓库只包含程序源码和练习规则。个人答题、错题及打卡记录保存在已部署的数据库或设备缓存中，不包含在源码里。

环境变量文件、依赖目录、运行缓存和构建产物均由 `.gitignore` 排除。变位引擎来源为 [jirimracek/conjugate-esp](https://github.com/jirimracek/conjugate-esp)，采用 MIT 许可；其他依赖按各自许可使用。
