# TAPD 缺陷修复 Skill 横向测评报告

> 测评日期：2026-07-31
> 测评对象：`tapd-bug-auto-fix`（v1.1.0） vs `tapd-bugfix-workflow`
> 测评方法：纯静态文档分析（两个 skill 全部源文件逐行通读）+ 对照当前环境 mcp-server-tapd 实际可用的 41 个工具做调用准确性核验
> 说明：测评未实际调用 TAPD API、未执行任一 skill 的流程，避免对线上项目产生副作用。

---

## 一、测评概览

### 1.1 测评对象

| 项目 | tapd-bug-auto-fix | tapd-bugfix-workflow |
|------|-------------------|----------------------|
| 定位 | TAPD Bug **全自动**修复流程 | TAPD 缺陷修复**标准化（半自动）**流程 |
| 版本 | 1.1.0（`_meta.json`、`_skillhub_meta.json`） | 无版本号（SKILL.md frontmatter 仅 `agent_created: true`） |
| 一句话概括 | 给一个链接，AI 全程自主修完所有 Bug 并流转状态，零人工决策 | 给需求 ID 和人员名单，AI 拉缺陷、分组、修前端、@相关方，人工验证后才改状态 |

### 1.2 测评维度

输入灵活性、自动化程度、上下文获取、修复决策逻辑、状态流转健壮性、错误处理兜底、可恢复性、协作通知、质量控制、工具调用准确性，共 10 个维度（等权重各 10%）。

### 1.3 结论摘要（TL;DR）

- **两者是同一场景的两种对立设计哲学**：`tapd-bug-auto-fix` 追求"无人值守的全自动化"，`tapd-bugfix-workflow` 追求"人机协作的质量可控"。二者不是替代关系，而是互补关系。
- **加权总分打平（7.4 : 7.4）**，但长短板高度互补：auto-fix 强在输入灵活性、自动化、上下文获取（截图视觉分析）与状态流转健壮性；workflow 强在可恢复性（活文档）、协作通知、质量控制与工具调用准确性。
- **auto-fix 存在一个严重硬伤**：其流程依赖的 `get_current_user` 工具在当前 TAPD MCP 工具列表中**不存在**（见第 5、6 章），直接运行会在评论环节卡住或产生幻觉调用，需修复后方可投产。
- **workflow 没有硬伤**，主要问题是输入局限（强绑前端视角、仅支持需求 ID）与状态流转无兜底。
- **选型建议**：个人批处理、追求效率且接受自动修复风险 → auto-fix（修复硬伤后）；团队协作、前后端分工明确、质量优先 → workflow。详细建议见第 8 章。

---

## 二、基本信息对比

| 维度 | tapd-bug-auto-fix | tapd-bugfix-workflow | 简评 |
|------|-------------------|----------------------|------|
| 版本 | 1.1.0（`_meta.json:4`） | 无版本号 | auto-fix 元数据更规范 |
| 文件构成 | SKILL.md + 1 个 reference + 3 个元数据文件，共 5 个文件 | SKILL.md + 3 个 references + 1 个 Python 脚本，共 5 个文件 | 数量相同，构成思路不同 |
| 主文档规模 | SKILL.md 约 397 行 | SKILL.md 约 213 行 | auto-fix 流程更庞大 |
| 参考文档 | `references/tapd_bug_workflow.md`（约 400 行，状态映射/URL 正则/API 参考/决策树/分配规则/评论模板，单文件大而全） | `references/grouping-rules.md` + `plan-template.md` + `tapd-tool-params.md`（按职责拆分为分组规则、计划模板、参数速查三个文件） | workflow 的 reference 拆分更符合"按需加载"原则；auto-fix 单文件聚合利于一次查阅 |
| 可执行脚本 | 无 | `scripts/extract_workspace_id.py`（含长度/前缀/数字三重校验，`extract_workspace_id.py:38-57`） | workflow 有工程化脚本沉淀 |
| 元数据/发布信息 | 完整：`_meta.json`（版本/发布时间）、`_skillhub_meta.json`（中英文示例与描述）、`skill-card.md`（License、风险与缓解声明、伦理说明） | 仅 frontmatter `agent_created: true` | auto-fix 具备上架 skillhub 的完整物料 |
| 触发方式 | 自然语言触发词 + 链接识别（description 内嵌 8 个触发词） | 触发关键词 5 个（修复bug、缺陷修复、tapd bugfix 等） | 两者触发词设计均合格；auto-fix 的 description 偏长（见缺陷清单 A-5） |

