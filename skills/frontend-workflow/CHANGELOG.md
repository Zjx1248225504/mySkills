# Changelog

本文件记录 `frontend-workflow` skill 的版本变更历史，按时间倒序排列。

**维护约定**：
- 版本号唯一来源为 `SKILL.md` 的 YAML frontmatter `version` 字段（语义化版本 `MAJOR.MINOR.PATCH`）。
- 每次改动后：在 `SKILL.md` 递增 `version`，并在本文件顶部新增对应 `[x.y.z] - YYYY-MM-DD` 条目。
- `README.md` 顶部的版本号展示需与 `SKILL.md` 保持同步（仅展示，不另立来源）。
- 变更类型：新增（Added）/ 修改（Changed）/ 修复（Fixed）。

---

## [1.2.0] - 2026-08-15

### Fixed
- **P0** 修复 `sync-fw-openspec.cjs` `check` 子命令调用未定义 `readFileSync` 导致的崩溃（改用 `readFileSafe`）。
- **P0** 修复「OpenSpec 关联模式」默认 `openspecPath` 相对路径少一级（`../../openspec` → `../../../openspec`），`fw-dev-spec.md` 9.4 示例与脚本默认值同步，并新增解析路径警示。
- **P1** 人工 Gate 状态机强制化：新增 `scripts/set-fw-gate.cjs` 显式置位；`validate-fw-phase-gate.cjs` 强校验「离开 Gate 前 gateChecks=true」；`advance-fw-phase.cjs` 不再自动置位。
- **P1** 修复 `--biz-doc skip` 流程死锁：`validate` 感知 `bizDocPlan`；新增 `scripts/skip-fw-phase.cjs`（阶段跳过）与 `finish-fw-workflow.cjs`（提前收尾）。
- **P1** 修复多 Agent 模板 01/02/03/06 的 `advance` 目标 phase 号 off-by-one（确认后应推进到**下一** phase），并在编排协议 §9 固化范式。
- **P1** 统一「默认单 agent / 多 agent」口径：仅端到端（08）默认多 agent；09/10 与 TAPD 改回「可选」。
- **P2** 人工 Gate 清单全库统一为 **④⑤a⑦⑦c⑧a⑪⑫**（⑦b「模式确认」标注为内嵌 Gate）；⑤a 归属统一为编排器（prd-analyst 只做 ⑤）。
- **P2** 清理旧目录名 `frontend-workflow-skills`；README 安装章节改为环境无关表述 + 宿主对照表（WorkBuddy/CodeBuddy/DeepSeek Harness）；usage 手册标题与路径修正。
- **P2/P3** 文档一致性批量修复：README 目录树/脚本清单补齐；「12 阶段」改为 11 个内部 phase 表述；references 编号统一 3.x；figma-design-constraint「〇」章前移并补索引；tapd-tool-params 阶段标签、跨天恢复检测、4.1 勾选、`{tapd_base_url}` 取值说明；qa-reviewer 报告落盘职责（编排器落盘）；api-contractor 补「生成后人工验收（⑦c）」步骤；模板 07/09 标题号、01 的 `{{figma_url}}`、占位符写法规范等（完整整改清单见 `dev/frontend-workflow-skill审查报告-2026-08-15.md`）。

### Added
- 新增脚本：`set-fw-gate.cjs`、`skip-fw-phase.cjs`、`finish-fw-workflow.cjs`、`smoke-fw-scripts.cjs`（临时目录全链路回归，34 项断言）。
- 新增 `references/cross-cutting.md`（横切共享块：安全硬约束 + 敏感操作统一清单 + 只读语义白名单），8 个角色文件改为共享引用，消除 7 处拷贝漂移。
- 新增 `技能使用提示词模板/00-模板骨架.md` 与 README 占位符速查总表。
- README 新增「前置依赖清单」（Figma/TAPD MCP、openspec CLI、Node/Python）。
- 状态机脚本增强：项目根 git 兜底探测 + `FW_STATE_DIR` 可配置；rollback 拒绝 skipped 目标并重置回流计数；`--biz-doc` 枚举校验；移除死代码。

