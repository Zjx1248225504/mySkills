---
name: content-compliance-rewriter
description: "用本地 SQLite 语料库对生成内容做合规降敏：规则与替换词按内容风格分库存储（一个 .db 一个库，路径通过 --db 库名=路径 传入），制品只输出 ${{\"库名\".\"规则id\"}} 占位符，再用本地脚本渲染为最终文本；支持内置分类词库、AC 自动机匹配、白名单、归一化容错、L0-L3 分层与多库冲突消解。同一规则同时约束思考过程与最终正文，库更新后重渲染即可让全文同步更新，渲染与替换均不调用大模型。This skill should be used when the user mentions 内容合规、敏感词替换、降敏改写、和谐词、禁用词、极限词、擦边/血腥/辱骂内容处理、占位符制品、语料库、SQLite 词库、UGC/小说/文案合规，or asks to sanitize model output without breaking the story."
license: MIT
compatibility: "适用于 CodeBuddy、Claude Code、Cursor 等支持 Agent Skills 的工具；执行层需要 Python 3.8+（仅标准库，含 sqlite3）。"
metadata:
  author: my-skills
  version: "2.0.0"
  language: zh-CN
  category: content-safety
  tags: "compliance, sensitive-words, content-rewrite, sqlite, placeholder, tokenize, render, novel, ugc, advertising-law, 内容合规, 敏感词, 降敏改写, 占位符"
---

# 内容合规降敏替换（SQLite 语料库 + 占位符）

把「生成内容可能触发平台/广告法/内容分级限制」拆成可复用的四层：**语料库 → 生成前约束 → 占位符化 → 本地渲染/复查**。目标不是简单删词，而是让最终文本**合规、可读、剧情功能不缺失**，并且**改一次库、全文同步**。

**四条核心事实（先读）**：

- 规则与替换词只存在 SQLite 里，**一个库文件对应一种内容风格**；库路径由使用者维护，命令用 `--db 库名=路径` 传入（可重复传多个库）。
- `tokenize` 产出的制品**不写替换文本**，只写 `${{"库名"."规则id"}}`；`render` 才把占位符换成库中当前值。库更新后重跑 `render`，历史制品自动跟随。
- 匹配与渲染都是**纯本地确定性计算**，不调用大模型；语义级句级改写仍由 Agent 完成（脚本只出 L3 清单）。
- 隐藏的内部思维链无法被脚本拦截；能约束的是**可见推理与最终输出**。不要承诺「拦截了模型内部思考」。

> 字段语义见 `references/db-schema.md`，算法细节见 `references/matching-algorithm.md`，策略选择见 `references/replacement-strategies.md`，剧情检查见 `references/narrative-continuity.md`。

---

## 一、什么时候用

| 场景 | 典型说法 |
| --- | --- |
| 生成前预防 | 「写小说/文案时不要出现血腥、擦边、辱骂词」 |
| 生成后处理 | 「把这段内容里的敏感词换掉」「让输出能过平台审核」 |
| 批量合规 | 「把这个目录的章节/文案按规则扫一遍」 |
| 长期维护 | 「词库以后还要改，文章别重新生成」「换词后全文要同步」 |
| 规则维护 | 「检查词库有没有冲突/替换词自己又违规」 |

本技能不内置政治、宗教、法律类词条，也不提供此类规避能力。

---

## 二、五阶段工作流

```mermaid
flowchart LR
  A[① 建库/维护] --> B[② 生成前约束]
  B --> C[③ 生成]
  C --> D[④ tokenize 占位符]
  D --> E[⑤ render / verify]
  E -->|L3 待复核| A
```

### ① 建库与维护（一次）

```bash
# 新建库；--seed base 写入内置基础词库（85 条规则 / 7 分类 / 8 条白名单）
python <skill>/scripts/compliance_cli.py db init --db novel=./db/novel.db --seed base --profile novel,urban

# 体检 / 统计 / 查看规则
python <skill>/scripts/compliance_cli.py db check --db novel=./db/novel.db --strict
python <skill>/scripts/compliance_cli.py db stats --db novel=./db/novel.db
python <skill>/scripts/compliance_cli.py db list  --db novel=./db/novel.db --category violence
```

