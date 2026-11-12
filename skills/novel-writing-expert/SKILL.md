---
name: novel-writing-expert
description: "按小说类型为 Agent 注入「专家预设 + 原创文风语料」的写作技能。内置仙侠修真、武侠、都市、言情、悬疑、犯罪、犯罪情色、玄幻、历史架空、穿越十大类型，每种类型提供可直接复制的专家人设（你是一位擅长创作XXX小说的专家。请按照以下要求创作：）、分条创作要求与含 3~5 段原创示范段落的文风参考。适用场景：(1) 按指定类型/题材写小说、写章节、写片段；(2) 需要某类型的专家化提示词或提示词模板；(3) 指定、切换或混合类型与文风；(4) 查询某类型的写作要点、套路与雷区；(5) 新增类型、扩展预设或补充文风语料。本技能只负责预设与文风（prompt 注入层），不接管大纲规划、连续性记忆与章节审查。Use when users ask to write a novel, write web fiction, 写小说/写网文/按类型写作/换文风, or mention 仙侠/武侠/都市/言情/悬疑/犯罪/情色/官能/艳尸/玄幻/历史架空/穿越 with writing intent."
license: MIT
metadata:
  author: my-skills
  version: "1.2.0"
  language: zh-CN
  category: creative-writing
  tags: "novel, fiction, creative-writing, genre, persona, style-corpus, prompt-injection, 小说, 网文, 类型小说, 专家预设, 文风语料"
---

# 小说写作专家 Novel Writing Expert

类型化写作的**预设与语料注入层**：先确认小说类型，再加载对应「专家预设 + 文风语料」，拼装成一份可直接执行的创作提示词，然后按该预设写作。

## 能力边界

| 做 | 不做 |
|---|---|
| 类型识别、主/副类型判定 | 分卷大纲规划、章节任务拆解 |
| 输出专家预设与人设提示词 | `.learnings/` 连续性记忆维护 |
| 输出创作要求清单与雷区 | 多维度章节审查、情节图解 |
| 提供原创文风语料与描写范式 | 剧情数据持久化与断点续跑 |

用户若同时需要「长篇连续创作、记忆、审查」，先完成本技能的预设注入与写作，再提示可另启 `webnovel-crafter`；**不要自行实现**大纲与记忆体系。

## 资源结构

```
novel-writing-expert/
├── manifest.json          # 类型注册表，唯一真源（id/别名/关键词/子类型/文件路径）
├── SKILL.md               # 本文件：路由与执行规则
├── presets/<id>.md        # 每个类型一份专家预设（人设 + 创作要求 + 子类型差异 + 雷区）
├── styles/<id>.md         # 每个类型一份文风语料（规则 + 原创示范段落）
├── references/            # 协议层：怎么识别、怎么拼、怎么混、怎么扩、怎么验
├── assets/                # 新增类型所用的两个模板
└── scripts/validate_manifest.py
```

## 执行流程

### 第 1 步：识别类型

1. 读 `manifest.json`，用 `aliases` 精确匹配，再用 `keywords` 命中计数打分；用户显式说出的类型永远优先。
2. 输出一段极简判定：`主类型：<name>（<id>）｜副类型：<name>…｜依据：<命中的词>`。
3. 置信度规则、歧义消解、混合类型的融合方式见 `references/genre-index.md`。
4. 无任何命中时**不要**臆造类型：按 `references/extending.md` 现场新建，或复用最接近类型并在回复开头声明假设。

### 第 2 步：按需加载（硬性）

- 只读 **1 份** `presets/<主类型id>.md` 与 **1 份** `styles/<主类型id>.md`。
- 副类型**只读** `manifest.json` 中该条目的 `subgenres` / `keywords`，需要用其规则时再单独打开对应文件，最多 2 个副类型。
- 禁止一次性读取 `presets/` 或 `styles/` 全量；禁止把多类型语料同时塞进上下文。

### 第 3 步：拼装提示词

按 `references/prompt-assembly.md` 的模板拼装，产物必须包含：