---

## 三、定位与设计哲学对比

这是理解两者一切差异的根。两个 skill 解决的是同一个问题（TAPD 需求下的缺陷处理），但选择了两条相反的路线：

### 3.1 tapd-bug-auto-fix：无人值守的全自动流派

设计信条是"**全程无需人工参与任何决策**"（SKILL.md:14）。从解析链接开始，到修复可行性判断、代码修改、评论、状态流转、人员分配，全部由 AI 自主完成；批量处理时明确规定"必须连续循环处理所有 Bug，中途不得暂停或请求用户确认任何决策"（SKILL.md:234），最后统一输出汇总报告。

为了支撑"无人值守"，它在两个关键点做了重投入：
- **防误修**：内置严格的修复可行性门槛（SKILL.md:265-280），不满足条件一律跳过，且跳过不是不管——而是评论分析 + 流转"接受/处理" + 按原因智能分配人员（产品类问题分给需求 creator，技术类分给 developer/owner，SKILL.md:315-326）。
- **防卡死**：状态流转有完整的多级兜底，包括"重新打开"状态的两步流转方案（SKILL.md:336-338）。

### 3.2 tapd-bugfix-workflow：人机协作的质量流派

设计信条是"**AI 干活、人做决定**"。流程中设置了两个人工门禁：
1. 筛选确认门禁：缺陷筛选结果先列表展示，"**等待用户确认**后再进入下一阶段"（SKILL.md:77-85）；
2. 验证门禁：修复完成后"**不自动更新 Bug 状态**，等待用户验证"（SKILL.md:181），验证通过后才批量置"已解决"（SKILL.md:185-202）。

为了支撑"协作"，它在两个关键点做了重投入：
- **责任分组**：不按"能不能修"分，而按"谁来修"分——A 前端缺陷改代码、B 后端缺陷发评论 @后端、C 需求问题发评论 @产品（SKILL.md:91-99，详细规则见 `references/grouping-rules.md`）。
- **过程可恢复**：独创活文档（Living Document）机制，计划文档写入 `.bugfix-workflow/bugfix-plan-YYYY-MM-DD.md`，用 `⬜🔄✅⏭` 状态标记实时追踪进度，中断后可从断点恢复（SKILL.md:112-133，`references/plan-template.md:5-24`）。

### 3.3 流程差异图

```mermaid
flowchart TD
    subgraph A[tapd-bug-auto-fix 全自动流]
        A1[TAPD 链接<br/>Story 或 Bug] --> A2[解析 URL<br/>提取 workspace_id/entity_id]
        A2 --> A3[拉取 Bug + 附件截图<br/>+ 关联需求上下文]
        A3 --> A4{AI 自主判断<br/>修复可行性}
        A4 -->|可修复| A5[改代码 + 评论<br/>+ 置已解决 + 分配验证人]
        A4 -->|不确定| A6[评论分析 + 置接受/处理<br/>+ 按原因自动分配]
        A5 --> A7[连续处理下一个<br/>中途不停]
        A6 --> A7
        A7 --> A8[输出汇总报告]
    end

    subgraph B[tapd-bugfix-workflow 人机协作流]
        B1[需求 ID + 人员名单] --> B2[计算 workspace_id]
        B2 --> B3[拉取并筛选 Bug]
        B3 --> B4{{人工确认<br/>筛选结果}}
        B4 --> B5[生成活文档计划<br/>A前端/B后端/C需求 分组]
        B5 --> B6[A组: 改代码 + lint 检查<br/>B/C组: 发评论 @相关方]
        B6 --> B7{{人工验证}}
        B7 -->|通过| B8[批量置已解决<br/>+ 结果表格]
    end

    style B4 fill:#ffe4b5,stroke:#d2691e
    style B7 fill:#ffe4b5,stroke:#d2691e
```

黄色节点为 workflow 独有的两个人工门禁；auto-fix 流程中不存在任何人工节点。

---

## 四、分维度详细对比

### 4.1 输入与触发方式

**auto-fix**：输入是"一个链接"，支持 Story 链接（批量）和 Bug 链接（单个）两种形态，并覆盖 6 种 URL 格式（tapd_fe / prong / bugtrace 等，SKILL.md:71-81）。workspace_id 与 entity_id 全部从 URL 自动解析，用户零参数负担；解析失败时才回退询问（SKILL.md:89）。Bug 链接还会反向追溯关联需求获取上下文（SKILL.md:151-164）。

