# 内容导出 SKILL（export）

> 面向本地 AI Agent。按本文档把 `vault/` **增量**导出为只读静态站点（默认 `.folio/site/`）。导出只写产物目录，永不修改事实来源。

## 触发条件

用户出现以下意图时使用本 SKILL：

- 「导出站点 / 生成静态页 / 发布知识库 / 更新网站」；
- 条目发生增删改后，需要刷新对外页面；
- 部署到 GitHub Pages、对象存储或内网静态托管前的构建步骤；
- 需要把知识库交给浏览器阅读（含站内检索），但不想起服务。

## 输入

| 输入 | 是否必需 | 说明 |
|------|---------|------|
| 前置状态 | 必需 | 索引已建立且与 `vault/` 同步（先 `ingest` 或 `maintain`） |
| 输出目录 | 可选 | `--site <dir>`，默认 `<root>/site`；不得等于项目根，也不得位于 `vault/` 内 |
| 强制全量 | 可选 | `--full`，忽略增量状态重渲染全部条目 |
| 保留旧页面 | 可选 | `--no-prune`，不清理已删除条目/标签的页面（默认清理） |
| 图片处理 | 可选 | `--images auto\|copy\|none`，默认 **auto**：远程图直接引用、本地图才复制进 `assets/`；`copy` 始终复制（等价 `--copy-images`）；`none` 一律不复制 |
| 保留遗留资源 | 可选 | `--keep-images`，不清理 `assets/` 中未被引用的历史资源（默认清理图片 / 旧 CSS / 旧 JS） |
| 模板 | 可选 | `--template <id>`，默认 `default`；可用值见 `site-template/src/templates/` 下的模板目录 |
| 主题 | 可选 | `--theme <name>`，默认取模板 `defaultTheme`（`default` / `sepia` / `night`） |
| 运行环境 | 必需 | 已执行 `pnpm build`，存在 `dist/index.js`；模板产物 `src/lib/site/templates.generated.ts` 已随仓库提供 |

## 执行步骤

1. **确认构建产物**：`dist/index.js` 不存在时先执行 `pnpm build`。
2. **前置体检**：运行 `node dist/index.js status --json`。
   - `indexMissing: true` → 先 `node dist/index.js init` 或 `rebuild`；
   - `orphanFiles > 0` 或 `staleEntries > 0` → 先 `node dist/index.js maintain`，让索引与 `vault/` 对齐；
   - 否则直接进入下一步。
3. **触发增量构建**：

   ```bash
   node dist/index.js export --json
   ```

   - 自定义目录：`node dist/index.js export --site ./public --json`；
   - 切换模板/主题：`--template minimal --theme sepia`（切换会自动全量重建）；
   - 全局安装过 CLI 时等价于 `folio export`；
   - 需要强制刷新（怀疑状态损坏）：追加 `--full`；模板改动后应先 `pnpm template:build`。
4. **读报告并判断**（`--json` 字段）：

   | 字段 | 含义 |
   |------|------|
   | `entries` | 本次参与导出的条目总数 |
   | `added` / `modified` / `unchanged` / `removed` | 四态差集 |
   | `written` | 实际写入的文件数（含聚合产物） |
   | `pruned` | 清理掉的过期页面数 |
   | `assets` | 本次复制到站点 `assets/` 的本地图片数（默认 0） |
   | `template` / `theme` | 本次使用的模板 ID 与主题名 |
  | `templateVersion` | 模板指纹 `<templateId>@<version>` |
  | `prunedAssets` | 从 `assets/` 清理掉的遗留资源数（图片 / 旧 CSS / 旧 JS） |
   | `remoteImages` | 正文中指向对象存储的图片数（直接引用，不复制） |
   | `aggregates` | 本次被重写的聚合产物列表 |
   | `templateChanged` | 因模板版本或主题变化触发全量 |
   | `warnings` | 图片缺失、路径越界等告警 |
   | `durationMs` | 构建耗时 |

   判断规则：
   - `written = 0` 且 `aggregates = []` → 无变更，产物已最新，直接结束；
   - `templateChanged = true` 且未显式 `--full` → 属正常（模板版本 bump 会强制全量）；
   - `warnings` 非空 → 逐条汇报，**不要**擅自改正文或删除图片引用。
