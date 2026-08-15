# frontend-workflow skill 审查报告

> **审查日期**：2026-08-15
> **审查对象**：`F:\Develop\www\mySkills\skills\frontend-workflow`（v1.1.1）
> **整改状态**：✅ 本报告所列问题已于 2026-08-15 按第六节路线图修复完毕（skill 升至 **v1.2.0**），整改摘要见 skill 内 `CHANGELOG.md` 的 [1.2.0] 条目；本报告保留为整改依据与审计存档。
> **审查方式**：全量文件静态通读（SKILL.md / README / CHANGELOG / 12 个 references / 8 个 .agents / 7 个 scripts / 19 个提示词模板）+ **状态机与同步脚本在临时目录实跑验证**（Node v22.22.0 / Python 3.12.9）+ 分层并行审查（references / .agents / 模板三层子代理）。
> **审查范围**：skill 内部一致性 + 当前运行环境（DeepSeek Harness）适配。仅产出本报告，未修改任何 skill 文件。

---

## 〇、执行摘要

- 总体架构设计优秀：**路由层 + 领域规则层 + 角色层 + 状态机层**四层清晰，双模式（单/多 agent）并存、懒加载 reference 控制上下文、脚本做确定性校验，是值得保留的底座。
- 问题集中在两个层面：**① 少量脚本缺陷直接破坏功能**（sync 校验崩溃、biz-doc skip 死锁、人工 Gate 状态机架空）；**② 多份文档互为"单一事实来源"却已大面积漂移**（目录名、安装路径、人工 Gate 清单、阶段编号三套并存）。
- 统计：**P0 阻断级 2 条**；**P1 高风险 5 条**；**P2 一致性/维护性 17 条**；**P3 优化建议 24 条**；另有环境适配专项 6 条。每条均附影响与修复建议，可直接作为整改清单。
- 修复成本低：P0 一处为一行动笔误、一处为相对路径层级错误；P1 各需一处脚本小改 + 对应文档同步；P2/P3 多为批量文案统一与维护性加固。

---

## 一、P0 阻断级（必须立即修复）

### P0-1 `sync-fw-openspec.cjs check` 引用未定义函数，校验功能必然崩溃（已实跑复现）
- **位置**：`scripts/sync-fw-openspec.cjs:347`（`cmdCheck`）
- **问题**：`const s = readFileSync(specFile, 'utf8');` —— 文件头部只 `require` 了 `fs`，`readFileSync` 是未定义标识符。只要 capability 规范文件存在（即 `init` 成功后的正常状态），`check` 子命令必抛 `ReferenceError: readFileSync is not defined`（实测：Node v22.22.0，exit=1，栈指向 `cmdCheck` 第 347 行）。`node --check` 语法检查无法发现此类运行时错误，属漏网。
- **影响**：3.7 活文档「OpenSpec 关联模式」的 9.5 校验环节（`fw-dev-spec.md` 明确要求执行 `check`）完全不可用；`check` 是关联模式唯一的一致性校验入口，崩溃后无法发现锚点缺失/指纹漂移。
- **修复建议**：改为 `const s = fs.readFileSync(specFile, 'utf8')`（或复用文件内已有的 `readFileSafe`，并保持 `null` 判断语义）。建议顺手为 `cmdCheck` 补一个最小冒烟测试（构造 spec 存在场景）。

### P0-2 「OpenSpec 关联模式」相对路径少一级：`openspecPath` 默认指向 `fw_dev_spec/openspec` 而非项目根（路径推演已验证）
- **位置**：`references/fw-dev-spec.md:273`（9.4 示例块 `openspecPath: ../../openspec`）、`scripts/sync-fw-openspec.cjs:117,159,195`（默认值 `'../../openspec'`）
- **问题**：活文档按 `fw-dev-spec.md` 4.3 落在 `fw_dev_spec/<需求名>-<日期>/specs/<文档>.md`。脚本以 `path.dirname(活文档)` 为基准解析 `openspecPath`：从 `fw_dev_spec/<名>/specs/` 向上 2 级是 `fw_dev_spec/`，`../../openspec` 实际解析为 **`fw_dev_spec/openspec`**，而项目根的 openspec 目录需要 `../../../openspec`。文档 9.4 示例与脚本默认值同病。
- **影响**：不显式传 `--openspec` 时，`init` 的环境校验（`fs.existsSync(openspecDir)`）在"项目根已有 openspec/"的正常场景下必然失败并退出；`sync`/`check` 同样定位错误目录。即关联模式默认用法下 `init` 无法完成初始化，与 P0-1 叠加后该模式两端全断。
- **修复建议**：脚本默认值改为 `'../../../openspec'`，`renderBlock` 默认值同步；`fw-dev-spec.md` 9.4 示例与注释改为 `../../../openspec`，并加一句说明"相对活文档所在 `specs/` 目录解析"；建议脚本在 init 时打印解析后的绝对路径（已打印，保持）并对"疑似解析到 fw_dev_spec 子目录"的场景给出警示。

---

## 二、P1 高风险（短期必修）

### P1-1 人工 Gate 在状态机层面被架空：`advance` 离开 Gate 阶段自动置 `gateChecks=true`，`validate` 不拦截（已实跑复现）
- **位置**：`scripts/advance-fw-phase.cjs:95-105`、`scripts/validate-fw-phase-gate.cjs:74,90-97`；对照 `references/multi-agent-orchestration.md` §9.4（第 204-206 行）、`SKILL.md` 2.2c-6
- **问题**：实测三条链路：
  1. `advance` 进入 Gate 阶段（如 1→2）时，`validate` 对目标 Gate 只输出 warning、不阻断（第 90-97 行）；
  2. `advance` 离开 Gate 阶段（如 2→3）时，无论用户是否确认，直接把 `gateChecks.staticConfirmed` 置 `true`（第 101-104 行）；
  3. `validate` 对前置阶段的产物检查显式跳过 `gate` 类型（第 74 行）。
  实测记录：`advance 2` 后 `gateChecks.staticConfirmed` 仍为 `false`，此时 `advance 3` 照样成功并把该字段自动置 `true`。而编排协议 §9.4 声称 Gate 已"从提示词约定升级为脚本强制"，SKILL.md 2.2c-6 也声称"门控才放行后续生成阶段"——与实现相悖。此外脚本目录中**没有独立的 Gate 置位命令**，文档要编排器"置位后推进"，但唯一的置位途径是手改 JSON 或依赖 advance 的自动置位。
- **影响**：④⑤a⑦⑦c⑧a⑪⑫ 六个核心人工确认点在状态机里**零强制力**。编排器一旦疏忽（漏问用户、或被生成 agent 带偏），流程可无确认穿透所有 Gate，且状态文件会被写成"已确认"，事后无法审计。这是多 agent 模式最核心的质量承诺的落空。
- **修复建议**（二选一，推荐前者）：
  1. **Gate 显式置位 + validate 强校验**：新增 `set-fw-gate.cjs <任务名> <gateKey>`（或给现有脚本加 `--confirm` 子命令）；`advance` 删除"离开 Gate 自动置 true"逻辑；`validate` 把"前置 phase 为 gate 且 `gateChecks[gateKey]!==true`"列为 blocker（不再 `continue`）。
  2. 保持自动置位，但把编排协议/ SKILL.md 的措辞改为"Gate 由编排器在获得用户确认后调用 advance 离开，advance 内置记录"，并明确状态机不独立强制 Gate。

