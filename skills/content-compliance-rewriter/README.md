# content-compliance-rewriter

用**本地 SQLite 语料库**做内容合规降敏：规则与替换词按内容风格分库存放，文章制品只保留 `${{"库名"."规则id"}}` 占位符，再由本地脚本渲染成最终文本。库改一次，历史文章重渲染即可全文同步，**全程不调用大模型**。

解决的痛点：

- JSON 规则包越改越乱、多套风格互相污染 → **一个 `.db` 一个语料库**，路径自己管。
- 替换词散落在文章里，词库更新无法回溯 → 制品只存**占位符**，`render` 时取库中当前值。
- 每次润色都要模型重写全文，浪费 token → 匹配/渲染都是**确定性本地脚本**（Python 标准库，含 `sqlite3`）。

## 安装

技能源目录是 `my-skills/skills/content-compliance-rewriter`（进 git）。要让 CodeBuddy 加载它，复制到用户技能目录：

```powershell
Copy-Item -Recurse -Force "F:\Develop\www\myTools\my-skills\skills\content-compliance-rewriter" "$env:USERPROFILE\.codebuddy\skills\"
```

> 本技能不自动安装副本；需要更新时重新执行上面的命令。执行层只依赖 **Python 3.8+ 标准库**，无需 pip。

## 快速开始

```bash
cd <你的内容项目>

# 1. 建一个语料库（写入内置基础词库：85 条规则 / 7 分类 / 8 条白名单）
python <skill>/scripts/compliance_cli.py db init --db novel=./db/novel.db --seed base --profile novel,urban

# 2. 体检
python <skill>/scripts/compliance_cli.py db check --db novel=./db/novel.db --strict

# 3. 扫描（只读，有可处理命中退出 1）
python <skill>/scripts/compliance_cli.py scan --db novel=./db/novel.db --in chapters/ \
  --report compliance/scan-report.md

# 4. 生成占位符制品（预演先看 diff）
python <skill>/scripts/compliance_cli.py tokenize --db novel=./db/novel.db --in chapters/ \
  --in-place --dry-run --diff

python <skill>/scripts/compliance_cli.py tokenize --db novel=./db/novel.db --in chapters/ \
  --in-place --report compliance/token-report.md \
  --rewrite-queue compliance/rewrite-queue.md

# 5. 渲染为最终文本
python <skill>/scripts/compliance_cli.py render --db novel=./db/novel.db --in chapters/ \
  --out final/

# 6. 复查（先渲染再扫描；零残留退出 0）
python <skill>/scripts/compliance_cli.py verify --db novel=./db/novel.db --in chapters/
```

制品示例（`chapters/第01章.md`）：

```
他${{"novel"."violence.kill.01"}}了对方，${{"novel"."gore.corpse.01"}}倒在
${{"novel"."gore.blood.01"}}里。
```

`render` 之后才会变成「他了结了对方，遗骸倒在深色水痕里。」这类可直接交付的文本。

## 三个典型用法

**小说降敏（保剧情）**：每部书/每种风格建一个库；`rewrite` 规则只产出占位符与待复核队列，按 `assets/prompts/sentence-rewrite.md` 改写后**更新库里的 `replacement`**，再重渲染。

**营销文案合规**：单独建 `ads.db`，只放广告法极限词；`--categories advertising` 控制范围，避免误伤正文。

**UGC 批量巡检**：`scan --format json` 接 CI，有可处理命中即退出 1（`keep` 仅监控）；确认后再 `tokenize`。

## 占位符与渲染规则

| 形式 | 用途 |
| --- | --- |
| `${{"库名"."规则id"}}` | 输出标准形式（普通替换 / alternatives / L3 建议） |
| `${{"库名"."规则id"\|len=4}}` | `mask` 遮盖，渲染为 `maskChar × 4` |
| `${{库名.规则id}}` | 简写，渲染器兼容（不接受输出） |

- 取值顺序：`replacement` → `styles[profile]` → `alternatives[0]`。
- 原文里的 `${{` 会转义为 `\${{`，渲染时还原；重复 `tokenize` 幂等。
- 缺库/缺规则/缺 `len` → 报错并给出「行:列」，可用 `--keep-unresolved` 保留占位符继续输出。

## 多库

```bash
python <skill>/scripts/compliance_cli.py tokenize \
  --db base=./db/base.db --db novel=./db/novel.db --in chapters/
```

- 每个库独立加载规则与白名单；白名单只在所属库生效。
- 跨库同区间冲突：`priority` 高 → 命中更长 → `--db` 顺序靠前。
- 跨库允许规则 id 重名，占位符用库名区分。

## 目录

```
content-compliance-rewriter/
├── SKILL.md                  # 触发条件、五阶段流程、占位符契约、命令速查
├── references/               # 8 篇：工作流 / 数据库 schema / 匹配算法 /
│                             #   分层策略 / 剧情连续 / 双通道 / 分类 / 集成
├── assets/
│   ├── db/schema.sql         # SQLite 建表语句
│   ├── db/seed.base.sql      # 内置基础词库种子（db init --seed base）
│   ├── project-template/     # compliance/ 项目模板（仅文档骨架）
│   └── prompts/              # 生成前约束 / 生成后自检 / 句级改写
└── scripts/
    ├── compliance_core.py        # 纯函数：归一化、AC 自动机、冲突消解、体检
    ├── compliance_db.py          # SQLite 读写、多库合并、统计
    ├── compliance_placeholder.py # 占位符编码/解析/转义/渲染
    ├── compliance_cli.py         # db / scan / tokenize / render / verify
    └── tests/                    # 零依赖用例（匹配 / 占位符 / 库 / CLI）
```

## 2.0 破坏性变更

- 规则来源只剩 SQLite：**不再读取** `rules.json` / `lexicon.base.json`，也不提供 JSON→SQLite 自动迁移。
- 输出从「直接替换」改为「占位符」：`apply` 更名 `tokenize`（`apply` 暂保留为别名并打印提示）。
- 删除 `rewrite-map.json/.md`：统一替换由数据库承担。
- `--rules` 参数移除，改用可重复的 `--db 库名=路径`。

## 已知限制

- **隐藏的内部思维链无法被脚本拦截**：只能通过生成前约束；可见 reasoning 可一并过引擎。
- **L3 句级改写不自动完成**：脚本只给待改写清单，需要 Agent/人工确认后回写数据库。
- **内置词库是示例规模**：生产请以团队/平台词库为准，用 SQL 增删改。
- **不做语义审核**：只按规则匹配，不能判断反讽、医学语境或引用；用白名单与 `keep` 处理例外。
- **库需自行维护**：技能不管理 `.db` 的版本、备份与并发写入。
