---
name: fsflow-standalone
version: 1.0.0
description: FullstackFlow 全栈研发工作流（8 Phase）的「无插件」通用入口。当用户说「做个需求 / 开发这个功能 / 修这个 bug / 修复 TAPD 缺陷 / 当前工作流到哪一步了 / 继续上次的工作流 / 结束本次会话 / 工作流体检 / 归档或复档 Story / 只做一件事（审代码、生成接口定义、写用例、查知识库）」，或提到 fsflow / FullstackFlow / harness / 8 Phase / dev-pass / e2e-state 时触发。本 skill 负责把请求路由到 `skills/fullstackflow/plugins/fsflow` 下的 harness-* 与业务子技能，并以真实路径替代插件环境变量 `${CLAUDE_PLUGIN_ROOT}`。**注意：这是插件形态的独立化包装，斜杠命令 `/fsflow:*` 与 hook 自动门控不可用，规则见正文「降级清单」。**
---

# FullstackFlow Standalone（无插件通用入口）

把 `plugins/fsflow` 这套 8 Phase 工作流当作普通 skill 使用：触发词代替斜杠命令，真实路径代替 `${CLAUDE_PLUGIN_ROOT}`。

**先读三行**：

1. 所有脚本都用 **`<FSFLOW_ROOT>` 绝对路径**执行，`<FSFLOW_ROOT>` 必须先按下一节解析，**禁止凭猜测拼路径**。
2. 子技能文档里的 `${CLAUDE_PLUGIN_ROOT}` 一律视为 `<FSFLOW_ROOT>` 的同义词（全局替换规则见第三节）。
3. 没有 `/fsflow:*` 命令、没有 hook 自动拦截 —— 门控要靠你按脚本自觉执行（第六节铁律）。

---

## 一、先解析 FSFLOW_ROOT（每次任务开始时做一次）

按顺序取第一个命中项，**不要跳过探测直接编造路径**：

| 顺序 | 来源 | 说明 |
|---|---|---|
| 1 | 环境变量 `FSFLOW_ROOT`（Windows：`$env:FSFLOW_ROOT`） | 用户显式指定时优先 |
| 2 | 本机默认路径 | `F:\Develop\www\myTools\my-skills\skills\fullstackflow\plugins\fsflow` |
| 3 | 探测 | 用 Glob 搜 `**/fullstackflow/plugins/fsflow/package.json`，校验其中 `"name": "fsflow"` |

校验命令（可选，确认目录有效）：

```powershell
Test-Path "<FSFLOW_ROOT>/scripts/commands/dispatch.js"   # 期望 True
```

若三项都失败：**停止执行并询问用户**插件仓库位置，不要用相近目录顶替。

下文所有 `<FSFLOW_ROOT>` 都指解析结果，例如：

```powershell
node "<FSFLOW_ROOT>/scripts/commands/harness-workflow.js" status
```

---

## 二、降级清单（与插件版的能力差异）

| 能力 | 插件版 | 本 standalone 版 |
|---|---|---|
| `/fsflow:run` 等 8 个斜杠命令 | 宿主注册 | ❌ 不可用 → 用本文档第三节的触发词路由 |
| 编辑守卫 / dev-pass 限域 / 产出物校验 / 会话恢复 | `hooks/hooks.json` 自动执行 | ❌ 不自动执行 → 必须按第六节自觉执行脚本，并自行核对改动范围 |
| 6 个 Agent（需求分析师 / 任务规划师 / 全栈开发工程师 / 代码审查师 / 测试工程师 / 发布助手） | 插件命名空间 | ⚠️ 已 junction 到 `~/.agents/agents/`（6 个文件）；宿主能识别该目录就直接 spawn，识别不到则读文件按 `name` 注册或把正文注入 Task |
| output-style `harness.md` | 插件注册 | ❌ 不生效 → 输出风格按需自行遵守该文件内容 |
| 子技能（16 个） | `use_skill("kb-init")` 等 | ✅ 可用（已逐条挂到宿主 skills 目录） |
| 全部脚本 | 可用 | ✅ 可用（用 `<FSFLOW_ROOT>` 绝对路径） |

---

## 三、意图 → 路由（替代 8 个斜杠命令）

