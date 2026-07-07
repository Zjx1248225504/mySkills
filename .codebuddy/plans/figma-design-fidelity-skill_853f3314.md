---
name: figma-design-fidelity-skill
overview: 在项目根目录下新建一个"Figma 设计稿还原约束"skill，包含 SKILL.md 文件，用于约束 AI 在 Figma 设计稿还原为代码时的行为规范。
todos:
  - id: create-skill-md
    content: 在 f:\Develop\www\mySkills\figma-design-constraint\ 下创建 SKILL.md，包含 YAML frontmatter 和完整的 Figma 设计稿还原约束规则
    status: completed
---

## 用户需求

在项目主目录 `f:\Develop\www\mySkills` 下新增一个名为 `figma-design-constraint` 的 skill，用于约束 AI Agent 在根据 Figma 设计稿生成前端代码时的行为。

## 核心功能

- 规定静态页面样式必须与 Figma UI 稿保持完全一致
- 明确禁止自行添加 Figma 中不存在的样式、颜色、阴影、边框、图标、元素、组件、动效、文案
- 要求所有布局、间距、字号、颜色、圆角、边框、表格/按钮/弹窗样式以 Figma 为准
- 设计稿中未出现的状态或样式不允许自行补充
- 图标、图片、空状态等资源优先使用 Figma 已有资源，无法导出时保留占位结构但不创造新视觉样式
- 严禁为了"美化"页面而修改设计稿表现

## 技术方案

### 实现方式

本次任务仅需新增一个 SKILL.md 文件，属于纯文本文档创建。该 skill 为"规则约束类"skill，无需脚本、资源文件或可执行程序，只需要一份结构化的 Markdown 规则文档。

### Skill 文件结构

参考现有 `watermark/SKILL.md` 的格式：

- **YAML frontmatter**: 包含 `name` 和 `description` 字段，用于 skill 系统的识别与触发
- **Markdown 正文**: 包含规则的详细说明、适用场景、禁止事项清单

### 关键设计决策

- **目录命名**: 使用 `figma-design-constraint`（语义清晰、符合现有项目的英文命名惯例）
- **触发关键词**: 在 description 中包含常见触发词，如"figma 还原"、"设计稿还原"、"UI 还原"、"高保真还原"
- **规则优先级**: 在正文中明确标注【最高优先级】，与实际使用场景对齐
- **不创建多余文件**: 不同于 watermark skill（需要脚本/二进制），本 skill 为纯规则约束，仅需 SKILL.md

## 目录结构

```
f:\Develop\www\mySkills\
├── figma-design-constraint/
│   └── SKILL.md          # [NEW] Figma 设计稿还原约束规则文件
└── (其他已有文件不变)
```