**workflow**：输入是"需求 ID + 人员名单"，其中前端开发人员为必填，后端/产品/测试可选（SKILL.md:17-23）。workspace_id 通过实体 ID 格式规则计算（`11{workspace_id}00{seq}`，截取索引 2-10，SKILL.md:29-35），并提供独立 Python 脚本带三重校验（`scripts/extract_workspace_id.py:38-57`）。不支持 URL 输入，也不支持单个 Bug 直接处理。

**小结**：auto-fix 显著胜出。链接是最自然的用户输入形态（用户通常直接从浏览器复制），双模式覆盖批量与单点场景；workflow 的 ID+人员参数模式更繁琐，且强绑定"前端团队视角"。

### 4.2 自动化程度与人工介入点

**auto-fix**：零人工介入。可行性判断、修复实施、评论、状态变更、人员分配全部自主完成，批量模式明令"中途不得暂停或请求用户确认"（SKILL.md:234）。

**workflow**：两个人工门禁（筛选确认 SKILL.md:77-85、验证后改状态 SKILL.md:181-202），修复阶段全自动。

**小结**：单看"自动化"指标 auto-fix 满分。但需注意自动化是双刃剑——auto-fix 把验证责任转移给了"事后分配给验证人"（SKILL.md:298-303），而 workflow 把验证作为状态流转的前置条件。前者效率高、后者质量稳，属于设计取向差异，不计为缺陷。

### 4.3 Bug 筛选与上下文获取

**auto-fix**：
- 支持附件截图：下载 `image/*` 附件并用 Read 工具做视觉分析，还能解析 description 内嵌的 `/tfl/captures/` 图片（SKILL.md:141-149、225-230）。这是**独有能力**，对 UI 类/报错类 Bug 的定位价值极大。
- 上下文维度：Bug 详情 + 截图 + 关联需求 + 子需求人员映射（SKILL.md:216-223）。

**workflow**：
- 筛选手段更工程化：API 层 `status` 预筛选减少传输（`references/tapd-tool-params.md:57`），处理后按 `current_owner/fixer/de` 二次过滤（SKILL.md:71-75），超过 100 条分页（SKILL.md:67）。
- 分组判定时可读历史评论辅助（SKILL.md:93）。
- **无截图/附件处理能力**。

**小结**：auto-fix 胜在上下文丰富度（截图是质变能力）；workflow 胜在筛选的工程化（API 层预筛选、分页意识）。综合 auto-fix 占优。

### 4.4 修复决策逻辑

**auto-fix**：判"能不能修"。明确的可修复条件 5 条 + 跳过条件 6 条（SKILL.md:261-279），并有 >10 文件降级为跳过的安全阀（SKILL.md:388）。跳过还细分原因（产品确认类 vs 技术不确定类），分别走不同分配策略（SKILL.md:315-326）。决策树在 reference 中图形化呈现（`references/tapd_bug_workflow.md:274-294`）。

**workflow**：判"谁来修"。A/B/C 责任分组，判定流程 5 步（描述→标题→评论→代码搜索→兜底归 A 组），并处理"混合责任 Bug 拆分"等边界场景（`references/grouping-rules.md:13-42`）。

**小结**：两种决策逻辑面向不同问题，各自完备。auto-fix 的决策更细（跳过原因分流是其精华），workflow 的分组更贴合团队协作实际（含兜底与拆分规则）。打平。

### 4.5 工作流状态流转健壮性

**auto-fix**：全流程最扎实的部分。
- 强制前置：筛选/检查 Bug 前必须先动态获取状态映射（SKILL.md:180-198、372-374），承认"不同项目状态英文标识可能不同"。
- 多级回退：置"接受/处理"失败时依次尝试"处理中"→"接受"→查询 transitions 选最近中间态（SKILL.md:330-335）。
- 两步流转兜底："重新打开"无法直接流转时，先回"待解决"再转"接受/处理"（SKILL.md:336-338）。
- 终局保底：全部失败时评论说明原因并至少保证人员分配完成（SKILL.md:338-339）。

