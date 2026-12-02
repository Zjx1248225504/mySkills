---
name: folio-kb
description: 操作本地 folio-kb 个人知识库（Markdown 为事实来源、SQLite 为派生索引）。用于归档/收藏网页链接、摄入 Markdown、检索问答、补打标签、体检与重建索引、删除条目与回收站、清理对象存储图片、导出静态站、优化部署资源、发布上线、版本发布，以及通过微信等远程通道触发上述操作。用户以 kb 开头（如「kb 归档 <链接>」）或输入 /kb 时优先使用本技能；提到 folio、知识库、vault、归档、摄入、检索、打标、删除、回收站、导出、部署、热铁盒、kb 时也使用。
---

# folio-kb 统一入口

`vault/` 下的 Markdown 是唯一事实来源，`.folio/index/index.db` 是派生索引，随时可删可重建。
本技能是全部能力的总入口；每一项的完整流程在同目录的分项文档里，需要细节时再读。

## 0. 定位项目根

按顺序尝试，取第一个可用的：

```bash
echo "$FOLIO_ROOT"                 # 1. 环境变量
ls vault folio.config.json         # 2. 当前目录即项目根
```

本机默认根目录：`D:\wwwroot\my-content\folio-kb`。
若本技能是通过目录联接安装的，可用它反查真实根：

```powershell
(Get-Item "$env:USERPROFILE\.codebuddy\skills\folio-kb").Target
```

以下命令都在项目根内执行。CLI 会从 cwd 向上查找含 `vault/` 的目录，一般**不需要** `--root`：

```bash
node dist/index.js <命令> --json    # 已构建，优先
pnpm dev -- <命令> --json           # dist 不存在或改了 src
```

构建产物缺失时先 `pnpm build`。按需注入的环境变量：`FOLIO_MEDIA_RUSTFS_*`（图片上传）、`PLAYWRIGHT_BROWSERS_PATH`（小红书）、`DENO_BIN`（部署）、`KB_NODE_BIN`（常驻服务选 node）、`KB_ADMIN_TOKEN`（管理端启用鉴权时的登录口令，不打印）。

## 1. 能力总表

| 意图 | 命令 | 产物 / 副作用 |
| --- | --- | --- |
| 归档网页 | `archive <url> [--engine http\|playwright\|monolith] [--headed] [--keep-html]` | `vault/<slug>/<slug>.md`，可选 `assets/`、`snapshot.html` |
| 摄入 Markdown | `ingest <path\|dir> [--dry-run] [--tags "a,b"] [--summary "..."] [--no-recursive]` | 索引 upsert，幂等 |
| 检索 | `search "<词>" [--tag <标签>] [--limit N] [--json]` | 只读 |
| AI 建议标签/摘要 | `suggest <path> [--apply --yes] [--pending] [--model] [--host]` | 默认只打印；`--apply` 才写 |
| 打标 | 读正文判定 → `ingest <path> --tags "..."` | 只补 `tags` / `summary` |
| 删除 / 回收站 | 管理端 `DELETE /api/entries`、`POST /api/entries/batch-delete`、`GET/POST/DELETE /api/trash` | 软删除进 `.folio/index/trash/`；彻底删除前 `media purge` 清桶 |
| 体检 | `maintain --check`（退出码 3 = 有问题） | 只读报告 |
| 修复索引 | `maintain` | 修 orphan / stale / outdated / tags / index |
| 彻底重建 | `rebuild` | 删 `index.db` 重扫 `vault/` |
| 状态 / 容量 | `status [--storage] [--git] [--json]` | 只读 |
| 导出静态站 | `export [--site <dir>] [--full] [--no-prune] [--images auto\|copy\|none] [--template] [--theme]` | 默认 `.folio/site/` |
| 优化部署副本 | `node scripts/optimize-site-assets.mjs [--src] [--out] [--max-mb 4]` | 只写 `.folio/tmp/deploy-site/` |
| 发布上线 | `pnpm run deploy`（小批）/ `pnpm run deploy:long`（上百页） | 推送 `zsk.webmeng.top` |
| 常驻管理端 | `pnpm admin:prod` / `admin:pm2:restart\|stop\|status\|logs` | 127.0.0.1:8787 |
| 版本发布 | `node scripts/version.mjs bump <patch\|minor\|major\|x.y.z> [--dry-run]`、`check` | `package.json` + `CHANGELOG.md` |
| 条目迁移 | `migrate --layout folders [--dry-run]` | 移动 `vault/` 文件，**须先确认** |
| 图片远端化 | `media upload ...` | 上传并改写正文链接 |
| 清理桶对象 | `media purge --entry <path> [--before <ISO>] [--dry-run]` | 只删仅被目标条目引用的 S3 对象，共享保留 |
| 初始化 | `init` | 建 `vault/`、`.folio/index/`、`skills/` |

