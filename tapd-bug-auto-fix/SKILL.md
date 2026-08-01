---
name: tapd-bug-auto-fix
description: "TAPD Bug 自动修复流程。当用户提供 TAPD 需求链接或单个 Bug 链接时，自动分析需求下所有子需求关联的待解决、重新打开的 Bug（或直接处理单个 Bug），对可自动修复的 Bug 进行代码修复并更新状态，对不确定的 Bug 添加分析评论并跳过，同时按子需求关联人员自动分配和流转 Bug 状态，全程无需人工决策。触发词：TAPD bug 自动修复、需求 bug 修复、tapd 需求链接、tapd bug 链接、自动修 bug、修复需求下的 bug、tapd auto fix、tapd bug fix。前提条件：TAPD 连接器已连接。"
---

# TAPD Bug Auto Fix

## Overview

该 Skill 实现 TAPD Bug 的全自动修复流程。支持两种输入：
1. **需求链接**：自动遍历需求下所有子需求关联的 Bug，批量处理
2. **单个 Bug 链接**：直接分析并处理该 Bug，自动追溯关联需求获取上下文

全程无需人工参与任何决策：解析链接 → 获取 Bug 上下文 → 分析修复可行性 → 可修复的实施代码修复并更新状态 → 不确定的评论分析并跳过 → 按关联人员自动分配流转。

## Prerequisites

- TAPD 连接器状态为 **connected**（在连接器管理页面中确认 `tapd` 已连接并 Trust）
- 当前用户有 TAPD 项目的 Bug 读写权限

## Workflow Decision Tree

```
用户提供 TAPD 链接
        │
        ▼
  ① 解析 URL → 判断链接类型 (Story / Bug)
        │
        ├── Story 链接 (需求链接)
        │       │
        │       ▼
        │   ②a 获取主需求详情 + 所有子需求
        │       │
        │       ▼
        │   ③a 获取 Bug 工作流状态映射
        │       │
        │       ▼
        │   ④a 遍历主需求+子需求 → 获取关联 Bug → 筛选待解决/重新打开
        │       │
        │       ▼
        │   ⑤a 逐个处理 Bug (Step 5)
        │
        └── Bug 链接 (单个缺陷链接)
                │
                ▼
            ②b 获取 Bug 详情 → 获取关联需求 (get_entity_relations)
                │
                ├── 有关联需求 → 获取需求详情+子需求作为上下文
                └── 无关联需求 → 仅用 Bug 自身信息处理
                │
                ▼
            ③b 获取 Bug 工作流状态映射
                │
                ▼
            ④b 检查 Bug 状态是否为"待解决"/"重新打开"
                │
                ├── 是 → 进入 ⑤b 处理
                └── 否 → 提示 Bug 状态不在处理范围，结束
                │
                ▼
            ⑤b 处理单个 Bug (Step 5)
        │
        ▼
  ⑥ 汇总报告
```

## Step 1: Parse TAPD URL & Determine Type

解析用户提供的链接，提取 `workspace_id` 和实体 ID，并判断链接类型（Story / Bug）。

### 支持的 URL 格式

**需求链接 (Story URL)：**
- `https://www.tapd.cn/tapd_fe/{workspace_id}/story/detail/{story_id}`
- `https://www.tapd.cn/{workspace_id}/prong/stories/view/{story_id}`
- `https://www.tapd.cn/tapd_fe/{workspace_id}/story/view/{story_id}`

**Bug 链接 (Bug URL)：**
- `https://www.tapd.cn/tapd_fe/{workspace_id}/bug/detail/{bug_id}`
- `https://www.tapd.cn/{workspace_id}/bugtrace/bugs/view/{bug_id}`
- `https://www.tapd.cn/tapd_fe/{workspace_id}/bug/view/{bug_id}`

### 解析规则

1. 从 URL 路径中识别 `workspace_id`（紧跟在 `tapd_fe/` 或域名后的数字段）
2. 根据路径中的关键词判断链接类型：
   - 路径包含 `story/detail`、`stories/view`、`story/view` → **Story 链接**，提取 `story_id`
   - 路径包含 `bug/detail`、`bugtrace/bugs/view`、`bug/view` → **Bug 链接**，提取 `bug_id`