**workflow**：状态映射获取被标注为"**可选**"（SKILL.md:101-110）；`update_bug` 直接用中文"已解决"并假设 TAPD 自动映射（`references/tapd-tool-params.md:127-130`）；失败处理仅"重试一次，仍失败告知用户手动处理"（SKILL.md:192）。对跨状态流转限制（如 待解决→已解决 需经中间态）无任何预案。

**小结**：auto-fix 明显胜出。workflow 在自定义工作流项目上有较大概率在状态更新环节失败。

### 4.6 错误处理与兜底

**auto-fix**：单点失败不阻塞批量（记录错误跳过继续，SKILL.md:386）、状态更新失败评论说明（SKILL.md:387）、大变更降级（SKILL.md:388）、连接器前置检查（SKILL.md:390-393）。skill-card.md 还显式声明了 3 项风险与缓解措施。

**workflow**：MCP 调用失败重试一次（SKILL.md:69）、零结果给出明确用户提示（SKILL.md:50、75）、自定义字段 entity_type 不一致的兜底链（`"bugs"` → `"stories"` → `"tasks"`，`references/tapd-tool-params.md:43`）——这一条说明作者踩过真实的坑。

**小结**：两者都有合格的错误处理意识。auto-fix 覆盖面更广，workflow 的兜底更"实战派"（踩坑沉淀）。auto-fix 略胜。

### 4.7 中断可恢复性

**auto-fix**：**无恢复机制**。批量处理中断后需从头再来，对大批量场景是实际痛点。

**workflow**：**活文档机制是本测评中最亮眼的单项设计**。计划文档即状态机：`⬜→🔄→✅/⏭` 逐 Bug 实时更新，重进流程时先做"恢复检测"，依据「当前状态」字段和进度总览表从断点继续（SKILL.md:124-133，`references/plan-template.md:5-24`）。兼具审计追踪价值（每个 Bug 的修复记录、评论记录沉淀在文档中）。

**小结**：workflow 碾压性胜出。auto-fix 得 2 分（仅有最终汇总报告可作事后追溯）。

### 4.8 协作通知能力

**auto-fix**：通知载体是两种评论模板（自动修复 / 跳过分析，SKILL.md:289-291、311-313），协作体现在"自动分配合适的人"——修复后按 te→owner→de 优先级分验证人，跳过按原因分 creator 或 developer（SKILL.md:298-303、315-326）。分配规则细致且全局排除 reporter。

**workflow**：通知载体是三类定向 @评论——@后端协助、@产品确认、@测试验证（SKILL.md:146-169），且支持 4.2/4.3/4.4 无依赖并行发起（SKILL.md:171）。@人由用户显式提供名单，确定性更强。

**小结**：workflow 胜。它的 @通知模型更完整（覆盖修复前中后三类角色），auto-fix 的评论是"汇报式"而 workflow 的是"协作式"。

### 4.9 质量控制

**auto-fix**：质量控制全部前置在"修不修"的判断上（可行性门槛），修复后**没有任何验证环节**——不跑 lint、不做 type-check、直接置"已解决"，验证依赖分配给验证人事后进行。修复质量完全押注于 AI 的自律与门槛判断。

**workflow**：双重质量门禁——修复后检查 `package.json` 存在 `lint`/`type-check` 则运行（SKILL.md:141）；状态变更以"用户验证通过"为前置条件（SKILL.md:181、187）。此外流程末尾要求"追加工作记录到项目 memory"（SKILL.md:213），有知识沉淀意识。

**小结**：workflow 明显胜出。"先验证后流转"符合缺陷管理的标准实践；auto-fix 的"先流转后验证"在严格的质量体系中不可接受（但可作为效率优先场景的合理取舍）。

### 4.10 工具调用准确性

详见第 5 章核验表。结论：**workflow 引用的 8 个工具全部存在**且附参数速查文档；**auto-fix 引用的 13 个工具中 12 个存在，但 `get_current_user` 不存在**——该工具用于获取评论作者昵称，是评论环节的必经步骤（SKILL.md:292、380），构成运行时硬伤。

**小结**：workflow 胜。

---

## 五、工具调用准确性核验

核验基准：当前环境 mcp-server-tapd 实际提供的 41 个工具。逐一比对两个 skill 文档中引用的全部工具名。

### 5.1 tapd-bug-auto-fix 引用工具核验