### P1-2 `--biz-doc skip`（⑤a 选择"跳过业务文档"）流程在 phase 4 被永久卡死（已实跑复现）
- **位置**：`scripts/workflow-state-utils.cjs:99`（`PHASE_ARTIFACTS[3]` dir 校验）+ `scripts/validate-fw-phase-gate.cjs:67-79`；对照 `SKILL.md` 2.2c-2（`--biz-doc` 含 `skip`）、`multi-agent-orchestration.md` §四（方案含"跳过"）
- **问题**：phase 3（⑤a⑤）的标志产物固定为 `openspec/` 或 `fw_dev_spec/` 目录存在，校验逻辑完全不感知 `bizDocPlan`。实测：`create-fw-workflow.cjs skip-task --start 3 --biz-doc skip` 后，`advance 3` 成功，`validate 4` 必返回 blocker"业务文档目录缺失"，且没有任何脚本命令能把 phase 3 标记为 skipped（`--start` 只能标记起始之前的阶段）。
- **影响**：端到端流程中用户在 ⑤a 选择"跳过业务文档"（文档已明确支持该选项）后，状态机死锁，只能手改 JSON（把 phase 3 置 skipped）或伪造空目录才能继续——编排器会卡在 ⑥ 前，多 agent 流程中断。
- **修复建议**：`validate` 校验 phase 3 的 dir 产物前，先读 `state.bizDocPlan`：为 `skip` 时跳过该检查；同时给 `rollback` 之外的场景补一个脚本化"跳过 phase"手段（如 `create` 支持 `--skip <phase>`，或新增 `mark-phase-skipped` 子命令），避免一切手改 JSON。`advance` 把 skipped 前驱改标 completed 的问题（见 P3-1③）一并处理。

### P1-3 ⑤a 业务文档方案确认的职责归属四方分裂
- **位置**：`SKILL.md` 2.2 阶段表（⑤a=编排器人工 Gate）；`.agents/prd-analyst.md:3,8,26`（自述 ⑤a⑤，但第 26 行又承认"由编排器在 ⑤a 与用户确认后传入"）；`references/multi-agent-orchestration.md` §二:30 / §三:50,59；`scripts/workflow-state-utils.cjs:40,52,78`（`PHASE_DISPLAY[3]='⑤a⑤'`、`PHASE_AGENTS[3]='prd-analyst'`）
- **问题**：⑤a（决定 OpenSpec / fw-dev-spec / 跳过）是 ⑤ 的内嵌人工 Gate。SKILL.md 路由层把 ⑤a 判给编排器、⑤ 判给 prd-analyst；而编排协议、状态机脚本、prd-analyst 自身 frontmatter 都把"⑤a⑤"整体打包给 prd-analyst——四份"权威"互相矛盾，prd-analyst 文件内部还自相矛盾。
- **影响**：多 agent 执行时编排器无法确定是否要先代做 ⑤a；若按编排协议 spawn prd-analyst 处理 ⑤a⑤，则人工 Gate 落到生成 agent 手里，与"编排器统一持有 Gate"不变量冲突；若按 SKILL.md，则状态机 phase 3 的展示编号与负责 Agent 数组又对不上。
- **修复建议**：收敛为一种口径。推荐：**⑤a 由编排器执行并置位，prd-analyst 只做 ⑤**。同步修改：`prd-analyst.md` frontmatter/标题去掉 ⑤a；`workflow-orchestrator.md` spawn 表；`multi-agent-orchestration.md` §二/§三；`workflow-state-utils.cjs` 的 `PHASE_DISPLAY[3]`（改为 `⑤`，或显式注明"⑤a 由编排器 Gate"）。

### P1-4 多 Agent 模板的 `advance` 目标 phase 号 off-by-one，按 01/02/06 照抄会在 Gate 处原地卡住
- **位置**：`技能使用提示词模板/多Agent模式/01-Figma还原-多Agent.md:43`、`02-Figma原型转OpenSpec-PRD-多Agent.md:43`、`06-业务文档接入与前端工程实现-多Agent.md:45`；正确示例 `05-Swagger接口定义生成-多Agent.md:44`
- **问题**：脚本语义为「`advance <目标phase>` → 目标前驱置 completed、目标置 running，且**离开** Gate 阶段时自动置位对应 gateChecks」。因此正确的 Gate 模式是"确认后 advance 到**下一个** phase"：模板 05 写「确认后 `advance 7`（离开 phase 6 ⑦b⑦c）」是对的；而模板 01 写「确认静态页后 `advance 2`」（2 是 Gate ④ 自身）、02 写「确认需求后 `advance 5`」（5 是 Gate ⑦ 自身）、06 写「确认业务后 `advance 9`」（9 是 Gate ⑪ 自身），照抄结果是把状态机停在 Gate 阶段原地，不进入下一生成阶段。01 同行的 `validate-fw-phase-gate.cjs <任务名> 2` 也存在同源误用。
- **影响**：三份模板照抄即卡流程（在 ④/⑦/⑪ 确认后无进展）；与 P1-1 叠加后更难排查（gateChecks 被置位但 phase 不前进）。同一套模板里 01/02/06 错、05 对，属复制笔误而非有意约定。
- **修复建议**：三处 `advance` 目标改为 `3`/`6`/`10`，01 的 `validate` 目标同步改 `3`；并在编排协议 §9 补一句统一范式："Gate 确认后的推进目标是**下一**内部 phase（advance <gatePhase+1>）"，防止再次笔误。

### P1-5 「默认单 agent / 默认多 agent」口径在 SKILL.md 与模板 08/09/10 间互相矛盾
- **位置**：`SKILL.md:96`（2.2c：默认单 agent，仅端到端例外）；`技能使用提示词模板/单Agent模式/08-端到端全流程.md:62`（"默认即走多 agent：在提示词开头追加…后"+"单 agent 只是可切换的默认回退"，自相矛盾）；`09-TAPD缺陷修复.md:63`（"默认即由专职 agent tapd-bugfixer 执行"，同段又要求"显式追加触发句"）；`10-活文档关联OpenSpec.md:60`（"默认由 prd-analyst 执行"，同段又要求显式追加）；`技能使用提示词模板/README.md:27`（10 标"可选"，而 04 同为 3.7 亦标"可选"，但 09 标"启用"）
- **问题**：SKILL.md 权威口径只有端到端（08）默认多 agent；模板 09/10 却声称 TAPD 与 3.7 关联也"默认多 agent"，且同一段既说"默认"又要"显式追加触发句"；模板 08 说"默认多 agent"却仍要求追加触发句、"默认回退"一词本身自相矛盾；模板 README 对 09/10 的"启用/可选"标注也互不一致。
- **影响**：用户与编排器无法确定某场景的实际默认模式与是否需要追加触发句，直接动摇"单 Agent→多 Agent 切换"机制的可信度，可能造成用户以为已启用多 agent 而实际单 agent 跑完（或反之）。
- **修复建议**：统一口径为"**除端到端（08）外一律默认单 agent；要启用多 agent 一律在开头追加『用多 agent / 团队协作模式』**"。删除 09/10 的"默认即由专职 agent 执行"表述，模板 10 的多 Agent 块与模板 README 第 27 行标注改回"可选"。

