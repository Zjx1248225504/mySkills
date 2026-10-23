# content-compliance-rewriter

按事先规划好的规则包，把 AI 生成内容里的敏感词与预设字符替换为合规表达，**同时作用于思考过程与最终正文**，并用分层策略避免「换完词剧情断了」。

解决的问题：模型语料里某类风格样本不足时，容易生成平台/广告法不允许的表述；人工删词又会让句子缺主语、丢因果、前后文用词漂移。这个 skill 把这件事拆成可复用的四层：

1. **规则资产**：JSON 规则包 + 内置分类词库（可覆盖、可追加），支持「题材/风格叠加层」。
2. **生成前约束**：把禁用词、首选替换、世界内委婉语写进提示词，先降低命中率。
3. **生成后确定性替换**：AC 自动机 + 归一化 + 白名单 + 优先级消解，脚本可复现、可进 CI。
4. **复查与回填**：`verify` 暴露残留；无法词级替换的句子进入 L3 改写队列，由 Agent 保剧情改写后回填映射。

> 内容降敏的方式（血腥暴力关键字替换抹除、擦边替换抹除、辱骂替换、恐怖替换抹除、极限词合规、导流词收敛）。不内置政治/宗教/法律词条。

## 安装

技能源目录是 `my-skills/skills/content-compliance-rewriter`（进 git）。要让 CodeBuddy 加载它，复制到用户技能目录：

```powershell
Copy-Item -Recurse -Force "F:\Develop\www\myTools\my-skills\skills\content-compliance-rewriter" "$env:USERPROFILE\.codebuddy\skills\"
```

> 本技能不自动安装副本，避免两份目录漂移；需要更新时重新执行上面的命令。

执行层只依赖 **Python 3.8+ 标准库**，无需 pip 安装任何包。

## 快速开始

```bash
cd <你的内容项目根目录>

# 1. 初始化 compliance/（rules / lexicon / rewrite-map / scan-report / chapters）
python <skill>/scripts/compliance_cli.py init --dest .

# 2. 体检规则包（重复 id、非法正则、替换词自污染）
python <skill>/scripts/compliance_cli.py lint --rules compliance/rules.json

# 3. 先看命中，不改文件
python <skill>/scripts/compliance_cli.py scan --rules compliance/rules.json --in chapters/ \
  --format markdown --report compliance/scan-report.md

# 4. 预演替换（输出 unified diff）
python <skill>/scripts/compliance_cli.py apply --rules compliance/rules.json --in chapters/ \
  --in-place --dry-run --diff

# 5. 正式替换（自动 .bak 备份，写映射与待改写队列）
python <skill>/scripts/compliance_cli.py apply --rules compliance/rules.json --in chapters/ \
  --in-place --map-json compliance/rewrite-map.json \
  --rewrite-queue compliance/rewrite-queue.md \
  --report compliance/scan-report.md

# 6. 复查：零残留退出 0，有残留退出 1
python <skill>/scripts/compliance_cli.py verify --rules compliance/rules.json --in chapters/
```

## 三个典型用法

**小说降敏（保剧情）**：`init` 后把 `meta.profile` 设为 `["novel","xuanhuan"]`，在 `rules.json` 给「杀死/血泊/尸体」类配置 L1 替换与 `styles.xuanhuan` 委婉语；`apply` 后处理 `rewrite-queue.md` 里的 L3 句子，按 `assets/prompts/sentence-rewrite.md` 改写并回填 `rewrite-map.md`，再 `verify`。

**营销文案合规**：内置「广告法极限词」分类（最好、最强、最低价、100% 等；不含裸「最」「第一」这类高误伤词）走 L1；`--categories advertising` 只处理该类，避免误伤正文。

**UGC 批量巡检**：`scan --format json` 接入 CI，有可处理命中即退出 1（`keep` 仅监控）；`keep` 策略用于观察期——只统计不修改。

## 目录

```
content-compliance-rewriter/
├── SKILL.md                    # 触发条件、五阶段流程、双通道口径、脚本速查、边界
├── references/                 # 9 篇：工作流 / 规则 Schema / 匹配算法 / 分层策略 /
│                               #        剧情连续 / 双通道 / 分类词库 / 集成 / 边界
├── assets/
│   ├── rules.schema.json       # 规则包 JSON Schema（draft-07）
│   ├── lexicon.base.json       # 内置分类词库（示例规模，可整体替换）
│   ├── project-template/       # compliance/ 项目模板
│   └── prompts/                # 生成前约束 / 生成后自检 / 句级改写
└── scripts/
    ├── compliance_core.py      # 纯函数引擎（无 IO，无打印）
    ├── compliance_cli.py       # init / scan / apply / verify / lint
    ├── README.md               # 参数、退出码、编码与备份说明
    └── tests/                  # 零依赖用例（匹配 / 替换 / 规则 / CLI 全链路）
```

## 已知限制

- **隐藏的内部思维链无法被脚本拦截**：只能通过生成前约束；可见的 reasoning 字段可一并过引擎。
- **L3 句级改写不自动完成**：纯规则无法保证语义等价，脚本只给待改写清单，需要 Agent 或人工确认。
- **内置词库是示例规模**：生产使用请以团队/平台词库为准，通过 `extends` 或 `lexicon.base.json` 替换。
- **不做语义审核**：只按规则匹配，不能判断反讽、医学语境或引用；用白名单与 `keep` 策略处理例外。
