# frontend-workflow vs fullstackflow 横向对比分析报告

> 对比对象：`skills/frontend-workflow`（v1.4.0） 与 `skills/fullstackflow`（fsflow 插件 v1.4.0）
> 报告日期：2026-11-10　｜　取证方式：结构盘点 + 文档精读 + 实现代码核验 + 双方内置自检实跑
> 评分模型：8 个通用维度等权绝对分（0~10，折算百分制）+ 两套场景加权（纯前端需求开发 / 全栈工程化管控）
> 修订：2026-11-10 增补 §6「唤起与使用方式对比」（行为链路取证，不改变 §2 评分；原 §6/§7 顺延为 §7/§8）

---

## 0. 结论摘要

**一句话结论**：两者不是同一物种——`frontend-workflow` 是「前端领域知识密集的 skill 合集，流程靠自律」，`fullstackflow` 是「跨端交付流水线的工程化框架，流程靠 Hook 强制」。按通用等权口径，`fullstackflow` 领先约 4.3 分（85.6 vs 81.3）；但在纯前端需求开发场景下两者几乎打平（82.8 vs 83.2），胜负取决于你更缺「像素级还原规范」还是更缺「流程不跑偏」。

| 口径 | frontend-workflow | fullstackflow | 领先方 |
|---|---:|---:|---|
| 通用等权总分（8 维均值 × 10） | **81.3** | **85.6** | fullstackflow（+4.3） |
| 场景 A：纯前端需求开发（加权） | **83.2** | 82.8 | frontend-workflow（+0.4，实质打平） |
| 场景 B：全栈 / 工程化管控（加权） | 79.4 | **87.8** | fullstackflow（+8.4） |

**三条关键判断**：

1. **强制力存在代差，不是风格差异。** `fullstackflow` 用宿主 `PreToolUse` Hook 在写入前 `deny + exit 2`（`skills/fullstackflow/plugins/fsflow/scripts/hooks/enforce-dev-pass.js:129-160`、`enforce-state-file.js:133-165`），`frontend-workflow` 全仓无 Hook 实现，只靠「`advance` 必先过 `validate` + 编排器 Checkpoint 条款」的流程约束（`skills/frontend-workflow/.agents/workflow-orchestrator.md:120-130`）。前者是「不执行脚本就改不动状态」，后者是「主 Agent 愿意守规矩才守得住」。
2. **领域深度与流程严谨度是两家的相反长板。** 前端还原/工程/测试规范，`frontend-workflow` 是教科书级（`figma-design-constraint.md` 覆盖 Token 体系、Auto Layout 映射、a11y、组件库共存、七类 QA Checklist，见 `:41-101`、`:102-268`、`:604-648`）；`fullstackflow` 对应文件只有 24 行（`.../frontend-tech-spec/references/design.md`），密度高但缺可执行细节。反过来，`fullstackflow` 的交付闭环（P5 Git/MR → P6 合入核验 → P7 发布）`frontend-workflow` 完全没有。
3. **可验证性两边都强，但落地质量本次实测出现反差。** 同一台 Windows + CRLF 工作区下：`frontend-workflow` 的冒烟测试 **61 通过 / 0 失败，退出码 0**；`fullstackflow` 的 `npm run verify` **退出码 1**（一致性检查报 138 项、单测 7/18 文件失败），根因是自身检查器的换行符/路径平台耦合缺陷，而非内容缺失（详见附录 A）。

**选型一句话**：新项目要「一个人把全栈需求从需求做到上线且过程可审计」→ `fullstackflow`；要把「Figma 稿还原成不跑偏的前端代码 + 一套能落地的前端规范与测试规范」→ `frontend-workflow`；已有 `fullstackflow` 流水线但前端质量不稳 → 把 `frontend-workflow` 的 `references/` 当领域知识层接进去（见 5.2）。

---

## 1. 事实档案

### 1.1 基本盘

| 项目 | frontend-workflow | fullstackflow |
|---|---|---|
| 形态 | 单一 Skill 目录（复制即安装） | 插件（插件市场 + 双向 manifest） |
| 版本 | 1.4.0（`SKILL.md` frontmatter 唯一真源） | 1.4.0（`plugin.json` / `package.json` / manifest 多处需一致） |
| 安装单元 | `<宿主 skills>/frontend-workflow/` | `/plugin marketplace add` + `/plugin install fsflow@...` |
| 入口 | 自然语言触发（`SKILL.md` description 长尾关键词） | 斜杠命令 `/fsflow:run|fixbugs|status|end|evolve|archive` |
| 文件构成 | 65 个：49 md + 11 cjs + 5 py = 632 KB | 172 个：85 md + 53 js + 18 json + 12 cjs + 4 其他 = 1589 KB（去 vendor 后 1279 KB） |
| 运行时依赖 | 无 npm 依赖（Node ≥18；按分支需 Figma/TAPD MCP、openspec CLI、playwright） | 零外部依赖（ajv 以 `vendor/ajv.bundle.js` 内置，6648 行） |
| 角色 | 8 个 `.agents/*.md`（编排器 + 5 生成/检查 + TAPD + 测试） | 6 个 `agents/*.md`（注册名 requirement-analyst / task-planner / fullstack-developer / code-reviewer / test-engineer / release-assistant） |
| Skill 数 | 1 个（内部 13 篇 references + 23 个提示词模板） | 16 个（含 69 篇 skill 文档） |
| 自动化脚本 | 11 个 cjs（状态机 7 + 进程治理 1 + 冒烟 1 + OpenSpec 同步 1 + TAPD 提取 1）+ 5 个 py（with_server + 3 示例 + workspace 提取） | 65 个 js/cjs（53 js + 12 cjs，含 18 个测试文件、9 个 JSON Schema、5 个 Hook、审计/度量/服务层） |
| 文档双轨 | `VERSION.md`（版本级）+ `CHANGELOG.md`（技术流水） | `README.md` + `INSTALL.md` + skill 内 references（无独立 CHANGELOG/VERSION 文件） |

### 1.2 阶段模型对照

| fullstackflow 阶段 | frontend-workflow 对应 | 说明 |
|---|---|---|
| P0 需求分析（requirement-analyst，Grill 四阶段 + AC 契约） | ⑤ 业务文档生成 / 2.1 意图解读 + `grilling.md` | 前者产出 `acceptance-criteria.json`（机器可校验），后者产出 OpenSpec specs 或 `fw_dev_spec/` 活文档（人读友好） |
| P1 任务规划（task-planner，task-dag + 批次 + Figma 绑定） | ⑧a 前置编排 / ⑧ 设计桥梁 | 前者有 `task-dag.json` schema 与 `files[]` 限域，后者是文档化组件树/状态草案 |
| P2 代码开发（fullstack-developer，分批串行） | ② 静态页面 + ⑨ 业务逻辑 | 前者以 `dev-pass.json` 限定 `src/` 写入范围，后者无运行时写保护 |
| P3 代码审查（code-reviewer，逐文件覆盖 + 指纹） | ③⑥⑩ qa-reviewer（只读 + 偏差报告） | 前者有 `review-scope.cjs` 快照与 `code-review.json` 契约，后者靠结构化偏差报告文本 |
| P4 功能测试（test-engineer，AC 逐条结论） | 3.5 测试可选用例插槽 | 前者是固定阶段（可跳过但留痕），后者是 ⑨→⑩ 可选插槽 |
| P5 知识维护 + Git/MR | 无（⑫ 终验后止步） | 定位差异，非能力缺陷 |
| P6 合入知识核验 | 无 | 同上 |
| P7 发布收尾（前端云端构建部署） | 无 | 同上 |
| `/fsflow:fixbugs` 分支（Bug 分析 → 修复 → fix-verification） | 3.6 TAPD 缺陷修复独立分支 | 前者强在根因分析与失败路由，后者强在 TAPD 分组规则与评论/状态流转闭环 |
| 无独立接口契约阶段（`api-generator` 按需调用） | ⑦b⑦c 接口定义生成 + 人工验收（含模式画像） | `frontend-workflow` 把「按项目既有风格生成接口定义」做成了有 Gate 的阶段 |