| 用户意图 / 说法 | 路由动作 |
|---|---|
| 「做个需求」「开发这个功能」「改造这个页面」 | `use_skill("harness-start")` → 判定为 **run** 模式 → 建流后立即 `use_skill("harness-conductor")` |
| 「修这个 bug」「修复 TAPD 缺陷」 | 已有 storyId 且是同一缺陷：先 `node "<FSFLOW_ROOT>/scripts/commands/harness-workflow.js" resume <storyId>`，成功后 `use_skill("harness-conductor")`；新缺陷：`use_skill("harness-start")` → **fixbugs** 模式 → `use_skill("harness-conductor")` |
| 「当前到哪一步了」「查看状态」 | `node "<FSFLOW_ROOT>/scripts/commands/harness-workflow.js" status`，只读，简洁转述 |
| 「结束这次会话」「解除编辑门控」 | `node "<FSFLOW_ROOT>/scripts/commands/harness-workflow.js" end`，只清激活标记，不代替归档 |
| 「工作流体检」「自进化」「分析这套流程哪里有问题」 | `use_skill("harness-evolve")`，参数原样传入；默认只出诊断与提案，**未经确认不改插件文件** |
| 「归档 / 复档 / 看归档列表」 | `use_skill("harness-archive")`，必须保留明确动作（`archive` / `restore` / `list` / `status`），缺动作先列可用动作 |
| 「只做一件事」（审一段改动、生成接口定义、写一组用例、查一次知识库） | 按第四节单段执行规则，直接 `use_skill(<技能名>)` |
| 「初始化项目知识库」 | `use_skill("kb-init")` |
| 「查业务域 / 接口 / 踩坑记录」 | `use_skill("kb-query")` |
| 「提交前维护知识库」 | `use_skill("kb-update")` |

**不要由主 Agent 抢做子 Agent 的工作**：需求分析、任务规划、开发、审查、测试、发布都由 `dispatch.js` 指派；失败只能重派或转人工。

---

## 四、单段执行（替代 `/fsflow:only`）

第一个词是技能名，其余是任务描述；带 `--write` 才允许写文件。

| 档 | 技能 | 规则 |
|---|---|---|
| 只读 / 产物 | `code-review`、`figma-to-component-map`、`tapd-bug-analyzer`、`kb-query`、`frontend-tech-spec`、`backend-tech-spec` | 默认允许 |
| 写入（需 `--write`） | `api-generator`、`test-design-and-execution`、`systematic-debugging`、`gen-project-docs`、`kb-init`、`kb-update` | 未带 `--write` 说明风险后停止，**不要先写再问** |
| 拒绝 | `harness-start`、`harness-conductor`、`harness-evolve`、`harness-archive` | 流程本体，走 run / fixbugs |

技能名不在白名单 → 列出可用技能并退出，**不猜相近技能**。

单段执行不建 Story、不写 `.harness-active`、不产生 Phase 证据；写入类**没有 dev-pass 限域保护**，改动边界需用户确认。

---

## 五、路径替换规则（对所有子技能生效）

加载任一子技能后，遇到下面这些写法时按此表处理，**不要原样执行**：

| 子技能里的写法 | 实际执行 |
|---|---|
| `${CLAUDE_PLUGIN_ROOT}/scripts/commands/<x>.js` | `node "<FSFLOW_ROOT>/scripts/commands/<x>.js"` |
| `HARNESS="${CLAUDE_PLUGIN_ROOT}/scripts/commands"` | `HARNESS="<FSFLOW_ROOT>/scripts/commands"` |
| `${CLAUDE_PLUGIN_ROOT}/agents/<角色>.md` | 读文件 `<FSFLOW_ROOT>/agents/<角色>.md` |
| `/fsflow:run`、`/fsflow:fixbugs` 等命令字样 | 按本文档第三节路由，**不要尝试执行斜杠命令** |

常用脚本（都在 `<FSFLOW_ROOT>/scripts/`）：

- `commands/harness-workflow.js`：`start <storyId> "<标题>" [--mode=run|fixbugs]`、`resume <storyId>`、`status`、`end`
- `commands/dispatch.js <storyId>`：调度循环入口（输出 `nextAgent` / `agentPrompt` / 四态 status）
- `commands/advance-phase.js <storyId> <targetPhase>`：唯一允许推进 Phase 的入口
- `commands/create-workflow.js`、`commands/archive-story.js`、`commands/workflow-metrics.js`
- `commands/validate-openspec.js`、`commands/kb-maintenance.js`
- `lib/trace.js`：`phase-outcome` 等留痕

---