- **一个库 = 一种内容风格**（都市悬疑 / 玄幻 / 营销文案 / 某平台 UGC…）。不同风格用不同 `.db`，互不污染。
- 库文件放在哪由你决定（不要放进技能目录）；备份/版本管理交给你的内容项目。
- 维护规则直接用 SQL（推荐）或 `db list` 核对：

```sql
UPDATE rules SET replacement = '了结' WHERE id = 'violence.kill.01';
UPDATE rules SET enabled = 0     WHERE id = 'platform.trade.02';
INSERT INTO rules (id, category, severity, pattern, strategy, replacement, note)
VALUES ('custom.01', 'violence', 3, '捅进', 'replace', '没入', '刀锋动作的自然表达');
```

- 表结构与字段含义见 `references/db-schema.md`；建表语句在 `assets/db/schema.sql`。
- 旧 JSON 规则包不再被读取：需要迁移时，按 `rules` 表字段手工建库（不提供自动转换）。

### ② 生成前约束

从 `assets/prompts/pre-generation-constraint.md` 取模板，把**当前库的规则摘要**填进去（可以直接跑 SQL 导出）：

```sql
SELECT category, pattern, strategy, replacement FROM rules WHERE enabled = 1 ORDER BY category;
```

要点：

- 明确「**思考过程与最终正文都适用**」同一套替换口径。
- 给出**首选替换词**而不是只给禁用词，否则模型会即兴造词，全书不一致。
- 声明 L3 边界：允许为避词调整句式，但不得删改情节功能、因果与信息量。

### ③ 生成（双通道）

- 可见推理 / 草稿 / 最终输出：同一规则、同一映射。
- 无法获取的隐藏 CoT：只能靠前置约束，**如实告知**。
- 流式输出场景：先缓冲再替换，或改为「生成 → tokenize → render」，伪代码见 `references/integration.md`。

### ④ tokenize：生成占位符制品

```bash
# 只体检，不改文件；有可处理命中退出 1
python <skill>/scripts/compliance_cli.py scan --db novel=./db/novel.db --in chapters/ \
  --report compliance/scan-report.md

# 预演（看 diff，不写文件）
python <skill>/scripts/compliance_cli.py tokenize --db novel=./db/novel.db --in chapters/ \
  --in-place --dry-run --diff

# 正式产出占位符制品
python <skill>/scripts/compliance_cli.py tokenize --db novel=./db/novel.db --in chapters/ \
  --in-place --report compliance/token-report.md \
  --rewrite-queue compliance/rewrite-queue.md
```

- `--in-place` 默认生成 `.bak`；`--out 目录` 保留原目录结构、不改源文件。
- 命中 `replace` / `alternatives` / `styles` / `mask` / `rewrite` 都会变成占位符；`keep` 保留原文，只在报告里监控。
- 制品中的替换文本是**零**：只有 `${{...}}`、原文其他字符与转义。

### ⑤ render / verify 与 L3 回填

```bash
# 渲染为最终纯文本
python <skill>/scripts/compliance_cli.py render --db novel=./db/novel.db --in chapters/ \
  --out final/

# 复查：先渲染，再对渲染结果重新扫描；有残留/未解析 → 退出 1
python <skill>/scripts/compliance_cli.py verify --db novel=./db/novel.db --in chapters/
```

L3（`strategy: "rewrite"`）处理：

1. 看 `compliance/rewrite-queue.md` 的上下文与理由，按 `assets/prompts/sentence-rewrite.md` 改写。
2. **更新数据库**该规则的 `replacement`（或补 `alternatives`），不要改制品里的占位符。
3. 重跑 `render` / `verify`；同一库内所有引用该规则的句子同步更新。

剧情检查清单（S1–S7）见 `references/narrative-continuity.md`，交付前逐条过。

---

## 三、占位符语法（制品契约）

```
普通替换 / L3 建议：  ${{"库名"."规则id"}}
mask（保留字数）：    ${{"库名"."规则id"|len=4}}
简写（渲染器兼容）：  ${{库名.规则id}}
```

- 输出统一用**精确形式**（带 ASCII 双引号）；`render` 同样接受简写与引号两侧空白。
- 规则 id 可以含点号（如 `violence.kill.01`），解析时以**库名后第一个点**分隔。
- 原文本来就有 `${{` 时，`tokenize` 写成 `\${{`，`render` 还原；重复 tokenize 幂等。
- `mask` 的 `len` 是该次命中的原文字数，渲染为 `maskChar × len`；缺 `len` 视为不可解析。
- 渲染取值顺序：`replacement`（库内权威值）→ `styles[profile]` → `alternatives[0]`。