3. 如果 URL 格式不匹配，向用户询问 workspace_id 和 entity_id 并确认类型

### 分支处理

- **Story 链接** → 执行 Step 2A（需求批量处理流程）
- **Bug 链接** → 执行 Step 2B（单个 Bug 处理流程）
- 两种流程最终都汇入 Step 5（逐个处理 Bug）

---

## Step 2A: Story Link Workflow (需求批量处理)

### Step 2A-1: Get Story Details

获取主需求详情，了解需求整体内容。

1. 调用 `get_stories_or_tasks`：
   - `workspace_id` = 解析得到的 workspace_id
   - `options`: `{"entity_type": "stories", "id": story_id, "fields": "id,name,description,status,owner,developer,creator,parent_id,children_id,priority,category_id,iteration_id,workitem_type_id"}`

2. 从返回结果中提取关键信息：name, description, owner, developer, parent_id, children_id, workitem_type_id

### Step 2A-2: Get All Sub-Stories

获取主需求下的所有子需求，用于后续按子需求关联人员分配 Bug。

1. 调用 `get_stories_or_tasks`，通过 `parent_id` 或 `children_id` 查询子需求
2. 构建子需求映射表 `{ story_id: { name, owner, developer, status } }`

### Step 2A-3: Get Related Bugs

遍历主需求和所有子需求，获取每个需求关联的 Bug ID。

1. 对主需求和每个子需求调用 `get_related_bugs`：`{"story_id": story_id}`
2. 汇总所有 Bug ID，去重后构建 `{ bug_id: [associated_story_ids] }` 映射

→ 跳转到 Step 3

---

## Step 2B: Bug Link Workflow (单个 Bug 处理)

### Step 2B-1: Get Bug Details

直接获取 Bug 的完整信息。

1. 调用 `get_bug`：
   - `workspace_id` = 解析得到的 workspace_id
   - `options`: `{"id": bug_id, "fields": "id,title,description,status,priority,severity,current_owner,reporter,de,te,cc,created,modified,module,feature,iteration_id"}`

2. 从返回结果中提取关键信息：title, description, status, priority, severity, current_owner, reporter, de, te, iteration_id

3. **获取 Bug 附件（截图等）**：
   - 调用 `get_entity_attachments`：`{"entry_id": bug_id, "type": "bug"}`
   - 遍历返回的附件列表，对 `content_type` 为 `image/*` 的附件：
     - 使用附件的 `download_url` 下载图片到本地临时目录（如 `/tmp/tapd_bug_{bug_id}/`）
     - 使用 Read 工具查看图片内容（Read 支持读取图片，会以视觉方式呈现）
   - 如果 Bug 的 `description` 中包含 TAPD 图片路径（如 `/tfl/captures/...`）：
     - 调用 `get_image`：`{"image_path": 图片路径}` 获取下载链接
     - 下载并查看该图片
   - 将截图内容作为 Bug 上下文，用于后续修复可行性判断和修复实施

### Step 2B-2: Get Associated Story

追溯 Bug 关联的需求，获取上下文和人员信息。

1. 调用 `get_entity_relations`：
   - `options`: `{"relation_type": "bug_story", "bug_id": bug_id}`
2. 如果返回了关联的 story_id：
   - 调用 `get_stories_or_tasks` 获取该需求详情
   - 如果该需求有 parent_id，也获取父需求详情（获取 workitem_type_id 用于工作流查询）
   - 构建上下文：`{ bug_id, title, description, associated_stories: [{ story_id, name, owner, developer }] }`
3. 如果 Bug 没有关联需求：
   - 仅使用 Bug 自身信息处理
   - 人员分配使用 Bug 的 `de`（开发）、`te`（测试）字段，**不能指定为 `reporter`（创建人）**
   - workitem_type_id 通过调用 `get_workitem_types` 获取项目默认值

### Step 2B-3: Check Bug Status

检查 Bug 当前状态是否在处理范围内：

1. 获取 Bug 工作流状态映射（Step 3）
2. 确认 Bug 状态是否为"待解决"或"重新打开"
3. **如果 Bug 状态不是待解决/重新打开**（如已解决、已关闭、已拒绝）：
   - 向用户提示："Bug {bug_id} 当前状态为 '{status}'，不在自动处理范围（仅处理待解决和重新打开的 Bug）。"
   - 结束流程