> 结论：`frontend-workflow` 的阶段是「前端交付物导向」（设计稿 → 静态页 → PRD → 接口 → 业务码），`fullstackflow` 的阶段是「软件交付生命周期导向」（需求 → 规划 → 码 → 审 → 测 → 提交 → 发布）。二者不是同一根轴的强弱，而是两根轴。

### 1.3 实测自检结果（详见附录 A）

| 项目 | 命令 | 退出码 | 结果 |
|---|---|---:|---|
| frontend-workflow | `node scripts/smoke-fw-scripts.cjs` | 0 | 61 通过 / 0 失败（含进程登记/回收/finish 阻断） |
| fullstackflow 一致性检查 | `node scripts/audit/plugin-check.js` | 1 | 失败 138 项（frontmatter 解析被 CRLF 击穿，级联假阳性） |
| fullstackflow 单元测试 | `node scripts/__tests__/run-all.js` | 1 | 11/18 文件通过，7 个失败（多数为路径/换行平台耦合，1 条疑似真实缺口） |
| fullstackflow 合并入口 | `npm run verify` | 1 | `check && test` 双双失败 |

---

## 2. 评分总表

### 2.1 评分锚点（先定尺，再打分）

| 分值 | 含义 |
|---|---|
| 9~10 | 有实现级证据且闭环完整，可直接依赖 |
| 7~8 | 能力完整，存在可接受的缺口 |
| 5~6 | 具备核心能力但依赖人工自觉，或有明显空白 |
| 3~4 | 仅有约定/文档，缺实现或覆盖不足 |
| 0~2 | 缺失 |

### 2.2 八维评分

| 维度 | frontend-workflow | fullstackflow | 分差 | 一句话归因 |
|---|---:|---:|---:|---|
| D1 能力覆盖广度 | 8.0 | **9.5** | -1.5 | 前者缺后端/审查契约/交付闭环，后者缺像素级还原深度 |
| D2 流程与阶段模型严谨性 | 8.5 | **9.5** | -1.0 | 前者阶段清晰但无交付段，后者有恢复路由/预算/证据复用规则 |
| D3 强制力与工程化管控 | 6.5 | **9.5** | -3.0 | 前者无 Hook，状态可被 AI 直接改写；后者 Hook 前置 deny |
| D4 领域专业深度 | **9.5** | 6.0 | +3.5 | 前者 Figma/工程/测试规范达教科书级，后者 24 行浓缩版 |
| D5 上下文工程与渐进披露 | 8.5 | **9.0** | -0.5 | 前者路由+懒加载已很干净，后者 `agentPrompt` 单一信源更彻底 |
| D6 可验证性与证据链 | 7.5 | **8.5** | -1.0 | 前者有铁律 + 61 断言，后者有 Schema/覆盖率/trace/度量 |
| D7 可维护性与可演进性 | 8.0 | **8.5** | -0.5 | 前者双轨版本记录规范，后者自检器本次实测不可用 |
| D8 易用性与生态集成 | **8.5** | 8.0 | +0.5 | 前者 23 个提示词模板 + 适配手册，后者需宿主支持 plugin/hook |
| **等权合计** | **65.0 / 80** | **68.5 / 80** | -3.5 | — |
| **折算百分制** | **81.3** | **85.6** | -4.3 | — |

### 2.3 场景加权

| 维度 | 权重·场景 A（纯前端） | 权重·场景 B（全栈/管控） |
|---|---:|---:|
| D1 广度 | 0.15 | 0.12 |
| D2 流程严谨 | 0.10 | 0.18 |
| D3 强制力 | 0.08 | 0.20 |
| D4 领域深度 | 0.22 | 0.10 |
| D5 上下文工程 | 0.12 | 0.10 |
| D6 可验证性 | 0.13 | 0.15 |
| D7 可维护演进 | 0.07 | 0.10 |
| D8 易用生态 | 0.13 | 0.05 |

**重算校验**（加权和，满分为 10）：

- 场景 A：`FW = 8.0×.15 + 8.5×.10 + 6.5×.08 + 9.5×.22 + 8.5×.12 + 7.5×.13 + 8.0×.07 + 8.5×.13 = 8.32` → **83.2**；`FS = 9.5×.15 + 9.5×.10 + 9.5×.08 + 6.0×.22 + 9.0×.12 + 8.5×.13 + 8.5×.07 + 8.0×.13 = 8.275` → **82.8**。
- 场景 B：`FW = 8.0×.12 + 8.5×.18 + 6.5×.20 + 9.5×.10 + 8.5×.10 + 7.5×.15 + 8.0×.10 + 8.5×.05 = 7.94` → **79.4**；`FS = 9.5×.12 + 9.5×.18 + 9.5×.20 + 6.0×.10 + 9.0×.10 + 8.5×.15 + 8.5×.10 + 8.0×.05 = 8.775` → **87.8**。

> 读法提醒：场景 A 的 0.4 分差在主观评分误差范围内，应理解为「打平，各有胜场」，不应据此宣布某一方全面领先。

---

## 3. 逐维度对比

### D1 能力覆盖广度：8.0 vs 9.5

**frontend-workflow 覆盖到的**（有独立 reference 与流程位置）：Figma 像素级还原、原型（Figma/.md）→ OpenSpec PRD、`fw_dev_spec` 开发计划活文档（含可选 OpenSpec 关联模式）、前端工程规范（类型/API/状态/安全/性能/注释）、Swagger → 接口定义（含项目模式画像）、测试与用例生成（单元/组件/E2E/视觉回归）、TAPD 缺陷修复（workspace 提取/分组规则/修复计划模板/评论与状态流转）、需求拷问（grilling）、本地进程生命周期、多 agent 编排。入口组织见 `skills/frontend-workflow/SKILL.md:194-226`（3.1~3.11 索引）。

**缺口**：无后端任何内容；无独立「代码审查」reference（qa-reviewer 复用 figma QA checklist 与工程硬约束，缺跨文件覆盖/指纹概念）；无 Git/MR/合入核验/部署；无项目知识库；无多仓库概念（`repos.json` 级支持）；无度量与归档。

**fullstackflow 覆盖到的**：前后端规范、需求分析（Grill 四阶段 + 可测试 AC + featurePoints）、任务 DAG 与批次、Figma 帧清单与 node 绑定、开发、代码审查（前后端规则 + 逐文件覆盖 + 指纹）、功能测试（AC 逐条结论）、同仓知识库（init/query/update + Git hook + 变更片段清理）、Git/MR、合入知识核验、发布收尾、度量（耗时/调用/Token）、自进化（`harness-evolve`）、归档复档、TAPD Bug 分析、系统化调试、API 生成。能力清单自述见 `skills/fullstackflow/README.md:208-217`，逐项均有对应目录。

**归因**：广度差距主要来自「是否覆盖交付后半段」。这是定位差异，不是实现偷懒——`frontend-workflow` 明确把 Git/部署列为「敏感操作必须询问」（`references/cross-cutting.md:19-33`），即主动放弃该段。

### D2 流程与阶段模型严谨性：8.5 vs 9.5

**frontend-workflow**：12 个展示阶段映射到 11 个内部 phase，⑤a/⑦b⑦c/⑧a 作为内嵌 Gate 不占 phase，3.5 测试作为 ⑨→⑩ 可选插槽，映射集中在 `scripts/workflow-state-utils.cjs:94-106`（PHASE_AGENTS）。回流上限 3 次、返工必须 `rollback-fw-phase.cjs` 形式化回退、`advance` 不自动置位 Gate（`scripts/advance-fw-phase.cjs:80-107` 只校验并写 `phases`，置位仅 `set-fw-gate.cjs:104`）。设计优点：**阶段视觉上比 fullstackflow 更易读**（一张表 + 一条竖排流程图 + 独立分支分离），且 `⑦b⑦c` 把「接口契约」提升为一等公民。