5. **删除条目后的清理**：删除先按 `delete.md` 走回收站（软删除会自动 `maintain`；失败时手动补一次），再执行 `export`；需要保留旧页时用 `--no-prune`。
6. **校验产物**：
   - `.folio/site/index.html`、`.folio/site/tags/index.html` 存在；
   - `.folio/site/entries/*.html` 数量等于 `entries`；
   - `.folio/site/search-index.json` 的 `entries.length` 等于 `entries`。
7. **汇报**：输出目录、条目数、写入/清理/图片数量、耗时、告警；部署动作（推送 `.folio/site/` 到 Pages 或对象存储）交由人工或 CI，不在本 SKILL 内执行。

## 输出

- 终端摘要：`条目 N：新增 x / 更新 y / 未变 z / 删除 w`、`写入文件 n 个，清理页面 m 个`（有远程图时追加 `，远端图片 j 张（直接引用，不复制）`，清理遗留图时追加 `，清理遗留图片 k 张`）、聚合产物列表；
- `--json`：单个 JSON 报告（字段见上表）；
- 退出码：`0` 成功、`1` 运行错误（索引缺失、输出目录非法）、`2` 用法错误；
- 产物目录结构：`index.html`、`entries/`、`tags/`、`assets/`（`site.<hash8>.css` + `search.<hash8>.js`，仅首页引用检索脚本；仅当条目仍有本地图时才会出现 `assets/<hash>.<ext>`）、`search-index.json`（外部消费）、`search-index.js`（首页脚本加载的数据副本，兼容 `file://` 直开）、`pages.json`。

## 图片处理策略（默认 auto：按需复制）

| 正文图片链接 | `auto`（默认） | `copy` | `none` |
|---|---|---|---|
| 对象存储绝对 URL（命中 `media.providers.*.publicBaseUrl`） | 原样输出 | 原样输出 | 原样输出 |
| `data:` URI / 协议相对 `//` / 外链 | 原样输出 | 原样输出 | 原样输出 |
| 相对本地路径（`assets/1.webp`），文件存在 | 复制为 `assets/<sha1前16位>.<ext>` 并改写链接 | 同 auto | 不复制，保留原链接并告警（`--images none`） |
| 相对本地路径但文件缺失/越界 | 保留原链接并告警 | 同 auto | 同 auto，另加「未复制」告警 |

要点：

- **远程图永远不下载、不复制**，站点直接引用 `publicBaseUrl`，因此已迁移知识库的 `.folio/site/assets/` 只会有模板自带的 `site.<hash>.css` / `search.<hash>.js`；
- 本地图是「按需兜底」：只要条目里还有未远程化的图片就会自动复制，页面不会坏图；
- `assets/` 中**未被任何 HTML 引用的资源会被自动清理**（依据页面实际引用来判断，增量导出同样安全；范围限图片 / `.css` / `.js`）；需要保留历史文件时用 `--keep-images`。

## 安全约束

- **只写产物目录**：仅创建/更新 `--site` 指定目录（默认 `.folio/site/`），不修改 `vault/`、`.folio/index/index.db`；`.folio/index/site-state.db` 仅记录构建状态。
- **拒绝危险输出路径**：输出目录等于项目根、或位于 `vault/` 内时，`export` 直接报 `INVALID_SITE_DIR` 并以退出码 `1` 结束，不得绕道用其他方式写入。
- **不隐式全量**：只有显式 `--full` 或 `template_version` 变化才全量重建，避免 6K+ 条目被无谓重写。
- **prune 范围受限**：页面清理只删 `entries/` 与 `tags/` 下的 `*.html`（`--no-prune` 可关）；资源清理只删 `assets/` 下未被任何页面引用的图片 / `.css` / `.js`，绝不碰 `vault/` 或站点目录之外的文件（`--keep-images` 可关）。
- **不复制远程图**：远程图只计数不下载；不要为了「离线可看」而擅自复制，需要离线请显式 `--copy-images`（仅对本地文件生效）并说明代价。
- **不改写用户内容**：图片缺失或越界仅产生 `warnings` 并保留原链接，禁止为了「构建干净」而修改 `vault/` 中的 Markdown。
- **不自动部署**：不执行 `git push`、不上传对象存储、不改动远程仓库；部署需用户明确指令。
- **不做隐式重建**：索引缺失时报错并提示 `init`/`rebuild`，不要静默生成空站点。