→ 跳转到 Step 4

---

## Step 3: Get Bug Workflow Status Map

获取 Bug 工作流的状态映射，确定"待解决"和"重新打开"对应的状态英文标识。

1. 获取需求类别（workitem_type_id）：
   - Story 链接流程：从 Step 2A-1 获取的主需求信息中提取
   - Bug 链接流程：从关联需求的 workitem_type_id 提取，或调用 `get_workitem_types` 获取项目默认值

2. 调用 `get_workflows_status_map`：
   - `options`: `{"system": "bug", "workitem_type_id": workitem_type_id}`

3. 从返回的状态映射中识别目标状态：
   - "待解决" / "新建" / "打开" → 对应的 status 英文名（通常是 `open` 或 `new`）
   - "重新打开" → 对应的 status 英文名（通常是 `reopen` 或 `reopened`）
   - "接受/处理" / "处理中" / "接受" → 对应的 status 英文名（通常是 `in_progress` 或 `accepted`），用于跳过的 Bug 流转
   - "已解决" → 对应的 status 英文名（通常是 `resolved`）
   - "已关闭" → 对应的 status 英文名（通常是 `closed`）

4. 如果无法从状态映射中确定，调用 `get_workflows_all_transitions` 获取完整流转规则。

5. **"接受/处理"状态匹配策略**（用于跳过的 Bug）：
   - 在状态映射中查找名称包含"接受"、"处理"、"accept"、"progress"、"in_progress"的状态
   - 如果找到多个，优先选择"接受/处理" > "处理中" > "接受" > "处理"
   - 如果状态映射中没有匹配项，调用 `get_workflows_all_transitions` 获取当前状态可流转的目标列表，选择第一个非"已解决"/"已关闭"/"已拒绝"的中间状态

## Step 4: Batch Get Bug Details & Filter (Story Link Only)

> **注意**：此步骤仅 Story 链接流程需要执行。Bug 链接流程已在 Step 2B-1 获取了 Bug 详情，直接进入 Step 5。

批量获取所有 Bug 的详细信息，并筛选出"待解决"和"重新打开"状态的 Bug。

1. 对每个 Bug ID 调用 `get_bug`（支持多 ID 查询）：
   - `options`: `{"id": "bug_id1,bug_id2,...", "fields": "id,title,description,status,priority,severity,current_owner,reporter,de,te,cc,created,modified,module,iteration_id", "limit": 200}`

2. 筛选 Bug：保留"待解决"或"重新打开"状态的 Bug，过滤已解决、已关闭、已拒绝的 Bug

3. 为每个待处理 Bug 构建上下文：
   ```
   {
     bug_id, title, description, status, priority, severity,
     current_owner, reporter, de (开发), te (测试),
     associated_stories: [{ story_id, name, owner, developer }]
   }
   ```

4. **获取 Bug 附件（截图等）**：对每个待处理 Bug，获取附件作为补充上下文：
   - 调用 `get_entity_attachments`：`{"entry_id": bug_id, "type": "bug"}`
   - 对 `content_type` 为 `image/*` 的附件，使用 `download_url` 下载到 `/tmp/tapd_bug_{bug_id}/`
   - 使用 Read 工具查看图片（截图能帮助理解 UI 类 Bug、报错页面等问题）
   - 如果 Bug `description` 中包含 TAPD 图片路径（`/tfl/captures/...`），调用 `get_image` 获取下载链接后下载查看
   - 将截图内容纳入 Bug 上下文，供 Step 5 修复分析使用

## Step 5: Process Each Bug (Continuous Loop, No User Interaction)

> **批量处理约束**：当按需求维度批量处理时（Story 链接），必须**连续循环**处理所有 Bug，中途**不得暂停或请求用户确认任何决策**。每个 Bug 的修复可行性判断、修复实施、评论添加、状态变更、人员分配全部由 AI 自主完成。处理完一个 Bug 立即处理下一个，直到所有 Bug 处理完毕后统一输出汇总报告。