**fullstackflow**：P0~P7 每阶段在 `skills/harness-conductor/references/phases/README.md:8-18` 明确「名称/Agent/产物/门控实现函数」四要素；上游还有 `PHASE_GATE_CONDITIONS` 逐阶段声明 prerequisites / completionChecks / conditionalChecks（`scripts/services/validate-phase-gate.js:65-118`）。严谨度体现在细节规则上：
- 轻量路线（`workflowProfile: auto|light`）避免「小改动也跑全流程」，但门控仍逐一执行（`harness-conductor/SKILL.md:63-68`）；
- 失败按 `failureKind`（requirement/planning/implementation/environment/verification/unknown）路由回对应阶段，**明令禁止「统一回 P2」**（`harness-conductor/SKILL.md:87-90`）；
- 阶段去重与证据复用有边界条件（同版本同范围、环境未变），见 `references/verification.md:18-31`；
- 测试选择（full/review-only/ask）持久化，恢复与返修不重复询问（`harness-start/SKILL.md:47`）。

**归因**：`fullstackflow` 的阶段模型把「异常路径」也当成一阶设计对象（恢复/预算/去重/留痕），`frontend-workflow` 的异常路径主要靠「回流 ≤3 次 + 转人工」。前者更工程化，后者更好懂。

### D3 强制力与工程化管控：6.5 vs 9.5

**fullstackflow（结构性强制）**：
- `hooks/hooks.json:13-41` 在 `PreToolUse` 挂三个守卫：`enforce-state-file.js`（`e2e-state.json`/`dev-pass.json` 只有 4 个授权脚本可写，见 `:63-74`；shell 写模式黑名单 `:133-165`；`apply_patch` 通道提及文件名即 deny `:81-97`）、`enforce-dev-pass.js`（仅拦 `src/` 目标 `:106-111`；`currentPhase !== 2` 一律 deny `:165-205`；按 `allowedPaths` 做 realpath 校验防 symlink 越权 `:228-346`；并解析 Bash 命令中的重定向/sed -i/tee 等写通道 `:66-105`）、`enforce-artifact.js`。
- 失败即 `permissionDecision: 'deny'` + `exit 2` + `trace` 记录 `hook_rejection`（`:129-160`），且状态不可读时 **fail-closed**。
- `dev-pass` 生命周期完整：签发（`scripts/lib/state.js:1361-1390`）→ 限域来源 `task-dag.json` 的 `tasks[].files`（`:1301-1345`）→ 过期即失效（`:1397-1454`）。

**frontend-workflow（流程性约束）**：门控本身是真的——`checkPhaseArtifact` 按 file/dir/bizdoc/workspace/gate 六种类型分派（`scripts/workflow-state-utils.cjs:410-480`），phase 0/7 走真实 `git status --porcelain -uall` 扫描代码变更并排除文档/lock/依赖（`:134-146`、`:189-218`），gate 类型严格比对布尔（`:471`），空产出必须 `--allow-empty` 并写 `allowEmptyPhases` 留痕（`:436-444`）；失败时 `validate` 以 `exit 1` 阻断（`scripts/validate-fw-phase-gate.cjs:121-123`）。但**没有写保护**：AI 若绕过 `advance` 直接编辑 `*-fw-state.json`，无任何技术拦截；`qa-reviewer` 的只读性由提示词 + 语义白名单保证，文档自身也承认为提示词强制（`references/multi-agent-orchestration.md:39`）。

**归因**：这是本报告分差最大的一维。判据不是「有没有脚本」，而是「违规是否有可能发生」。`frontend-workflow` 的所有门控都以「AI 主动调用脚本」为前提，一旦模型跳步，门控不产生任何效果；`fullstackflow` 把同一条约束下沉到宿主工具层，模型想跳步会被宿主拒绝。

### D4 领域专业深度：9.5 vs 6.0

**frontend-workflow（明显领先）**：
- Figma：核心 6 条硬规则（禁自造内容/禁美化/禁补未画状态，`:41-101`）→ Design Token 体系含 **可自动执行的 lint 规则**（`:102-268`）→ Auto Layout/绝对定位/语义标签映射（`:270-318`）→ 精确测量与单位取舍（`:320-350`）→ a11y 最小约束（`:352-393`）→ 命名与 CSS 声明顺序（`:395-446`）→ 资源导出（`:448-472`）→ 与既有组件库共存含「主动选型 UI 库」（`:474-579`）→ Dev Mode（`:581-602`）→ 七类还原 QA Checklist（`:604-648`）。
- 工程规范：第〇章业务文档接入与前置编排（`:19-93`）、类型安全、API 三态/错误码/请求取消防竞态、状态分级决策树、安全四章、性能五章、注释规范、AI 不确定时处理协议、第八章进程生命周期（`:806`）。
- 测试：两段式（用例文档 → 内嵌人工 Gate → 代码）含覆盖矩阵与优先级定义（`references/testing.md:44-118`），E2E 明确「侦察后行动」「禁止裸后台启动」「Red-Green 回归才算成立」（`:161-190`、`:238-244`）。
- 接口生成：项目模式画像 → 命名/注释/类型/模块归类 → 增量与冲突 → 生成后人工 Gate（`references/api-definition-generation.md`，363 行）。
- 实战校准：`frontend-workflow-usage.md` 提供 Vue3+TS 默认写法 → Vue2.6+JS+ElementUI 的映射表（`:120-136`）与各分支检查清单，说明规则经过真实项目回灌。

**fullstackflow（前端侧偏薄）**：`skills/frontend-tech-spec/references/engineering.md` 仅 37 行、`design.md` 仅 24 行。内容密度不低（覆盖请求竞态与旧响应污染、Vue2 响应式新增属性、小程序 setData、`v-loading` 与滚动容器冲突、Token 不要放进 scoped 等实战坑），但**缺可执行细节**：无 Token 提取模板、无 lint 规则、无测量精度约束、无组件库共存策略、无还原 QA Checklist。后端侧 `backend-tech-spec/references/java-spring-boot.md` 53 行、审查规则 `code-review/references/rules/{default 23, java 42, mapper_dao_xml 34, ts_js_tsx_jsx 41}` 同样属于「提示级」而非「手册级」。

**归因**：`fullstackflow` 把预算压在流程与契约上，领域知识做成「够用即止的清单」；`frontend-workflow` 把预算全押在少数领域（前端 + 缺陷修复）的深度上。二者都是理性选择，但优劣随任务类型翻转。

### D5 上下文工程与渐进披露：8.5 vs 9.0

**frontend-workflow**：`SKILL.md` 只做路由与编排（229 行），领域规则全在 `references/` 按需 `Read`，并在 2.5 明确「不内联规则正文」；章节索引给出每篇 reference 的子章节清单，便于精确跳读（`:194-226`）。横切块抽到 `cross-cutting.md` 供 8 个角色共享，避免多份拷贝漂移（`:1-5` 的自述与文件实际内容一致）。扣分点：`SKILL.md:96-116` 把状态机 10 条脚本用法内联进路由层，与「路由层保持轻量」的自我约束有张力；`技能使用提示词模板/` 23 个模板与 README 存在「数量口径」双维护风险（已用「README 为唯一来源」的声明缓解）。

**fullstackflow**：三层披露做得更彻底——conductor 常驻只留骨架（核心原则/三步循环/铁律），8 个 phase 详情、脚本 API、错误恢复按「动作触发」读取（`harness-conductor/SKILL.md:151-184`，并明写「触发条件是动作，不是想了解就读」）。最亮的一手是 **prompt 单一信源**：`dispatch.js` 输出的 `agentPrompt` 由 `services/prompt-builder.js` 统一生成，主 Agent 禁止改写正文，只允许 prepend 三类块（已验证环境事实 / 用户裁决 / 重试说明），见 `harness-conductor/SKILL.md:106-122`。这既省 token 又从结构上消除「prompt 漂移」。扣分点：16 个 skill + 69 篇 md 的入口分散在 README/INSTALL/各 SKILL，本次实测已暴露 README 与 manifest/agent 表格不同步（附录 A）。

**归因**：`frontend-workflow` 是「好的文档架构」，`fullstackflow` 是「好的运行时架构」。后者对 token 与漂移的控制更工程化。

### D6 可验证性与证据链：7.5 vs 8.5

