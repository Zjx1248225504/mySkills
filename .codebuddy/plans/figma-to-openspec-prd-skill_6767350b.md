---
name: figma-to-openspec-prd-skill
overview: 在 frontend-workflow-skills/engineering-standards/ 下新建子 skill「figma-to-openspec-prd」，实现从 Figma 原型读取需求→生成/更新 OpenSpec PRD（含 specs 与 tasks 拆解）的完整工作流，并包含 OpenSpec 可用性检查与安装引导。沿用现有 SKILL.md 的 YAML frontmatter 约定。
todos:
  - id: scaffold-skill
    content: Use [skill:skill-creator] 规范 frontmatter 与触发描述，创建 figma-to-openspec-prd 目录并编写 SKILL.md 前半部分（工作流总览、Figma 需求读取分析、OpenSpec 环境检查与安装引导、PRD 写法规范）
    status: completed
  - id: write-latter
    content: 续写 SKILL.md 后半部分：PRD 生成工作流、需求变更 delta 更新、拆解策略与约束、质量校验清单、协作关系、边界处理
    status: completed
    dependencies:
      - scaffold-skill
  - id: update-readme
    content: 同步更新合集 README.md：目录结构示意与能力领域表（engineering-standards 行补 figma-to-openspec-prd）
    status: completed
    dependencies:
      - write-latter
---

## Product Overview

在 frontend-workflow-skills 合集中新增一个"从 Figma 设计原型到 OpenSpec 需求规范（PRD）"的 skill，定位为前端开发流程中"需求理解 → 规范产出"阶段的标准化能力。它把产品提供的 Figma 原型转化为结构化、可追溯、可协作更新的 OpenSpec 规范文档，并自动拆解为可实施的 capability（specs）与 tasks。

## Core Features

- **Figma 原型需求读取与分析**：读取 Figma 文件数据，识别页面/组件结构、交互行为、数据字段、各类状态与业务流程，输出结构化需求清单。
- **OpenSpec 环境就绪保障**：生成 PRD 前检查本地 OpenSpec 是否可用，不可用时引导用户完成安装与项目初始化（不自动执行安装命令）。
- **OpenSpec PRD 生成**：按 OpenSpec 真实结构生成 `specs/<capability>/spec.md` 与 `changes/<id>/` 提案（`proposal.md`/`design.md`/`tasks.md`），规范使用 `SHALL` 与 `GIVEN/WHEN/THEN` 写法。
- **需求变更驱动的文档更新**：基于 spec 增量（delta，`+`/`-` 前缀）更新已有规范，而非整篇重写，保留可追溯的变更历史，完成后支持归档。
- **PRD 拆解策略**：按交付模块组织；同一需求允许多个提案但不建议拆分过细；内容较多时按 specs（capability）或 tasks（阶段/任务）拆分，并提供粒度决策指引。
- **质量校验与边界处理**：生成/更新后提供校验清单；遇不明确的业务逻辑、接口契约、字段含义时停止并询问用户，不猜测。

## 技术方案

### 交付物性质

本任务交付一份 Markdown 指令文档（`SKILL.md`）及合集 `README.md` 的同步更新，不涉及代码逻辑或 UI。skill 文档用于指导 AI 在被触发后按既定工作流操作 Figma 数据与 OpenSpec 结构。

### 沿用仓库既有约定（已核实）

- frontmatter：`---\nname: <kebab-case>\ndescription: <一句话职责 + 触发关键词列表>\n---`，description 用于触发判断，须列举"从 Figma 生成 PRD、Figma 转 OpenSpec、生成需求规格、更新 OpenSpec 文档、需求拆解为 specs/tasks、OpenSpec 提案"等关键词。
- 正文结构：`## 何时使用此 Skill` 开篇；章节用「## 一、」「### 1.1」中式编号；含表格、代码块、清单、QA 校验清单；末尾设边界/不确定处理章节。
- 与既有 skill 协作但不重复：本 skill 为上游 PRD，**不重复** `figma-design-constraint` 的像素级代码还原规则（仅交叉引用其"设计稿分析"思路），**不照搬** `frontend-engineering-standards` 第七章不确定协议（仅引用并对齐）。

### OpenSpec 真实结构与用法（已通过官方 README 核实，100% 准确）