1. **专家人设**——原样使用 `manifest.json` 的 `persona`（格式固定为「你是一位擅长创作XXX小说的专家。请按照以下要求创作：」）。
2. **创作要求**——类型预设中的分条要求（世界观、人物、冲突节奏、语言风格、硬性禁忌）。
3. **文风约束**——从 `styles/` 提炼 5~8 条可执行约束（句长、意象、对白、禁词），不要整篇复制。
4. **本次任务槽位**——篇幅、视角人称、主角设定、必须包含/禁止出现的情节、输出格式。

拼装结果默认直接展示给用户复制，也用于自己后续写作时自我约束。

### 第 4 步：执行写作

- 严格遵守第 3 步刚拼好的约束；示范段落只学**句法与质感**，不得照抄原句、专名或桥段。
- 用户明确指定视角/人称/篇幅时以用户为准；与预设冲突时先照办，再一句话说明偏离了哪条预设。
- 写作中的通用红线见 `references/quality-checklist.md` 的「写作前」部分。

### 第 5 步：自检

交稿前按 `references/quality-checklist.md` 的「写作后」清单自检：文风一致性、类型要素到位、AI 味、信息密度、禁忌。发现硬伤先修再交。

## 类型速查

| 类型 | id | 典型触发词 |
|---|---|---|
| 仙侠修真 | `xianxia` | 仙侠、修真、修仙、筑基、金丹、宗门、飞升 |
| 武侠 | `wuxia` | 武侠、江湖、内力、镖局、侠客、门派 |
| 都市 | `urban` | 都市、职场、商战、总裁、赘婿、兵王、神医 |
| 言情 | `romance` | 言情、甜宠、虐恋、追妻、破镜重圆、先婚后爱 |
| 悬疑 | `suspense` | 悬疑、推理、密室、凶手、怪谈、无限流 |
| 犯罪 | `crime` | 犯罪、警匪、卧底、缉毒、黑帮、法庭 |
| 犯罪情色 | `erotic-crime` | 情色、色情、官能、奸杀、艳尸、偷情、丝袜 |
| 玄幻 | `fantasy` | 玄幻、异界、斗气、魔法、神魔、学院、争霸 |
| 历史架空 | `historical` | 历史、架空、朝堂、权谋、变法、边关、种田 |
| 穿越 | `timetravel` | 穿越、穿书、快穿、系统、重生、回到过去 |

> 另有预留模板类型 `demo`（示例题材，`enabled: false`，**不参与识别**）：`presets/demo.md` + `styles/demo.md` 是把七章/十章结构逐节写满的完整样例，仅供新增类型时对照复制。

完整关键词与子类型表以 `manifest.json` 为准（不要在文档里维护第二份词表）。

## 扩展新类型

三步，缺一不可：

1. `manifest.json` 的 `genres` 追加一条（`id` 小写短横线、`persona` 用 `conventions.personaTemplate` 生成、填 `aliases`/`keywords`/`subgenres`）。
2. 复制 `presets/demo.md` → `presets/<id>.md`，`styles/demo.md` → `styles/<id>.md`（`demo` 是预留的模板示范，`enabled: false`，按文件头的「替换清单」整体替换内容）；也可用空白表单 `assets/PRESET-TEMPLATE.md` / `assets/STYLE-TEMPLATE.md`。
3. 运行 `python scripts/validate_manifest.py`，0 错误才算完成。

细则与语料写作规范见 `references/extending.md`；`presets/demo.md` + `styles/demo.md` 是可对照的完整样例（含逐节「要求 + 本例」）。模板内已列出必需章节，缺章节会被校验脚本判错。

## 硬约束

1. 只用原创语料：不引入任何受版权保护的作品原文，示范段落由本技能原创撰写。
2. 不照抄示范段落；不把多个类型的语料混读进上下文。
3. 不虚构未收录的类型；扩展时同步更新 `manifest.json` 与校验结果。
4. 犯罪类只写动机、侦破与法理张力，不提供可操作的危险手法细节（制毒配方、爆炸物制作、真实入侵步骤等一律不写）。
5. 正文中不出现「以下是」「综上所述」「让我们」这类元叙述与总结式收尾。

## 校验

```bash
python scripts/validate_manifest.py            # 全量校验
python scripts/validate_manifest.py --list     # 只列出已注册类型
```