退出码：`0` 成功、`1` 运行错误、`2` 用法错误、`3` `maintain --check` 发现问题（不是失败）。

## 2. 口令 → 命令

用户用自然语言说的，落到这些确定性命令；不要用「资料库检索」之类的外部工具替代。

| 用户说 | 执行 |
| --- | --- |
| 归档 / 收藏 / 抓一下 `<链接>` | `node dist/index.js archive "<url>" --json` |
| 摄入 / 收录 `<路径>` | `node dist/index.js ingest "<path>" --json` |
| 查 / 搜 / 有没有关于 X | `node dist/index.js search "X" --json` |
| 打标 / 补标签 | 按 `tagging.md` 判标签，再 `ingest --tags` |
| 删除 / 不要了 `<条目>` | 管理端 `DELETE /api/entries?path=...&removeDir=true`（先确认） |
| 彻底删除 / 连图片一起清 | `GET /api/trash` → dry-run → `DELETE /api/trash?trashId=...` |
| 恢复 / 找回 | `POST /api/trash/restore` |
| 状态 / 多大了 | `node dist/index.js status --json`（容量加 `--storage`） |
| 体检 / 修复 / 重建 | `maintain --check` → `maintain` → 必要时 `rebuild` |
| 导出 / 生成站点 | `node dist/index.js export --json` |
| 发布 / 上线 | `export` → `optimize` → `pnpm run deploy` |
| 登录小红书 | `node dist/index.js auth xiaohongshu`（**必须本人交互执行**） |
| 发版 | `node scripts/version.mjs bump <kind>` → `check` |

## 3. 分项流程（压缩版）

### 3.1 归档网页

1. 判断平台：`folio.config.json` 的规则决定引擎（公众号 → `http`，小红书 → `playwright`，其余 → `monolith`）。
2. 直接执行 `archive`，把完整 URL 作为**独立参数**传入（含 `&` 的链接必须加引号，否则 `xsec_token` 会被截断）。
3. 小红书需要登录态与浏览器路径：先设 `PLAYWRIGHT_BROWSERS_PATH`，缺 headless shell 时加 `--headed`；图片要上传时先注入 `FOLIO_MEDIA_RUSTFS_*`。
4. 按错误码分支处理（见第 4 节），**不要**换手段伪造存档。
5. 抓取只写 `title/summary/source/url/site/author/published/captured/created/updated`，**不打标签**——新条目 `tags` 必为空，属正常。

### 3.2 摄入

1. 内容必须已在 `vault/` 内的 `.md`；不在就先生成文件。
2. `ingest <path> --dry-run` 看解析与文件清单。
3. `ingest <path>` 落库；重复摄入是幂等更新。
4. 需要补标签/摘要时走 3.3，不要手改 frontmatter。

### 3.3 打标

1. 先盘点现有标签频次，**优先复用**既有词，不为同义词造新词。
2. 读正文判定，按「主题 + 形态 + 领域」取 3~5 个标签。
3. 唯一写入口：`ingest "<path>" --tags "标签A,标签B,标签C"`（`,` `，` `、` 均可分隔，自动合并去重）。
4. `suggest` 只打印建议，**必须经用户确认**才能 `--apply`。模型不可用不等于无法打标，人工判定是兜底路径。
5. 超过 10 篇先做 3~5 篇让用户确认风格。

### 3.4 体检与修复

1. `maintain --check` → 0 结束；3 进入修复；1 是命令本身失败，停下。
2. 问题类型：`orphan` / `stale` / `outdated` / `tags` / `index` 可自动修；`archive`（快照缺失）与 `layout`（旧布局）只报告。
3. `maintain` 修复，再 `maintain --check` 验证应为 0。
4. 怀疑索引损坏才 `rebuild`；它只删 `.folio/index/`，不碰 `vault/`。
5. 容量问题用 `status --storage --json`，看 `buckets` / `topItems` / `platforms` / `projections`；`confidence: low` 时必须声明样本不足。

### 3.5 导出

1. 先 `status --json`：`indexMissing` 先 `init`/`rebuild`；`orphanFiles`/`staleEntries` 非 0 先 `maintain`。
2. `export --json`，读 `written` / `pruned` / `warnings` / `templateChanged`。
3. `written = 0` 且 `aggregates = []` 即产物最新。
4. 输出目录不得等于项目根、不得在 `vault/` 内（会报 `INVALID_SITE_DIR`）。
5. 远程图只计数不下载；`--full` 仅在显式要求或状态损坏时用。