| 工具 | 引用位置 | 是否存在 | 说明 |
|------|----------|:---:|------|
| `get_stories_or_tasks` | SKILL.md Step 2A-1/2A-2、2B-2 | 是 | |
| `get_related_bugs` | SKILL.md Step 2A-3 | 是 | |
| `get_bug` | SKILL.md Step 2B-1、Step 4 | 是 | |
| `get_entity_relations` | SKILL.md Step 2B-2 | 是 | |
| `get_entity_attachments` | SKILL.md Step 2B-1、Step 4 | 是 | |
| `get_image` | SKILL.md Step 2B-1、Step 4 | 是 | |
| `get_workitem_types` | SKILL.md Step 2B-2、Step 3 | 是 | |
| `get_workflows_status_map` | SKILL.md Step 3 | 是 | |
| `get_workflows_all_transitions` | SKILL.md Step 3、5.2、5.3 | 是 | |
| `get_entity_custom_fields` | SKILL.md Important Notes #3 | 是 | |
| `get_workspace_users` | references §3.8 | 是 | |
| `create_comments` | SKILL.md 5.2、5.3 | 是 | |
| `update_bug` | SKILL.md 5.2、5.3 | 是 | |
| **`get_current_user`** | SKILL.md 5.2-2（line 292）、Important Notes #4（line 380）、references §3.6 | **否** | **严重问题**，见缺陷清单 A-1 |

14 处引用中 13 个工具存在，1 个不存在。

### 5.2 tapd-bugfix-workflow 引用工具核验

| 工具 | 引用位置 | 是否存在 | 说明 |
|------|----------|:---:|------|
| `get_related_bugs` | SKILL.md 阶段二步骤 1 | 是 | |
| `get_entity_custom_fields` | SKILL.md 阶段二步骤 2 | 是 | 含 entity_type 取值兜底链 |
| `get_bug` | SKILL.md 阶段二步骤 3 | 是 | |
| `get_workitem_types` | SKILL.md 阶段三 | 是 | |
| `get_workflows_status_map` | SKILL.md 阶段三 | 是 | |
| `get_comments` | SKILL.md 阶段三 | 是 | |
| `create_comments` | SKILL.md 4.2/4.3/4.4 | 是 | |
| `update_bug` | SKILL.md 阶段五 | 是 | |

8 处引用全部存在，且 `references/tapd-tool-params.md` 为每个工具提供了参数速查，调用准确性保障最好。

### 5.3 核验结论

- workflow：**完全通过**。
- auto-fix：**未通过**。`get_current_user` 不在可用工具列表中，而它处在修复流程的评论必经路径上（`create_comments` 的 `author` 字段依赖其返回值），运行时该调用必然失败或引发幻觉式编造。修复方案见第 9 章。

---

## 六、风险与缺陷清单

严重度定义：**严重** = 阻断主流程或产生错误行为；**中等** = 特定环境/场景下失效；**轻微** = 规范或体验问题。

### 6.1 tapd-bug-auto-fix

| 编号 | 严重度 | 位置 | 问题 | 影响 | 修复方向 |
|------|:---:|------|------|------|----------|
| A-1 | **严重** | SKILL.md:292、380；references §3.6 | 依赖不存在的 `get_current_user` 工具获取评论作者 | 评论环节必现失败/幻觉调用，主流程阻断 | 改用 `get_workspace_users` 匹配当前用户，或新增"操作人"输入参数 |
| A-2 | 中等 | SKILL.md:144、227 | 附件下载目录硬编码为 `/tmp/tapd_bug_{bug_id}/` | Windows 环境无 /tmp，截图能力直接失效 | 改用 OS 临时目录或工作区子目录（如 `.tapd-attachments/`） |
| A-3 | 中等 | 全文 | 无中断恢复机制 | 大批量处理中断后全部重来，浪费且可能重复评论 | 引入轻量进度落盘（可借鉴 workflow 的活文档） |
| A-4 | 中等 | SKILL.md 5.2 | 修复后无任何静态验证（lint/type-check），直接置"已解决" | 错误修复以"已解决"形态流入验证环节，污染状态流 | 修复后增加 lint/type-check 检查（若项目存在对应 script） |
| A-5 | 轻微 | SKILL.md:3 | frontmatter description 过长（含 8 个触发词 + 前提条件），不符合 skill 描述最佳实践 | 触发匹配噪声、维护困难 | 精简 description，触发词迁移至独立字段 |
| A-6 | 轻微 | SKILL.md:295、329 | 状态流转与人员分配分两次 `update_bug` 调用（references §3.7 已给出合并调用示例） | 多一次网络往返，批量场景放大延迟 | 合并为单次调用 |
| A-7 | 取向提示 | SKILL.md:295 | 修复后直接置"已解决"，无人工验证门禁 | 非缺陷（skill-card.md:19-24 已声明风险与缓解），但在严格质量体系下不可接受 | 提供可选的"验证门禁"配置模式 |