### Changed
- `.agents/` 8 个角色文件 frontmatter 增加 `skillVersion` 同步标记；角色覆盖阶段与 spawn 表修正（⑦b⑦c / ⑧a⑧⑨ / 3.5 可选环节）。
- 编排协议 §8.1 只读白名单改为「语义白名单 + 宿主工具名映射表」；§9 补 9.7 阶段跳过与提前完成。
- 提示词模板内的 userlive 项目专属内容改为通用参数化示例，并指向 `frontend-workflow-usage.md`。

### Fixed
- 仅补丁修复：修正文档与措辞细节，无新增能力，向后兼容。

---

## [1.1.0] - 2026-07-27

### Added
- 开发计划活文档（`fw-dev-spec`）新增可选的「OpenSpec 关联模式」：单向同步活文档到 OpenSpec，并建立双向锚点（`fw_dev_spec ↔ OpenSpec change`）。
- 新增同步钩子脚本 `scripts/sync-fw-openspec.cjs`，支持 `init` / `sync` / `check` 子命令。
- `fw-dev-spec.md` 新增第九章「OpenSpec 关联模式」规则与关联文档说明。
- 提示词模板新增 `10-活文档关联OpenSpec.md`（单/多 Agent 模式），覆盖关联模式触发与同步流程。
- `SKILL.md` / `README.md` 路由与索引补充 OpenSpec 关联相关触发词与章节指针。

---

## [1.0.0] - 2026-07-20

初始基线版本，汇总合并后的统一前端开发工作流能力：

### Added
- **Figma 还原约束**（`references/figma-design-constraint.md`）：像素级还原、Design Token、节点映射、a11y、资源导出、QA Checklist。
- **原型（Figma / .md）→ OpenSpec PRD**（`references/prototype-to-openspec-prd.md`）：需求规范生成与拆解策略。
- **前端工程通用规范**（`references/frontend-engineering-standards.md`）：类型安全 / API 集成 / 状态管理 / 安全约束 / 性能优化 / 注释文档 / AI 不确定时处理；第〇章业务文档接入与前置编排。
- **Swagger → 接口定义生成**（`references/api-definition-generation.md`）：Swagger/open.json → 前端接口定义（函数 + 类型 + JSDoc），自动探测项目既有接口模式。
- **测试能力（占位）**（`references/testing.md`）：单元 / 组件 / E2E / 视觉回归骨架，规则待扩展。
- **TAPD 缺陷修复（独立分支）**（`references/tapd-bugfix-workflow.md` 及 `tapd-tool-params.md` / `tapd-grouping-rules.md` / `tapd-plan-template.md`）：提取 workspace_id → 读筛选缺陷 → 生成活文档计划 → 执行修复/发评论 → 验证后更新状态。
- **开发计划活文档（独立分支，3.2 替代）**（`references/fw-dev-spec.md`）：原型 → 本地分层活文档（`fw_dev_spec/<需求名-日期>/`），五模块统一规范、单/多文档询问。
- **多 agent 编排（可选模式）**（`references/multi-agent-orchestration.md` 与 `.agents/` 8 个角色）：编排器按阶段 spawn 专职 agent，状态机门控推进、人工 Gate 统一管理、敏感操作统一询问。
- 多 agent 状态机脚本：`scripts/create-fw-workflow.cjs`、`validate-fw-phase-gate.cjs`、`advance-fw-phase.cjs`、`rollback-fw-phase.cjs`、`workflow-state-utils.cjs`、`extract_workspace_id.py`。
- 用户侧入口：`技能使用提示词模板/`（单/多 Agent 模式模板）与 `frontend-workflow-usage.md` 项目适配手册。
- 单一入口路由层 `SKILL.md`（触发描述 + 意图解读 + 阶段调度 + 章节索引）。
