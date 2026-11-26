# my-skills

集中托管与分发 Agent Skills 的母仓库：`skills/` 是所有 skill 的唯一收口目录，第三方优秀 skill 以 **git 子模块**追踪上游仓库，自研 skill 直接提交；再通过 **Windows junction（目录软链）**把 skill 挂进本地 Agent 工具（CodeBuddy / Claude Code / 通用 agents）的 skills 目录，做到「一处修改、三端生效」。

> 核查基线：2026-11-10，分支 `dev`，远程 `origin = https://gitee.com/my-toolkit/mu-skills.git`。
> 复核命令：`git submodule status`、`Get-ChildItem $HOME\.codebuddy\skills -Force | Select-Object Name,LinkType,Target`。

**快速导航**：[仓库总览](#一仓库总览) · [Skill 清单与作用](#二skill-清单与作用) · [组织关系与软链](#三组织关系skills-与本仓库) · [已知例外](#四已知例外与注意事项) · [维护指南](#五维护指南)

---

## 一、仓库总览

```
my-skills/
├── skills/                          # 全部 skill 的统一收口目录
│   ├── frontend-workflow/           # [子模块] 前端开发全流程（v1.4.0）
│   ├── fullstackflow/               # [子模块] 全栈研发工作流插件（v1.4.0）
│   ├── icon-font-builder/           # [子模块] SVG → iconfont 构建（v1.0.0）
│   ├── ui-ux-pro-max-skill/         # [子模块] 设计智能合集（内含 7 个子技能）
│   ├── content-compliance-rewriter/ # [自有] 内容合规降敏（v2.0.0）
│   ├── webnovel-crafter/            # [自有] 小说创作（v1.2.1）
│   ├── novel-writing-expert/        # [自有] 小说写作专家：类型预设 + 文风语料（v1.1.1）
│   ├── retinbox-autodeploy/         # [自有] 热铁盒网页托管部署（v1.0.1）
│   ├── gitpush/                     # [自有] /gitpush 一键提交并推送（v1.0.1）
│   ├── tapd-bugfix-workflow/        # [自有] TAPD 缺陷修复标准流程
│   ├── tapd-bug-auto-fix/           # [自有] TAPD 缺陷全自动修复
│   ├── watermark/                   # [自有] 图片批量水印
│   ├── character-image-to-profile/  # [自有] 人物图转人物设定（v1.0.0）
│   ├── autonomous-game-builder/     # [第三方] 一句话创意 → 可玩游戏的自治开发（HF-code/skills）
│   ├── fsflow-standalone/           # [自有] fullstackflow 的无插件通用入口（8 Phase 工作流）
│   └── content-blocks/              # [半成品] 内容创作积木（仅 .pyc 残留，无 SKILL.md）
├── dev/                             # 开发过程文档（skill 审查报告 / 工作流分析）
├── reports/                         # 技能测评报告
├── .codebuddy/plans/                # 历史规划文档（被 .gitignore 忽略但已被跟踪）
├── .gitmodules                      # 4 个子模块注册信息
├── .gitignore                       # 忽略 zip / .codebuddy / .sandbox / __pycache__
├── .gitattributes                   # 锁定 autonomous-game-builder 目录为 LF（对齐上游字节）
└── push-both.ps1                    # gitee master + github main 双远程同步脚本
```

本仓库承担三个职责：

1. **托管**：自研 skill 的全部源码（`SKILL.md` + `references/` + `scripts/`）在此维护。
2. **追踪**：第三方 skill 默认以子模块登记，只记录 commit 指针；当上游是「一个仓库多技能」时，按自有目录原样落地（如 `autonomous-game-builder`，只取其中一份，不引入无关技能）。
3. **分发**：用 junction 把 `skills/*` 挂进各 Agent 工具的 skills 目录，更新仓库即更新所有端。

### 1.1 三种来源形态

| 形态 | 本仓库跟踪什么 | 内容实际位置 | 更新方式 |
|---|---|---|---|
| git 子模块 | 仅 gitlink（commit 指针） | 独立上游仓库 | 子模块内 pull 后，主仓库再提交新指针 |
| 仓库自有目录 | 全部文件 | 本仓库 | 直接改 → 提交 |
| 插件市场形态 | 整个目录作为子模块登记，但以插件方式安装 | 上游仓库 | `/plugin install` 或 `git submodule update --remote` |

---

## 二、Skill 清单与作用

### 2.1 git 子模块（4 个）

#### frontend-workflow · v1.4.0

前端开发全流程的**单一入口 Skill**（原 4 个分散 skill 合并而成）。`SKILL.md` 只做路由与阶段调度，领域规则全部拆到 `references/`，按需读取以控制上下文体积。

覆盖能力（触发分支 ↔ 规则文件）：

| 分支 | 规则文件 | 解决的问题 |
|---|---|---|
| Figma 还原 | `references/figma-design-constraint.md` | 设计稿像素级还原、Design Token、节点映射、资源导出、a11y、QA Checklist |
| 原型 → PRD | `references/prototype-to-openspec-prd.md` | Figma / `.md` 原型转 OpenSpec（specs / proposal / design / tasks） |
| 工程规范 | `references/frontend-engineering-standards.md` | 类型安全、API 集成、状态管理、前端安全、性能、注释 |
| 接口定义生成 | `references/api-definition-generation.md` | Swagger / open.json → 接口函数 + TS 类型 + JSDoc，并匹配项目既有风格 |
| 测试与用例 | `references/testing.md` + `scripts/testing/` | 两段式用例生成（业务文档 → 用例文档 → 人工 Gate → 可执行代码）、单测/组件/E2E/视觉回归 |
| TAPD 缺陷修复 | `references/tapd-bugfix-workflow.md` 等 4 个文件 | 独立分支：拉缺陷 → 分组 → 活文档计划 → 修复/评论 → 验证后流转 |
| 开发计划活文档 | `references/fw-dev-spec.md` | 原型 → `fw_dev_spec/<需求名-日期>/` 分层活文档，可选 OpenSpec 关联模式 |
| 多 agent 编排 | `references/multi-agent-orchestration.md` + `.agents/` | 编排器按阶段 spawn 8 个专职角色，状态机门控 + 人工 Gate |
| 需求追问澄清 | `references/grilling.md` | 设计树 / Frontier 轮次 / 每题推荐答案 / 收敛护栏 |
| 横切约束 | `references/cross-cutting.md` | 安全硬约束、完成前验证铁律、敏感操作清单、只读白名单 |

`.agents/` 角色：`workflow-orchestrator`（调度）、`figma-restorer`、`prd-analyst`、`api-contractor`、`frontend-implementer`、`qa-reviewer`（只读）、`tapd-bugfixer`、`test-engineer`。

`scripts/`：`create-fw-workflow.cjs` / `validate-fw-phase-gate.cjs` / `advance-fw-phase.cjs` / `set-fw-gate.cjs` / `rollback-fw-phase.cjs` / `skip-fw-phase.cjs` / `finish-fw-workflow.cjs` / `fw-process.cjs`（本地进程回收）/ `smoke-fw-scripts.cjs`（脚本冒烟）。

#### fullstackflow · v1.4.0

面向 Claude Code / CodeBuddy Code 的**全栈研发工作流插件**（不是普通 skill）。以斜杠命令串起需求 → 规划 → 开发 → 审查 → 测试 → 交付：

- `/fsflow:run`、`/fsflow:fixbugs`、`/fsflow:status`、`/fsflow:end`、`/fsflow:evolve`、`/fsflow:archive`
- 阶段 P0~P7 + 完成态 P8，每次推进由脚本复核产物与门控，AI 不直接改工作流状态。
- 自带插件元数据（`.claude-plugin/`、`.codebuddy-plugin/`），安装走插件市场，因此**未建 junction**。

`plugins/fsflow/skills/` 下 16 个子技能：

| 子技能 | 作用 |
|---|---|
| `harness-start` | 工作流统一入口，识别「开发需求 / 修 Bug」意图并启动 |
| `harness-conductor` | 编排器：调度 Agent、推进 Phase、错误恢复（状态只由脚本写） |
| `harness-evolve` | 自进化分析：体检 → 度量 → 诊断 → 治疗 → 验证 五步闭环 |
| `harness-archive` | Story 归档 / 复档 / 归档历史 |
| `kb-init` | 初始化项目知识库 `llm-knowledge/` 骨架（按项目画像动态扫描） |
| `kb-query` | 渐进式分层检索（L1 overview → L2 meta.yaml → L3 文档） |
| `kb-update` | 提交前增量维护知识库，沉淀业务规格与经验 |
| `gen-project-docs` | 扫描源码生成结构化项目文档，支持增量与手工批注保留 |
| `figma-to-component-map` | 产出 Figma 节点清单，把 UI 任务绑定到精确 `figmaRefs` |
| `frontend-tech-spec` | 前端规范解析与执行（框架/设计还原/跨端规则） |
| `backend-tech-spec` | 后端规范解析与执行（Java / Spring Boot 基线 + 项目约定优先） |
| `api-generator` | Swagger / api doc → 接口定义、请求函数、JSDoc / TS 类型 |
| `code-review` | 对明确 Git 范围做前后端审查（不修改源码，输出覆盖证据） |
| `systematic-debugging` | 复现 → 数据流追踪 → 最小实验定位根因，给回归范围 |
| `tapd-bug-analyzer` | 拉 TAPD 缺陷并按处理人分类，输出结构化根因报告 |
| `test-design-and-execution` | 从验收标准设计并执行单测/组件/接口/E2E/视觉验证 |

#### icon-font-builder · v1.0.0

把 SVG 图标库批量转换成字体图标（`woff2` / `woff` / `ttf` + `style.css` + `demo.html`）。

- 五步固定流程：**setup → preflight → dry-run → build → verify**，不允许跳步。
- 自带已编译 CLI（`dist/`），首次运行需联网安装 5 个运行时依赖（`fonteditor-core` / `svg2ttf` / `svgicons2svgfont` / `ttf2woff` / `wawoff2`）；依赖未装时连 `--help` 都会失败，所以必须先 `setup`。
- 目录必须显式传 `--project` 或 `--icon-dir` + `--out`。
- 职责边界：不做纯 SVG 设计、不做 UI 切图、**不含部署**（部署交给 `retinbox-autodeploy`）。

#### ui-ux-pro-max-skill · 设计智能合集

子模块根目录是上游工程（含 `cli/`、`src/`、`docs/`、`gallery/`、`preview/`、`projects/`、`screenshots/`、`stack/`），**实际安装单元是 `.claude/skills/` 下的 7 个子技能**：

| 子技能 | 作用 |
|---|---|
| `ui-ux-pro-max` | 可检索的本地 UI/UX 知识库：79 种风格、192 套产品配色与推理画像、74 组字体搭配、119 条 UX 规范、105 个图标、17 个 GSAP 预设、25 类图表、22 个技术栈 |
| `design` | 综合设计：品牌识别、设计令牌、Logo 生成（55 风格）、CIP 与 50 项交付物、HTML 演示、Banner（22 风格）、图标（15 风格）、社媒图 |
| `design-system` | 三层 token 架构（primitive → semantic → component）、CSS 变量、间距/字号比例、组件规范、战略型 slides |
| `ui-styling` | 基于 shadcn/ui + Radix + Tailwind 的界面实现、主题与暗色模式、响应式与可访问组件 |
| `banner-design` | 多平台 Banner 设计（社交/广告/网站 Hero/印刷），可选生成或指定视觉素材 |
| `brand` | 品牌语气、视觉识别、信息框架、素材管理与一致性校验 |
| `slides` | Chart.js + 设计令牌 + 响应式布局的 HTML 演示文稿 |

---

### 2.2 仓库自有目录（11 个 + 1 个半成品）

#### content-compliance-rewriter · v2.0.0

用**本地 SQLite 语料库 + 占位符**对生成内容做合规降敏。核心设计是四层解耦：

1. 规则与替换词只存在 SQLite 中，**一个 `.db` 对应一种内容风格**，用 `--db 库名=路径` 传入（可多次）。
2. `tokenize` 产出的制品只写 `${{"库名"."规则id"}}` 占位符，**不写替换文本**；`render` 才落库中当前值 → 改一次库、历史制品重渲染即全文同步。
3. 匹配与渲染是纯本地确定性计算（AC 自动机、白名单、归一化容错、L0~L3 分层、多库冲突消解），**不调用大模型**；语义级改写仍由 Agent 完成。
4. 同一规则同时约束可见推理与最终正文；不承诺拦截模型内部隐藏思维链。

目录：`references/`（`db-schema` / `matching-algorithm` / `replacement-strategies` / `narrative-continuity`）、`scripts/`、建库 SQL。

#### webnovel-crafter · v1.2.1

章节制小说创作（都市/修仙/玄幻/科幻/悬疑/言情/历史，爽文作为可选专项）。自动完善提示词，用 `.learnings/` 记忆系统维护角色、地点、情节的连续性，支持写作卡文时的灵感续写与多分支剧情发散。

关键约定：`output/` 与 `.learnings/` 均落在**当前小说项目根目录（CWD）**，不是 skill 安装目录，保证每部作品互不干扰。基于 `ityhg/novel-generator` 二次开发。

#### novel-writing-expert · v1.1.1

按小说类型注入「专家预设 + 原创文风语料」的写作技能，与 `webnovel-crafter` **完全独立、职责互补**：本技能只做 prompt 注入层（类型识别 → 加载 1 份预设 + 1 份语料 → 拼装提示词 → 写作 → 自检），不接管大纲规划、`.learnings/` 连续性记忆与章节审查。

- 内置 9 类启用类型：仙侠修真、武侠、都市、言情、悬疑、犯罪、玄幻、历史架空、穿越；每类一份 `presets/<id>.md`（人设原句 + 创作要求 + 子类型差异 + 开篇钩子 + 雷区 + 可复制提示词片段）与一份 `styles/<id>.md`（文风画像 + 句式正反例 + 意象词表 + 对白规则 + **3~5 段原创示范段落** + 禁用清单 + 可调参数）。
- **预留模板 demo**：额外登记 `demo`（示例题材，`enabled: false`，不参与识别），`presets/demo.md` 每个小节都写「要求 + 本例怎么填」，`styles/demo.md` 含四段原创示范段落——新增类型直接复制这两个文件整体替换内容即可。
- **唯一真源**：类型清单只维护在 `manifest.json`（id/别名/关键词/子类型/文件路径/`styleVariants`），文档不重复词表。
- **可扩展**：新增类型 = manifest 加一条 + 复制 `presets/demo.md`、`styles/demo.md`（或 `assets/` 两个空白表单）+ 跑校验，不改代码；`scripts/validate_manifest.py` 校验结构、孤儿文件、缺失章节、示范段落数量、变体路径，并支持 `--list` / `--match "需求"`（类型识别预演）/ `--strict`。
- 协议层：`references/genre-index.md`（识别与歧义消解，如玄幻 vs 仙侠、悬疑 vs 犯罪）、`prompt-assembly.md`（拼装模板 + 风格强度三档）、`combining-genres.md`（主/副类型融合）、`style-guide.md`（可量化文风维度 + 通用 AI 味清单）、`quality-checklist.md`（写作前后清单与五维评分）、`extending.md`（扩展与版本兼容）。
- 红线：所有示范段落为原创，不摘录已有作品；犯罪/悬疑不提供可操作的危险手法细节。

#### retinbox-autodeploy · v1.0.1

把 Web 项目构建产物（`dist` 等）部署到「热铁盒网页托管（Retinbox Web Hosting）」。

- CLI 由热铁盒提供（Deno 远程脚本，**无需 npm 包**），要求 Deno ≥ 2.8，密钥走环境变量 `RTH_API_KEY`。
- `deploy` 支持全非交互参数可脚本化；`init` 是交互向导，脚本里不要用。
- 本地口令是 `pnpm run deploy`（**不要**写 `pnpm deploy`，会命中 pnpm 内建命令）。
- 覆盖配置生成与校验、一键部署、上线后产物比对、403 / 资源被注入 / 深链回退排障。
- **触发条件从严**：只有用户手动调用或明确点名「热铁盒 / Retinbox」才加载。

#### gitpush · v1.0.1

`/gitpush` 斜杠命令专用的轻量技能（`disable-model-invocation: true`，不参与语义触发）：`git status` → `git add -A` → 依据 `git diff --cached --stat` 生成提交信息 → `git commit` → `git push`，最后报告提交信息、变更文件数与耗时。Windows PowerShell 下提交中文前需先 `$OutputEncoding = [System.Text.Encoding]::UTF8`。

#### content-blocks · 半成品（未纳入仓库跟踪）

规划中的「内容创作积木」技能：以一个 SQLite 库承载一种内容风格的描写/对白/桥段，支持自然语言与机器两种占位符写法、加权随机选块、变量槽与人物表替换、三段式入库。当前目录**只剩 `scripts/**/__pycache__/*.pyc` 编译残留**，没有 `SKILL.md`、没有 `.py` 源文件，`git ls-files` 为空；对应的计划文档 `.codebuddy/plans/content-blocks-skill_62187892(未完成).md` 标注为未完成。视为待重做项。

#### tapd-bugfix-workflow

标准化 TAPD 缺陷修复：输入「需求 ID + 前端开发人员」，自动读关联缺陷 → 筛选待处理 → 分组生成修复计划 → 修复并评论 @ 相关人 → 验证后置为已解决。

- 目录：`SKILL.md` + `references/`（`grouping-rules` / `plan-template` / `tapd-tool-params`）+ `scripts/extract_workspace_id.py`。
- 全部走 TAPD MCP 工具（`mcp__tapd__` 前缀），参数 schema 见 `references/tapd-tool-params.md`。

#### tapd-bug-auto-fix

更激进的**全自动**版本：输入需求链接或单个 Bug 链接，自动判定可修性，可修的改码并流转，不确定的只发分析评论并跳过，全程无人工决策。

- 目录：`SKILL.md` + `references/tapd_bug_workflow.md` + `skill-card.md` + SkillHub 元数据（`_meta.json` / `_skillhub_meta.json`）。
- 前提：TAPD 连接器已连接。

#### watermark

图片批量加水印：JPEG/PNG/GIF/BMP/TIFF，九宫格或自定义坐标、透明度与缩放、递归目录与可控并发；封装无运行时依赖的静态二进制。

- 目录：`SKILL.md` + `assets/`（各平台可执行文件）+ `references/cli-reference.md` + `scripts/`（`run.bat` / `run.sh`）。
- **仅支持图片水印，不支持文字水印**。

#### autonomous-game-builder · 第三方原样引入

把「游戏类型 + 大致玩法」的一句话创意自动扩展为内部制作规格，并在同一次任务内原创开发、实际运行、调试、验收可玩版本（不允许停留在教程、伪代码或策划案）。

- 触发：`做个游戏`、`做一个 FPS / 塔防 / Roguelike / 赛车 / 平台跳跃 / 解谜 / 经营游戏`、`只有大概玩法，剩下的你决定`、`不要追问，做好给我体验`，以及中断后的游戏续作。
- 结构：`SKILL.md`（目标 / 强制原则 10 条 / 默认决策 8 项 / 工作区与参考边界 / 自动执行流程 6 步 / 长任务与截断防线 / 完成门槛 7 条）+ `references/` 四件套：
  - `production-brief.md`：一句话输入 → 内部制作契约（核心循环 / 操作 / 状态机 / 关卡波次 / 敌人 / 反馈 / UI / 音效 / 技术 / 性能 / 验收）。
  - `genre-playbooks.md`：分品类补全（FPS、塔防、Roguelike 等），只读当前类型相关章节。
  - `continuation.md`：断点续跑，状态文件字段与 `next_action` 恢复规则。
  - `verification.md`：分交付形态验证（浏览器预览 / Playwright / 本地静态服务 / 离线入口），并区分证据等级。
- 来源：`https://github.com/HF-code/skills`（`master`，目录 `autonomous-game-builder`）。2026-11-11 原样落地，5 个文件与上游 git blob SHA 逐字节一致；不改正文、不加 `version` 字段，更新方式见第四章。

#### fsflow-standalone · v1.0.0

给 `skills/fullstackflow`（插件形态）做的**无插件通用入口**：用触发词替代 `/fsflow:*` 斜杠命令，用真实绝对路径替代 `${CLAUDE_PLUGIN_ROOT}`，使 8 Phase 工作流可以直接从 skills 目录调用。

- 入口：`SKILL.md` 承载「`<FSFLOW_ROOT>` 解析（环境变量 → 默认路径 → Glob 探测）→ 意图路由 → 路径替换规则 → 门控自觉约束」。
- 配套：`skills/fullstackflow/plugins/fsflow/skills/` 下 16 个子技能（`harness-*` / `kb-*` / 规范类）已逐条 junction 到三端，可被语义触发。
- **降级**：无 `/fsflow:*` 斜杠命令；`hooks/hooks.json` 不自动执行（编辑守卫、dev-pass 限域、产出物校验、会话恢复均需按 SKILL.md 自觉执行）；6 个 Agent 改为读 `agents/<角色>.md` 注入 Task；`output-style` 不生效。
- 脚本不依赖插件环境变量（全库 `process.env.CLAUDE_PLUGIN_ROOT` 零命中），因此无需改上游代码：所有命令按 `<FSFLOW_ROOT>/scripts/...` 绝对路径执行即可。
- 6 个 Agent 以**目录 junction** 挂在 `~/.agents/agents`（`plugins/fsflow/agents/` 整体直链）：`requirement-analyst` / `task-planner` / `fullstack-developer` / `code-reviewer` / `test-engineer` / `release-assistant`。

#### character-image-to-profile · v1.0.0

把人物图片转成小说可用的**文字版人物设定卡**：虚构姓名、性别、年龄、身高、发型、气质、容貌、详细衣着、身材逐项成行，末尾附一行可直接入稿的「外貌特征/穿着打扮」描写。

- 形态：纯文档型（`SKILL.md` + `references/` + `assets/`），零脚本零依赖，靠 Agent 内置读图能力（`read_file` 支持 jpg/png/webp/gif）完成视觉理解。
- 流程：逐图按固定顺序观察（整体比例 → 头面 → 上身 → 下身 → 鞋包饰 → 姿态）→ 定气质族取名 → 填九字段 → 合成描写行 → 一致性自检 → 输出并询问保存。
- 命名：`references/name-bank.md` 按 8 个气质族（清冷 / 温婉 / 明艳 / 飒爽 / 书卷 / 娇憨 / 少年感 / 成熟）给姓与名用字，规则含声调错落、避谐音、避知名专名、同批与既有角色去重。
- 默认只在对话输出，用户确认后追加到 `characters.md` 或指定路径；目标为 `.learnings/CHARACTERS.md` 时按该档案字段映射写入。
- 支持单图单人、多图/整目录批量、同图多角色逐个编号。
- 红线：不推断真实身份、不评价美丑、疑似未成年不写身材曲线、图中无据的细节不写。
- 职责边界：不做图片编辑（`watermark`）、不写小说正文（`novel-writing-expert` / `webnovel-crafter`）。

> 2026-11-11：`tapd-bugfix-workflow`、`tapd-bug-auto-fix`、`watermark` 原先是仓库根目录下的游离目录，已统一迁入 `skills/`，仓库不再保留任何根级技能目录。

---

## 三、组织关系：skills/ 与本仓库

### 3.1 子模块清单

| 子模块路径 | 上游仓库 | 检出分支 |
|---|---|---|
| `skills/frontend-workflow` | https://github.com/jfxm-skills/frontend-workflow.git | `master` |
| `skills/fullstackflow` | https://github.com/AbyssPan/fullstackflow | `main` |
| `skills/icon-font-builder` | https://github.com/jfxm-skills/icon-font-builder.git | `master` |
| `skills/ui-ux-pro-max-skill` | https://github.com/jfxm-skills/ui-ux-pro-max-skill.git | `main` |

登记信息在 `.gitmodules`；主仓库只保存 gitlink（上游 commit），因此**子模块里的改动必须先在子模块内提交推送，再回主仓库提交新的指针**，否则别人拉取后拿不到你的修改。

### 3.2 分发机制（junction）

本地 Agent 工具会扫描各自 skills 目录加载技能。为了让同一份代码被三个工具共享，仓库不使用「复制」，而使用 Windows junction（目录联接，等价于 `mklink /J`，无需管理员权限即可读取、删除不误删源目录）：

```
上游仓库 / 本仓库 skills/*
        │  （git submodule / 直接提交）
        ▼
F:\Develop\www\myTools\my-skills\skills\<skill>
        │  （New-Item -ItemType Junction）
        ├──▶ C:\Users\HP\.codebuddy\skills\<skill>     # CodeBuddy
        ├──▶ C:\Users\HP\.claude\skills\<skill>        # Claude Code
        └──▶ C:\Users\HP\.agents\skills\<skill>        # 通用 agents 目录
```

存在两类链路：

- **一级直链**：宿主目录的 junction 直接指向本仓库真实目录（`frontend-workflow`、7 个 ui-ux 子技能、`.agents` 下的自有 skill）。
- **二级中转链**：`.codebuddy\skills\<skill>` → `C:\Users\HP\.agents\skills\<skill>` → `<repo>\skills\<skill>`。此时 `.codebuddy` 并没有直接指向仓库，排查链接失效要顺着两级看。

### 3.3 软链映射矩阵

图例：`✅ 直链` = junction 直接指向本仓库；`↪ 二级` = 先指向 `~/.agents/skills`，再由后者指向本仓库；`📄 副本` = 独立目录副本，与仓库无链接；`—` = 未注册。

| Skill | 本仓库真实路径 | `~/.codebuddy/skills` | `~/.claude/skills` | `~/.agents/skills` | 形态 |
|---|---|---|---|---|---|
| `frontend-workflow` | `skills/frontend-workflow/` | ✅ `frontend-workflow` | ✅ `frontend-workflow` | ✅ `frontend-workflow` | 直链 |
| `ui-ux-pro-max` | `skills/ui-ux-pro-max-skill/.claude/skills/ui-ux-pro-max/` | ✅ | ✅ | ✅ | 直链 |
| `design` | `.../.claude/skills/design/` | ✅ | ✅ | ✅ | 直链 |
| `design-system` | `.../.claude/skills/design-system/` | ✅ | ✅ | ✅ | 直链 |
| `ui-styling` | `.../.claude/skills/ui-styling/` | ✅ | ✅ | ✅ | 直链 |
| `banner-design` | `.../.claude/skills/banner-design/` | ✅ | ✅ | ✅ | 直链 |
| `brand` | `.../.claude/skills/brand/` | ✅ | ✅ | ✅ | 直链 |
| `slides` | `.../.claude/skills/slides/` | ✅ | ✅ | ✅ | 直链 |
| `content-compliance-rewriter` | `skills/content-compliance-rewriter/` | ↪ | — | ✅ | 二级中转 |
| `content-blocks` | `skills/content-blocks/`（无 `SKILL.md`） | ↪ | — | ✅ | 二级中转（半成品） |
| `icon-font-builder` | `skills/icon-font-builder/`（子模块） | 📄 指向 `~/.agents/skills/icon-font-builder` | 📄 同左 | 📄 独立目录（含 `node_modules`） | 副本，**未指向子模块** |
| `fullstackflow` | `skills/fullstackflow/` | — | — | — | 未链接（插件市场安装） |
| `gitpush` | `skills/gitpush/` | — | — | — | 未链接 |
| `retinbox-autodeploy` | `skills/retinbox-autodeploy/` | 📄 同名副本目录 | — | — | 未链接 |
| `webnovel-crafter` | `skills/webnovel-crafter/` | 📄 `webnovel-crafter-1.2.0` 副本 | — | — | 未链接 |
| `novel-writing-expert` | `skills/novel-writing-expert/` | ✅ | — | — | 直链（另挂 `~/.config/opencode/skills`、`~/.dsh/skills`） |
| `tapd-bugfix-workflow` | `skills/tapd-bugfix-workflow/` | 📄 同名副本目录 | — | — | 副本，**未指向仓库** |
| `tapd-bug-auto-fix` | `skills/tapd-bug-auto-fix/` | — | — | — | 未链接 |
| `watermark` | `skills/watermark/` | 📄 同名副本目录 | — | — | 副本，**未指向仓库** |
| `character-image-to-profile` | `skills/character-image-to-profile/` | ✅ | ✅ | ✅ | 直链 |
| `autonomous-game-builder` | `skills/autonomous-game-builder/` | ✅ | ✅ | ✅ | 直链（第三方原样引入） |
| `fsflow-standalone` | `skills/fsflow-standalone/` | ✅ | ✅ | ✅ | 直链（无插件降级入口） |
| fsflow 的 16 个子技能 | `skills/fullstackflow/plugins/fsflow/skills/*` | ✅ 16 项 | ✅ 16 项 | ✅ 16 项 | 直链（`harness-*` / `kb-*` / 规范类） |
| `grill-me` / `grilling` | **不在本仓库** | 📄 | 📄 | 📄 独立目录 | 与本仓库无关（外部 skill） |

> 结论：**子模块中真正软链进来的只有 2 个仓库** —— `frontend-workflow`（1 个技能目录）与 `ui-ux-pro-max-skill`（7 个子技能目录）。`icon-font-builder` 虽然也是子模块，但**没有走软链分发**（指向了一份 `.agents` 内的手装副本）；`fullstackflow` 本体是插件形态，但通过 `fsflow-standalone` 包装把 16 个子技能直链到三端（命令与 hook 不生效）。`autonomous-game-builder` 不是子模块，而是按自有目录原样落地并直链三端。

---

## 四、已知例外与注意事项

1. **`icon-font-builder` 双份代码**：仓库里是子模块，但三端链接的目标都是 `C:\Users\HP\.agents\skills\icon-font-builder`（含 `node_modules` 的独立副本）。改动容易只改到副本或只改到子模块，**生效前先确认改的是哪一份**；若统一，建议改为直链 `skills/icon-font-builder/`。
2. **`content-blocks` 是空壳**：只有 `.pyc` 残留，无 `SKILL.md`、无源文件、未进入版本库，但 `.agents`/`.codebuddy` 已挂了 junction。重做前不会被任何 Agent 识别为可用技能。
3. **`fullstackflow` 本体不走 junction**：它是插件形态（根目录无 `SKILL.md`），完整能力（`/fsflow:*` 命令 + hook 门控 + 6 个 Agent）依赖 marketplace 安装（`/plugin marketplace add AbyssPan/fullstackflow` + `/plugin install fsflow@fullstackflow-marketplace`）。只想用技能能力时走 `skills/fsflow-standalone/` 包装 + 16 个子技能直链（见 2.2 / 3.3），代价是无斜杠命令、hook 不自动执行。6 个 Agent 另以目录 junction 挂在 `~/.agents/agents`（Windows 下文件级软链需管理员权限，故用目录级 junction 整体直链）。
4. **`vz-agents-skills/` 已删除**：历史上作为 gitlink 存在，已在提交 `e1a8e6f` 移除，空目录于 2026-11-11 清理，不再存在。
5. **`.codebuddy/` 被忽略但已被跟踪**：`.gitignore` 里有 `.codebuddy/`，然而 `plans/` 下的历史计划文档早已入库，`git status` 不会提示、`push-both.ps1` 也不同步它（只同步 `skills/` 与 `dev/`）。新增文件前先确认是否要被跟踪。
6. **部分技能在宿主里是旧副本**：`retinbox-autodeploy`、`webnovel-crafter`（宿主为 `webnovel-crafter-1.2.0`）、`tapd-bugfix-workflow`、`watermark` 在 `~/.codebuddy/skills` 下都是**普通目录副本**，不会跟随仓库更新，需要手工同步或改建 junction。其中 `tapd-bugfix-workflow` 的宿主副本仍是脱敏前的旧文案（含真实开发人员姓名），仓库版本为准；改建 junction 前先去重并确认无本地改动：
   ```powershell
   cmd /c rmdir "$env:USERPROFILE\.codebuddy\skills\<skill>"   # 副本目录，请先备份
   New-Item -ItemType Junction -Path "$env:USERPROFILE\.codebuddy\skills\<skill>" -Target "F:\Develop\www\myTools\my-skills\skills\<skill>"
   ```
7. **`autonomous-game-builder` 是第三方原样落地、非子模块**：上游 `HF-code/skills` 一个仓库含多个技能，子模块会把无关技能一并引入，因此按「自有目录」直接提交 5 个文件（`SKILL.md` + `references/` 四件套），内容不改造。更新方式：重新下载 raw → 用 `git hash-object` 与上游 blob SHA 比对 → 一致才提交。目录已由根 `.gitattributes` 锁定 `eol=lf`，避免本机 `core.autocrlf=true` 在 checkout 时把 LF 转 CRLF 导致字节漂移。

---

## 五、维护指南

### 5.1 首次拉取

```powershell
git clone --recurse-submodules https://gitee.com/my-toolkit/mu-skills.git
# 已 clone 但子模块为空时：
git submodule update --init --recursive
```

### 5.2 更新子模块

```powershell
# 拉取上游最新并检出（会进入 detached HEAD，需回主仓库提交新指针）
git submodule update --remote skills/frontend-workflow skills/icon-font-builder
git submodule update --remote skills/fullstackflow skills/ui-ux-pro-max-skill
git add skills && git commit -m "chore: 更新子模块指针"
```

### 5.3 在子模块内改动

```powershell
cd skills/frontend-workflow
git switch master          # 不要停在 detached HEAD 上改
# ... 修改、提交、推送到上游
cd ../..
git add skills/frontend-workflow && git commit -m "chore: 升级 frontend-workflow 指针"
```

### 5.4 新增 skill 的挂载步骤

1. 在 `skills/` 下建目录（至少包含 `SKILL.md`，含 `name` / `description` frontmatter）。
2. 第三方 skill 用子模块引入，避免复制上游代码：
   ```powershell
   git submodule add https://github.com/<owner>/<repo>.git skills/<name>
   ```
3. 三个宿主目录各建一个 junction（管理员可省略，`New-Item` 建 junction 不需要提权）：
   ```powershell
   $repo = "F:\Develop\www\myTools\my-skills\skills"
   foreach ($h in @("$env:USERPROFILE\.codebuddy\skills", "$env:USERPROFILE\.claude\skills", "$env:USERPROFILE\.agents\skills")) {
       New-Item -ItemType Junction -Path "$h\<name>" -Target "$repo\<name>"
   }
   ```
   `cmd` 等价写法：`mklink /J "%USERPROFILE%\.codebuddy\skills\<name>" "F:\...\skills\<name>"`。
4. 校验：
   ```powershell
   Get-ChildItem "$env:USERPROFILE\.codebuddy\skills" -Force |
       Where-Object LinkType | Select-Object Name, LinkType, Target
   ```
   删除链接用 `Remove-Item <link>`（只删链接，不动源目录）；`Remove-Item -Recurse` 在 PowerShell 5.1 对 junction 有误删风险，建议用 `cmd /c rmdir <link>`。

### 5.5 双远程同步

`push-both.ps1` 把当前分支的 `skills/` + `dev/` 同步到 gitee `master` 与 github `main`（通过 `github-main` worktree 中转），**以源分支为唯一真源**，目标端多余文件会被删除：

```powershell
.\push-both.ps1                       # 用当前分支作为源
.\push-both.ps1 -Branch fix/fw
.\push-both.ps1 -GiteeOnly            # 只推 gitee master
.\push-both.ps1 -GithubOnly
.\push-both.ps1 -Message "fix: xxx"
```

前提：源分支工作区干净；本地需已配置 `github` 远程与 `github-main` 分支。

---

## 六、附录：其它目录

| 路径 | 内容 |
|---|---|
| `dev/` | `frontend-workflow-skill审查报告-2026-08-15.md`、`workflow-analysis(已修复).md` —— 技能设计审查与工作流分析 |
| `reports/` | `tapd-bugfix-skills-测评报告.md` —— TAPD 类技能横向测评 |
| `.codebuddy/plans/` | 10 份历史规划文档（含 `content-blocks` 未完成计划、`readme-frontend-workflow-section` 等），仅作留档 |
