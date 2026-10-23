---
name: content-compliance-rewriter
description: "按规则包对生成内容做合规降敏替换：内置暴力血腥、情色擦边、辱骂歧视、恐怖惊悚、广告法极限词、平台禁用/导流词分类词库与可扩展 JSON 规则，提供 AC 自动机匹配、白名单、归一化容错、分层替换（等长遮盖/词级/短语级/句级改写）与 scan→apply→verify 闭环；同一规则同时约束思考过程与最终正文，并用项目级 compliance/ 映射表保证同一敏感词全书统一替换、剧情与指代不断裂。This skill should be used when the user mentions 内容合规、敏感词替换、降敏改写、和谐词、禁用词、极限词、擦边/血腥/辱骂内容处理、生成内容自检、审核不通过、UGC/小说/文案合规，or asks to sanitize model output without breaking the story."
license: MIT
compatibility: "适用于 CodeBuddy、Claude Code、Cursor 等支持 Agent Skills 的工具；执行层需要 Python 3.8+（仅标准库，无第三方依赖）。"
metadata:
  author: my-skills
  version: "1.0.0"
  language: zh-CN
  category: content-safety
  tags: "compliance, sensitive-words, content-rewrite, censorship-safe, novel, ugc, advertising-law, 内容合规, 敏感词, 降敏改写, 和谐词, 剧情连续性"
---

# 内容合规降敏替换（Content Compliance Rewriter）

把「生成内容可能触发平台/广告法/内容分级限制」这件事拆成可复用的四层：**规则资产 → 生成前约束 → 生成后确定性替换 → 残留复查与句级改写回填**。目标不是简单删词，而是让替换后的文本**合规、可读、剧情功能不缺失**。

**三条核心事实（先读）**：

- 词级替换由脚本确定性完成（可复现、可进 CI）；**语义级句级改写由 Agent 完成**，脚本只产出「待改写清单」。纯正则会改坏剧情，不要让它猜。
- 同一敏感词在同一项目内必须**始终替换成同一个词**（`alternatives` 用稳定哈希 + `rewrite-map.json` 人工覆盖），否则前后文口吻会漂移。
- 隐藏的内部思维链无法被脚本拦截；能约束的是**可见推理与最终输出**。不要向用户承诺「拦截了模型内部思考」。

> 本文件只保留流程与决策。字段语义见 `references/rule-schema.md`，算法细节见 `references/matching-algorithm.md`，策略选择见 `references/replacement-strategies.md`，剧情检查见 `references/narrative-continuity.md`。

---

## 一、什么时候用

出现下列任一意图时加载：

| 场景 | 典型说法 |
| --- | --- |
| 生成前预防 | 「写小说/文案时不要出现血腥、擦边、辱骂词」「按这个禁用词表来写」 |
| 生成后处理 | 「把这段内容里的敏感词换掉」「让输出能过平台审核」「降敏改写」 |
| 批量合规 | 「把这个目录的章节/文案按规则扫一遍并替换」 |
| 一致性要求 | 「同一把刀不要一会儿叫这个一会儿叫那个」「换词后剧情别断」 |
| 规则维护 | 「检查我的词表有没有冲突/替换词自己又违规」 |

**不适用 / 必须拒绝**：
- 要求把**以下内容的洗白**（如伪造身份、诈骗话术、暴恐教程）。
- 政治、宗教、法律类词条**不内置**，也不提供此类规避能力。

---

## 二、五阶段工作流

```mermaid
flowchart LR
  A[① 规则包] --> B[② 生成前约束]
  B --> C[③ 生成]
  C --> D[④ scan / apply / verify]
  D -->|有 rewrite 项| E[⑤ 句级改写 + 回填]
  E --> D
  D -->|零残留| F[交付]
```

### ① 规划规则包（一次）

在**内容项目根目录**初始化（不要建在技能目录里；下文 `<skill>` 指技能安装目录）：

```bash
python <skill>/scripts/compliance_cli.py init --dest .
```

生成 `compliance/`：`README.md`、`rules.json`、`lexicon.base.json`、`rewrite-map.json`、`rewrite-map.md`、`scan-report.md`、`chapters/`。
然后按题材/风格调整 `rules.json`：

```json
{
  "schemaVersion": 1,
  "extends": ["./lexicon.base.json"],
  "meta": { "name": "都市悬疑", "profile": ["novel", "urban", "suspense"] },
  "rules": [
    { "id": "custom.knife.01", "category": "violence", "severity": 3,
      "pattern": "捅进", "strategy": "replace", "replacement": "没入",
      "styles": { "xuanhuan": "送入" } }
  ]
}
```

规则包写完后先自检，**不要带着坏规则去生产**：

```bash
python <skill>/scripts/compliance_cli.py lint --rules compliance/rules.json
```

`lint` 会拦：重复 id、非法/危险正则、空替换、替换词自己又命中规则（自污染）、`extends` 缺失或成环。

### ② 生成前约束

从 `assets/prompts/pre-generation-constraint.md` 取模板，把**当前生效的规则摘要**（分类、严重级、首选替换、风格委婉语）填进去，作为写作前置约束。要点：

- 明确「**思考过程与最终正文都适用**」同一套替换口径。
- 给出**首选替换词表**而不是只给禁用词，否则模型会即兴造词，全书不一致。
- 声明 L3 边界：允许为避词调整句式，但不得删改情节功能、因果与信息量。

### ③ 生成（双通道）

- 可见推理 / 草稿 / 最终输出：同一规则、同一映射。
- 无法获取的隐藏 CoT：只能靠前置约束，**如实告知**，不要声称已过滤。
- 流式输出场景：按「最大模式长度 − 1」缓冲后再替换，伪代码见 `references/integration.md`。