### 6.2 tapd-bugfix-workflow

| 编号 | 严重度 | 位置 | 问题 | 影响 | 修复方向 |
|------|:---:|------|------|------|----------|
| B-1 | 中等 | SKILL.md:29-35；scripts | workspace_id 依赖 `11{workspace_id}00{seq}` ID 格式硬编码假设 | 非标准格式 ID（历史数据、特殊项目）提取失败 | 提取失败时回退 `get_user_participant_projects` 匹配或询问用户 |
| B-2 | 中等 | SKILL.md:101-110、187-192 | 状态映射获取标注"可选"；`update_bug` 直接置"已解决"，无跨状态流转校验与两步流转兜底 | 自定义工作流项目上状态更新大概率失败，只能退回人工 | 对齐 auto-fix 的状态回退链（含 transitions 查询与两步流转） |
| B-3 | 中等 | SKILL.md:17-23 | 输入强绑定前端视角：前端开发人员必填、仅支持需求 ID | 后端团队/个人单 Bug 场景无法使用 | 人员参数可选化（从需求 owner/developer 推断）；支持 URL 与单 Bug 输入 |
| B-4 | 轻微 | 全文 | 无截图/附件处理能力 | UI 类 Bug 分组判定与修复定位准确率下降 | 复用 auto-fix 的附件下载 + 视觉分析方案 |
| B-5 | 轻微 | SKILL.md:114 | 在用户项目根目录创建 `.bugfix-workflow/` | 对目标项目有侵入性，需用户自行 gitignore | 文档中提示 gitignore，或支持目录路径配置 |
| B-6 | 轻微 | SKILL.md 阶段五 | 最终仅输出结果表格，无结构化汇总报告 | 复盘与归档价值弱于 auto-fix | 补一份 Markdown 汇总（可直接从活文档生成） |

### 6.3 清单小结

auto-fix 的问题集中在"**能跑起来的前提**"（A-1 硬伤、A-2 平台兼容）与"**跑完之后的质量**"（A-4 无验证）；workflow 的问题集中在"**适用场景的宽度**"（B-1、B-3）与"**边界情况的韧性**"（B-2）。两者缺陷几乎不重叠，再次印证互补关系。

---

## 七、评分矩阵

评分范围 1-10，10 个维度等权重（各 10%）。评分理由可追溯至第 4 章对应小节与第 6 章缺陷编号。

| # | 维度 | 权重 | auto-fix | workflow | 评分理由 |
|---|------|:---:||:---:|:---:|------|
| 1 | 输入灵活性 | 10% | **9** | **6** | auto-fix：双链接模式 + 6 种 URL 格式 + 全自动解析（4.1）；workflow：仅需求 ID + 必填人员参数，且依赖 ID 格式假设（B-1/B-3） |
| 2 | 自动化程度 | 10% | **10** | **6** | auto-fix：零人工介入全流程（4.2）；workflow：设计性保留两个人工门禁——按"自动化"指标扣分，但属于取向而非缺陷 |
| 3 | 上下文获取 | 10% | **9** | **6** | auto-fix：附件截图视觉分析为独有能力（4.3）；workflow：无截图能力（B-4），但筛选更工程化（API 预筛选、分页） |
| 4 | 修复决策逻辑 | 10% | **8** | **8** | 两种完备但不同面向的决策体系：可行性判断（含跳过原因分流）vs 责任方分组（含兜底与混合拆分），打平（4.4） |
| 5 | 状态流转健壮性 | 10% | **9** | **5** | auto-fix：动态映射 + 多级回退 + 两步流转（4.5）；workflow：映射"可选"、直接置态、无兜底（B-2） |
| 6 | 错误处理兜底 | 10% | **8** | **7** | auto-fix：覆盖面更广（失败跳过、降级、连接器预检）；workflow：重试 + 明确提示 + 实战型兜底链（4.6） |
| 7 | 可恢复性 | 10% | **2** | **9** | auto-fix：无恢复机制（A-3）；workflow：活文档 + 断点恢复，全场最佳单项设计（4.7） |
| 8 | 协作通知 | 10% | **7** | **9** | auto-fix：汇报式评论 + 智能分配；workflow：@后端/@产品/@测试三类定向协作评论 + 并行发起（4.8） |
| 9 | 质量控制 | 10% | **6** | **9** | auto-fix：无修复后验证（A-4）；workflow：lint/type-check 门禁 + 人工验证前置（4.9） |
| 10 | 工具调用准确性 | 10% | **6** | **9** | auto-fix：`get_current_user` 硬伤（A-1）；workflow：8 个引用全部核验通过且有参数速查（第 5 章） |
| | **加权总分** | 100% | **7.4** | **7.4** | |

