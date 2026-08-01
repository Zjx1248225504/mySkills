# TAPD Bug 工作流状态映射、流转规则与 API 调用参考

## 1. Bug 状态标准映射

TAPD Bug 工作流的状态名称因项目配置不同而异。以下是常见的标准状态映射：

### 1.1 默认 Bug 状态枚举

| 中文名称 | 英文标识 (status) | 说明 |
|----------|-------------------|------|
| 新建 | `new` | Bug 刚创建时的默认状态 |
| 待解决 | `open` | Bug 已确认，等待开发处理 |
| 重新打开 | `reopened` | Bug 验证未通过，重新打开 |
| 接受/处理 | `accepted` / `in_progress` | 开发已接受，正在处理（跳过的 Bug 流转目标） |
| 处理中 | `in_progress` | 开发正在处理 |
| 已解决 | `resolved` | 开发已修复，等待验证 |
| 已关闭 | `closed` | Bug 已验证关闭 |
| 已拒绝 | `rejected` | Bug 被判定为非问题 |
| 暂缓 | `postponed` | Bug 暂不处理 |

### 1.2 获取项目实际状态映射

不同项目可能配置了自定义工作流，必须动态获取：

```
# 步骤 1: 获取需求类别 ID
get_workitem_types(workspace_id)  → 提取 workitem_type_id

# 步骤 2: 获取 Bug 工作流状态映射
get_workflows_status_map(workspace_id, {
    "system": "bug",
    "workitem_type_id": workitem_type_id
})
```

返回示例：
```json
{
    "status_1": {"name": "新建", "english_name": "new"},
    "status_2": {"name": "待解决", "english_name": "open"},
    "status_3": {"name": "重新打开", "english_name": "reopened"},
    "status_4": {"name": "已解决", "english_name": "resolved"},
    ...
}
```

从映射中识别：
- **待解决状态**: 查找名称包含"待解决"、"打开"、"新建"、"open"、"new"的项
- **重新打开状态**: 查找名称包含"重新打开"、"reopen"的项
- **接受/处理状态**（跳过的 Bug 流转目标）: 查找名称包含"接受"、"处理"、"accept"、"progress"、"in_progress"的项
  - 优先级：接受/处理 > 处理中 > 接受 > 处理
  - 如果状态映射中无匹配项，调用 `get_workflows_all_transitions` 获取当前状态可流转目标，选第一个非"已解决"/"已关闭"/"已拒绝"的中间状态
- **已解决状态**: 查找名称包含"已解决"、"resolved"、"已修复"的项

## 2. Bug 工作流流转规则

### 2.1 获取流转规则

```
get_workflows_all_transitions(workspace_id, {
    "system": "bug",
    "workitem_type_id": workitem_type_id
})
```

返回每个状态可以流转到的目标状态列表。在更新 Bug 状态前，必须确认当前状态可以流转到目标状态。

### 2.2 常见流转路径

```
新建 → 待解决 → 处理中 → 已解决 → 已关闭
                ↑                    ↓
                └── 重新打开 ←────────┘ (验证不通过)

任何状态 → 已拒绝
任何状态 → 暂缓
```

### 2.3 状态更新注意事项

1. **直接设置状态**：调用 `update_bug` 时设置 `v_status`（中文状态名）或 `status`（英文标识）
2. **工作流限制**：如果直接设置目标状态失败（API 返回错误），说明工作流不允许跨状态流转
3. **中间状态处理**：如果需要经过中间状态（如 待解决→处理中→已解决），需要分步调用 `update_bug`

## 3. TAPD API 调用参考

### 3.1 URL 解析正则

```python
import re

# 匹配多种 TAPD URL 格式
# Story 链接
story_patterns = [
    r'tapd\.cn/tapd_fe/(\d+)/story/detail/(\d+)',          # tapd_fe 格式
    r'tapd\.cn/(\d+)/prong/stories/view/(\d+)',             # prong 格式
    r'tapd\.cn/tapd_fe/(\d+)/story/view/(\d+)',             # story view 格式
]

# Bug 链接
bug_patterns = [
    r'tapd\.cn/tapd_fe/(\d+)/bug/detail/(\d+)',             # tapd_fe bug 格式
    r'tapd\.cn/(\d+)/bugtrace/bugs/view/(\d+)',             # bugtrace 格式
    r'tapd\.cn/tapd_fe/(\d+)/bug/view/(\d+)',               # bug view 格式
]

def parse_tapd_url(url):
    # 先检查 Bug 链接
    for pattern in bug_patterns:
        match = re.search(pattern, url)
        if match:
            return {
                "workspace_id": match.group(1),
                "entity_id": match.group(2),
                "entity_type": "bug"
            }
    # 再检查 Story 链接
    for pattern in story_patterns:
        match = re.search(pattern, url)
        if match:
            return {
                "workspace_id": match.group(1),
                "entity_id": match.group(2),
                "entity_type": "story"
            }
    return None
```