### 3.6 部署

链路固定：`vault/` → `.folio/site/`（export）→ `.folio/tmp/deploy-site/`（optimize）→ 线上。

1. 前置：`status --json`、`deno --version`、热铁盒登录态。
2. `export --json` 构建。
3. `node scripts/optimize-site-assets.mjs`：退出码非 0 必须停（图片超 4MB 或 `leftoverRefs > 0` 都会导致线上 404）。
4. `pnpm run deploy`；上百页面变动用 `pnpm run deploy:long`（`scripts/deploy-retinbox.mjs` 会下载官方 bundle 并把提交超时从 10s 延到 120s）。
5. 必须写 `pnpm run deploy`，直接 `pnpm deploy` 会报 `ERR_PNPM_CANNOT_DEPLOY`。
6. 部署需用户明确指令，日常构建后不要自动上线。

### 3.7 小红书授权

`folio auth` **要求 TTY**，会开有头浏览器让人扫码；CI 或非交互调用报 `AUTH_REQUIRES_TTY`。
登录态存 `.folio/index/browser-state/xiaohongshu.json`，已被 Git 忽略——**只确认存在，不读不打印不外传**。
判定成功看 `--json` 的 `status: ok` 与 `matched` 含 `web_session`、`a1`，不看 cookie 条数（游客也有 cookie）。

### 3.8 常驻管理端

```bash
pnpm admin:prod              # 构建前端 + pm2 常驻（应用名 folio-kb-admin）
pnpm admin:pm2:status        # 运行状态
pnpm admin:pm2:logs          # 最近 80 行，日志在 .folio/logs/
```

`scripts/admin-server.mjs` 是 pm2 启动垫片：pm2 自带的 node 可能是 v18，而服务需要 ≥20，垫片负责挑合适版本拉起。可用 `KB_NODE_BIN` 指定。

删除/回收站等写操作走该服务；后端路由改动后 pm2 不会热重载，需 `pnpm admin:pm2:restart`。

### 3.9 版本发布

```bash
node scripts/version.mjs bump patch|minor|major|x.y.z [--dry-run]
node scripts/version.mjs check
```

`bump` 会同步 `package.json` 与 `CHANGELOG.md`（把 `## [Unreleased]` 内容移入新版本小节）；`check` 校验两者一致。工作区不干净时会拒绝，先提交或 stash。

### 3.10 删除与回收站

1. 管理端是唯一删除入口：先确认 `curl.exe -sS http://127.0.0.1:8787/api/health` 与 `/api/system` 的 `root` 指向本项目；未启动按 3.8 启动，仍不可用就停止，不要用 `rm` 代替。
2. 定位条目：`GET /api/entries?keyword=...` 取 `path` 与 `dirMode`；多义时让用户选。
3. 软删除：`DELETE /api/entries?path=...&removeDir=true`（目录型整目录移入回收站）；批量走 `POST /api/entries/batch-delete`，单次 ≤200。读 `trashId` / `indexCleanup`；`indexCleanup=failed` 时补 `folio maintain`。
4. 彻底删除：`GET /api/trash` 取 `trashId` 与 `deletedAt`；先 `media purge --entry "vault/<path>" --before "<deletedAt>" --dry-run --json`（目录型 `<path>` 末尾加 `/`）把预计删除/共享对象数报给用户确认；再 `DELETE /api/trash?trashId=...`。HTTP 200 不代表桶已清理，必须读 `media.executed` / `ledgerMissing` / `deleted` / `bytes` / `skippedShared` / `skippedUnsupported` / `failed` / `warnings`。
5. 恢复：`POST /api/trash/restore` body `{"trashId":"..."}`；`indexErrors` 非空则补 `maintain`；目标已存在时是 `1004 CONFLICT`，不要覆盖。
6. 软删除可恢复；彻底删除不可恢复。共享对象保留是正常保护，失败项要列 key；详细流程与错误表见 `delete.md`。

## 4. 错误对照