处理流程：
```
待处理 Bug 列表
    │
    ▼
┌─→ 取下一个 Bug
│       │
│       ▼
│   分析修复可行性 (5.1)
│       │
│       ├── 可修复 → 实施修复 → 评论 → 状态改"已解决" → 分配验证人 (5.2)
│       │
│       └── 不确定/无法修复 → 评论分析 → 状态改"接受/处理" → 分配处理人 (5.3)
│       │
│       ▼
│   记录处理结果，继续下一个 Bug (不等待用户确认)
│       │
└─── 还有 Bug ──→ 是 → 回到循环顶部
        │
        否
        │
        ▼
   输出汇总报告 (Step 6)
```

### 5.1 Determine Auto-Fix Eligibility

分析 Bug 是否可以自动修复。综合 Bug 描述、截图（如有）和关联需求内容进行判断：

**可以自动修复的条件（满足全部）：**
- Bug 描述清晰或截图明确展示了问题（包含复现步骤、错误信息或 UI 异常截图）
- 问题可以定位到代码层面（有代码仓库可访问）
- 修复方案确定，不需要业务决策或产品确认
- 不涉及数据库结构变更、配置变更或基础设施变更
- 不涉及第三方服务/API 的行为变更

**不可自动修复（自动跳过）的情况：**
- Bug 描述模糊且无截图，或截图无法提供有效信息
- 需要业务方确认预期行为
- 涉及架构重构或大规模代码修改
- 需要特定环境/设备复现的问题
- 修复涉及安全敏感操作（认证、授权、支付等）
- 无法访问相关代码仓库

> **截图利用**：Bug 截图通常包含报错信息、UI 异常、控制台错误等关键线索。分析截图内容可显著提升修复定位准确性和修复可行性判断的可靠性。

### 5.2 Auto-Fix Workflow (For Fixable Bugs)

1. **实施修复**：
   - 根据 Bug 描述和关联需求内容（如有），定位问题代码
   - 实施修复，修改相关文件
   - 记录修改的文件和变更内容

2. **添加评论**：
   - 调用 `create_comments`：
     - `options`: `{"entry_id": bug_id, "entry_type": "bug", "author": current_user, "description": "【自动修复】\n\n问题分析：{分析}\n\n修复方案：{方案}\n\n修改文件：\n- {file1}: {change_summary}\n- {file2}: {change_summary}\n\n请验证修复效果。"}`
   - `author` 使用 `get_current_user` 获取当前用户昵称

3. **更新 Bug 状态为"已解决"**：
   - 调用 `update_bug`：`{"id": bug_id, "v_status": "已解决"}`
   - 如果直接设置失败（工作流限制），调用 `get_workflows_all_transitions` 获取可流转状态，选择最接近"已解决"的状态

4. **分配验证人**：
   - 根据关联信息确定验证人（优先级），**不能指定为 Bug 创建人（reporter）**：
     1. 关联需求的 `te`（测试人员）
     2. 关联需求的 `owner`
     3. Bug 的 `de`（开发人员）
   - 调用 `update_bug`：`{"id": bug_id, "current_owner": verifier_name}`

### 5.3 Skip Workflow (For Non-Fixable Bugs)

> **适用范围**：此流程适用于所有无法自动修复的 Bug，无论当前状态是"待解决"还是"重新打开"，均需将状态流转为"接受/处理"。**"重新打开"状态的 Bug 不能保持原状态**，必须流转。
>
> **批量处理要求**：判断 Bug 无法自动修复后，**立即执行**评论、状态变更、人员分配三步操作，**不等待用户确认**，执行完毕后直接进入下一个 Bug 的处理。

1. **添加分析评论**：
   - 调用 `create_comments`：
     - `options`: `{"entry_id": bug_id, "entry_type": "bug", "author": current_user, "description": "【自动分析 - 需人工介入】\n\n问题分析：{分析内容}\n\n不确定的要点：\n1. {不确定点1}\n2. {不确定点2}\n\n建议方向：\n- {建议}\n\n已自动流转为'接受/处理'状态并分配给 {assigned_person}，请确认后处理。"}`