### 7.1 分数解读

- **总分打平不是巧合而是互补的证明**：auto-fix 的失分点（可恢复性 2、质量控制 6、工具准确性 6）恰好是 workflow 的得分点；workflow 的失分点（输入 6、自动化 6、上下文 6、状态流转 5）恰好是 auto-fix 的得分点。
- **维度得分分布**（雷达特征）：
  - auto-fix 呈"前重后轻"——流程前段（输入、获取、判断、流转）强，后段（验证、恢复、协作）弱。
  - workflow 呈"前轻后重"——入口窄，但过程与收尾扎实。
- 若团队对某一维度有硬性要求（如"必须可断点续跑"或"必须支持单 Bug 链接"），总分打平无意义，应直接按该维度得分选型。

---

## 八、选型建议

| 使用场景 | 推荐 | 理由 |
|----------|------|------|
| 个人开发者批量清理需求下 Bug，追求效率、能自行 review 代码变更 | **auto-fix**（修复 A-1/A-2 后） | 零干预、截图辅助定位、汇总报告完整；效率天花板最高 |
| 前端团队协作、前后端/产品/测试分工明确的正式项目 | **workflow** | 责任分组契合分工、@通知闭环、人工验证门禁符合质量流程、活文档支持多人异步接力 |
| 需要处理单个 Bug（非批量） | **auto-fix** | workflow 不支持单 Bug 输入（B-3），auto-fix 的 Bug 链接模式是唯一能直接处理单 Bug 的方案 |
| 缺陷量大（20+）且处理时间长、有中断风险 | **workflow** | 活文档断点恢复是唯一防中断方案（4.7） |
| 项目使用自定义工作流（状态名/流转非标） | **auto-fix** | 动态状态映射 + 回退链是唯一能可靠处理非标工作流的方案（4.5） |
| Bug 以 UI 展示/报错截图为主 | **auto-fix** | 截图视觉分析独有能力（4.3） |
| 上线前质量敏感窗口期 | **workflow** | "先验证后流转"避免错误修复污染状态流（4.9） |

**混合使用建议**：日常迭代用 workflow 保证质量与协作闭环；版本末期大批量清理、或个人side project，用修复硬伤后的 auto-fix 追求吞吐。两者甚至可以串联——workflow 的活文档机制值得移植进 auto-fix，auto-fix 的截图能力与状态回退链值得移植进 workflow（见第 9 章）。

---

## 九、改进建议

### 9.1 tapd-bug-auto-fix（按优先级）

| 优先级 | 对应缺陷 | 改进项 | 具体做法 |
|:---:|------|------|----------|
| P0 | A-1 | 移除 `get_current_user` 依赖 | 评论 author 改为两种方案之一：① 调用 `get_workspace_users` 获取成员列表后与当前登录身份匹配；② 在 skill 输入中新增"操作人"参数（用户显式提供 TAPD 昵称，与 workflow 的做法一致，确定性最强） |
| P1 | A-2 | 附件目录跨平台化 | `/tmp/tapd_bug_{bug_id}/` 改为相对工作区目录（如 `.tapd-attachments/{bug_id}/`），并在流程末尾清理；同时兼容 Windows/macOS/Linux |
| P1 | A-3 | 引入轻量进度落盘 | 批量处理时在临时目录维护 `progress.json`（已处理/已跳过/待处理列表），重跑时先读取并跳过已完成项；成熟后可升级为 workflow 式活文档 |
| P2 | A-4 | 修复后静态验证 | 参照 workflow 的做法：修复完成检查 `package.json` 是否存在 `lint`/`type-check` script，存在则运行，失败则降级为"跳过"流程 |
| P2 | A-7 | 可选验证门禁 | 新增配置项（如"严格模式"）：开启后修复完成仅评论 + 置"接受/处理"，等待人工验证再置"已解决"，适配质量敏感团队 |
| P3 | A-5 | 精简 frontmatter description | 触发词迁移至 `_skillhub_meta.json` 的 examples 字段（该文件已存在且结构支持），description 收敛为一句话定位 |
| P3 | A-6 | 合并状态与人员更新 | 状态流转与 `current_owner` 分配合并为单次 `update_bug` 调用（references §3.7 已有示例，直接对齐即可） |