**frontend-workflow**：有明确的「完成前验证铁律」——Iron Law（`NO COMPLETION CLAIMS WITHOUT FRESH VERIFICATION EVIDENCE`）+ 5 步 Gate 函数 + 「断言 vs 所需证据」对照表 + Red Flags + 无法验证只能写「待验证」（`references/cross-cutting.md:35-64`）；测试侧补充「回归用例必须 Red-Green」（`references/testing.md:238-244`）。脚本层有 61 项断言覆盖状态机主链路、biz-doc skip、bizdoc 精确/回退、workspace/allow-empty、用例门控、进程回收、finish 阻断、参数校验（`scripts/smoke-fw-scripts.cjs:81-348`），本次实跑 61/0 通过。
缺口：无机器可校验的产物契约（无 JSON Schema），产物是 md 文本，语义正确性仍靠人工 Gate；无拒绝/阻断事件的审计流水，无法统计「门控被绕过多少次」；证据由 AI 自述承载。

**fullstackflow**：证据链是分层的——① 9 个 JSON Schema（`scripts/schemas/`）fail-closed 校验；② AC↔Task 交叉引用（孤儿 AC、不存在的 AC ID、格式漂移升级为 error，`scripts/lib/state.js:1149-1217`）；③ AC 覆盖率强制 100% 且每条必须有 evidence（`:1225-1283`）；④ `trace.jsonl` 记录 Hook 拒绝、Agent 调用、命令执行；⑤ `workflow-metrics.{md,json}` 记录阶段耗时/调用/Token（缺失显示「未采集」，明确不许推算，`harness-conductor/SKILL.md:70-85`）；⑥ 18 个测试文件由 `run-all.js` 真实串行执行（`scripts/__tests__/run-all.js:16-40`）。
缺口：本次实测 `npm run verify` 退出码 1；即便设计完备，**「本地跑不起来」直接削弱了它作为验证手段的可信度**（尤其当团队在 Windows 上开发时）。

**归因**：设计层面 `fullstackflow` 领先一档（机器可校验 + 可审计 + 可度量），落地层面本次被平台耦合拖回。这不是「纸面强」，而是「纸面强 + 交付前没在 Windows 验过」。

### D7 可维护性与可演进性：8.0 vs 8.5

**frontend-workflow**：版本治理是同类里的样板——`VERSION.md` 按「目标 / 使用者变更点 / 影响文件 / 验证证据 / 升级动作 / 兼容性」六段记录 6 个版本（1.0.0→1.4.0），并明确「CHANGELOG 是技术流水、VERSION 是版本摘要、版本号唯一真源在 SKILL.md」。单一信源意识强（模板清单/脚本清单收敛到 README；description 从 500+ 字收敛到约 200 字，长尾触发词移到正文，见 `VERSION.md:31`）。脚本零第三方依赖，`node --check` + smoke 即可回归。
缺口：无自动化一致性检查（文档提到的「全库 grep 复核」是人工动作），因此模板数量/阶段编号这类漂移只能靠人发现；无 CI 配置。

**fullstackflow**：有 `plugin-check.js`（328 行，覆盖 manifest/命令入口/frontmatter/链接/文档版本与数量/模型声明）+ 18 个测试 + 审计与度量 + `harness-evolve`（audit→度量→诊断→治疗→验证）+ `experience/{failure-patterns,metrics-insights}.json` 的失败经验沉淀 + 归档/复档。这套「自检 + 自进化」是 `frontend-workflow` 完全没有的。
缺口：自检器本身不健壮（CRLF 不容错，一次产生 138 项假阳性），且 README 与代码事实已漂移（6 个 agent 的注册名/模型行匹配失败）；核心实现体量大（`state.js` 1648 行、`policy.js` 1621 行、`advance-phase.js` 1303 行），改动门槛高，且它们自身没有单测覆盖率的量化约束。

**归因**：`fullstackflow` 的维护「上限」更高（有自检与度量基础设施），`frontend-workflow` 的维护「下限」更稳（文件少、依赖少、无平台耦合）。本次实测恰好证明：有检查器但检查器本身有 bug，比没有检查器更容易制造噪声。

### D8 易用性与生态集成：8.5 vs 8.0

**frontend-workflow**：安装即复制目录，4 个宿主的路径都写清楚了（`README.md:140-149`）；23 个提示词模板（单 Agent 01~11 + 多 Agent 01~09 + 骨架 + README 映射）让新用户「复制黏贴就能跑」，模板开头补一句「用多 agent 模式」即可切换编排（`SKILL.md:37-43`）；`frontend-workflow-usage.md` 提供真实项目的适配手册与 v1.4.0 升级提示。默认单 agent 顺序执行，学习成本低。
缺口：无斜杠命令、无插件市场、无自动更新；分支能力各自依赖外部服务（Figma MCP / TAPD MCP / openspec CLI / playwright），缺一个「环境能力探测 + 降级路径」的统一入口（散落在各 reference 的「边界情况」里）。

**fullstackflow**：安装/更新/排障/卸载/知识库 Git hook 接入全在 `INSTALL.md`，并有可执行的冒烟步骤（`:61-103`）；6 个斜杠命令覆盖启动、查状态、结束会话、体检、归档，`/fsflow:status` 是运维友好设计；双宿主清单（Claude Code / CodeBuddy）自动识别；零 npm 依赖降低落地阻力。
缺口：强依赖宿主支持 plugin 与 hooks，纯 skill 环境不可用；无面向新用户的提示词模板，入口语义（`run` vs `fixbugs` vs 继续已有 story）需要理解 storyId 概念；主 Agent「不许判断、不许拼 prompt」的铁律对习惯了自由编排的用户是反直觉的。

**归因**：一个优化「第一次用就成功」，一个优化「长期跑不跑偏」。

---

## 4. 优势与短板

### 4.1 frontend-workflow 优势

1. **前端还原规范可直接当团队标准**：六条硬规则 + Token 体系 + 可执行 lint + 七类 QA Checklist，是同类资产里最接近「可验收标准」的（`references/figma-design-constraint.md:41-101`、`:197-268`、`:604-648`）。
2. **接口契约被当成阶段而非工具**：⑦b 模式画像 → ⑦c 人工验收，避免「按 Swagger 生成一堆风格不一致的函数」（`SKILL.md:80`、`references/api-definition-generation.md`）。
3. **缺陷修复闭环贴合 TAPD 实战**：workspace 提取、分组规则、活文档计划模板、评论与状态流转、验证后才改状态（`references/tapd-bugfix-workflow.md:205-213`）。
4. **两段式测试**：用例文档经人工 Gate 后才写代码，避免「测试代码复述实现」（`references/testing.md:44-118`）。
5. **验证铁律写得比多数工程规范更硬**：Iron Law + 证据对照表 + Red-Green 要求（`references/cross-cutting.md:35-64`）。
6. **版本治理可复制**：VERSION/CHANGELOG 双轨六段式，含「升级动作/兼容性」，是少见的把「使用者要不要动手」写清楚的资产（`VERSION.md`）。
7. **跨平台与零依赖**：12 个脚本纯 Node 内置模块，在本机 Windows 实跑 61/61 通过。
8. **提示词模板体系**：23 个模板 + 占位符说明 + 单/多 Agent 对照，降低触发门槛（`技能使用提示词模板/README.md`）。

### 4.2 frontend-workflow 短板

1. **无运行时强制**：状态文件无写保护，门控依赖 AI 主动调用；D3 差 3.0 分的主因。
2. **产物无 schema**：md 文本产物无法机器校验覆盖率/一致性，`bizDocPath` 只能校验「文件存在且近期改过」。
3. **无审计流水**：门控被绕过、返工次数、Gate 置位历史只存在状态文件里，缺独立可追溯日志。
4. **无交付后半段**：不做 Git/MR/合入核验/发布，多团队协作时需要外部流程补齐。
5. **无知识库与度量**：不沉淀项目业务域知识与踩坑，也不统计 Agent 调用/耗时/Token。
6. **自检覆盖单一**：61 项断言只覆盖状态机与进程治理，不覆盖 reference 内容与模板一致性（模板数量漂移靠人工 grep）。
7. **路由层轻微膨胀**：`SKILL.md:96-116` 内联了 10 条脚本用法，与「SKILL 只路由」原则不一致。