---

## 三、P2 一致性与维护性（中期统一）

### P2-1 qa-reviewer「偏差报告落盘」与「只读白名单」自相矛盾，门控可能误阻断
- **位置**：`.agents/qa-reviewer.md:31-38,93,96,112`；`.agents/workflow-orchestrator.md`（无代写职责）
- **问题**：qa-reviewer 的"交付物（唯一产物）"要求报告落位 `.codebuddy/plans/<任务名>-review-<阶段>.md` 并回报路径（第 33/38 行），Checkpoint #3 也要求"报告必须落位"（第 112 行）；但工具白名单禁止一切写工具（第 93 行）并声明"由编排器落盘"（第 96 行）。编排器角色文件却未声明"代为落盘 qa-reviewer 报告"的职责。`validate-fw-phase-gate.cjs` 以 `-review-*.md` 文件存在性作为 ③⑥⑩ 产物校验——若双方都以为对方写，门控会误阻断。
- **影响**：多 agent 模式 ③⑥⑩ 检查环节存在"报告无人落盘"的真实风险；出现即表现为门控"产物未就绪"假阳性。
- **修复建议**：明确单一责任人。推荐：qa-reviewer 只回传报告内容，编排器落盘，并在 `workflow-orchestrator.md` 推进职责中显式补一条；同时 `validate` 的报告存在性校验保持，但编排器落盘步骤写进 Checkpoint。

### P2-2 人工 Gate 清单"⑦b 是否入列"在 6+ 处漂移
- **位置**：`SKILL.md:125`（含⑦b）、`SKILL.md:155`（不含⑦b，正确版）、`README.md:86,109`、`references/multi-agent-orchestration.md:28,206,256`、`frontend-workflow-usage.md:81,201`、`技能使用提示词模板/多Agent模式/README.md:42`、模板 08（两处）——均写作"④⑤a⑦b⑦c⑧a⑪⑫"（含⑦b、漏⑦）
- **问题**：权威事实（状态机 gate 阶段 = 2/5/6/9 对应 staticConfirmed/docConfirmed/apiConfirmed/bizConfirmed）对应 Gate 清单应为 **④⑤a⑦⑦c⑧a⑪⑫**（⑦ 是独立 Gate 阶段，⑦b 不单独占 phase）。SKILL.md 内部两份清单就不一致；README/编排协议/usage/模板多数把 ⑦b 当 Gate、把 ⑦ 丢掉。而 `api-contractor.md` 第 3 步又新增了"⑦b 模式确认【人工 Gate】"（生成前），该内嵌 Gate 从未被任何权威清单登记。
- **影响**：编排器在多处可能多停/漏停；"模式确认（⑦b 内嵌）"与"生成后验收（⑦c）"两个 Gate 的关系从未被厘清。
- **修复建议**：统一为 **④⑤a⑦⑦c⑧a⑪⑫**，并将"⑦b 模式确认"显式标注为"⑦b 内嵌 Gate（同 ⑤a/⑧a，不单独占 phase）"；批量替换 README/编排协议/usage/模板中的错误清单；修正 `SKILL.md:125`。

### P2-3 目录名/安装路径三套并存，安装说明照做会失败
- **位置**：`README.md:1,10,113-120`（`frontend-workflow-skills` + WorkBuddy `~/.workbuddy/skills`）、`frontend-workflow-usage.md:8,19`（`~/.codebuddy/skills/frontend-workflow-skills/`，CodeBuddy）、`references/multi-agent-orchestration.md:3` 与 `.agents/workflow-orchestrator.md:8`（自称"frontend-workflow-skills 的编排器/单一事实来源"）、实际目录为 `skills/frontend-workflow`（DeepSeek Harness）
- **问题**：README 的安装命令 `cp -r frontend-workflow-skills ...` 复制的是一个不存在的目录名；usage 手册声称 skill 位于 CodeBuddy 的 skills 路径且用旧名；README 又说安装到 WorkBuddy。三套宿主、两个目录名并存，且与当前实际部署位置（`mySkills/skills/frontend-workflow`）全部不符。
- **影响**：新用户按任一文档安装都会失败或装错位置；文档可信度受损。
- **修复建议**：README 安装章节改为环境无关表述（"复制本目录到宿主 skills 目录，目录名保持 `frontend-workflow`"），另附宿主对照表（WorkBuddy/CodeBuddy/DeepSeek Harness 各一行）；usage 手册第 8/19 行的旧路径改为通用描述或删除绝对路径。

### P2-4 README 目录树与脚本清单过时
- **位置**：`README.md:9-40`（目录树）、`README.md:78-84`（脚本清单）
- **问题**：目录树根名用旧名 `frontend-workflow-skills/`；`scripts/` 列表只有 6 个脚本，**缺 `rollback-fw-phase.cjs`**（README 的 create 命令示例同样缺 `--biz-doc`）；树中 `api-contractor` 标注"阶段⑦b"而 SKILL.md/角色文件为 ⑦b⑦c。
- **影响**：README 与 SKILL.md 抢"能力索引"权威，读者按树理解会漏掉回退能力与关联模式脚本。
- **修复建议**：同步 README 目录树（补 rollback-fw-phase.cjs、sync-fw-openspec.cjs 已有、改目录名与 ⑦b⑦c），并把"脚本清单以 scripts/ 目录为准、SKILL.md 2.2c 为用法权威"写进 README 约定。

### P2-5 "12 阶段主流程"说法与实际不符；阶段编号三套并存
- **位置**：`SKILL.md:27,88`、`references/multi-agent-orchestration.md:247`、模板 07/09 中"12 阶段状态机"；`frontend-workflow-usage.md:32-39` 与 `技能使用提示词模板/README.md:57-64` 给 references 编了 ①②③…序号；SKILL.md 3.1~3.9 是第三套
- **问题**：状态机内部 phase 为 **0~10 共 11 个**，展示编号 ②~⑫；全库无"①"的定义，却称"12 阶段"。references 在 SKILL.md 索引里是 3.1~3.9，在 usage 手册里是 ①~⑧，在模板 README 里是 ①~⑦+⚙——三套编号并存，交叉引用时极易指错。
- **影响**：文档间互相引用（"见 XX 章/XX 阶段"）经常对不上，读者与 agent 都需要额外脑内换算。
- **修复建议**：统一口径——"11 个内部 phase（0~10）/ 展示 ②~⑫（含 ⑤a/⑦b⑦c/⑧a 内嵌点）"，删除"12 阶段"表述；references 编号统一采用 SKILL.md 的 3.x 体系，usage/模板 README 的树图改回文件名引用。

### P2-6 3.7 关联模式：文档目标路径与脚本实际路径不一致
- **位置**：`references/fw-dev-spec.md:260`（9.3 要求写入 `openspec/changes/<change-id>/specs/<capability>/spec.md`）vs `scripts/sync-fw-openspec.cjs:208,289`（脚手架与校验均落在 `openspec/specs/<capability>/spec.md` 顶层 specs）
- **问题**：OpenSpec 标准布局中 delta 应写在 changes 目录下；脚本 `init` 只建顶层 `specs/<cap>/spec.md` 和 `changes/<id>/{proposal,design,tasks}.md`，从不创建 `changes/<id>/specs/`。按 9.3 执行回写的 Agent 会找不到目标目录；而 `check` 只校验顶层 specs 的锚点与指纹。
- **影响**：开启关联模式后，Agent 按文档回写会落空或自行造目录，与脚本的校验体系脱节。
- **修复建议**：二选一并在文档+脚本同步收敛：(a) 按 OpenSpec 惯例，脚本 `init` 增建 `changes/<id>/specs/<cap>/spec.md`，`check` 同步校验；(b) 简化方案只维护顶层 specs，改写 9.3 的目标路径。