### 3.2 获取子需求

```python
# 方法 1: 通过 parent_id 查询
get_stories_or_tasks(workspace_id, {
    "entity_type": "stories",
    "parent_id": main_story_id,
    "fields": "id,name,description,status,owner,developer,priority,workitem_type_id",
    "limit": 200
})

# 方法 2: 通过 ancestor_id 查询所有层级子需求
get_stories_or_tasks(workspace_id, {
    "entity_type": "stories",
    "ancestor_id": main_story_id,
    "fields": "id,name,description,status,owner,developer,priority,workitem_type_id",
    "limit": 200
})

# 方法 3: 如果主需求有 children_id 字段
get_stories_or_tasks(workspace_id, {
    "entity_type": "stories",
    "id": ",".join(children_id_list),
    "limit": 200
})
```

### 3.3 获取 Bug 关联的需求 & 需求关联的 Bug

```python
# 获取需求关联的 Bug ID（Story 链接流程使用）
get_related_bugs(workspace_id, {
    "story_id": story_id  # 支持多 ID: "id1,id2,id3"
})

# 获取 Bug 关联的需求（Bug 链接流程使用，追溯上下文）
get_entity_relations(workspace_id, {
    "relation_type": "bug_story",
    "bug_id": bug_id  # 支持多 ID
})
# 返回示例: {"bug_id": ["story_id1", "story_id2"]}
# 拿到 story_id 后调用 get_stories_or_tasks 获取需求详情和人员信息
```

### 3.4 单个 Bug 直接获取（Bug 链接流程使用）

```python
# 直接通过 bug_id 获取 Bug 详情
get_bug(workspace_id, {
    "id": bug_id,
    "fields": "id,title,description,status,priority,severity,current_owner,reporter,de,te,cc,created,modified,module,feature,iteration_id"
})
```

```python
# 支持多 ID 查询，逗号分隔
get_bug(workspace_id, {
    "id": "bug_id1,bug_id2,bug_id3",
    "fields": "id,title,description,status,priority,severity,current_owner,reporter,de,te,cc,created,modified,module,iteration_id",
    "limit": 200
})
```

### 3.5 获取 Bug 附件（截图等）

```python
# 获取 Bug 的所有附件信息
get_entity_attachments(workspace_id, {
    "entry_id": bug_id,
    "type": "bug"
})
# 返回示例:
# [{
#   "id": "附件ID",
#   "filename": "screenshot.png",
#   "content_type": "image/png",
#   "download_url": "https://file.tapd.cn/...",  # 有效期300s
#   "owner": "上传人",
#   "created": "创建时间"
# }]

# 获取 Bug 描述中内嵌图片的下载链接（description 中的 /tfl/captures/... 路径）
get_image(workspace_id, {
    "image_path": "/tfl/captures/2023-07/tapd_10104801_base64_1689686020_146.png"
})
# 返回: {"download_url": "https://file.tapd.cn/...", "filename": "...png"}
```

**附件下载与查看流程**：
1. 调用 `get_entity_attachments` 获取附件列表
2. 筛选 `content_type` 为 `image/*` 的附件
3. 使用 `curl` 或 `wget` 下载图片到 `/tmp/tapd_bug_{bug_id}/` 目录
4. 使用 Read 工具读取图片文件（Read 支持图片，会以视觉方式呈现给 AI）
5. 同时检查 Bug `description` 中是否包含 `/tfl/captures/` 图片路径
6. 如有，调用 `get_image` 获取下载链接后下载查看

### 3.6 添加 Bug 评论

```python
# 先获取当前用户
current_user = get_current_user()
# 返回: {"nick": "用户昵称", "company_id": "公司ID"}

# 添加评论
create_comments(workspace_id, {
    "entry_id": bug_id,
    "entry_type": "bug",
    "author": current_user["nick"],  # 必须使用当前用户昵称
    "description": "评论内容..."
})
```

### 3.7 更新 Bug 状态和分配

```python
# 更新状态 (使用中文状态名)
update_bug(workspace_id, {
    "id": bug_id,
    "v_status": "已解决"
})

# 更新处理人
update_bug(workspace_id, {
    "id": bug_id,
    "current_owner": "用户昵称"
})

# 同时更新状态和处理人
update_bug(workspace_id, {
    "id": bug_id,
    "v_status": "已解决",
    "current_owner": "验证人昵称"
})
```