### 4.3 fullstackflow 优势

1. **强制力是结构性的**：状态文件单写者 + dev-pass 限域（含 symlink 防越权 + shell 写通道拦截）+ fail-closed，违规在宿主层被拒（`enforce-dev-pass.js:129-346`、`enforce-state-file.js:63-165`）。
2. **产物契约机器可校验**：9 个 Schema + AC↔Task 交叉引用 + 覆盖率 100% + 每条 AC 必须有 evidence（`state.js:1149-1283`）。
3. **流程异常路径是一阶设计**：`failureKind` 路由、恢复预算、证据复用边界、测试选择持久化、阶段去重（`harness-conductor/SKILL.md:63-96`、`references/verification.md:18-31`）。
4. **prompt 单一信源**：`agentPrompt` 只由 `prompt-builder` 生成，主 Agent 只允许 prepend 三类块，从机制上消除 prompt 漂移与重复探测（`harness-conductor/SKILL.md:106-122`）。
5. **知识随代码走**：`.docs/llm-knowledge/` + `meta.yaml`（`domains[]` + `git.hash`）+ kb-init/query/update + Git hook + 合入候选检查（`skills/kb-init/SKILL.md:95-112`、`scripts/lib/kb.cjs:24-45`）。
6. **可度量、可自进化**：阶段耗时/调用/返修/Token 采集，「未采集」显式标注不许推算；evolve 做体检与改进建议（`harness-conductor/SKILL.md:70-85`、`skills/harness-evolve`）。
7. **交付闭环到发布**：P5 知识+提交、P6 核验实际合入版本、P7 云端构建部署，是唯一覆盖「合入后」的资产。
8. **多仓库与批次**：`repos.json` + 批次串行 + 按批下发任务，适配真实的多仓前端/后端协作。

### 4.4 fullstackflow 短板

1. **前端领域深度不足**：`design.md` 24 行、`engineering.md` 37 行，缺可执行的还原手册（Token/lint/测量/组件库/QA 清单），与 `frontend-workflow` 差 3.5 分。
2. **自检器平台耦合**：`plugin-check.js:53-66` 的 frontmatter 解析被 CRLF 击穿，Windows 检出上 138 项假阳性；7/18 单测因路径分隔符/换行失败。
3. **文档与代码已漂移**：README 的 agent 注册名/模型表格与 `agents/*.md` frontmatter 不一致（实测报 12 项），说明「检查器没跑过」或「跑了没修」。
4. **4 个阶段产物退化为描述**：Phase 2/5/6/7 的 `fileName: null`（`state.js:324-334`），门控在这些阶段只剩「有没有签字」，无法校验内容。
5. **维护门槛高**：核心逻辑 1648 + 1621 + 1303 行，缺少等量的测试覆盖说明；小改动需要理解 dispatch/advance/policy 三层协作。
6. **无提示词模板**：新用户必须理解 `storyId`、`verificationMode`、`dev-pass` 等概念才能顺畅启动。
7. **阶段语义重叠**：P2 开发自测与 P4 功能测试的边界、P3 审查与 P4 测试的证据复用规则写得很细，但读者需要读三份文档才能拼出全貌。

---

## 5. 选型决策矩阵

### 5.1 按任务类型

| 任务类型 | 推荐 | 理由 |
|---|---|---|
| 单页/组件像素级 Figma 还原 | **frontend-workflow** | 唯一有 Token/lint/测量/组件库/QA Checklist 全套的资产 |
| 从 Figma 或 .md 原型产出需求规范 | **frontend-workflow**（要人读活文档）/ **fullstackflow**（要机器可校验 AC） | 前者 `fw_dev_spec` 五模块 + 可选 OpenSpec；后者 AC 契约带 `featurePoints` 防漏功能 |
| 前端批量缺陷修复（TAPD） | **frontend-workflow** | 分组规则 + 活文档计划 + 评论/状态流转更贴合 TAPD 实战；根因分析可用 fullstackflow 的 `tapd-bug-analyzer` 补 |
| 全栈需求（前端 + 后端 + DB + 发布） | **fullstackflow** | 唯一覆盖后端、迁移、合入与发布的流水线 |
| 多仓库 / 多人协作 / 流程治理 | **fullstackflow** | `repos.json`、批次、Hook、审计、度量 |
| 团队要沉淀项目知识 | **fullstackflow** | `.docs/llm-knowledge/` + kb 三件套 + Git hook |
| 只想要前端工程/测试规范速查 | **frontend-workflow** | references 可独立 `Read`，无需走流程；fullstackflow 对应文件仅 20~40 行 |
| 需要流程度量与自我改进 | **fullstackflow** | metrics + evolve + experience 库 |
| 宿主不支持 plugin/hook | **frontend-workflow** | 纯 skill 目录即可用；fullstackflow 的强制力依赖 Hook |
| 只需要接口定义生成 | 两者皆可 | `frontend-workflow` 有模式画像 + 人工 Gate；`fullstackflow` 有 `api-generator` 技能 |

### 5.2 组合使用（推荐给「已上 fullstackflow 但前端质量不稳」的团队）

**定位切分**：`fullstackflow` 当「骨架」，`frontend-workflow` 当「前端领域知识层」。

- 方案 A（软引用，改动最小）：在 `plugins/fsflow/skills/frontend-tech-spec/SKILL.md:17-18` 与 `figma-to-component-map/SKILL.md` 中增加一条「像素级还原细则见外部 `frontend-workflow/references/figma-design-constraint.md`」的指针，不改流程。收益：立刻补齐 D4，代价是跨仓路径耦合。
- 方案 B（物理合并，推荐）：把 `frontend-workflow/references/{figma-design-constraint,frontend-engineering-standards,testing,api-definition-generation}.md` 复制进 `plugins/fsflow/skills/frontend-tech-spec/references/`，并在 `code-review/references/frontend.md`、`test-design-and-execution/references/browser.md` 内引用。收益：随插件分发，无外部路径依赖；代价是双源维护，需要在 `plugin-check.js` 加一条「同步指纹」校验防漂移。
- 方案 C（反向）：用 `frontend-workflow` 的多 Agent 模式做前端交付，等进入 Git/发布阶段再交 `fullstackflow` 的 P5~P7。代价：两套状态机需要人工对齐，不推荐高频使用。

**不宜组合的部分**：两套状态机（`*-fw-state.json` 与 `e2e-state.json`）不要同时驱动同一任务，会出现「双门控互相阻断」；两套 `dev-pass`/写保护语义不同，避免同时启用。

### 5.3 不建议的用法

- 用 `frontend-workflow` 驱全栈需求：它会停在 ⑫ 终验，Git/发布全落空。
- 用 `fullstackflow` 做高保真还原验收：它的设计规范会告诉你「要核对截图」，但不会告诉你「间距取 8 的倍数、Token 不许进 scoped、按钮态缺一不可」。
- 在 Windows + `core.autocrlf=true` 且不修 `plugin-check.js` 的情况下依赖 `npm run verify` 作为 CI 门禁：目前必然红。

---

## 6. 唤起与使用方式对比

> **本章定位**：§1.1 只记录「形态 / 安装单元 / 入口」三格事实，D8 只做易用性评分归因；本章补**请求进入系统后的完整行为链路**——从用户发出请求到任务结束，谁在决策、谁在组装上下文、在哪里停下来等人。本章属行为取证，不改变 §2 的八维评分，但可解释 D3 / D5 / D8 三处分差的形成机制。

**一句话**：`frontend-workflow` 是「靠自然语言唤起、由 AI 自己按文档自律推进」的**对话式 skill**；`fullstackflow` 是「靠斜杠命令唤起、由脚本决定下一步」的**会话式产品**。前者唤起更自由但不确定，后者唤起更确定但需要先建立一套概念。

### 6.1 唤起层：怎么被叫起来

