# webnovel-crafter

**通用化小说生成器** — 一个 [Agent Skill](https://agentskills.io)，让 AI 代理根据用户提供的方向自动生成章节制通用化小说（支持爽文、都市、修仙、玄幻、科幻、悬疑、言情等多题材）。

[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-compatible-blue)](https://agentskills.io)
[![ClawdHub](https://img.shields.io/badge/ClawdHub-published-green)](https://github.com/kimo/webnovel-crafter)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

## 功能特性

- **智能提示词生成** — 用户只需提供一句话方向（如"都市修仙"或"悬疑推理"），自动补全为完整的创作提示词
- **分章节生成** — 逐章创作，每章长度可变（默认 5000 字，生成前确认），章章有高光，层层递进
- **记忆系统** — 通过 `.learnings/` 记录角色、地点、情节，确保前后一致不穿帮
- **关键情节图解** — 自动生成人物关系图、势力分布图、等级体系图（Mermaid 格式）
- **失败记录** — 生成问题自动记录，持续优化创作质量
- **多题材支持** — 都市、修仙、玄幻、科幻、悬疑、言情等，可按专项题材加载专属参考（见 references/GENRES.md）
- **导入已有小说** — 支持把已有正文（含非本技能生成）反向初始化 `.learnings/` 记忆：自动从散文抽取角色 / 地点 / 情节 / 伏笔 / 世界观，推断题材并经你确认后写入 `题材配置.md`，生成复盘大纲与章节规划，跑一致性校验，即可无缝续写
- **灵感续写（多分支）** — 卡文或关键抉择前，基于记忆发散 3-5 个后续剧情分支（含前提 / 转折 / 爽点 / 伏笔回收 / 评分），Mermaid 分支树对比，选定后自动落盘进章节规划再续写（见 assets/BRANCH-INSPIRATION.md）

## 快速开始

### 安装

**从团队聚合仓库安装（推荐）：**

本技能已纳入团队技能聚合仓库 [mySkills](https://github.com/Zjx1248225504/mySkills)，仓库内路径为 `skills/webnovel-crafter/`。将整个 `webnovel-crafter/` 目录复制到对应平台的技能目录即可：

- **CodeBuddy**：复制到项目或用户级 `.codebuddy/skills/`
- **WorkBuddy**：复制到 `skills/` 目录
- **Trae（国内版）**：复制到 `~/.trae-cn/skills/`
- **Claude Code**：复制到项目 `.claude/skills/` 或用户级 `~/.claude/skills/`
- **Cursor**：复制到项目 `.cursor/skills/` 或用户级 `~/.cursor/skills/`

```bash
git clone git@github.com:Zjx1248225504/mySkills.git
# 然后将 skills/webnovel-crafter/ 目录复制到上面对应平台的 skills 目录即可
```

**通过 ClawdHub（原始发布源）：**

```bash
clawdhub install webnovel-crafter
```

**手动安装：**

```bash
git clone https://github.com/kimo/webnovel-crafter.git ~/.openclaw/skills/webnovel-crafter
```

**Cursor / Claude Code：**

将 `webnovel-crafter/` 目录放入项目根目录的 `skills/` 文件夹中即可。

### 使用

1. 告诉 AI 你想写什么类型的小说：

   > "帮我写一个废柴少年获得炼丹系统后逆袭的修仙小说"

2. AI 自动完善提示词，生成大纲，请你确认

3. 确认后逐章生成，每章输出为独立 md 文件

4. 角色、地点、情节自动记录，确保故事连贯

5. 写作卡文或想对比多种走向时，随时说"灵感续写"，AI 发散多个候选剧情分支供你选择

### 初始化新小说

记忆与章节默认创建在**当前所在的小说项目目录**（即运行命令时的工作目录）。最简便的方式是让 AI 代理直接在你的小说项目根目录创建 `output/` 与 `.learnings/`；也可使用可选脚本：

```bash
# 在当前目录初始化（默认项目根目录 = 当前目录）
./scripts/init-novel.sh 我的小说名

# 指定项目目录
./scripts/init-novel.sh 我的小说名 --project /path/to/my-novel

# 清空旧数据后重新开始
./scripts/init-novel.sh 我的小说名 --clean
```

> Windows 用户：脚本为 bash 编写，请用 Git Bash / WSL / MSYS2 运行，或直接让 AI 代理初始化。

### 导入已有小说

如果你已经写了一部分（甚至整部）小说，想用本技能接管记忆系统与续写：

1. 告诉 AI 你的小说正文所在目录（未指定时默认尝试 `output/`，否则请提供路径，支持 `.md` / `.txt` 散文）
2. AI 扫描并按章节排序，分批从散文中抽取角色 / 地点 / 情节 / 伏笔，回填 `.learnings/`
3. 全书读完后 AI 补全世界观并推断题材，**经你确认**后才写入 `题材配置.md`
4. 生成复盘大纲与章节规划，跑一致性校验，即可无缝进入续写

> 导入为纯 Agent 工作流，无需脚本；详细抽取规则见 [assets/IMPORT-NOVEL.md](assets/IMPORT-NOVEL.md)。

### 提示词模板（快速上手）

如果你不确定该对 AI 说什么，本技能在 `prompts/` 目录提供**各场景可直接复制的提示词模板**：从"新建小说"到"灵感续写"共 10 个，覆盖完整工作流。每个模板含可复制的提示词、可选定制项与预期产出。

- 目录索引与用法：[`prompts/README.md`](prompts/README.md)
- 新手建议：依次使用 `00-新建小说` → `01-大纲规划` → `02-卷级章节规划` → `03-逐章生成`，即可产出开头几章
- 续写老书：直接用 `06-续写恢复` 或 `07-导入已有小说`；卡文时用 `08-灵感续写`
- 这些模板是"你该对 AI 说什么"，与 `assets/` 下给 AI 的执行细则模板不同

## 目录结构

```
webnovel-crafter/                    # 技能目录（只读资产，随技能分发，不要写入小说数据）
├── SKILL.md                    # 主文件：完整工作流和创作规范
├── prompts/                   # 用户提示词模板（各场景可直接复制上手，见 prompts/README.md）
├── assets/
│   ├── PROMPT-TEMPLATE.md      # 提示词生成模板
│   ├── CHAPTER-TEMPLATE.md     # 章节生成模板
│   ├── LEARNINGS-TEMPLATE.md   # 记忆文件模板
│   ├── IMPORT-NOVEL.md         # 导入已有小说·抽取细则（反向初始化 .learnings）
│   └── BRANCH-INSPIRATION.md   # 灵感续写·多分支剧情发散细则
├── references/
│   ├── GENRES.md               # 题材专项登记索引
│   ├── genre-shuangwen.md      # 爽文题材专项参考
│   ├── prompt-guide.md         # 提示词完善指南
│   ├── plot-structures.md      # 爽文题材情节结构参考（专项）
│   └── examples.md             # 完整示例集
└── scripts/
    └── init-novel.sh           # 初始化脚本（可选）

<你的小说项目目录>/                # 由用户持有，随单部小说创建（运行创作任务的工作目录）
├── output/                     # 生成的章节输出目录（提示词/大纲/各章节/图解）
└── .learnings/                 # 记忆系统（角色/地点/情节/世界观/错误/审查）
    ├── CHARACTERS.md           # 角色档案
    ├── LOCATIONS.md            # 地点档案
    ├── PLOT_POINTS.md          # 关键情节档案
    ├── STORY_BIBLE.md          # 世界观设定
    ├── 题材配置.md             # 专项题材登记与加载配置（多题材支持）
    ├── ERRORS.md               # 生成错误日志
    └── 审查记录.md             # 章节审查记录
```

> **重要**：记忆目录 `.learnings/` 与章节输出 `output/` 都位于**你的小说项目根目录**，而非技能安装目录。这样每部小说都有独立、互不干扰的记忆空间。

> **关于本仓库内的 `.learnings/`**：技能目录 `webnovel-crafter/.learnings/` 仅作为**文档示例 / 模板占位**，展示记忆文件的结构与字段规范，并非真实小说数据。真实创作时请在小说项目根目录初始化（见上文），请勿把小说数据写入技能安装目录。详见该目录内的 `README.md`。

## 工作流

```
用户提供方向 → 自动完善提示词 → 生成大纲 → 逐章创作 → 输出 md 文件
                                              ↕
                                     .learnings/ 记忆系统
                                   （角色/地点/情节/世界观）
```

## 记忆系统

每次生成新章节前，AI 代理会自动读取记忆文件：

| 文件 | 作用 |
|------|------|
| `CHARACTERS.md` | 防止角色穿帮（已死复活、等级倒退） |
| `LOCATIONS.md` | 保持空间描写一致 |
| `PLOT_POINTS.md` | 管理伏笔的埋设与回收 |
| `STORY_BIBLE.md` | 守护世界观设定不自相矛盾 |
| `题材配置.md` | 登记启用的专项题材并控制其参考加载（多题材支持） |
| `ERRORS.md` | 记录问题，避免重蹈覆辙 |

## 支持的题材

本技能定位为**通用化小说生成器**，内置通用创作规范（`SKILL.md`）；各题材的专属要素、套路、节奏、禁忌以"专项"形式按需加载，互不干扰。

专项以"登记索引 + 专项参考"形式管理，详见 [references/GENRES.md](references/GENRES.md)：

- **爽文**（已就绪）— 都市爽文、修仙爽文、系统流、废柴逆袭等以"情绪爽感"为核心的题材 → references/genre-shuangwen.md
- **其他题材**（言情 / 悬疑 / 科幻 / 历史 / 西幻 / 玄幻）— 已预留占位，可按需启用或新增专项

> 启用列表写入项目级 `.learnings/题材配置.md`；新增专项：创建 `references/genre-<slug>.md` 并在 `references/GENRES.md` 登记即可，创作时自动按需加载。

## 兼容性

本技能遵循 [Agent Skills 规范](https://agentskills.io/specification)，兼容以下工具：

- Claude Code
- Cursor
- OpenAI Codex
- GitHub Copilot
- OpenClaw
- 其他支持 Agent Skills 的工具

## 灵感来源

记忆系统设计参考了 [self-improving-agent](https://github.com/peterskoett/self-improving-agent) 的 `.learnings/` 模式。

## 许可证

[MIT](LICENSE)