### P2-7 api-contractor 工作流缺"生成后人工验收（⑦c）"步骤
- **位置**：`.agents/api-contractor.md:8,35-72,91-97`；对照 `references/api-definition-generation.md` 第十章"生成后人工 Gate"
- **问题**：角色 intro 声称"生成完成并经用户确认验收（gateChecks.apiConfirmed=true）后本阶段才算通过"，但核心工作流程 7 步只有生成前的"模式确认【人工 Gate】"（第 3 步），7 步结束后没有生成后验收步骤，5 条 Checkpoint 也无此项。
- **影响**：api-contractor 可能只做模式确认就回报，漏掉 ⑦c 生成后验收；而 ⑦c 是内部 phase 6 唯一的 gate 校验项（`apiConfirmed`），漏掉即跳过人工确认。
- **修复建议**：工作流末尾补"8. 生成后人工验收【人工 Gate】→ 经编排器置 `apiConfirmed=true`"，并加 Checkpoint 第 6 条。

### P2-8 编排器 spawn 表缺行/错行
- **位置**：`.agents/workflow-orchestrator.md:51-58`
- **问题**：表中"⑦b | api-contractor"漏 ⑦c；整表无 3.5 测试分支的 `test-engineer` 行（只有 3.6 | tapd-bugfixer）。与编排协议 §二/§三（api-contractor=⑦b⑦c）、SKILL.md 3.8（8 角色含 test-engineer）不一致。
- **影响**：编排器照表 spawn 可能漏 ⑦c 验收；测试任务无角色可派。
- **修复建议**：⑦b→⑦b⑦c；补"独立分支 3.5（占位）| test-engineer"行。

### P2-9 3.5 测试分支定位三方不一致
- **位置**：`SKILL.md:90`（2.2b 独立分支只列 3.6/3.7）、`.agents/test-engineer.md:8` 与 `references/multi-agent-orchestration.md:249`（称 3.5 独立分支）、`references/testing.md:4`（暗示插在"业务逻辑实现 → 验收"之间）
- **问题**：测试到底是"独立生命周期"还是"主流程可选插入环节"没有定论；主流程 phase 表与编排器 spawn 表也都没有测试的位置。
- **影响**：触发测试任务时编排器无 phase 可挂、无调度规则可用。
- **修复建议**：明确 3.5 为"可选环节，插在 ⑨→⑩ 之间（生成业务逻辑后、终验前），由 test-engineer 执行"，在 SKILL.md 2.2b、编排协议 §十一、编排器 spawn 表三处统一。

### P2-10 qa-reviewer 只读约束无工具层强制，报告内容无结构校验
- **位置**：`references/multi-agent-orchestration.md:37`、`.agents/qa-reviewer.md:89-96`、`scripts/validate-fw-phase-gate.cjs:97`（只查 `-review-*.md` 存在性）
- **问题**：编排协议自认只读约束"通过提示词强制，不依赖 hooks"；门控脚本只校验报告文件存在，不校验 6 字段结构，也检测不到 qa-reviewer 是否越权改源码。
- **影响**：只读承诺可被绕过；结构不合规的报告照样过门控，回流时生成 agent 拿不到"路径+行号+规则来源"锚点。
- **修复建议**：宿主支持时用工具级只读权限授予 qa-reviewer（DSH 下可用 subagent 工具白名单/角色权限）；编排器在 advance 前对报告做轻量结构解析（至少校验 6 字段与"检查结论"段）。

### P2-11 测试能力 3.5 整体占位，但触发词已对外承诺
- **位置**：`references/testing.md`（27 行骨架）、`.agents/test-engineer.md`（占位）、`SKILL.md` frontmatter description 与宿主技能目录中的触发词（"写单测/组件测试/E2E"）
- **问题**：测试规则未定稿，但 skill 描述把测试类请求列入触发条件；命中后只能提示"规范未定稿"再让用户手写要求，体验断裂。
- **影响**：触发词承诺的能力实际不可用，用户预期落空。
- **修复建议**：短期在 SKILL.md 测试类触发说明中显式标注"规则未定稿，触发后由 test-engineer 引导补充约定"（README 已有类似表述，SKILL.md 未同步）；中期补全 testing.md 四类规范与 QA Checklist（骨架已就绪，工作量可控）。

### P2-12 skill 目录内遗留旧分析文档（安装包污染）
- **位置**：`skills/frontend-workflow/dev/workflow-analysis(已修复).md`
- **问题**：2026-07-21 的旧分析报告残留在 skill 安装目录内，会随 skill 一起被复制分发；其内容（旧目录名、file:// 旧路径、已过时结论）对使用者是噪音，且 `dev/` 不属于 skill 运行时结构。
- **影响**：安装包体积与噪音；文档中旧路径可能误导。
- **修复建议**：将该文件移出 skill 目录（如并入仓库级 `dev/` 归档或删除）；skill 目录内不保留任何 dev/分析类产物。

### P2-13 TAPD 工具速查表阶段标签与主流程错位
- **位置**：`references/tapd-tool-params.md:14-16`
- **问题**：工具一览把 `get_workitem_types`、`get_workflows_status_map` 标为"阶段二"，但 `tapd-bugfix-workflow.md` 实际在**阶段三（状态映射）**使用；`get_comments` 标为"阶段四"，实际在**阶段三（缺陷分组）**使用（该行自身备注就写"用于分组判定"）。
- **影响**：agent 按速查表找工具会找错阶段，增大执行偏差；两份 3.6 文档互相矛盾。
- **修复建议**：三行阶段列改为"阶段三"，并在表头加兜底说明"以 tapd-bugfix-workflow.md 阶段划分为准"。

### P2-14 `fw-dev-spec.md` 9.6 悬空引用"第六章/第八章既有清单"
- **位置**：`references/fw-dev-spec.md:293`
- **问题**：9.6 写"在第六章 / 第八章既有清单基础上…"，但本文件第六章是「组织形式决策」、第八章是「通用协作约定」，都不是校验清单；基础质量清单实际在 `prototype-to-openspec-prd.md` 第八章，且未跨文件指明。
- **影响**：读者找不到"既有清单"，9.6 的"关联模式补充项"失去基准，校验口径不完整。
- **修复建议**：改为"在 `references/prototype-to-openspec-prd.md` 第八章质量清单基础上"，或在 fw-dev-spec 内补一份基础清单后自引用。

### P2-15 单 Agent 模板 07/09 标题编号错位（标题号 ≠ 文件名号）
- **位置**：`技能使用提示词模板/单Agent模式/07-测试能力（待扩展）.md:1`（标题写"06"）、`09-TAPD缺陷修复.md:1`（标题写"08"）
- **问题**：模板正文大标题里的序号与文件名序号不一致（07→06、09→08），与模板 README 索引、SKILL.md 3.9 的 01~10 编号体系错位。
- **影响**：检索、引用、复制标题时易错认模板归属；说明手工维护编号必然漂移（见 P3-20 模板骨架建议）。
- **修复建议**：两处标题序号改为"07"/"09"。

