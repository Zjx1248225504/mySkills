---
name: figma-design-constraint 拆分为 2 个 skill
overview: 将 figma-design-constraint/SKILL.md（1760 行）按主题拆分为两个 skill：保留还原核心（第 1–15 章，1–1051 行），将通用前端工程规范（第 16–22 章，1053–1760 行）迁移为新建的 frontend-engineering-standards skill，并修正触发词与交叉引用。
todos:
  - id: create-engineering-skill
    content: 新建 frontend-engineering-standards/SKILL.md，迁移第16-22章并补全 frontmatter 与"何时使用"小节
    status: completed
  - id: renumber-engineering
    content: 将新 skill 章节十六~二十二重编号为独立一~七，同步顺延子节编号
    status: completed
    dependencies:
      - create-engineering-skill
  - id: trim-figma-skill
    content: 截断 figma-design-constraint/SKILL.md 至第15章，更新 description 与开头说明聚焦还原
    status: completed
  - id: fix-cross-refs
    content: 修正第3行 description 与第474行 QA 清单指向已迁出章节的断链引用
    status: completed
    dependencies:
      - trim-figma-skill
      - create-engineering-skill
  - id: verify-skills
    content: 校验两文件标题层级、编号连续、description 独立可触发，使用 [skill:skill-creator] 复核规范
    status: completed
    dependencies:
      - renumber-engineering
      - fix-cross-refs
---

## 用户需求

将现有的 `figma-design-constraint` skill（1760 行，22 个章节）拆分为 2 个职责清晰的 skill（方案 A）。

## 产品概述

当前 skill 把"Figma 视觉还原约束"与大量"通用前端工程规范"混在单个文件中，约 40% 内容（第 16–22 章，约 708 行）与还原弱相关，造成触发污染与上下文浪费。拆分后两个 skill 各自聚焦、可独立触发。

## 核心特性

- 保留 `figma-design-constraint`：聚焦第 1–15 章（核心规则、Design Token、节点映射、测量、a11y、代码组织、资源导出、组件库共存、Dev Mode、QA 清单、边界情况、技术栈适配、项目类型适配、工作流程、错误示例）。
- 新建 `frontend-engineering-standards`：承载第 16–22 章（代码质量与类型安全、API 集成、状态管理、安全性、性能优化、代码注释、AI 不确定处理协议），作为任何前端任务通用的工程规范。
- 更新两个 skill 的 `description` 触发词，使之不重叠、各自可独立触发。
- 修正交叉引用：清理指向已迁出章节的 description 与 QA 清单勾选项，避免断链。

## 技术栈

- 纯 Markdown skill 文件，无运行时代码。每个 skill 由 `SKILL.md` 组成：YAML frontmatter（`name` / `description`）+ 正文。
- 复用现有 skill 目录约定（`f:/Develop/www/mySkills/<skill-name>/SKILL.md`），与 `watermark`、`figma-design-constraint` 保持一致。

## 实现方案

### 拆分策略

在干净的章节边界处切分：原文件第 15 章"错误示例与正确做法"止于约第 1051 行，第 16 章"代码质量与类型安全"始于第 1053 行。以第 1052 行附近的分隔符（`---`）为切割线：

- 原文件保留第 1–1051 行（第 1–15 章），作为聚焦后的 `figma-design-constraint`。
- 第 1053–1760 行整体迁入新建 `frontend-engineering-standards/SKILL.md`，并将章节编号由"十六~二十二"顺延重排为"一~七"，避免与还原 skill 的"一~十五"混淆。

### 关键技术决策

1. **双向收敛 description**：原 `figma-design-constraint` 的 `description`（第 3 行）列举了"类型安全、API 集成、状态管理、安全防护、性能优化"等将迁出的维度，需移除，仅保留还原相关触发词（Figma 还原 / 设计稿还原 / 设计稿转代码 / 切图 / Figma to Code）。新 skill 的 `description` 改为通用前端触发词，使通用规范在非 Figma 场景下也能生效。
2. **新建"何时使用此 Skill"小节**：新 skill 正文新增触发说明，明确"任何前端开发任务均生效，非仅 Figma 场景"，并保留"安全规则为硬约束"等通用性表述；原 Figma 专属的"最高优先级还原规则"措辞在新 skill 中收敛。
3. **性能章节限定语泛化**：第 20 章第 1524 行"性能优化仅在不影响 Figma 设计稿还原的前提下进行"改为"仅在不影响设计要求 / 产品需求的前提下进行"，去除 Figma 绑定。

