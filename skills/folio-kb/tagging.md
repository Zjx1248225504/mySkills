# 打标 SKILL（tagging）

> 面向本地 AI Agent。按本文档执行「为知识库条目补充分类标签」的流程；标签由本 SKILL 阅读正文后判定，
> 不依赖 Ollama（模型不可用时的兜底路径），写入统一走 `folio ingest --tags`。

## 触发条件

用户出现以下意图时使用本 SKILL：

- 「给新抓的条目打标签 / 补标签 / 打标」；
- 「哪些条目还没标签」「把没标签的条目都补上」；
- 抓取或导入后需要让条目进入标签体系（站点 `tags/` 页、`search --tag` 过滤都依赖 frontmatter 的 `tags`）。

## 输入

| 输入 | 是否必需 | 说明 |
|------|---------|------|
| 目标范围 | 可选 | 具体条目路径 / 目录 / 「全部无标签条目」（默认） |
| 标签体系 | 可选 | 缺省沿用库内既有标签（见「标签体系」），用户可显式指定 |
| 是否限定数量 | 可选 | 如「先补 5 篇」，用于分批处理 |

## 前置事实（务必先确认，避免误判）

- **抓取不打标**：`folio archive` 只写 `title/summary/source/url/site/author/published/captured/created/updated`，
  `tags` 一律继承旧值（`existing?.tags ?? previous?.tags ?? []`），新条目必然是空的。
- **AI 打标是可选自动化**：`folio suggest` 依赖本地 Ollama，且默认只建议、不写入；
  模型能力不足时会报 `OLLAMA_EMPTY_SUGGESTION` / `OLLAMA_BAD_OUTPUT`。**模型不可用不等于无法打标**——本 SKILL 就是人工判定路径。
- **管理端可自动触发**：`KB_AUTO_TAG`（默认开）会在抓取成功后调用 `suggest --apply --yes`，同样受模型质量限制。

## 执行步骤

1. **盘点无标签条目**（只读）：

   ```bash
   folio status            # 看条目总数，必要时用下面脚本精确列举
   ```

   ```powershell
   Get-ChildItem vault -Recurse -File -Filter *.md |
     Where-Object { (Get-Content $_.FullName -Raw -Encoding UTF8) -notmatch '(?m)^tags:' } |
     ForEach-Object { $_.FullName }
   ```

   目录形态条目的路径是 `vault/<slug>/<slug>.md`；平铺条目是 `vault/<name>.md`。

2. **对齐既有标签词表**（只读，决定复用而非造新词）：

   ```bash
   folio search "*" --limit 1 > /dev/null   # 触发索引检查（可选）
   ```

   统计现有标签频次（PowerShell）：

   ```powershell
   Get-ChildItem vault -Recurse -File -Filter *.md | ForEach-Object {
     $raw = Get-Content $_.FullName -Raw -Encoding UTF8
     if ($raw -match '(?ms)^tags:\s*\r?\n((?:\s*-\s*.+\r?\n)+)') { $matches[1] }
   } | Select-String -Pattern '- (.+)' | ForEach-Object { $_.Matches[0].Groups[1].Value.Trim() } |
     Group-Object | Sort-Object Count -Descending | Select-Object Count,Name
   ```

   **优先复用**词表内标签；只有当条目确实跨不出既有分类时，才新增一个名词短语（≤8 字、中文、非句子）。

3. **阅读正文并判定标签**：逐篇读 `title` + 正文（图片链接可折叠成 `[图片]` 减少噪声），
   按「主题 + 形态 + 领域」三件事各取 1~2 个标签，总数 **3~5 个**：
   - 主题：这篇在讲什么（如 `工具推荐`、`观点思考`、`教程指南`）；
   - 形态：是盘点、复盘还是评测（如 `清单盘点`、`经验复盘`、`评测对比`）；
   - 领域：所属技术/生活领域（如 `前端开发`、`产品与设计`、`育儿教育`）。

   判定要点：以正文实际内容为准，不看标题党；有开源仓库/SKILL 的优先补 `开源项目` / `Agent与Skill`；
   纯图片写真类才用 `图文写真` / `穿搭美妆` 等生活向标签，避免把所有内容都塞进「工具推荐」。

4. **写入标签**（唯一写入口，同时刷新索引）：

   ```bash
   folio ingest "vault/<slug>/<slug>.md" --tags "标签A,标签B,标签C"
   ```

   - `--tags` 支持 `,` / `，` / `、` 分隔，会与已有标签合并去重；
   - 一次传多篇：对每篇各执行一次，或 `folio ingest vault/<slug-a> vault/<slug-b> --tags ...`（不推荐，标签会相同）；
   - 需要摘要时同样用 `--summary "一句话"`，不要手改 frontmatter。

5. **校验**：

   ```bash
   folio ingest "vault/<slug>/<slug>.md" --dry-run   # 应显示 updated，不再有 tags 变更
   folio search "<该条目的关键词>" --tag <选用的标签>   # 确认标签过滤命中
   ```

   并确认全库无标签条目已归零（重复步骤 1 的盘点命令）。

6. **报告**：列出「条目路径 → 标签」，说明哪些是复用词表、哪些是新增词，以及仍待人工确认的条目。

## 标签体系（本库当前习惯）

| 维度 | 常用标签 |
|------|---------|
| 技术领域 | `前端开发`、`后端与运维`、`AI编程`、`Agent与Skill`、`产品与设计`、`数码硬件`、`开源项目` |
| 内容形态 | `工具推荐`、`教程指南`、`观点思考`、`经验复盘`、`清单盘点`、`评测对比`、`副业变现`、`自媒体运营` |
| 身份/职业 | `程序员`、`独立开发`、`职场求职`、`个人成长`、`家长`、`育儿教育` |
| 生活/兴趣 | `摄影`、`旅行`、`美食`、`穿搭美妆`、`图文写真`、`日常记录`、`心理健康`、`情感关系`、`家居生活`、`艺术创作` |

> 该表随库演进而变化：执行前用步骤 2 的命令取当前真实分布，不要照抄本表当唯一真源。

## 输出

- 终端/对话：`条目路径 → 标签列表`，附「复用 N 个既有标签 / 新增 M 个」；
- `folio ingest --json` 返回 `{ scanned, indexed, created, updated, failures[], dryRun }`，`failures` 为空才算成功；
- 若用户要求批量核对，可给出「无标签条目剩余数 = 0」的结论及所依据的命令输出。

## 安全约束

- **只写标签与摘要**：不得改动正文；`tags` / `summary` / `updated` 之外的 frontmatter 字段保持原样（`folio ingest` 已保证）。
- **必须走 CLI**：不要手写 frontmatter 或直接写 SQLite；索引一致性由 `folio ingest` 维护。
- **不造同义标签**：`教程` / `教程指南`、`AI` / `AI工具` 这类重复要先合并到既有写法，避免标签云碎片化。
- **不宣称 AI 打标可用**：`folio suggest` 需要可用模型；模型输出不可用时如实报告，不要用编造的标签伪造「自动完成」。
- **批量前先抽样**：超过 10 篇时先处理 3~5 篇并让用户确认标签风格，再继续。