### P2-16 模板 10 多 Agent 块残留"TAPD/"复制痕迹
- **位置**：`技能使用提示词模板/单Agent模式/10-活文档关联OpenSpec.md:60`
- **问题**："关联 Gate 与 openspec init 确认仍须人工确认，**TAPD/**openspec 写操作前须询问"——模板 10 是 fw-dev-spec 关联 OpenSpec，与 TAPD 无关，属从模板 09 复制粘贴残留。
- **影响**：误导用户以为该流程涉及 TAPD 写操作。
- **修复建议**：删除"TAPD/"，仅保留 openspec 写操作询问。

### P2-17 模板 01 精简版使用未定义的占位符 `{{figma_url}}`
- **位置**：`技能使用提示词模板/单Agent模式/01-Figma还原.md:44`（模板 B）vs 第 49-54 行（占位符表只定义 `{{figma_url_or_node}}`）
- **问题**：模板 B 使用了占位符说明表中不存在的名字，与模板 A / 表格不一致。
- **影响**：用户按表替换占位符会漏改模板 B 里的 `{{figma_url}}`，粘贴后留下未替换占位符。
- **修复建议**：模板 B 改用 `{{figma_url_or_node}}`，或在表中补充 `{{figma_url}}` 别名说明。

---

## 四、P3 优化建议（锦上添花）

### P3-1 状态机细粒度问题（已实跑验证，共 6 小点）
- **位置**：`scripts/rollback-fw-phase.cjs:70-85`、`scripts/advance-fw-phase.cjs:95-97`、`scripts/create-fw-workflow.cjs:59`、`scripts/workflow-state-utils.cjs:108,236-246`
- **问题**：① `rollback` 可回退到 `skipped` 阶段（实测 `--start 3` 任务可回退到 phase 1，skipped 被"复活"为 running）；② 回退不重置 `reviewLoopCount` 与 `pendingConfirmations`；③ `advance` 会把 skipped 的前驱阶段改标 completed（实测 `--start 3` 时 advance 3 将 phase 2 从 skipped→completed）；④ `--biz-doc` 不校验枚举值（实测 `bogus` 被接受并写入状态文件）；⑤ `reviewLoopCount`（回流上限 3 次）无任何脚本强制；⑥ 无"提前完成/中止"机制（如 `--start 6` 的接口-only 任务永远到不了 final，状态文件永久 running）。
- **影响**：边缘场景下状态语义漂移；回流上限依赖编排器自觉。
- **修复建议**：rollback 拒绝 skipped 目标（或显式提示）；回退时重置回流计数；advance 保持 skipped 原状；`--biz-doc` 加枚举校验；如支持提前完成可新增 `finish` 子命令或允许 `advance 10` 跳过中间 phase（需先解决 P1-2 的 skip 语义）。

### P3-2 `figma-design-constraint.md` 章节顺序"一 → 〇 → 二"，且 SKILL.md 索引漏收
- **位置**：`references/figma-design-constraint.md:16-101`；`SKILL.md:168`（3.1 章节索引）；`.agents/figma-restorer.md:17` 已用注释打补丁提示
- **问题**：第〇章（Figma 数据获取）排在第一章之后，靠角色文件注释"纠正"阅读顺序，说明作者已知但未修；SKILL.md 3.1 索引既未收录该"〇"章，又把第十二章（技术栈判断）与第十三章（项目类型判断）合并成一项"技术栈与项目类型适配"。
- **修复建议**：把第〇章移到文件开头（数据获取本就是第一步），删除 figma-restorer 中的顺序提示注释；同步更新 SKILL.md 3.1 索引，补齐"〇 数据获取"并拆分十二/十三两章。

### P3-3 横切安全约束与敏感操作清单在 7 个角色文件重复且已漂移
- **位置**：`figma-restorer.md:80,83`、`prd-analyst.md:79`、`api-contractor.md:88`、`frontend-implementer.md:72-76,95`、`tapd-bugfixer.md:71-78,84`、`test-engineer.md:58`、`workflow-orchestrator.md:85-87`；对照 `multi-agent-orchestration.md` §六
- **问题**：安全硬约束与敏感操作清单在 7+ 处复制，且三份敏感操作清单粒度/命名互不一致（§六：git/文件破坏/TAPD 写/命令/部署；编排器 §6：git/删除/批量替换/TAPD 写/npm/部署；tapd-bugfixer：update_bug/create_comments/execute_command/批量改码）。
- **修复建议**：提取共享块（`references/cross-cutting.md` 或 `.agents/_shared.md`），角色文件一行引用编排协议 §六/§七，消除漂移源。

### P3-4 `frontend-implementer.md` 硬约束要点漏"第五章 性能优化"
- **位置**：`.agents/frontend-implementer.md:55-87`（只列第一/二/三/四/六/七章）；对照 `.agents/qa-reviewer.md:58`（⑩ 检查含第五章）
- **修复建议**：补"第五章 · 性能优化（图片/懒加载/防抖节流/重渲染）"要点，避免 ⑩ 检查时才暴露。

### P3-5 test-engineer 与 testing.md 占位内容明细漂移
- **位置**：`.agents/test-engineer.md:20-28` vs `references/testing.md:8-19`
- **问题**：组件测试工具（Testing Library vs +Cypress Component）、视觉回归（Chromatic/Percy vs +Playwright 截图）、单元范围（工具函数/composables vs 纯函数/Store action/组件逻辑）、E2E 范围四处明细不一致。
- **修复建议**：以 testing.md 为权威骨架，test-engineer 表格改为指针引用，删除第二份拷贝。

### P3-6 8 个角色 frontmatter 无版本同步标记；SKILL.md 3.8 阶段描述漏 ⑧a
- **位置**：8 个 `.agents/*.md` frontmatter；`SKILL.md:187`（"frontend-implementer（⑧⑨）"）
- **问题**：角色文件无 `version`/`skillVersion` 字段，修订无法与 SKILL.md 版本对齐审计；SKILL.md 3.8 对 frontend-implementer 的描述漏 ⑧a（api-contractor 的 ⑦b⑦c 却写对了）。
- **修复建议**：frontmatter 加 `version: 1.1.1`（与 SKILL.md 同步）；3.8 改为"frontend-implementer（⑧a⑧⑨）"。

### P3-7 可复用 skill 内嵌项目专属内容
- **位置**：`frontend-workflow-usage.md`（整份，标题 `@command://frontend-workflow`、userlive Vue2.6 专属映射）；`技能使用提示词模板/单Agent模式/01-Figma还原.md:33-38`（"【本项目（Vue2/JS/ElementUI）适配】"块）、`05-Swagger接口定义生成.md:39-43`（`src/utils/http/http.js`、`v-permission`/`v-rich-text` 等 userlive 专属规则）、`06-业务文档接入与前端工程实现.md:36`
- **问题**：通用 skill 包内带了具体项目（userlive）的适配内容与 CodeBuddy 命令式调用约定；SKILL.md 2.1 明确支持 Vue2/Vue3/React/原生/小程序，项目适配本应由 usage 手册（1.2 已声明职责）承担，模板内嵌后形成双写、双处漂移。
- **修复建议**：usage 手册从 skill 移出到目标项目仓库（或改造成多栈适配矩阵的通用文档）；三个模板的项目适配块改为参数化示例（"若技术栈为 X 则…"通用写法）或删除并指向 usage 手册。