### ④ 生成后扫描、替换、复查

```bash
# 只体检，不改文件；有命中退出码 1
python <skill>/scripts/compliance_cli.py scan --rules compliance/rules.json --in chapters/ \
  --format markdown --report compliance/scan-report.md

# 就地替换 + 备份 + 生成映射与报告；--dry-run 先看 diff
python <skill>/scripts/compliance_cli.py apply --rules compliance/rules.json --in chapters/ \
  --in-place --dry-run --diff
python <skill>/scripts/compliance_cli.py apply --rules compliance/rules.json --in chapters/ \
  --in-place --map-json compliance/rewrite-map.json \
  --rewrite-queue compliance/rewrite-queue.md \
  --report compliance/scan-report.md

# 复查：零残留退出 0，有残留退出 1（可进 CI）
python <skill>/scripts/compliance_cli.py verify --rules compliance/rules.json --in chapters/
```

`apply` 默认只做 L0/L1/L2；`strategy: "rewrite"` 的命中**不改原文**，写入待改写队列（`--mark` 可在文中插入 `【待改写】` 标记，默认关闭）。

### ⑤ 句级改写并回填

对 `rewrite-queue.md` 中每一项：

1. 用 `assets/prompts/sentence-rewrite.md` 让 Agent 结合前后文改写，保持情节功能、因果、信息量、情绪强度。
2. 把「原句 → 改写 → 理由 → 情节功能 → 章节」写入 `compliance/rewrite-map.md` 的句级表。
3. 重新 `verify`，直到零残留。

剧情检查清单（S1–S7）见 `references/narrative-continuity.md`，交付前逐条过。

---

## 三、分层替换策略（选择口径）

| 层级 | 策略值 | 何时用 | 代价 |
| --- | --- | --- | --- |
| L0 | `mask` | 平台硬禁、必须消失且无法自然改写 | 可读性最差，等长保留排版 |
| L1 | `replace` | 有稳定同义/委婉表达（默认） | 几乎无损 |
| L2 | `alternatives` | 一词多语境，需要按风格选词 | 依赖规则质量 |
| L3 | `rewrite` | 词级替换会导致语法/指代/因果断裂 | 需 Agent 参与，最慢但最保剧情 |
| — | `keep` | 只监控不改（观察期/灰度） | 不解决合规 |

升级到 L3 的触发条件、`alternatives` 稳定选词与自污染防护见 `references/replacement-strategies.md`。

---

## 四、脚本速查

以下命令在**内容项目根目录**执行，`<skill>` 指技能安装目录（如 `~/.codebuddy/skills/content-compliance-rewriter`）。所有 `compliance/...`、`chapters/` 路径均相对项目根目录；若在技能目录执行，需改成项目绝对路径。

| 子命令 | 作用 | 关键参数 |
| --- | --- | --- |
| `init` | 在项目下建 `compliance/` 项目模板 | `--dest`、`--force`、`--profile` |
| `scan` | 只扫描并出报告 | `--rules`、`--in`、`--format md\|json`、`--report`、`--categories`、`--min-severity` |
| `apply` | 应用 L0–L2 替换 | `--in-place`/`--out`、`--dry-run`、`--diff`、`--map-json`、`--rewrite-queue`、`--mark` |
| `verify` | 复查残留 | 同上，零残留退出 0 |
| `lint` | 规则包体检 | `--strict`、`--json` |

退出码：`0` 成功且无残留；`1` 有命中/残留或规则错误；`2` 参数或 IO 错误。`keep` 策略只监控，不计入命中/残留。
目录模式默认只处理文本扩展名，自动跳过 `.git`、`node_modules`、`compliance/`、`__pycache__`、`.bak`。完整参数与编码/备份说明见 `scripts/README.md`。

---

## 五、项目级产物（一致性保证）

```
<内容项目>/
└── compliance/
    ├── rules.json          # 规则包（extends 基础词库 + 项目自定义）
    ├── lexicon.base.json   # 内置分类词库副本（可整体替换为团队词库）
    ├── rewrite-map.json    # 机器可读的已确认替换（apply 读取，优先级最高）
    ├── rewrite-map.md      # 人读：词级映射表 + 句级改写表（理由/情节功能）
    ├── scan-report.md      # 命中汇总、明细、残留结论
    └── chapters/           # 每章处理记录与人工复核
```

- **同一词全书统一**：`alternatives` 用 `sha1(rule_id + 原词 + 风格)` 稳定选词；人工确认后写入 `rewrite-map.json`，后续 `apply` 以映射优先于规则。
- **不重复改写**：已替换片段不参与下一轮匹配；`apply` 连续执行两次结果一致。
- **可定位**：报告给到「文件:行:列 + 12 字上下文」，不倾倒大段原文。

---

## 六、资源索引

| 需要什么 | 读哪里 |
| --- | --- |
| 端到端流程与人工确认点 | `references/workflow.md` |
| 规则包字段、优先级、冲突、版本迁移 | `references/rule-schema.md` |
| 归一化、AC 自动机、最长匹配、白名单 | `references/matching-algorithm.md` |
| L0–L3 选择器与升级条件 | `references/replacement-strategies.md` |
| 剧情完整度 S1–S7 检查表 | `references/narrative-continuity.md` |
| 思考过程/最终输出双通道 | `references/output-channels.md` |
| 内置分类与扩展方式 | `references/categories.md` |
| 与写作技能/流式 API 集成 | `references/integration.md` |
| 规则包 Schema | `assets/rules.schema.json` |
| 内置词库 | `assets/lexicon.base.json` |
| 项目模板 | `assets/project-template/` |
| 提示词模板 | `assets/prompts/` |
| 引擎与 CLI | `scripts/compliance_core.py`、`scripts/compliance_cli.py` |