| 维度 | frontend-workflow | fullstackflow | 差异性质 |
|---|---|---|---|
| 安装单元 | 目录复制到 `<宿主>/skills/frontend-workflow`（`README.md:140-149`） | `/plugin marketplace add` + `/plugin install fsflow@...`（`README.md:15-18`） | 复制即装 vs 市场安装 |
| 注册面 | 仅 1 个 skill（`SKILL.md` frontmatter） | 16 skill + 6 agent + 7 命令 + hooks + outputStyle（`plugin.json:12-16`） | 单点 vs 多点 |
| **主唤起通道** | **自然语言**：`SKILL.md:7` 的 description 长尾词 + `:24-33` 的 9 类触发条件 | **斜杠命令**：`/fsflow:run\|fixbugs\|status\|end\|evolve\|archive`，必须带命名空间（`INSTALL.md:67-68`） | 概率匹配 vs 确定路由 |
| 唤起兜底 | 23 个提示词模板，替换 `{{...}}` 后粘贴即触发（`技能使用提示词模板/README.md:1-10`） | 自然语言兜底：「说『开发退款功能』『修复订单列表报错』」（`README.md:28`、`harness-start/SKILL.md:5`） | 两条方向相反的路 |
| 唤起后第一跳 | AI 读 `SKILL.md` → 2.1 意图解读 + grilling 追问（`SKILL.md:53-65`） | 命令 → `use_skill("harness-start")` → 判 run/fixbugs → 写 `story-input.json` → `use_skill("harness-conductor")`（`启动入口.md:5-58`） | 追问澄清 vs 机械接力 |
| skill 间协作 | **无 skill 链**：全仓 0 处 `use_skill`，跨文件协作全部靠 `Read references/*.md` | **skill 链**：18 个文件、47 行出现 `use_skill`，`harness-start` → `harness-conductor` → 各领域 skill | 文件路由 vs 技能调用 |
| 多 agent 注册 | `.agents/` 8 个角色文件带 frontmatter，但**无清单注册**（无 `plugin.json`），靠编排器读文件后 spawn | `agents/` 6 个，`plugin.json` 显式注册；`harness-conductor/SKILL.md:138-140` 强调必须用英文注册名 spawn | 提示词约定 vs 运行时注册 |
| 触发确定性 | 低：可能不触发，或错误命中相邻分支 | 高：命令直达；但**必须先知道有这条命令** | 学习成本 vs 确定性 |

**判据**：这一层的分野不是「有没有命令」，而是**唤起动作能否被程序判定**。`/fsflow:run` 保证进入 run 模式并落到 `story-input.json`；`frontend-workflow` 完全依赖模型对 description 的理解，同一句请求在不同上下文可能落到 `figma-design-constraint.md` 或 `frontend-engineering-standards.md` 两个相邻分支。

### 6.2 使用层：叫起来之后怎么跑

| 维度 | frontend-workflow | fullstackflow |
|---|---|---|
| 谁决定下一步 | **AI 自己**：按 `SKILL.md:71-86` 的 ②~⑫ 表顺序推进 | **脚本**：`dispatch.js` 输出 `status / nextAgent / agentPrompt`，主 Agent 机械分支（`harness-conductor/SKILL.md:33-50`） |
| 谁组装上下文 | **AI 自己**：读上一轮偏差报告 + 2.4 的 9 项上下文清单，手写 dispatch 提示词 | **脚本**：`agentPrompt` 由 `prompt-builder` 生成，主 Agent 只允许 prepend 三类块（`:106-122`） |
| 阶段模型 | 12 个展示阶段 / 11 个内部 phase，**默认单 agent 不创建状态文件** | 8 Phase 强制，`e2e-state.json` 是唯一真源 |
| 人工介入节奏 | **高频**：④⑤a⑦⑦c⑧a⑪⑫ 共 8 个 Gate（`SKILL.md:153-164`），几乎每阶段停一次 | **低频集中**：仅 `verification_choice_required`（测试选择）与 `blocked` 两类流程内置阻塞（`:87-90`、`:94-96`） |
| 返工预算 | 单环节回流 ≤3 次，超出转人工（`SKILL.md:142`） | 按 `failureKind` 路由回对应阶段，review / test 各 2 轮（`phase-2.md:81-82`） |
| 中断恢复 | 依赖状态文件，但默认不创建；无 `resume` 概念 | 一等公民：`resume <storyId>`、`/fsflow:status`、`/fsflow:end`、`archive/restore`（`fixbugs.md:11-15`、`status.md:13-17`） |
| 会话边界 | 无显式边界，对话结束即散 | Story 目录 + `end` 解除编辑门控 + `archive` 归档轮次 |
| 路径解析 | `node scripts/xxx.cjs` **裸相对路径**（`SKILL.md:101-114`），全仓 0 处 `CLAUDE_PLUGIN_ROOT`，需 AI 自行推断 skill 根 | 全程 `${CLAUDE_PLUGIN_ROOT}/scripts/...`，与 CWD 解耦 |
| 输出形态约束 | Gate 报告格式 + 偏差报告模板（`:130-140`） | 另有 `output-styles/harness.md`：Phase 结果表格化、禁止暴露内部状态文件路径 |
| 路由层体量 | `SKILL.md` 229 行，含 10 条脚本用法内联 | `harness-conductor/SKILL.md` 136 行，脚本 API 全部外移到 `references/api/*.md` |

### 6.3 四条结构性差异

**① 唤起是「选择」还是「接力」。** `frontend-workflow` 由模型在 9 类触发条件间做判断，AI 既是路由器又是执行器；`fullstackflow` 的 `harness-start` 被明确限死为「判模式 → 写输入 → 启动 → 交棒」，并禁止它分析需求、访问 TAPD/Figma（`harness-start/SKILL.md:11-12`、`:42-46`）。后果：模糊请求上 FW 更聪明（主动 grilling 追问），明确请求上 FS 更快（不废话直接建流），但 FS 对模糊请求只问一次模式（`:20`）。

**② 使用中的流程权威在文档还是在脚本。** FW 的权威是**条款**：「advance 不自动置位 Gate」「回流 ≤3 次」写在文档里，靠模型读到并遵守；FS 的权威是**返回值**：`status` 四态穷尽且无「其他情况自行处理」（`harness-conductor/SKILL.md:39-47`），并明列 6 条「主 Agent 禁止的行为」（`:98-104`）。这正是 D3 维差 3.0 分的直接来源——**跳步在 FW 里是可能的，在 FS 里会被宿主拒绝**。

**③ 强制力投放在流程的不同位置。** 这一条常被忽略：FW 把强制力放在**自测阶段**（`cross-cutting.md` §五 的四步进程契约：register → 启动 → 执行 → cleanup + check，含「禁止裸后台启动」「禁止用 kill 返回 0 代替端口校验」）；FS 把强制力放在**编辑阶段**（`dev-pass` 限域 + Hook deny）。所以两边互相看都会觉得对方「缺了关键一环」——FW 能保证「假绿」不发生，但保证不了「改错文件」；FS 相反。

**④ 上下文成本的分布位置不同。** FW 常驻成本低（229 行路由），但**每次分派都要 AI 重新组织上下文**，模板质量决定成败——所以它必须配 23 个提示词模板兜底；FS 常驻成本也低，且**分派成本接近零**（prompt 已生成），代价是「主 Agent 不许判断」对使用者反直觉——所以它必须配 `/fsflow:status` 让用户看得见「现在卡在哪」。同一问题的两种解法：FW 用**模板**降低人的输入成本，FS 用**状态命令**降低人的观测成本。

### 6.4 用户视角的摩擦点对照

| 场景 | frontend-workflow | fullstackflow |
|---|---|---|
| 第一次用 | 找一个模板改 `{{...}}` 即可，23 个覆盖全分支 | 需先理解 `storyId` / `verificationMode` / `dev-pass` 才能顺畅（D8 已扣分） |
| 只做一小步（如只生成接口定义） | **优势**：直接 `Read api-definition-generation.md`，不进流程（`SKILL.md:88` 明说各 reference 可独立使用） | **劣势**：要么走 `api-generator` 单技能，要么进 P0~P2；轻量路线只合并 P0/P1，不解决「只做一段」 |
| 接着上次继续 | 无恢复语义，靠状态文件是否还在 | `status` + `resume` 明确（`fixbugs.md:11-15`） |
| 跑到一半模型想偷懒 | 无拦截，可能跳过 Gate | Hook `deny + exit 2` 拦截（`enforce-dev-pass.js:129-160`） |
| 多仓库 | 无概念 | `repos.json` + 批次串行 |
| 想知道进度 | 靠对话历史 | `/fsflow:status` + `workflow-metrics.md` |
| 本地自测跑完 | **优势**：进程登记/回收/端口校验有强制点，`finish` 默认阻断残留 | 无等价机制 |