| 错误码 | 处理 |
| --- | --- |
| `MONOLITH_NOT_FOUND` | 按提示安装 Monolith 后重试，不要换方式伪造存档 |
| `AUTH_REQUIRED` / `AUTH_EXPIRED` | 用户本人执行 `folio auth <platform>`，不代登录、不复用他人 cookie |
| `AUTH_REQUIRES_TTY` | 只能在交互式终端跑，远程/CI 里停下并告知 |
| `CAPTCHA_DETECTED` | 停止，请用户浏览器人工验证后重试，不绕验证 |
| `PLAYWRIGHT_NOT_INSTALLED` | 装 `playwright` 与 Chromium，或改用 `--engine http` |
| `EXTRACT_EMPTY` / `PAGE_NOT_FOUND` | 平台改版或链接失效/被 `&` 截断；核对 `contentSelector`，重新取完整链接 |
| `INVALID_SITE_DIR` | 输出目录非法（等于根或在 `vault/` 内），换目录，不要绕 |
| `INDEX_MISSING` | `init` 或 `rebuild` |
| `1002` / HTTP 401（管理端） | 需登录：让用户提供口令或先在浏览器登录，不绕过 |
| `1003` / `1004`（管理端） | 条目或回收站记录不存在 / 恢复目标已存在；重新定位，不覆盖 |
| 删除接口返回 `1003 接口不存在` / 响应缺 `media` | 管理端进程是旧版本：`pnpm admin:pm2:restart` 后重试 |
| `media.executed: false` / `ledgerMissing` | 远端未清理（CLI 未构建、台账缺失或调用失败）；如实报告，不宣称已清桶 |
| `media.failed[]` 非空 | 本地已删，桶对象需人工核对；列清 `provider` / `key` / `reason` |
| `OLLAMA_EMPTY_SUGGESTION` / `OLLAMA_BAD_OUTPUT` | 模型不可用或输出不可解析；转人工判定，不要编造标签 |

## 5. 硬约束

- **事实来源只有 `vault/`**。正文不改写，只允许补 `tags` / `summary` / `updated`。
- **不直接写 SQLite**。索引、FTS、媒体台账一律经 CLI 维护。
- **摄入目标限 `vault/` 内**。命令拒绝时如实报告，不换路径绕。
- **不自动批准 AI 建议**。`suggest` 的结果必须经用户确认才落盘。
- **不碰凭证**。不读、不打印、不复制、不提交 `browser-state/` 下的任何内容。
- **不绕风控**。验证码、登录墙、付费墙、地区限制命中即停，交用户处理。
- **不伪造成功**。工具缺失、未登录、网络失败、超时，一律如实报告原始错误。
- **高风险动作先确认**：`deploy`、`migrate`（会移动 `vault/` 文件）、`rebuild`、删除条目（尤其彻底删除）。
- **删除先软删除**：只走管理端回收站；禁止 `rm -rf vault/...`、禁止手写 `manifest.json`；彻底删除前先 dry-run 并把结果报给用户。
- **桶清理如实说**：`executed: false`、`ledgerMissing`、`failed[]` 都不得掩盖；`skippedShared`（共享对象保留）是正常结果。
- **不引入远程 AI**。打标只走本地 Ollama 或人工判定，不把正文发给远端服务。

## 6. 汇报与远程通道

- 本地：给出条数、条目路径、失败清单即可。
- 删除类操作：软删除报 `trashId`；彻底删除报「删除 N 个对象 / 共享保留 M / 失败 F」，远端未清理时明确说明。
- 微信等远程通道：**三行以内**——结果（新增/更新条数）、条目标题、失败原因；细节留在电脑端。
- 长任务（抓取、构建、部署、导出）先回一句「已开始」，完成后补结果。
- 远程会话的工作目录固定，项目通常以子目录出现（如 `folio-kb/`），指令里带上目录名可避免歧义。
- 远程不执行 `auth`、`deploy`、`migrate`，除非用户当次明确要求。

## 7. 分项文档

| 文件 | 内容 |
| --- | --- |
| `ingest.md` | 摄入与网页归档的完整流程、输出字段、错误分支 |
| `query.md` | 检索模式、`--tag` 过滤、零命中处理 |
| `tagging.md` | 标签体系、盘点脚本、批量打标纪律 |
| `maintain.md` | 体检项语义、修复与重建、容量评估口径 |
| `delete.md` | 软删除与回收站、彻底删除、`media purge` 桶清理、恢复与错误表 |
| `export.md` | 导出参数、报告字段、图片策略、产物结构 |
| `deploy.md` | 发布门禁、资源优化、热铁盒部署细节 |
| `auth-xiaohongshu.md` | 扫码授权、浏览器路径、登录态校验、错误表 |

## 8. 自检

三条命令确认环境可用：

```bash
node dist/index.js status --json     # 期望 entries 与 vaultFiles 一致、orphan 0
node dist/index.js maintain --check  # 期望退出码 0
node -e "console.log(process.version)"  # 期望 >= v20
```

任一条不通过，先修环境再执行具体任务；不要在索引异常的状态下做导出或部署。