## 六、门控降级后的自觉约束（替代 hook）

没有 hook 拦截，以下四条必须**主动**执行，否则证据链与限域保护会失效：

1. **状态文件只能由脚本改**：禁止手写/手改 `e2e-state.json`、`dev-pass.json`；Phase 推进只走 `advance-phase.js`。
2. **Phase ≠ 2 不碰源码**：写业务源码前确认当前 Phase=2 且有有效 dev-pass；改写前自行核对 `task-dag.json` 的 `files[]` 限域清单。
3. **产出物未落盘不推进**：`advance-phase.js` 会校验前置产出物，失败就补产出，不要绕过。
4. **待确认项必须由用户确认**：`open-questions.json` 的 `resolved` 不得自行置 true。

会话结束前用 `harness-workflow.js end` 解除编辑门控；归档必须走 `harness-archive` 的明确动作，归档后要改先 `restore`。

---

## 七、16 个子技能索引（何时用）

| 技能 | 用途 |
|---|---|
| `harness-start` | 入口：判模式 → 写 `story-input.json` → 建流 |
| `harness-conductor` | 编排器：按 `dispatch.js` 结果调度 Agent、推进 Phase、错误恢复 |
| `harness-evolve` | 自进化：体检 → 度量 → 诊断 → 治疗 → 验证 |
| `harness-archive` | Story 归档 / 复档 / 历史 |
| `kb-init` | 初始化项目知识库 `llm-knowledge/` 骨架 |
| `kb-query` | 分层检索（L1 overview → L2 meta → L3 文档） |
| `kb-update` | 提交前增量维护知识库与回执 |
| `gen-project-docs` | 扫描源码生成项目文档（增量、保留人工批注） |
| `figma-to-component-map` | 产出 Figma 节点清单，绑定 UI 任务到 `figmaRefs` |
| `frontend-tech-spec` | 前端规范（含 `design.md` / `design-restoration.md` / `engineering.md` 条件读取） |
| `backend-tech-spec` | 后端规范（Java / Spring Boot 基线，项目约定优先） |
| `api-generator` | Swagger / api doc → 接口函数 + JSDoc / TS 类型 |
| `code-review` | 对明确 Git 范围做前后端审查（只读，输出覆盖证据） |
| `systematic-debugging` | 复现 → 数据流追踪 → 最小实验定位根因 |
| `tapd-bug-analyzer` | 拉 TAPD 缺陷并按处理人分类，输出根因报告 |
| `test-design-and-execution` | 从验收标准设计并执行单测/组件/接口/E2E/视觉验证 |

### Agent 清单（6 个，已挂到 `~/.agents/agents/`）

`dispatch.js` 返回的 `nextAgent` 与下表 `name` 对应；宿主若不识别该目录，读文件正文注入 Task 即可。

| `name` | 文件 | 职责 |
|---|---|---|
| `requirement-analyst` | `需求分析师.md` | Phase 0 需求分析（知识库前置确认 + Grill + OpenSpec 门控） |
| `task-planner` | `任务规划师.md` | Phase 1 任务规划与 `task-dag.json` 限域清单 |
| `fullstack-developer` | `全栈开发工程师.md` | Phase 2 开发（受 dev-pass 限域约束） |
| `code-reviewer` | `代码审查师.md` | Phase 3 前后端代码审查（只读，输出覆盖证据） |
| `test-engineer` | `测试工程师.md` | Phase 4 功能测试与回归 |
| `release-assistant` | `发布助手.md` | Phase 5~7 提交、MR、发布收尾与知识核验 |

---

## 八、排障

| 现象 | 处理 |
|---|---|
| 找不到 `dispatch.js` / `harness-workflow.js` | `FSFLOW_ROOT` 解析错 → 重跑第一节探测，不要换别的目录凑 |
| `e2e-state.json 不存在或解析失败` | 冷启动正常：让用户确认后按 harness-start 建流；已归档先 `archive-story.js <storyId> restore` |
| `非法 storyId` | 只允许字母/数字开头、`[A-Za-z0-9_-]`、≤64 字符；重新生成后复述一次 |
| 子技能里出现 `/fsflow:xxx` 无法执行 | 按第三节路由，这是预期行为（无斜杠命令） |
| 想恢复自动门控 | 改用插件安装（`/plugin marketplace add AbyssPan/fullstackflow` + `/plugin install fsflow@fullstackflow-marketplace`） |