### P3-8 api-contractor「（7 阶段）」措辞歧义
- **位置**：`.agents/api-contractor.md:14,33`
- **问题**：必读注释"api-definition-generation.md —— Swagger → 接口定义生成（7 阶段）"中的"7 阶段"既不是该 reference 的章节数（共十章），也不是主流程阶段号（⑦b⑦c），容易与"核心工作流程（7 阶段）"混淆。
- **修复建议**：改为"（含十章规则）"或直接引用"第七章质量校验清单"。

### P3-9 编排协议 §9.1 create 用法漏 `--biz-doc`
- **位置**：`references/multi-agent-orchestration.md:179`
- **问题**：作为单一事实来源的 §9.1 只列 `[--start] [--title]`，漏 `--biz-doc`（SKILL.md 2.2c、编排器、脚本都有）。
- **修复建议**：补参数并加一句"默认 null，待 ⑤a 确认"。

### P3-10 其他小漂移汇总
- `README.md:16`（目录树）api-contractor 标"阶段⑦b"；`README.md:73` 角色表同理。
- `skill` 描述 frontmatter 与 README 对"测试能力（待扩展）"的说明，SKILL.md 正文 3.5 已注明占位，但 1.1/description 未醒目标注（并入 P2-11 修复）。
- `sync-fw-openspec.cjs` 的 `openspecInstalled()` 依赖 `npx --no-install`/全局 `openspec` CLI，check 每次运行都探测一次 CLI（慢且环境敏感），可缓存或降级为目录存在性检查。
- `workflow-state-utils.cjs` 的 `readStdin()` 未被任何脚本使用（死代码）。

### P3-11 编排协议 §三 phase 6 标志产物描述与脚本校验不一致
- **位置**：`references/multi-agent-orchestration.md:53` vs `scripts/workflow-state-utils.cjs:102`（`PHASE_ARTIFACTS[6]` = `type:'gate'`）
- **问题**：§三写 phase 6 标志产物为"接口定义文件 + gateChecks.apiConfirmed=true"，暗示有文件级门控；脚本实际只校验 `apiConfirmed`，不校验接口文件。
- **修复建议**：改为"接口定义文件（不强制文件校验）+ gateChecks.apiConfirmed=true"，与脚本对齐。

### P3-12 合并后各 reference 仍以"此 skill"自称 / 把 reference 误称 skill
- **位置**：`references/figma-design-constraint.md:3,666`、`api-definition-generation.md:3,7`、`prototype-to-openspec-prd.md:3,12,22`
- **问题**：这些文件原为独立 skill，现已是统一 skill 的 reference 子文件，正文仍称"此 skill 定义了/触发此 skill"；figma-design-constraint.md:666 更把 `frontend-engineering-standards` 称为"skill"（应为同目录 reference）。
- **影响**：与"单一入口 + references 子文件"架构定位不符，agent/读者认知噪音。
- **修复建议**：统一改为"本 reference / 本规则集"；:666 处改为"`references/frontend-engineering-standards.md` 第五章"。

### P3-13 `api-definition-generation.md` 第十章人工 Gate 未挂回主流程 ⑦c，且 SKILL.md 索引漏收
- **位置**：`references/api-definition-generation.md:347`；`SKILL.md:174`（3.4 索引）
- **问题**：第十章"生成后人工 Gate"即主流程 ⑦c（`gateChecks.apiConfirmed`），但文中未标注对应关系；SKILL.md 3.4 索引也只列到"质量校验清单"，漏了该章。
- **修复建议**：章节标注"对应主流程 ⑦c"，并在 SKILL.md 3.4 索引补"生成后人工 Gate"。

### P3-14 TAPD 计划恢复检测只按"当天日期"查找，跨天中断会失效
- **位置**：`references/tapd-bugfix-workflow.md:147`
- **问题**：恢复只读 `.bugfix-workflow/bugfix-plan-YYYY-MM-DD.md`（当天日期）；计划若前一天生成、次日恢复则找不到，退化为"从阶段一重新执行"。
- **影响**：跨天中断恢复失效，可能重复执行导致重复发评论/重复修复。
- **修复建议**：改为"读取 `.bugfix-workflow/` 下最新的 `bugfix-plan-*.md`"（glob 匹配 + 按 mtime 排序）。

### P3-15 TAPD 4.1 缺"实施步骤第 1 步勾选 [x]"，与 4.2/4.3/4.4 不对称
- **位置**：`references/tapd-bugfix-workflow.md:158-164`（对照第 170/179/187 行；模板 `tapd-plan-template.md:109` 确有"第 1 步：修复前端缺陷"）
- **修复建议**：4.1 补"实施步骤第 1 步勾选为 [x]"，与其余三组对齐。

### P3-16 TAPD 链接模板的 `{tapd_base_url}` 占位符全库未定义
- **位置**：`references/tapd-plan-template.md:62,81,97`
- **问题**：链接模板使用 `{tapd_base_url}/{workspace_id}/bugtrace/bugs/view/{id}`，但该占位符在 12 个 reference 与 SKILL.md 中均无取值说明。
- **修复建议**：模板头部补取值说明（如"TAPD 域名，例如 `https://www.tapd.cn`"），或改为可直接拼接的常量。

### P3-17 模板占位符写法不规范：花括号内混入中文/全角标点/逻辑表达式
- **位置**：`单Agent模式/03-MD原型文档转OpenSpec-PRD.md:16,17`、`02-Figma原型转OpenSpec-PRD.md:17`、`04-开发计划活文档.md:43`、`08-端到端全流程.md` 多处（如 `{{tech_stack，如 Vue2/JS/ElementUI}}`、`{{swagger_path or 无}}`、`{{figma_source | md_path}}`）
- **问题**：与"`{{占位符}}` + 括号外注释"的规范写法不一致，未来若做占位符校验/自动替换会解析失败。
- **修复建议**：统一为花括号内只放占位符名，取值说明移出括号外。

### P3-18 模板 04 与 10（同为 3.7）占位符命名两套
- **位置**：`单Agent模式/04-开发计划活文档.md:48-54`（`{{source_type}}/{{requirement_name}}/{{project_type}}` 等）vs `10-活文档关联OpenSpec.md:49-56`（`{{source}}/{{req_name}}/{{stack}}/{{org}}`，且 `{{stack}}` 示例是 Vue3+TS，与 usage 手册 Vue2 项目不一致）
- **修复建议**：10 复用 04 的占位符命名，仅新增 `{{capability}}`/`{{change_id}}`。

### P3-19 模板 README 缺跨模板占位符汇总表
- **位置**：`技能使用提示词模板/README.md:12-29`
- **问题**：无全局占位符总表，同名占位符（`{{tech_stack}}`/`{{project_dir}}` 等）在各模板的取值/示例无法一眼核对（P2-17、P3-18 即为已发生的漂移）。
- **修复建议**：README 增补"占位符速查总表"，统一命名与示例。