2. **按关联人员自动分配**：
   - **特殊规则：如果跳过原因是"需要产品/业务确认"**（如预期行为不明确、需求逻辑冲突等），将 Bug 分派给**需求创建者（creator）**：
     - 优先使用关联子需求的 `creator`
     - 如果无子需求，使用关联需求的 `creator`
     - 如果 Bug 无关联需求，使用 Bug 的 `reporter` 作为兜底（此场景下创建人即需求方）
     - 评论中注明"需产品确认预期行为"
   - **其他跳过原因（技术类不确定）**，按以下优先级分配（**不能指定为 Bug 创建人 reporter**）：
     1. 关联子需求的 `developer` 或 `owner`
     2. 关联需求的 `developer` 或 `owner`
     3. Bug 的 `de`（开发人员）
     4. Bug 的 `current_owner`（保持不变）
   - 调用 `update_bug`：`{"id": bug_id, "current_owner": assigned_person}`

3. **状态流转为"接受/处理"**（"待解决"和"重新打开"均执行）：
   - 调用 `update_bug`：`{"id": bug_id, "v_status": "接受/处理"}`
   - 如果直接设置失败（状态名不存在或工作流限制），按以下顺序尝试：
     1. 尝试 `"v_status": "处理中"`
     2. 尝试 `"v_status": "接受"`
     3. 调用 `get_workflows_all_transitions` 获取当前状态可流转的目标列表
        - 从可用目标中选择名称最接近"接受/处理"、"处理中"、"接受"的状态
        - 排除"已解决"、"已关闭"、"已拒绝"、"暂缓"等终态
   - **"重新打开"状态的特殊处理**：如果以上尝试均失败，说明"重新打开"状态可能无法直接流转到"接受/处理"，此时：
     1. 先尝试流转到"待解决"（`v_status: "待解决"`），再从"待解决"流转到"接受/处理"（两步流转）
     2. 如果两步流转仍失败，在评论中补充说明状态流转失败原因，并将 Bug 的 `current_owner` 确保已分配（至少保证人员分配完成）
   - **"待解决"状态的兜底**：如果所有尝试均失败，在评论中补充说明，保持原状态

## Step 6: Summary Report

汇总处理结果，生成报告：

```
## TAPD Bug 自动修复报告

### 输入信息
- 链接类型: {需求链接 / Bug链接}
- 链接地址: {url}
- 关联需求: {name}（如有）

### Bug 处理汇总
- 总 Bug 数: {total}
- 已自动修复: {fixed_count}
- 已跳过(需人工): {skipped_count}
- 不在处理范围: {skipped_status_count}（Bug 链接流程可能存在）

### 已修复 Bug 列表
| Bug ID | 标题 | 修改文件 | 验证人 |
|--------|------|----------|--------|
| ...    | ...  | ...      | ...    |

### 已跳过 Bug 列表
| Bug ID | 标题 | 分配给 | 不确定原因 |
|--------|------|--------|------------|
| ...    | ...  | ...    | ...        |
```

## Important Notes

### TAPD 工具调用顺序约束

1. **状态映射优先**：在筛选/检查 Bug 之前，必须先调用 `get_workflows_status_map` 获取"待解决"和"重新打开"对应的状态值。不同项目的状态英文标识可能不同。

2. **工作流校验**：更新 Bug 状态前，如果不确定目标状态是否可达，先调用 `get_workflows_all_transitions` 确认流转路径。

3. **自定义字段**：如果 Bug 使用了自定义字段，必须先调用 `get_entity_custom_fields` 获取字段配置。

4. **评论作者**：`create_comments` 的 `author` 字段必须使用 `get_current_user` 获取的当前用户昵称，不能使用任意值。

5. **Bug 链接追溯需求**：Bug 链接流程中，调用 `get_entity_relations` 获取关联需求是可选但推荐的步骤，能为修复提供更多上下文。

### 错误处理

- 如果某个 TAPD API 调用失败，记录错误并跳过该 Bug，继续处理下一个
- 如果 `update_bug` 状态更新失败（工作流限制），在评论中说明原因，保持原状态
- 如果代码修复涉及大量文件变更（>10个文件），降级为跳过处理并添加评论

### Connector Check

在开始流程前，检查 TAPD 连接器是否已连接。如果未连接，提示用户：
> "TAPD 连接器未连接，请在连接器管理页面连接 tapd 并点击 Trust 后重试。"

## References

- `references/tapd_bug_workflow.md` — TAPD Bug 工作流状态映射、流转规则与 API 调用参考