---

## 四、多库与冲突

```bash
--db base=./db/base.db --db novel=./db/novel.db
```

- 每个库独立加载规则/白名单；**白名单只在所属库生效**。
- 跨库命中同一区间时的裁决：`priority` 高 → 命中更长 → 库顺序靠前（`--db` 出现顺序）。
- 跨库允许规则 id 重名；占位符通过库名区分，渲染时按 `库名 → 规则id` 精确查找。
- 缺库/缺规则时 `render` 报 `E-TOKEN-LIB` / `E-TOKEN-MISSING`，定位到「行:列」；加 `--keep-unresolved` 可保留占位符继续输出（退出码仍为 1）。

---

## 五、脚本速查

以下命令在**内容项目根目录**执行，`<skill>` 指技能安装目录（如 `~/.codebuddy/skills/content-compliance-rewriter`）。

| 子命令 | 作用 | 关键参数 |
| --- | --- | --- |
| `db init` | 建库（可选写入内置种子） | `--db 名=路径`、`--seed base`、`--profile`、`--force` |
| `db check` | schema/规则/白名单体检 | `--db`、`--strict`、`--json` |
| `db stats` | 规则数量与分类统计 | `--db`、`--json` |
| `db list` | 列出规则 | `--db`、`--category`、`--json` |
| `scan` | 只扫描出报告 | `--db`、`--in`、`--categories`、`--min-severity`、`--report` |
| `tokenize` | 生成占位符制品 | `--db`、`--in`、`--in-place`/`--out`、`--dry-run`、`--diff`、`--rewrite-queue` |
| `render` | 占位符 → 最终文本 | `--db`、`--in`、`--out`/`--in-place`、`--profile`、`--keep-unresolved` |
| `verify` | 渲染后复查残留与未解析 | `--db`、`--in`、`--report` |
| `lint` | 等同 `db check` | `--db`、`--strict`、`--json` |
| `init` | 建 `compliance/` 文档骨架 | `--dest`、`--force` |

退出码：`0` 成功且无需处理；`1` 有命中/残留/未解析占位符/L3 待复核；`2` 参数、IO 或数据库错误。`keep` 策略只监控，不计入命中/残留。

---

## 六、项目产物

```
<内容项目>/
├── db/
│   └── novel.db              # 语料库（使用者自行维护，可多个）
├── chapters/                 # 原始/占位符制品
└── compliance/               # init 生成
    ├── README.md             # 项目合规约定
    ├── scan-report.md        # 最近一次 scan/tokenize 报告
    ├── rewrite-queue.md      # L3 待复核清单
    └── chapters/             # 每章处理记录与复核签名
```

- **制品可回渲染**：占位符指向 `库名 + 规则id`，库更新后整篇文章自动跟随。
- **不重复改写**：`tokenize` 连续执行两次结果一致（已有占位符与转义受保护）。
- **可定位**：报告给「文件:行:列 + 12 字上下文」，不倾倒大段原文。

---

## 七、资源索引

| 需要什么 | 读哪里 |
| --- | --- |
| 端到端流程与人工确认点 | `references/workflow.md` |
| 数据库表结构、字段、维护 SQL | `references/db-schema.md` |
| 归一化、AC 自动机、多库冲突 | `references/matching-algorithm.md` |
| L0–L3 选择器与升级条件 | `references/replacement-strategies.md` |
| 剧情完整度 S1–S7 检查表 | `references/narrative-continuity.md` |
| 思考过程/最终输出双通道 | `references/output-channels.md` |
| 内置分类与扩展方式 | `references/categories.md` |
| 与写作技能/流式 API 集成 | `references/integration.md` |
| 建表语句 | `assets/db/schema.sql` |
| 内置种子词库 | `assets/db/seed.base.sql` |
| 项目模板 | `assets/project-template/` |
| 提示词模板 | `assets/prompts/` |
| 引擎 / 数据库 / 占位符 / CLI | `scripts/compliance_core.py`、`compliance_db.py`、`compliance_placeholder.py`、`compliance_cli.py` |
