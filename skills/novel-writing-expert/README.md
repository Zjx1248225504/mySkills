# novel-writing-expert · 小说写作专家

按小说类型注入「专家预设 + 原创文风语料」的写作技能。给一个类型和一句需求，产出可直接执行的创作提示词，并按该类型的要求与文风写作。

## 它解决什么问题

通用模型写小说容易写成同一种腔调：无论仙侠还是犯罪，都是短句 + 情绪直陈 + 总结收尾。本技能把「类型」拆成两层可复用资产：

1. **专家预设**（`presets/`）——人设句、世界观规则、人物要求、冲突节奏、开篇钩子、雷区。
2. **文风语料**（`styles/`）——语言质地、句式正反例、意象词表、对白规则、3~5 段原创示范段落、禁用清单、可调参数。

生成前先拼装成完整提示词，生成后按清单自检，避免风格回落到通用腔。

## 边界

| 负责 | 不负责 |
|---|---|
| 类型识别、主/副类型判定 | 分卷大纲规划 |
| 专家预设与提示词拼装 | `.learnings/` 连续性记忆 |
| 文风约束与原创语料 | 多维度章节审查、情节图解 |
| 写作执行与质量自检 | 断点续跑 |

长期连续创作（大纲 + 记忆 + 审查）请配合 `webnovel-crafter` 使用，本技能不与它重叠。

## 目录

```
novel-writing-expert/
├── SKILL.md                      # 入口：路由与执行规则
├── README.md                     # 本文件
├── manifest.json                 # 类型注册表（唯一真源）
├── presets/                      # 10 个启用类型的专家预设 + demo.md（预留模板示范）
├── styles/                       # 10 个启用类型的文风语料 + demo.md
├── references/
│   ├── genre-index.md            # 类型识别、歧义消解、混合规则
│   ├── prompt-assembly.md        # 提示词拼装协议（模板 + 变量 + 强度档位）
│   ├── style-guide.md            # 通用文风维度与 AI 味清单
│   ├── combining-genres.md       # 类型融合配方
│   ├── extending.md              # 扩展指南
│   └── quality-checklist.md      # 写作前/后清单与评分
├── assets/
│   ├── PRESET-TEMPLATE.md        # 预设空白表单（复制到 presets/）
│   └── STYLE-TEMPLATE.md         # 语料空白表单（复制到 styles/）
└── scripts/validate_manifest.py  # 结构校验（纯标准库）
```

## 已支持类型

| 类型 | id | 子类型（节选） |
|---|---|---|
| 仙侠修真 | `xianxia` | 古典仙侠、凡人流、宗门流、剑修、丹修、洪荒 |
| 武侠 | `wuxia` | 传统武侠、江湖恩怨、朝堂武侠、复仇流、镖局行 |
| 都市 | `urban` | 都市异能、商战职场、校园、娱乐圈、神医、赘婿 |
| 言情 | `romance` | 现代/古代言情、甜宠、虐恋、破镜重圆、先婚后爱 |
| 悬疑 | `suspense` | 本格推理、社会派、心理悬疑、刑侦、无限流、怪谈 |
| 犯罪 | `crime` | 警匪缉毒、卧底、黑帮江湖、经济犯罪、法理博弈 |
| 犯罪情色 | `erotic-crime` | 奸杀犯罪、艳尸流、官能悬疑、强取豪夺、偷情出轨（时代不限） |
| 玄幻 | `fantasy` | 东方玄幻、异世大陆、斗气魔法、学院流、系统流、争霸流 |
| 历史架空 | `historical` | 王朝争霸、朝堂权谋、种田基建、军事战争、世家门阀 |
| 穿越 | `timetravel` | 古代穿越、异世穿越、快穿、穿书、系统流、平行世界 |

完整关键词、别名、子类型见 `manifest.json`。

> 另有预留模板类型 `demo`（示例题材）：`presets/demo.md` + `styles/demo.md` 是把七章预设、十章语料逐节写满的完整样例，`enabled: false` 不参与识别，仅用于新增类型时复制参考。

## 用法

技能由 Agent 自动触发；也可以直接说：

- `写一段仙侠，主角是外门杂役，2500 字`
- `给我一份犯罪小说的专家提示词`
- `写一段犯罪情色，奸杀线，3500 字`
- `古风背景的犯罪情色，宅院，被撞破那种`
- `都市 + 言情，写个职场相处的片段`
- `这个悬疑开头的文风不对，换成更冷硬的`
- `新增一个「末日废土」类型`

流程：识别类型 → 只加载 1 份 preset + 1 份 style → 拼装提示词 → 写作 → 自检。

## 扩展

新增类型三步：

1. `manifest.json` 的 `genres` 追加条目（`id`/`name`/`persona`/`aliases`/`keywords`/`subgenres`）。
2. 复制 `presets/demo.md` → `presets/<id>.md`、`styles/demo.md` → `styles/<id>.md`（结构已写满的完整样例），按文件头的替换清单整体换掉内容；也可改用 `assets/PRESET-TEMPLATE.md` / `assets/STYLE-TEMPLATE.md` 空白表单。
3. 运行校验。

```bash
python scripts/validate_manifest.py           # 全量校验
python scripts/validate_manifest.py --list    # 列出类型
python scripts/validate_manifest.py --strict  # 警告也视为失败
```

对照样例：`presets/demo.md`（每个小节都写「要求 + 本例怎么填」）与 `styles/demo.md`（四段原创示范段落）。颗粒度与语料规范见 `references/extending.md` 第四节。

## 约定

- **原创语料**：所有示范段落为本技能原创，不摘录任何已有作品；不提供可操作的危险手法细节。
- **上下文经济**：一次只加载 1 个类型的两份文件，禁止批量读取 `presets/`、`styles/`。
- **唯一真源**：类型清单只在 `manifest.json` 维护，文档不重复词表。
- **可扩展**：新增类型不改代码，只加数据文件 + 跑校验。