### 3.8 获取项目成员

```python
# 获取项目成员列表 (用于验证用户是否存在)
get_workspace_users(workspace_id, {
    "fields": "user,user_id,role_id,name,email"
})
# 返回: [{user: "昵称", name: "真实姓名", email: "邮箱", role_id: "角色ID"}]
```

## 4. Bug 自动修复决策树

```
Bug 描述分析
    │
    ├── 描述清晰 + 有复现步骤 + 代码可定位
    │   ├── 修复涉及 ≤10 文件 → ✅ 自动修复
    │   └── 修复涉及 >10 文件 → ⚠️ 跳过(评论说明)
    │
    ├── 描述模糊 / 缺少复现步骤 → ❌ 跳过(评论提问)
    │
    ├── 需要业务决策 / 产品确认 → ❌ 跳过(评论说明)
    │
    ├── 涉及架构重构 / 大规模修改 → ❌ 跳过(评论说明)
    │
    ├── 涉及安全敏感操作(认证/支付/权限) → ❌ 跳过(评论说明)
    │
    ├── 需要特定环境/设备复现 → ❌ 跳过(评论说明)
    │
    └── 无法访问代码仓库 → ❌ 跳过(评论说明)
```

## 5. Bug 分配规则

> **重要约束**：Bug 状态变更时，`current_owner`（处理人）**不能指定为 Bug 的创建人（reporter）**。以下分配规则中均已排除 reporter。

### 5.1 修复后的 Bug 分配

修复完成后，将 Bug 分配给验证人：

| 优先级 | 分配目标 | 获取方式 |
|--------|----------|----------|
| 1 | 关联子需求的测试人员 (te) | 子需求详情的 `te` 字段 |
| 2 | 关联子需求的处理人 (owner) | 子需求详情的 `owner` 字段 |
| 3 | 主需求的处理人 (owner) | 主需求详情的 `owner` 字段 |
| 4 | Bug 的开发人员 (de) | Bug 详情的 `de` 字段 |

### 5.2 跳过的 Bug 分配

跳过的 Bug 需要分配给合适的处理人。分配规则取决于跳过原因：

**情况 A：跳过原因为"需要产品/业务确认"**（预期行为不明确、需求逻辑冲突等）

→ 分派给**需求创建者（creator）**

| 优先级 | 分配目标 | 获取方式 |
|--------|----------|----------|
| 1 | 关联子需求的创建者 (creator) | 子需求详情的 `creator` 字段 |
| 2 | 关联需求的创建者 (creator) | 主需求详情的 `creator` 字段 |
| 3 | Bug 的 reporter | Bug 详情的 `reporter` 字段（无关联需求时兜底） |

**情况 B：其他跳过原因（技术类不确定）**

→ 按关联开发人员分配（**不能指定为 Bug reporter**）

| 优先级 | 分配目标 | 获取方式 |
|--------|----------|----------|
| 1 | 关联子需求的开发人员 (developer) | 子需求详情的 `developer` 字段 |
| 2 | 关联子需求的处理人 (owner) | 子需求详情的 `owner` 字段 |
| 3 | 主需求的开发人员 (developer) | 主需求详情的 `developer` 字段 |
| 4 | Bug 当前的处理人 (current_owner) | Bug 详情的 `current_owner` 字段（保持不变） |

### 5.3 多子需求关联的 Bug

如果一个 Bug 关联了多个子需求：
1. 取第一个子需求（按 story_id 排序）的关联人员
2. 在评论中列出所有关联的子需求和人员

## 6. 评论模板

### 6.1 自动修复评论模板

```
【自动修复】

问题分析：
{对 Bug 问题的简要分析}

修复方案：
{修复思路和具体方案}

修改文件：
- {file_path_1}: {变更说明}
- {file_path_2}: {变更说明}

修复验证建议：
{建议的验证方式}

---
此修复由 AI 自动完成，请验证后确认关闭。
```

### 6.2 跳过处理评论模板

```
【自动分析 - 需人工介入】

问题分析：
{对 Bug 问题的分析}

不确定的要点：
1. {不确定点1}
2. {不确定点2}

建议方向：
- {建议1}
- {建议2}

---
已自动分配给 {assignee}，请相关负责人确认后处理。
```

### 6.3 状态更新失败评论模板

```
【自动修复 - 状态更新受限】

修复已完成：
{修复内容摘要}

注意：由于工作流限制，Bug 状态未能自动更新为"已解决"。
当前状态：{current_status}
请手动流转 Bug 状态，或联系项目管理员调整工作流配置。

修改文件：
- {file_path}: {变更说明}
```
