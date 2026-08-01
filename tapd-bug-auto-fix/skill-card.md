## Description: <br>
TAPD Bug 全自动修复流程。支持两种输入：1) 需求链接 — 自动遍历子需求关联的 Bug 批量处理；2) 单个 Bug 链接 — 直接处理该 Bug 并追溯关联需求获取上下文。对可自动修复的 Bug 实施代码修复并更新状态为"已解决"，对不确定的 Bug 添加分析评论并跳过，同时按关联人员自动分配和流转 Bug 状态。全程无需人工参与任何决策。 <br>

This skill is ready for personal/commercial use. <br>

## Publisher: <br>
Agent Created (WorkBuddy) <br>

### License/Terms of Use: <br>
MIT <br>

## Use Case: <br>
开发者使用此 Skill 自动处理 TAPD 需求下的 Bug，适用于：日常 Bug 修复自动化、需求上线前批量 Bug 修复、减少重复性 Bug 处理的人工介入。触发方式：提供 TAPD 需求链接，Skill 自动解析并开始全流程处理。 <br>

### Deployment Geography for Use: <br>
中国 / Global <br>

## Known Risks and Mitigations: <br>
Risk: 自动修复可能产生不正确的代码变更。 <br>
Mitigation: Skill 内置了修复可行性判断逻辑（描述清晰度、代码可定位性、影响范围等），不确定的 Bug 会跳过并添加分析评论，不会强制执行修复。 <br>
Risk: Bug 状态更新可能因工作流配置差异而失败。 <br>
Mitigation: Skill 会先动态获取工作流状态映射和流转规则，状态更新失败时会记录错误并继续处理下一个 Bug。 <br>
Risk: 需要 TAPD 连接器已连接且有项目读写权限。 <br>
Mitigation: 流程开始前会检查连接器状态，未连接时给出明确提示。 <br>

## Reference(s): <br>
- 内置参考文档: references/tapd_bug_workflow.md <br>
- TAPD 连接器: tapd (mcp__tapd__*) <br>

## Skill Output: <br>
**Output Type(s):** [代码修改, TAPD Bug 状态更新, TAPD 评论, 汇总报告] <br>
**Output Format:** [Markdown 汇总报告, 代码文件修改, TAPD API 操作结果] <br>
**Output Parameters:** [1D] <br>
**Other Properties Related to Output:** [Skill 执行过程中会修改本地代码文件、更新 TAPD Bug 状态、添加评论，最后以 Markdown 表格形式汇总处理结果。] <br>

## Skill Version(s): <br>
1.0.0 <br>

## Ethical Considerations: <br>
用户应确认 TAPD 连接器权限范围，审查自动生成的代码修改，并根据组织安全与合规要求在部署前进行验证。此 Skill 不会修改与 Bug 无关的文件，也不会访问 TAPD 项目之外的资源。 <br>

## 前提条件: <br>
- TAPD 连接器已连接 (tapd: connected) <br>
- 当前用户有目标 TAPD 项目的 Bug 读写权限 <br>
- 相关代码仓库在当前工作区可访问 <br>