### 6.5 互鉴建议

**给 fullstackflow 补（成本低、收益直接）**

1. **`/fsflow:only <skill>` 单段入口**——允许「只跑 api-generator / 只跑 code-review / 只跑 test」，复用现有 skill，不建 Story。这是 FW 最大的易用性优势（reference 可独立使用），而 FS 目前所有能力都被 Story 包裹。
2. **6~8 个启动提示词模板**（run / fixbugs / 仅审查 / 仅测试 / 多仓 / 从 P2 恢复）——即 §7.2 的 FS-P2-1，本质是移植 FW 的模板体系。
3. **`/fsflow:status` 增加人话解释**——FW 的 Gate 提示有「➡️ 建议 + 理由」（`SKILL.md:155-162`），FS 的 status 目前偏机械。

**给 frontend-workflow 补（成本高、属结构性）**

1. 路径变量化（`${SKILL_ROOT}`），否则跨 CWD 调用脚本必然出错。
2. 显式 `resume` 语义，现在依赖「状态文件是否被创建」这一隐式条件。
3. `.agents/` 若要真正可 spawn，需走宿主注册路径而非仅 frontmatter。

**不建议互搬的部分**

- 不要把 FW 的「8 个 Gate」搬进 FS：FS 的价值恰是「少打断、连续跑」，加 Gate 会抵消 Hook 强制的意义。
- 不要把 FS 的斜杠命令硬塞进 FW：FW 是纯 skill 形态，装到不支持 plugin 的宿主时命令会直接消失（§5.1 已列此条选型依据）。

### 6.6 归纳

两者的差别可以压缩成一句话：**FW 优化「第一次用就成功」，FS 优化「长期跑不跑偏」**（与 D8 的归因同源）。因此互鉴的正确方向不是「让对方变成自己」，而是：FS 补**入口的柔性**（单段入口 + 模板 + 人话状态），FW 补**运行的刚性**（路径变量 + resume + 真正的 agent 注册）。

---

## 7. 改进清单

### 7.1 frontend-workflow

**P0（影响强制力，建议优先）**

| 编号 | 文件 | 改造点 | 预期收益 |
|---|---|---|---|
| FW-P0-1 | 新增 `hooks/fw-hooks.json` + `scripts/hook-guard-state.cjs` | 用宿主 `PreToolUse` 拦截对 `*-fw-state.json` 的直接写入（白名单仅 `create/advance/rollback/skip/finish/set-fw-gate` 六个脚本），复用 `workflow-state-utils.cjs` 的路径判定 | D3 从 6.5 抬到 8+，门控从「自律」变「结构」 |
| FW-P0-2 | 新增 `scripts/schemas/fw-state.schema.json` | 为状态文件定义 schema，`validate-fw-phase-gate.cjs` 前置 schema 校验并 fail-closed | 防字段漂移导致门控静默失效（当前旧字段缺失是「降级兼容」，风险与收益并存） |
| FW-P0-3 | `scripts/validate-fw-phase-gate.cjs` | 阻断时追加写 `.codebuddy/plans/<任务>-fw-audit.jsonl`（phase / blockers / 时间戳） | 补审计流水，可统计绕过与返工，D6 提分 |

**P1（影响可维护性与体验）**

| 编号 | 文件 | 改造点 | 预期收益 |
|---|---|---|---|
| FW-P1-1 | `SKILL.md:96-116` | 把 2.2c 的 10 条脚本用法移到 `references/multi-agent-orchestration.md` §9 或新增 `references/state-machine-cli.md`，正文只留「见 §9」 | 路由层回到「只路由」，减少常驻上下文 |
| FW-P1-2 | `scripts/smoke-fw-scripts.cjs` | 按域拆分（state / gate / process / bizdoc / cases），支持 `--filter` | 失败定位从「读 300 行输出」变「跑一个域」 |
| FW-P1-3 | `scripts/` | 新增 `verify-docs.cjs`：校验模板数量、阶段编号引用、`gateKey` 拼写、README/VERSION 与代码一致 | 用机器替代 VERSION.md 里那种「全库 grep 复核」的人工动作 |

**P2（补广度）**

| 编号 | 文件 | 改造点 | 预期收益 |
|---|---|---|---|
| FW-P2-1 | 新增 `references/code-review.md` | 补跨文件审查规范：文件覆盖清单、内容指纹、问题定级（BLOCKER/WARNING/SUGGESTION）、历史问题与本次变更的区分 | 补齐 D1 的审查空白，让 qa-reviewer 有独立依据 |
| FW-P2-2 | `references/testing.md:246-266` | 把 QA Checklist 与 `figma-design-constraint.md` 第十章交叉化，避免两处清单重复维护 | 降低漂移面 |
| FW-P2-3 | `README.md:151-160` | 增加「环境能力探测 + 降级矩阵」一节（哪些 MCP/CLI 缺失时可退到什么程度） | 减少首次使用的试错成本 |

### 7.2 fullstackflow

**P0（当前实测红，建议立即修）**

| 编号 | 文件 | 改造点 | 预期收益 |
|---|---|---|---|
| FS-P0-1 | `scripts/audit/plugin-check.js:53-66` | frontmatter 解析先做 `text.replace(/\r\n/g, '\n')`，或按 `/\r?\n/` 切分并把行正则改为 `(.*?)\r?$` | 消除 138 项假阳性（Windows 检出可直接 `npm run verify`） |
| FS-P0-2 | `scripts/__tests__/prompt-scope.test.js:37` 等 7 个失败文件 | 路径一律归一化为 POSIX 再断言（如 `toPosix(path.join(...))`），临时文件名去 `\r` | 18/18 可绿；否则「有测试」这件事本身不可信 |
| FS-P0-3 | `README.md:219-233` + `scripts/audit/plugin-check.js:269-275` | 统一 agent 注册名/模型表格格式（或让 checker 解析 `<details>` 内的 Markdown 表），并同步 License 字段 | 消除 12 项噪声，恢复「文档即事实」 |
| FS-P0-4 | `scripts/__tests__/kb-scripts.test.js`（`裸文件名 helper.js 兜底`） | 定位该断言失败是平台因素还是真实缺口；若真实，修 `kb` 的路径兜底逻辑 | 避免把真实回归混进平台噪声里被忽略 |

**P1（影响深度与门控完整性）**

| 编号 | 文件 | 改造点 | 预期收益 |
|---|---|---|---|
| FS-P1-1 | `scripts/lib/state.js:324-334` | 为 Phase 2/5/6/7 补结构化回执文件（`dev-receipt.json` / `commit-receipt.json` / `kb-receipt.json` / `release-receipt.json`），替换 `fileName: null` | 4 个阶段门控从「描述性」变「可校验」，D2/D6 同升 |
| FS-P1-2 | `skills/frontend-tech-spec/references/design.md`（24 行） | 扩为可执行还原清单：Token 提取与存放、测量精度与单位、组件库覆盖策略、七类还原 QA Checklist | D4 从 6.0 抬到 8+，可直接承接 Figma 门控 |
| FS-P1-3 | `skills/test-design-and-execution/references/browser.md`（28 行） | 补 Playwright 生命周期（端口预检/进程树回收/日志重定向）、`networkidle` 侦察后行动、Red-Green 回归要求 | 避免「测试通过」空转；`frontend-workflow/references/testing.md` 是现成范本 |
| FS-P1-4 | `skills/code-review/references/rules/*` | 把 `default.md`(23 行)/`ts_js_tsx_jsx.md`(41 行) 扩到「可判定」粒度（触发条件 + 反例 + 证据要求） | 审查结论从「风格偏好」收敛到「可证伪问题」 |

