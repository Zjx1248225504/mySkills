---
name: readme-frontend-workflow-section
overview: 在 README.md 中新增「前端开发工作流」章节，以 ASCII 流程图 + 环节/skill 对照表呈现：Figma 设计稿 → AI Coding 生成静态页面 → 人工验收+agent 微调 → 生成 OpenSpec PRD（Swagger 补齐 API/异常态）→ 验收，并标注每个环节对应的现有 skill。
todos:
  - id: add-workflow-section
    content: 在 README.md「能力领域」表与「如何扩展」之间新增「前端开发工作流」章节：含引导句、带 skill 标注的 ASCII 流程图、环节/skill 对照表
    status: completed
  - id: verify-readme
    content: 读取 README.md 校验章节顺序、流程图与表格渲染正确，确认无旧路径残留
    status: completed
    dependencies:
      - add-workflow-section
---

## 用户需求

在 `frontend-workflow-skills/README.md` 中新增「前端开发工作流」章节，描述前端部分的标准流程，并把各环节与合集内现有 skill 对应起来。

期望流程（前端部分）：

1. Figma 设计稿
2. AI Coding 生成静态页面
3. 人工验收生成的静态页面，调用 agent 微调
4. 根据产品提供的 Figma 原型图生成 OpenSpec PRD 文档；根据后端提供的 Swagger API JSON 文件补齐 API 列表，校准页面功能规格，补齐业务状态/权限/校验/异常态
5. 验收

## 笔误处理（合理假设，待确认）

- "根据参评提供的Figma" 中"参评"理解为"产品"（与前文及 figma-to-openspec-prd skill 语境一致）。
- "补齐求api列表" 中"求"为笔误，应为"补齐 API 列表"。

## 约束

- 仅修改 README.md，不改动任何 SKILL.md。
- 保持现有章节顺序与格式风格一致（标题层级、表格风格）。
- 不做 git 提交。