### P3-20 缺「模板骨架」入口，复制式新增模板持续产生漂移
- **位置**：`技能使用提示词模板/` 目录
- **问题**：无 `00-模板骨架.md` 之类空白骨架；新增模板靠复制既有文件再改，已导致 07/09 标题号错位（P2-15）、10 的"TAPD/"残留（P2-16）、advance 号笔误（P1-4）。
- **修复建议**：提供含"三段式结构 + 占位符规范 + 多 Agent 切换句模板"的骨架文件，并约定标题号必须与文件名对齐。

### P3-21 usage 手册未交叉引用提示词模板目录；端到端流程图 ⑤ 只写 OpenSpec
- **位置**：`frontend-workflow-usage.md`（全文，尤其第 69-77 行流程图）
- **问题**：适配手册全文未提及"技能使用提示词模板/"用户侧入口；流程图第 74 行"⑤ 生成 OpenSpec PRD"未提 fw-dev-spec 活文档替代方案（正文虽有，流程图单向表述易误导）。
- **修复建议**：手册开头加一句指向模板目录；流程图 ⑤ 改为"OpenSpec PRD 或 fw-dev-spec 活文档（⑤a 确认）"。

### P3-22 多 Agent README 未说明"10 号无对应多 Agent 模板"
- **位置**：`技能使用提示词模板/多Agent模式/README.md:16-28`
- **问题**：索引只列 01~09，未说明 10（活文档关联 OpenSpec）无独立多 Agent 模板、其多 agent 执行复用 prd-analyst 并指向 `单Agent模式/10-活文档关联OpenSpec.md`（SKILL.md 3.9 已声明此规则）。
- **修复建议**：索引表下加一条说明并给出指向链接。

### P3-23 接口 Gate 记法"⑦c"与"⑦b⑦c"混用
- **位置**：`技能使用提示词模板/README.md:39`（"接口定义的 ⑦c"）vs 模板正文多数"⑦b⑦c"、`SKILL.md:125`（"⑦⑦b⑦c"）
- **问题**：同一接口 Gate 三种写法并存，读者无法确认 ⑦b（生成）是否属于 Gate 环节。
- **修复建议**：与 P2-2 一并收敛——Gate 清单统一"④⑤a⑦⑦c⑧a⑪⑫"，阶段表述统一"⑦b⑦c（合并为内部 phase 6，Gate 在 ⑦c）"。

### P3-24 修复后建议的操作性事项
- 修复完成后按 CHANGELOG 维护约定登记 `[1.1.2]` 并递增 `SKILL.md` version（当前约定"版本号唯一来源为 SKILL.md frontmatter"）。
- 为 `sync-fw-openspec.cjs` 的三个子命令补最小冒烟测试（init/sync/check 各一 happy path），防止 P0 类运行时错误再次漏网（`node --check` 查不出引用错误）。

---

## 五、环境适配专项（DeepSeek Harness，按用户要求纳入审查）

### E-1 工具名假设未抽象，多 agent 编排在 DSH 下需要翻译
- **位置**：`SKILL.md:100`（"Task 工具" spawn）、`references/multi-agent-orchestration.md:132,165-168,174,206`、`.agents/qa-reviewer.md:91-94`
- **问题**：编排层写死了 Claude/CodeBuddy 风格工具名（Task、read_file/search_file/search_content/list_dir、execute_command、write_to_file/replace_in_file/delete_file）。DSH 的实际工具为 read/edit/write/glob/grep/pwsh，多 agent 编排对应 `subagent`/`workflow` 工具而非 "Task"。spawn 白名单照搬会失去约束力或完全无法执行。
- **修复建议**：编排协议与 qa-reviewer 白名单改为"语义白名单"（可读文件/搜索/只读命令；禁写/删/改），并加一个"宿主工具映射表"（WorkBuddy/CodeBuddy/DSH 各一列），由编排器 spawn 时按宿主翻译。DSH 下推荐用 subagent 工具 + 角色 prompt 内显式白名单实现"只读角色"。

### E-2 安装路径与宿主说明三套并存（与 P2-3 合并处理）
- README 为 WorkBuddy `~/.workbuddy/skills`、usage 为 CodeBuddy `~/.codebuddy/skills`、实际为 DSH `mySkills/skills/frontend-workflow`。建议改环境无关说明 + 宿主对照表。

### E-3 `.codebuddy/plans` 状态目录与 `CODDEBUDDY_PROJECT_DIR` 是 CodeBuddy 约定
- **位置**：`scripts/workflow-state-utils.cjs:23,26`
- **问题**：DSH 环境没有 `CODDEBUDDY_PROJECT_DIR`/`CLAUDE_PROJECT_DIR`，脚本回退 `process.cwd()`——功能可用（实测正常创建 `.codebuddy/plans/`），但目录名语义与宿主无关且易与 CodeBuddy 历史文件混放；若编排器 cwd 不在项目根，状态文件会落错位置。
- **修复建议**：PROJECT_ROOT 探测顺序加"git 根目录"兜底（`git rev-parse --show-toplevel`，可容忍失败）；状态目录名可配置（如环境变量 `FW_STATE_DIR`），文档注明默认值。

### E-4 TAPD / Figma MCP 依赖宿主装配
- **位置**：`references/tapd-bugfix-workflow.md`（`mcp__tapd__*` 9 工具）、`references/figma-design-constraint.md` 第〇章（Figma MCP `get_figma_data`/`download_figma_images`）
- **问题**：3.6 分支与 Figma 数据获取强依赖 MCP server 在宿主装配；DSH 下若未装配对应 MCP，分支不可用。文档已有"探针不通即中止/回退链接+截图"的兜底设计（这点值得肯定），但回退路径最终依赖截图/口述，还原精度降级。
- **修复建议**：在 README/usage 增加"前置依赖清单"（TAPD MCP、Figma MCP、openspec CLI、Node/Python 版本），一目了然地声明各分支的宿主依赖；探针文案保持现状即可。

### E-5 openspec CLI 依赖未在本机满足（实测）
- **位置**：`scripts/sync-fw-openspec.cjs:144-156`
- **问题**：本机实测 `npx --no-install openspec --version` 失败（openspec 未安装），`init` 会走引导报错（脚本行为正确），但"OpenSpec 关联模式"在当前环境实际不可用，需先 `npm install -g @fission-ai/openspec` 并 `openspec init`。
- **修复建议**：文档（fw-dev-spec 9.2 / README 安装节）把 openspec CLI 列为关联模式的前置依赖并给出安装命令（prototype-to-openspec-prd.md §3.2 已有话术，引用即可）。

### E-6 脚本可运行性验证结论（正面）
- 本机 Node v22.22.0 / Python 3.12.9 下全部脚本语法通过（`node --check` ×6），`create/validate/advance/rollback` 全链路与 `extract_workspace_id.py` 实测可用，`execSync` 管道子进程在 DSH 环境正常。DSH 下运行状态机脚本无环境障碍，问题集中在 P0/P1 的逻辑缺陷。

---

## 六、修复路线图建议