### 9.2 tapd-bugfix-workflow（按优先级）

| 优先级 | 对应缺陷 | 改进项 | 具体做法 |
|:---:|------|------|----------|
| P1 | B-2 | 状态流转兜底链 | 对齐 auto-fix 的方案：状态映射从"可选"改为"阶段五前置必选"；`update_bug` 失败时查询 `get_workflows_all_transitions`，支持经中间态两步流转；终局失败在活文档中标记并评论说明 |
| P1 | B-3 | 输入扩展 | ① 支持直接粘贴 TAPD URL（复用 auto-fix 的 6 种 URL 解析规则，含单 Bug 链接模式）；② 前端开发人员参数可选化，缺省时从需求的 `developer`/`owner` 字段推断 |
| P2 | B-1 | workspace_id 兜底 | 脚本提取失败时，回退调用 `get_user_participant_projects` 列出用户参与项目供选择，而非直接中断询问 |
| P2 | B-4 | 截图上下文支持 | 阶段二获取 Bug 详情后，复用 auto-fix 的附件方案：`get_entity_attachments` 下载 `image/*` 附件 + `get_image` 解析 description 内嵌图，Read 视觉分析纳入分组判定依据 |
| P3 | B-5 | 目录侵入性 | SKILL.md 中提示将 `.bugfix-workflow/` 加入 gitignore；或支持通过参数自定义计划文档目录 |
| P3 | B-6 | 结构化汇总报告 | 阶段五末尾从活文档自动生成汇总（分组统计、修复文件清单、通知记录），格式可参照 auto-fix 的 Step 6 模板 |

### 9.3 互相移植清单（性价比最高的改进路径）

| 方向 | 移植项 | 价值 |
|------|--------|------|
| workflow → auto-fix | 活文档机制（`references/plan-template.md`） | 一次性解决 A-3 可恢复性问题 |
| workflow → auto-fix | lint/type-check 门禁（SKILL.md:141） | 解决 A-4 质量验证空白 |
| auto-fix → workflow | 状态流转回退链（SKILL.md:330-338） | 解决 B-2 状态更新脆弱性 |
| auto-fix → workflow | 截图视觉分析（SKILL.md:141-149） | 解决 B-4 上下文短板 |
| auto-fix → workflow | URL 解析规则（references §3.1） | 解决 B-3 输入扩展的一半工作量 |

---

## 十、结论

1. **两个 skill 都达到了"可用"水准之上的完成度**，且体现了作者对 TAPD 真实使用场景的深入理解（如 workflow 的 entity_type 兜底链、auto-fix 的两步流转，都是踩坑后的沉淀）。
2. **总分 7.4 : 7.4 打平，但没有任何一个维度双双平庸**——每个维度都有明确的胜者，说明两者是同一问题的两种高质量但取向相反的解：**auto-fix 把赌注押在 AI 的判断力上换取效率，workflow 把控制权留给人换取质量**。
3. **auto-fix 有且仅有一个投产前必须修复的问题**：`get_current_user` 工具不存在（A-1，P0）。修复后其完整度在"全自动"赛道上是合格的；叠加 Windows 平台修复（A-2）后具备跨平台可用性。
4. **workflow 没有硬伤，可以直接投产**，其主要价值天花板在"输入宽度"（B-1/B-3），扩展 URL 输入与人员参数可选化后适用面可显著拓宽。
5. **最具性价比的演进方向是互相移植**（见 9.3）：活文档与质量门禁进 auto-fix，状态回退链与截图能力进 workflow。若两者完成交叉移植，将各自补平最大短板，形成"全自动但有恢复、有门禁"与"半自动但输入宽、流转稳"的双成熟形态。

---

*报告完。所有评分与缺陷结论均可通过文中标注的文件路径与行号回溯验证。*