### 交叉引用处理

- **第 3 行 description**：删除工程维度描述（已述）。
- **第 474 行 QA 清单 10.9 节**：勾选项 `- [ ] 防抖/节流/懒加载等性能优化点已按场景正确应用` 指向将迁出的第 20 章。拆分后改为指向新 skill（如"性能优化见 frontend-engineering-standards skill"）或直接删除该勾选项，避免断链。
- 其余前 15 章与后 7 章无强依赖（已 search_content 核查），第 14 章工作流程、第 19 章安全硬约束均无跨区引用风险。

### 性能与可靠性

- 单文件触发上下文由 1760 行降至约 1051 行（还原任务），通用规范按需独立加载，降低 token 成本且消除无关内容污染。
- 切割点在章节边界，不破坏任何代码块或表格结构；重编号仅改章节前缀数字，正文锚点（如 `### 16.2`）同步顺延（16.x→1.x、17.x→2.x…），保证内部引用连续。

## 实现说明

- 迁移采用整体文本搬运 + 编号替换，不做内容语义改写（除非上述限定语泛化点）。
- 保留所有"错误/正确"示例块，确保格式完整。
- 完成后人工核对两文件首尾分隔符（`---`）闭合、frontmatter 合法。

## 架构设计

```mermaid
graph TD
    S0["figma-design-constraint (1760行, 单文件)"] --> S1["figma-design-constraint<br/>第1-15章 还原核心 (~1051行)<br/>触发: Figma 还原/设计稿转代码"]
    S0 --> S2["frontend-engineering-standards [NEW]<br/>第16-22章 通用工程规范 (~708行)<br/>触发: 前端开发/TS/API/安全/性能"]
```

## 目录结构

```
f:/Develop/www/mySkills/
├── figma-design-constraint/
│   └── SKILL.md   # [MODIFY] 截断至第 15 章(行1-1051)。更新 frontmatter description 聚焦还原; 收敛开头"全方位行为规范"措辞; 改写第 474 行 QA 清单中指向性能优化的勾选项。保留第1-15章全部内容不变。
└── frontend-engineering-standards/
    └── SKILL.md   # [NEW] 承载原第16-22章(行1053-1760)。新增 frontmatter(name/description); 新增"何时使用"小节; 章节重编号十六~二十二 → 一~七(含子节 16.x→1.x 同步); 泛化第20章 Figma 限定语; 保留安全硬约束等通用表述。
```

## 关键结构（frontmatter 约定）

```
# figma-design-constraint/SKILL.md
---
name: figma-design-constraint
description: 约束 AI 在根据 Figma 设计稿还原前端代码时的视觉忠实度规则（布局/样式/Token/资源/适配/工作流）。当用户要求 Figma 还原、设计稿还原、UI 还原、高保真还原、切图、设计稿转代码、Figma to Code 时使用。
---

# frontend-engineering-standards/SKILL.md
---
name: frontend-engineering-standards
description: 通用前端工程规范，涵盖 TypeScript 类型安全、API 集成、状态管理、前端安全、性能优化、代码注释与 AI 不确定时处理协议。适用于任何前端开发任务（含 Figma 还原之外的场景）。
---
```

## Agent Extensions

### Skill

- **skill-creator**
- Purpose: 参考该 skill 中关于"有效 SKILL.md 的 frontmatter（name/description）格式、触发词设计、章节组织"的最佳实践，确保拆分后的两个 skill 结构规范、可被正确索引与触发。
- Expected outcome: 两个 skill 的 frontmatter 合法、description 触发词精准且不重叠，符合 skill 编写规范。