| 批次 | 内容 | 工作量 | 建议时机 |
|------|------|--------|---------|
| 第 1 批（阻断修复） | P0-1（1 行）；P0-2（路径默认值 + 文档示例）；P1-1（新增 gate 置位命令 + validate 强校验，约 40 行脚本 + 3 处文档）；P1-2（bizDocPlan 分支 + 阶段跳过命令，约 30 行脚本） | 0.5 天 | 立即 |
| 第 2 批（口径收敛） | P1-3、P1-4、P1-5、P2-1、P2-2（Gate 清单统一）、P2-7、P2-8：以编排协议为单一事实来源，批量同步 SKILL.md/README/usage/模板/角色文件 | 0.5 天 | 1 周内 |
| 第 3 批（文档一致性） | P2-3、P2-4、P2-5、P2-6、P2-9、P2-12~P2-17、P3-9、P3-10、P3-6、P3-12、P3-13、P3-16、P3-21~P3-23 | 0.5~1 天 | 2 周内 |
| 第 4 批（优化增强） | P2-10（报告结构校验）、P2-11（测试规范补充）、P3-1~P3-8、P3-11、P3-14、P3-15、P3-17~P3-20、P3-24、E-1~E-5 的环境适配说明 | 1~2 天 | 按需排期 |

> 建议：修复 P0/P1 后把 `CHANGELOG.md` 按约定新增 `[1.1.2]` 条目（当前约定"每次改动后在 SKILL.md 递增 version 并登记 CHANGELOG"）。

---

## 七、架构优点（应保留的设计，供后续演进参考）

1. **四层分离 + 懒加载**：SKILL.md 仅路由，领域规则按需 Read，单文件体积可控，一次安装全量能力。
2. **双模式并存**：单 agent 顺序执行与多 agent 编排共享同一套 references，无规则双写。
3. **确定性校验归脚本**：phase 双向映射、产物检查、pendingConfirmations 集中在 `workflow-state-utils.cjs`，脚本间复用（除 P0/P1 缺陷外设计正确）。
4. **只读检查 + 结构化偏差报告（6 字段）+ 回流上限**：质量闭环思路正确（强制力问题见 P2-10）。
5. **独立分支设计**：TAPD 修复（活文档断点恢复 ⬜🔄✅⏭）与 fw-dev-spec 活文档不污染主流程，OpenSpec 关联模式做成"可选 Gate"不改变默认语义。
6. **敏感操作统一询问清单**：git/删除/TAPD 写/npm/部署集中由编排器问询，安全底线清晰。
7. **内部一致性良好**：gateChecks 四键、pendingConfirmations 结构、`-review-*.md` 命名在脚本/协议/角色间对齐；`mcp__tapd__` 工具名与参数表在 3.6 各文档间一致。

---

## 附录 A：运行验证记录（2026-08-15，临时目录实测，未触碰 skill 文件）

| # | 验证项 | 结果 |
|---|--------|------|
| 1 | `node --check` × 6 个 .cjs | 全部通过（语法层无错） |
| 2 | create `--start 0` | 正常：状态文件落 `.codebuddy/plans/`，返回 `nextAgent: figma-restorer` |
| 3 | advance 0→1 | 正常：门控通过，返回 `qa-reviewer` |
| 4 | advance 1→2（进入 Gate ④） | **只 warning 不阻断**；gateChecks.staticConfirmed 仍为 false |
| 5 | advance 2→3（离开 Gate ④） | **成功且自动把 staticConfirmed 置 true**（P1-1 实证） |
| 6 | validate 4（无 openspec/fw_dev_spec 目录） | 阻断："业务文档目录缺失"（符合设计） |
| 7 | create `--start 3 --biz-doc skip` → advance 3 → validate 4 | **永久阻断，无脚本出口**（P1-2 实证） |
| 8 | rollback 4→1 | 正常：后向回退、目标置 running、产物保留 |
| 9 | rollback 3→1（目标为 skipped 阶段） | **成功把 skipped 阶段复活为 running**（P3-1 实证） |
| 10 | `sync-fw-openspec.cjs check`（spec 存在场景） | **ReferenceError: readFileSync is not defined**（P0-1 实证） |
| 11 | `extract_workspace_id.py 1138260062001029247` | 输出 `38260062` 正确 |
| 12 | create `--biz-doc bogus` | **被接受**，无枚举校验（P3-1 实证） |
| 13 | `npx --no-install openspec --version` | 失败（本机未装 openspec CLI，E-5） |

## 附录 B：人工 Gate 清单漂移对照表

| 来源文件 | 行号 | 写法 | 判定 |
|---------|------|------|------|
| SKILL.md（2.3） | 125 | ④⑤a⑦⑦b⑦c⑧a⑪⑫ | ❌ 含⑦b |
| SKILL.md（2.5） | 155 | ④⑤a⑦⑦c⑧a⑪⑫ | ✅ 正确 |
| workflow-orchestrator.md | 3, 62 | ④⑤a⑦⑦c⑧a⑪⑫ | ✅ 正确 |
| README.md | 86, 109 | ④⑤a⑦b⑦c⑧a⑪⑫ | ❌ 含⑦b、漏⑦ |
| multi-agent-orchestration.md | 28, 206, 256 | ④⑤a⑦b⑦c⑧a⑪⑫ | ❌ 同上 |
| frontend-workflow-usage.md | 81, 201 | ④⑤a⑦b⑦c⑧a⑪⑫ | ❌ 同上 |
| 多Agent模式/README.md | 42 | ④⑤a⑦b⑦c⑧a⑪⑫ | ❌ 同上 |
| 模板 08（单/多 Agent） | 33, 46, 53, 69 | ④⑤a⑦b⑦c⑧a⑪⑫ | ❌ 同上 |
| 模板 README（单Agent） | 39 | ④、⑦、⑦c、⑪、⑫ | ⚠️ 子集表述 |

> 正确权威：④⑤a⑦⑦c⑧a⑪⑫（对应 gateChecks 四键 + ⑫ 终验；⑦b"模式确认"为内嵌 Gate，同 ⑤a/⑧a 处理；阶段表述统一为"⑦b⑦c 合并为内部 phase 6，Gate 发生在 ⑦c"）。

---

## 附录 C：分层审查来源说明

- **references 规则层**（12 文件）：由独立子代理通读交叉审查，产出 15 条（P0×1 / P1×1 / P2×4 / P3×9），已并入本报告 P0-2、P2-2、P2-13、P2-14、P3-2、P3-9、P3-11~P3-16 等条目。
- **.agents 角色层**（8 文件 + 编排协议）：独立子代理审查，产出 15 条（P1×2 / P2×6 / P3×7），已并入 P1-3、P2-1、P2-2、P2-7、P2-8、P2-9、P2-10、P3-3~P3-6 等条目。
- **提示词模板与适配手册**（19 模板 + 2 README + usage）：独立子代理审查，产出 16 条（P1×2 / P2×7 / P3×7），已并入 P1-4、P1-5、P2-3、P2-5、P2-15~P2-17、P3-7、P3-17~P3-23 等条目。
- **脚本与路由层**（7 脚本 + SKILL.md/README/CHANGELOG）：主会话逐行精读 + 临时目录实跑验证（附录 A），产出 P0-1、P1-1、P1-2、P3-1、P3-8、P3-10 及环境适配 E-1~E-6。
- 三条子代理路径与主会话一手验证存在交叉覆盖（如 Gate 清单漂移、旧目录名、--biz-doc 遗漏被多路独立命中），本报告已去重合并；重复命中本身佐证了这些问题的显著程度。