**P2（体验与分发）**

| 编号 | 文件 | 改造点 | 预期收益 |
|---|---|---|---|
| FS-P2-1 | 新增 `docs/prompts/` | 提供 6~8 个可直接粘贴的启动模板（run/fixbugs/仅审查/仅测试/多仓/从 P2 恢复） | 降低新用户理解 `storyId`/`verificationMode` 的门槛 |
| FS-P2-2 | `README.md` | 增加「与纯 skill 形态的差异 / 不装 Hook 时的降级行为」一节 | 明确「没 Hook 就只剩流程约定」，避免误解强制力 |
| FS-P2-3 | `scripts/services/workflow-metrics.js` | 增加「门控拒绝次数/返修分布」聚合，输出到 `workflow-metrics.md` | 让度量从「耗时统计」升级为「流程健康度」 |

---

## 8. 方法论与局限

### 8.1 取证方法（四层）

| 层级 | 手段 | 覆盖 |
|---|---|---|
| L1 结构盘点 | 目录遍历 + 文件计数/体积/扩展名分布 | 双方 65 / 172 个文件，49 / 85 篇 md，脚本数量与构成 |
| L2 文档精读 | 入口文件（SKILL/README/INSTALL/VERSION）+ 核心 reference | 触发条件、阶段表、Gate 清单、版本演进 |
| L3 代码核验 | 状态机、门控、Hook、schema、prompt 构建关键实现 | 判定「宣称的强制力/契约」是否落地（本报告所有 D2/D3/D6 结论均以此为准） |
| L4 可执行证据 | 双方内置自检实跑 | 61/0（FW）、138 项失败 + 7/18 测试失败（FS） |

**反宣传驱动原则**：README/SKILL 自述仅作对照项，冲突时以实现为准。本次已发现两处自述与实现不一致：① `fullstackflow` README 的 agent 注册名/模型表格与 `agents/*.md` frontmatter 不一致（实测 12 项）；② `fullstackflow` `npm run verify` 在 Windows 检出不可用，与「插件零依赖、开箱自检」的使用预期不一致（`INSTALL.md:88-103`）。

### 8.2 未覆盖项

- 未在真实业务项目中执行完整工作流（双方均为「框架型」资产，端到端验证需要真实需求、真实仓库与外部服务，成本超出本次范围）。
- 未验证外部服务集成（Figma MCP、TAPD MCP、GitLab MCP、devops MCP、Playwright MCP）的实际可用性与失败降级。
- 未做多轮/多模型下的稳定性对比（如子 Agent 中断、产出缺失、prompt 漂移的真实发生率）。
- 未逐篇核对 `fullstackflow` 69 篇 skill 文档与 `frontend-workflow` 13 篇 reference 的全部细节，仅按「维度代表性文件」取证。

### 8.3 关于 fullstackflow 自检失败的定性

为避免误伤，明确区分三类：

1. **真实的平台健壮性缺陷**（应扣分）：`plugin-check.js` frontmatter 解析不容忍 CRLF，导致名称/描述全部解析为空并级联出 138 项假阳性。
2. **测试用例的平台耦合**（应扣分但不否定能力）：`prompt-scope.test.js:37` 用 `path.join` 生成反斜杠路径去匹配 prompt 里的正斜杠；`review-coverage`/`runtime-guards` 的 ENOENT 路径带 `\r`。
3. **疑似真实功能缺口**（需作者确认）：`kb-scripts.test.js` 的「裸文件名 `helper.js` 兜底到 `src/helper.js`」失败，无法排除平台因素，但也无法证明是平台因素。

**推断（未验证）**：若在 LF 换行的 Linux/macOS 检出上运行，`plugin-check` 与大部分测试应可通过；本报告不据此加分，只作为定性参考。

### 8.4 评分主观性说明

- 8 个维度的分数由单人（本报告作者）依据上述证据给出，锚点表已尽量压缩主观空间，但维度间仍存在权衡（例如「D4 领域深度」对全栈资产是否应按端均分，本报告按「实际可用细节量」计，未按端数摊薄）。
- 场景权重是显式选择的结果：场景 A 把 0.22 给 D4（前端深度），场景 B 把 0.20 给 D3（强制力）。换权重会改变排名，读者可按 2.3 的表自行重算。
- 场景 A 的 0.4 分差小于主观误差，**不应解读为确定胜负**；场景 B 的 8.4 分差超出误差范围，可作为结论使用。

---

## 附录 A 自检实测记录（2026-11-10，Windows / PowerShell）

### A.1 frontend-workflow

```
cd skills/frontend-workflow
node scripts/smoke-fw-scripts.cjs
→ 结果: 61 通过 / 0 失败
→ EXIT=0
```

覆盖范围（据输出实况）：状态机初始化/推进/门控阻断、`--biz-doc` 枚举校验、`--biz-doc-path` 与 skip 冲突拒绝、bizdoc 精确命中与回退、workspace 变更与 `--allow-empty` 留痕、用例门控登记与置位、进程 register/check/cleanup（含「登记 PID 已死但端口被占」兜底）、finish 残留阻断。临时目录自动清理（`%TEMP%\fw-smoke-*`）。

### A.2 fullstackflow

```
cd skills/fullstackflow/plugins/fsflow
npm run verify
→ node scripts/audit/plugin-check.js  → ❌ 插件一致性检查失败（138 项），EXIT=1
→ node scripts/__tests__/run-all.js   → ❌ 7/18 个测试文件失败，EXIT=1
```

一致性检查失败模式（节选）：

```
- commands/run.md 缺少 description
- Skill name 与目录不一致: api-generator -> (空)
- Skill 缺少 description: api-generator
- Skill name 重复: undefined
- 插件内 use_skill 调用指向不存在的技能: harness-start（commands/fullstack.md）
- README License 与 manifest 不一致
- README Agent 注册名不一致: 代码审查师
- README Agent 模型不一致: 代码审查师
```

**根因定位**（已用 node 单行脚本复现）：`scripts/audit/plugin-check.js:53-66` 的 `frontmatter()` 用 `/^---\s*\n([\s\S]*?)\n---\s*\n/` 取块后按 `\n` 切行，再逐行匹配 `/^([A-Za-z][\w-]*):\s*(.*)$/`。CRLF 文件每行尾部带 `\r`，而 JS 正则的 `.` 不匹配 `\r`（它是行终止符）、`$`（非 multiline）也不在 `\r` 前成立，故整行匹配失败 → `fields.name`/`fields.description` 全为 `undefined` → 触发「name 与目录不一致 / 缺少 description / name 重复 undefined / use_skill 指向不存在技能 / README agent 比对失败」的级联报错。同目录 `agents/*.md` 与 `commands/*.md` 均受影响。

失败测试分类：

| 测试文件 | 失败现象 | 定性 |
|---|---|---|
| `flow-regression.test.js` | 「检索入口含主仓绝对路径」等 5 项失败 | 路径分隔符耦合（疑似） |
| `prompt-scope.test.js:37` | `agentPrompt.includes(path.join(sandbox,'backend'))` 为假 | 路径分隔符耦合（确定） |
| `review-coverage.test.js` | `ENOENT ... \untracked` | 路径含 `\r`（确定） |
| `runtime-guards.test.js` | `ENOENT ... \src\line` | 路径含 `\r`（确定） |
| `kb-history.test.js` / `kb-maintenance.test.js` | 严格相等断言失败 | 换行/内容比较（疑似） |
| `kb-scripts.test.js` | 「裸文件名 `helper.js` 兜底到 `src/helper.js`」 | 疑似真实缺口（需作者确认） |

### A.3 一个对照结论

同一台机器、同一天、同为 Node 内置模块实现：`frontend-workflow` 的脚本在 CRLF 工作区零失败，`fullstackflow` 的检查器与 7 个测试失败。这说明差异不在「是否做过 Windows 兼容」的运气，而在**是否为跨平台输入（换行符、路径分隔符）写过容错**——而这一点恰好落在「可验证性」与「工程化管控」的评分依据上，故本报告对 `fullstackflow` 的 D6/D7 做了扣分而非清零处理。