- 安装：`npm install -g @fission-ai/openspec@latest`，要求 Node.js 20.19.0+。
- 可用性检查：`openspec --version`（或 `openspec init` 验证命令就位）。
- 项目初始化：目标项目目录执行 `openspec init`（生成 `openspec/` 目录与 agent 指引）。
- 目录结构：
- 持久规范：`openspec/specs/<capability>/spec.md`
- 变更提案：`openspec/changes/<change-id>/`，含 `proposal.md`（why & what's changing）、`specs/<capability>/spec.md`（spec 增量 deltas）、`design.md`（技术方法）、`tasks.md`（实现清单）
- 归档：`openspec/changes/archive/<YYYY-MM-DD>-<change-name>/`
- spec.md 写法：`# <capability> Specification` → `## Purpose` → `## Requirements` → `### Requirement: <需求名>`（正文用 SHALL）→ `#### Scenario: <场景名>`（GIVEN/WHEN/THEN/AND 列表项）。
- spec 增量（delta）：`-` 前缀=删除现有规范行，`+` 前缀=新增规范行。
- 命令分两类：终端 CLI（`openspec init`、`openspec update`、`openspec config profile`）与 AI 对话 Slash（`/opsx:explore`、`/opsx:propose <idea>`、`/opsx:apply`、`/opsx:archive`）；tasks.md 可按 phases（阶段）+ 具体条目组织。

### Figma 数据来源（已核实环境）

- 优先用 Figma MCP：`get_figma_data`（读取布局/内容/视觉/组件信息）、`download_figma_images`（下载图标/图片）。
- MCP 不可用时回退：引导用户提供 Figma 链接/节点 key 或截图。

### 拆解策略与约束（核心）

- 同一需求可做多个 proposal，但**不建议拆太细**；优先按**交付模块**分。
- 内容量大时：按 **specs（capability）** 拆分，或按 **tasks（阶段/任务）** 拆分；提供"粒度决策树"与反模式（如把单个按钮拆成独立 capability）。

### 安全与影响面

- skill 必须编码"安装/初始化命令不自动执行"：仅向用户呈现命令并请求确认后运行（遵循用户全局规则：不主动执行安装类操作）。
- 仅新增文件 + 更新合集 README，不改动既有两个 skill。

### 目录结构

```
frontend-workflow-skills/
├── README.md                                            [MODIFY] 更新目录结构示意 + 能力领域表（engineering-standards 行补 figma-to-openspec-prd）
├── figma/figma-design-constraint/SKILL.md               (不变)
└── engineering-standards/
    ├── frontend-engineering-standards/SKILL.md          (不变)
    └── figma-to-openspec-prd/
        └── SKILL.md                                     [NEW] 新 skill 主体
```

### SKILL.md 章节规划

1. 何时使用此 Skill（触发关键词）
2. 一、工作流总览（Figma 读取 → 需求分析 → 环境检查 → PRD 生成/更新 → 拆解）
3. 二、Figma 原型需求读取与分析（MCP 用法、回退、应提取要素清单）
4. 三、OpenSpec 环境检查与安装引导（`openspec --version` 检查、安装/初始化指引、不自动执行）
5. 四、OpenSpec PRD 文档结构与写法规范（目录结构、spec.md 骨架、SHALL/GIVEN-WHEN-THEN、delta +/-、tasks.md phases）
6. 五、PRD 生成工作流（Figma 分析 → capability 划分 → 写 spec.md → 建 change 提案 → design.md → tasks.md）
7. 六、需求变更与已有文档更新（读现有 specs → 生成 delta 增量提案 → 不整篇重写 → 归档）
8. 七、PRD 拆解策略与约束（交付模块优先、多提案不拆太细、specs/tasks 拆分决策树、命名规范、反模式）
9. 八、质量校验清单（每条需求有场景、用 SHALL、无歧义、可回溯 Figma、delta 一致）
10. 九、与其它 skill 的协作关系（上游 PRD，下游衔接 figma-design-constraint / frontend-engineering-standards）
11. 十、边界与不确定处理（业务逻辑/接口/字段不明时停止询问，对齐 frontend-engineering-standards 第七章）

### 关键写法骨架（spec.md）

```markdown
# <capability> Specification
## Purpose
<模块目的>
## Requirements
### Requirement: <需求名>
The system SHALL <可验证的行为>.
#### Scenario: <场景名>
- GIVEN <前置条件>
- WHEN <触发动作>
- THEN <预期结果>
- AND <补充约束>
```

## Agent Extensions

### Skill

- **skill-creator**
- Purpose: 参考官方 skill 创作最佳实践，规范新 `SKILL.md` 的 frontmatter（name/description）、触发关键词设计与文档结构骨架，确保 skill 可被正确触发且结构清晰。
- Expected outcome: 产出符合 CodeBuddy skill 规范、同时与仓库既有 skill 格式一致的 `SKILL.md` 骨架与 frontmatter，触发描述覆盖"从 Figma 生成 PRD / Figma 转 OpenSpec / 更新 OpenSpec 文档 / 需求拆解 specs 与 tasks"等关键词。