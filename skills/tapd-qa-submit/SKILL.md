---
name: tapd-qa-submit
description: 提测文案生成技能。用户说"提测"、"生成提测内容/文案/邮件"、"提测单"、"发提测"、"按提测格式整理"时使用；不需要用户再给需求链接——若当前会话里已经在做某个需求（报过 TAPD 链接、创建过需求、说过需求名），自动定位该需求。自动读取需求与子需求，按固定 16 行两列表格（需求方/需求名称/提测日期/开发分支/提测分支/是否自测通过/接口文档地址/特殊hosts配置/数据库改动/新增crontab/nginx配置变动/实现功能/开发备注/开发人员/是否已实现全部需求/需求文档）产出提测内容并在对话里打印。默认把邮件写进阿里邮箱草稿箱；只有显式 `/tapd-qa-submit:send` 才真发出去。**不推剪贴板、不落 HTML 备份文件**（表格 HTML 仅在进程内传给 mail.py）。English: TAPD QA-submit (提测) content generator. Triggered by "提测", "生成提测内容", "提测邮件", "qa submit", or `/tapd-qa-submit:send`. Resolves the story from conversation context when no link is given, reads the story + sub-stories via TAPD MCP, fills a fixed 16-row two-column template (requester, story name, submit date, dev branch dev, test branch test, self-tested yes, api doc / hosts / db / crontab / nginx = 无, implemented features, dev note, developers split frontend/backend, all-requirements-done yes, story doc link), prints the Markdown table in chat, writes an Aliyun Mail draft by default, and only sends it (SMTP) when invoked as `/tapd-qa-submit:send`. Never touches the clipboard and never leaves an HTML file behind.
---

# TAPD QA-Submit (提测) Copy Generator

> **Authoritative file.** Skill loaders read only this `SKILL.md`. Everything else in the folder (`templates/`) is a resource this file points to.

## 0. Output contract (read this first)

One run = one story → one table. Deliver exactly these:

1. **Suggested subject line**: `提测-<需求名称>`
2. **Markdown table** (16 rows, same order as §2) printed in chat, so the user can eyeball it
3. **邮件落地（§5.6）**：默认写进阿里邮箱**草稿箱**（收件人/抄送已按配置预填）；仅当命令带 `:send` 才直接发送。

Plus **one line listing anything still missing** — in practice only `需求方` can be unknown. Never invent it.

The user's real goal: **一条命令出稿发出去，零手工动作**。若产出还需要人工修，本次就算失败。

> **不要推剪贴板、不要写 HTML 备份文件**（用户 2026-11-11 明确要求）。表格 HTML 只在内存/临时文件中存在，作为 `mail.py` 的输入，用完即弃；正文审查看对话里的 Markdown 表格。

## 1. Inputs

| Input | Required | Notes |
|---|---|---|
| TAPD story | no | URL `https://www.tapd.cn/tapd_fe/<workspace_id>/story/detail/<story_id>`, bare id, or title. **若会话已在进行某个需求，省略即可** → §1.5 |
| 需求方 | usually | The person who raised the requirement — not derivable from TAPD fields in most workspaces |
| 提测分支 | optional | Default `test`; user overrides with e.g. `pre-txnj` |
| 开发人员 | optional | Auto-derived from sub-stories (§3); user override always wins |
| 开发备注 / 制品 | optional | Artifact links the user pastes in (e.g. devops build URLs) |
| 实现功能 | optional | Left empty unless the user asks for it to be filled |
| 自测/全部需求 | optional | Default `是` |

Today's date comes from the environment (`current_date`), never from the story text.

### 1.5 Resolve the story from conversation context (skip asking)

用户说"提测本需求""提测这个""生成提测内容"而**没给链接**时，不要反问，按顺序自解：

1. **本会话最近出现的 TAPD 需求 id**（用户贴过链接、你刚创建过需求、你刚读过某需求详情）→ 直接用，最多用 `get_stories_or_tasks(id=...)` 复核标题。
2. 会话里只提到**需求名称**没提到 id → `get_stories_or_tasks(name='%关键词%', entity_type='stories')` 模糊搜，命中唯一则用；命中多条则列出让用户选。
3. 会话里在讨论某个**页面 / 分支 / 缺陷**但没明确是哪个需求 → 用缺陷反查关联需求（`get_related_bugs` / `bug_story` 关联）或按最近一次提到的需求名搜索。
4. 仍然无法唯一确定，才问一句："提测哪个需求？给个 TAPD 链接就行。"

判定为"当前需求"的优先级：用户明确说"这个/本需求" > 最近一次创建或读取的需求 > 最近一次讨论的需求名。

## 2. Fixed rows and value rules

Emit in exactly this order — the order is what the QA/ops team reads.

| # | 行 | 取值规则 |
|---|---|---|
| 1 | 需求方 | 用户指定 > **TAPD 需求的创建人 `creator`**（固定口径，直接取，不要再推断）> creator 取不到才问用户。禁止拿处理人/开发人员充当需求方 |
| 2 | 需求名称 | TAPD 需求标题，标签保留但**半角括号转全角**：`[紧急惠康][星享]xxx` → `【紧急惠康】【星享】xxx`（与邮件口径一致） |
| 3 | 提测日期 | **当天**，格式 `YYYY.M.D`，月/日不补零（如 `2026.11.4`）；不复制需求里的任何日期 |
| 4 | 开发分支 | 固定 `dev` |
| 5 | 提测分支 | 固定 `test`；用户明确指定则用指定值 |
| 6 | 是否自测通过 | 固定 `是` |
| 7 | 接口文档地址 | 默认 `无` |
| 8 | 特殊hosts配置 | 默认 `无` |
| 9 | 数据库改动 | 默认 `无` |
| 10 | 新增crontab | 默认 `无` |
| 11 | nginx配置变动 | 默认 `无` |
| 12 | 实现功能 | **默认留空**；用户给了功能清单才逐行填 |
| 13 | 开发备注 | 默认 `无`；用户主动给制品时，**原样放用户给的链接**（一行一条，不擅自加项目名前缀/不缩短），禁止编造 |
| 14 | 开发人员 | 见 §3 |
| 15 | 是否已实现全部需求 | 固定 `是` |
| 16 | 需求文档 | 需求名称 + 换行 + `https://www.tapd.cn/tapd_fe/<workspace_id>/story/detail/<story_id>` |

Labels are copied verbatim — including `特殊hosts配置`（无空格）、`新增crontab`（小写）、`nginx配置变动`（小写 nginx）。

## 3. 开发人员 derivation (priority: sub-stories first)

1. **Parse ids** from the URL: `workspace_id` (default `38260062`), `story_id`.
2. **Fetch sub-stories**:
   `get_stories_or_tasks(workspace_id=<ws>, options={entity_type:'stories', parent_id:'<story_id>', fields:'id,name,owner,developer,status'})`
3. **If sub-stories exist** — they are the source of truth (this is the user's explicit rule):
   - name per sub-story: `developer` field; if empty fall back to `owner`
   - split on `;`, drop empties, dedupe, keep order
   - classify by sub-story title: contains `前端` / `H5` / `uni` / `web` → **前端**; contains `后端` / `服务端` / `java` / `api` / `接口` → **后端**; contains `APP` / `客户端` / `安卓` / `iOS` / `Android` → **APP**; neither → **其他**
4. **If no sub-stories** — fall back to the parent story's `developer`, then `owner`.
5. **Compose**: one space between segments, full-width colon, order 前端 → 后端 → APP：
   - `前端：傅成龙 后端：曾斌`
   - 三条子需求：`前端：傅成龙 后端：杨佳镇 APP：linchuangyou`
   - multiple people in one role: `前端：傅成龙、张三 后端：曾斌`
   - role unknown: default to `前端：<names>` and add a trailing note `开发人员角色按前端默认，需更正告诉我`
   - 人名原样取 TAPD 账号值（本工作区部分账号是拼音，如 `linchuangyou`）：不擅自翻译成中文，在回复末尾提示"如需中文名告诉我"
6. If the sub-story list exists but every role cell is empty, say so instead of writing an empty `开发人员` cell — that row is what QA routes on.

Note: in some workspaces `developer` is always empty and the real assignee lives in `owner` — always apply the fallback.

## 4. Field lookups (TAPD MCP)

```text
get_stories_or_tasks(workspace_id=<ws>, options={
  entity_type: 'stories',
  id: '<story_id>',
  fields: 'id,name,description,owner,developer,creator,parent_id,children_id,status,custom_field_one'
})
```

- If `children_id` is non-empty but the `parent_id` query returns nothing, re-query those ids via `id: 'a,b,c'`.
- Read-only: do **not** create/update TAPD items during this skill unless the user explicitly asks for that separately.
- If the MCP server or the story is unreachable: fill the table from whatever the user pasted, mark the unavailable rows as `无`, and ask for the story name/owner instead of failing the whole run.

## 5. Rendering

1. 从 `templates/qa-submit.html` 取 `<table>...</table>` 骨架（模板只当骨架用，**不得生成完整 HTML 页面文件**）。
2. 替换 `{{...}}` 占位符（键名 = §2 中文行名；最后一行用 `{{需求文档名称}}` + `{{需求文档链接}}`）。
3. HTML-escape `&`, `<`, `>` in 需求名称 / 需求方 / 开发人员 values.
4. **在对话里打印 Markdown 表格**（16 行，§2 顺序）—— 这就是用户评审的唯一视图。
5. 发邮件时把表格 HTML 写给 `mail.py`（§5.6）。**不写 workspace 备份、不推剪贴板**（用户 2026-11-11 明确要求）。

Multi-line cells in the Markdown version: use `<br>` for 需求文档 (name + link) and for multi-line 开发备注.

> §5.5 剪贴板推送已废弃：`scripts/copy-table.ps1` 与模板里的「复制表格」按钮作为历史能力保留，**默认不执行**；只有用户当次明确说"给我复制到剪贴板"才用。

### 5.6 写进阿里邮箱（默认草稿；`:send` 才真发）

表格 HTML 需要一个文件路径作为输入，**只写到系统临时目录，发完立即删除**，不在 workspace 留任何 .html：

```powershell
# 1) 把渲染好的表格 HTML 写到 %TEMP%\tapd-qa-submit\<story_id>.html（UTF-8，不留备份、不 commit）
# 2) 发邮件（默认草稿箱；:send 才真发）
python "<skill-dir>/scripts/mail.py" --html "%TEMP%\tapd-qa-submit\<story_id>.html" --subject "提测-<需求名称>" [--send]
# 3) 无论成功失败，最后删除 %TEMP%\tapd-qa-submit\<story_id>.html
```

- 若邮箱凭据未配 / mail.py 不可用：只输出对话里的 Markdown 表格，**不要退回生成 workspace HTML 文件**。
- 收件人/抄送默认取 `mail.json` 的 `to` / `cc`（当前：测试部 `ceshi@vzan.com`、产品部 `chanpin@vzan.com`、技术部 `jishu@vzan.com`），命令行 `--to/--cc` 可临时覆盖。
- IMAP APPEND 到 `\Drafts`（自动发现文件夹，兼容英文 `Drafts` 与中文 `草稿箱`）；发送走 SMTP SSL 465（`smtp.qiye.aliyun.com` / `smtp.aliyun.com`，按 imap host 自动推导）。表格作为 `text/html` 正文，另附 `字段 | 值` 纯文本兜底。
- 主机自动尝试 `imap.qiye.aliyun.com`（企业邮箱）与 `imap.aliyun.com`（个人邮箱），端口 993 SSL，两处均可连通。
- 收件人 / 抄送默认从配置读，命令行可覆盖：`--to "测试部 <qa@x.com>" --cc "产品部 <pd@x.com>,技术部 <tech@x.com>"`。中文显示名必须跟随真实地址（`名称 <addr@domain>`），只写"测试部"会直接报错——IMAP 头里放不了纯部门名。
- 凭据只从以下位置读取，**绝不写进仓库、绝不在回复里回显**：
  - `%USERPROFILE%\.tapd-qa-submit\mail.json` → `{"host","port","user","password","folder","to","cc"}`
  - 环境变量 `ALIYUN_MAIL_USER` / `ALIYUN_MAIL_PASS`（可选 `ALIYUN_MAIL_HOST` / `ALIYUN_MAIL_FOLDER` / `ALIYUN_MAIL_TO` / `ALIYUN_MAIL_CC`）
- **默认只写草稿；发送必须显式触发**：仅当用户用 `/tapd-qa-submit:send`，或明确说"直接发出去/发给他"，才加 `--send`。命令后缀统一用**冒号**（`:send`），与仓库其他 skill（`:mode` / `:off`）保持一致，不用 `-send`。
- **发送模式下"有疑问就先问，绝不猜着发"**（硬规则）：任何一行取值不是确定值 → 停下来一次性列出待确认项让用户拍板，用户答复前**不执行发送**。属于"不确定"的典型情况：
  - 需求方取不到（`creator` 为空）
  - 需求不唯一（模糊搜命中多条）
  - 开发人员某个角色的人取不到，或子需求标题无法判定前端/后端/APP
  - 制品链接只给了一半 / 明显被截断
  - 用户说过"实现功能要填"但没给内容
  - 提测分支被改过但有歧义、或有别于 `test` 但没明说
  - 表格不是本次会话新生成的（日期对不上）
- 发送模式下这些校验全过才发；草稿模式允许带 `待补充` 出稿（草稿不落地到对方邮箱，风险低）。
- 发送后在回复里回显 `主题 / 收件人 / 抄送 / smtp host`，并提示"附件、抄送追加要另说"。
- 发送不会自动在"已发送"文件夹留档（取决于邮箱服务端行为），需要留档就同时跑一次草稿。
- 密码必须是「客户端专用密码 / 授权码」，且邮箱设置里已开启 IMAP；登录失败时只提示检查这两点，不要猜测密码。
- **未配置凭据时不要反复索要密码**：说明"草稿箱功能需先配一次凭据"，给出配置方法，然后照常输出对话里的 Markdown 表格（不生成 HTML 文件），不阻塞出稿。
- 想先看邮件长什么样：加 `--dry-run`，只打印 MIME 不进邮箱。

## 6. Reply format

```text
邮件标题：提测-<需求名称>

| 需求方 | ... |
| 需求名称 | ... |
...（16 行）

已写入邮箱草稿箱：主题 / 收件人 / 抄送          ← 仅当邮件落地成功（默认草稿，:send 则写"已发送"）

待确认：<only if something is missing；发送模式下此项非空 => 不发，先问>
```

`/tapd-qa-submit:send` 时把回复改成确认式：先列 `主题 / 收件人 / 抄送 / 待确认项`，待确认项为空才执行发送；有则不发送，等用户答复。

## 7. Worked example (golden sample, verified against a real sent mail)

Story `1138260062001031598` — title in TAPD: `[紧急惠康][星享]个人中心团购模式兼容提货码,优惠券码,时长码,积分码`; `creator=唐其熙`, `owner=hupengfei`; sub-stories: `… 前端`(owner `傅成龙`), `… 后端`(owner `曾斌`).
Sent mail rendered exactly:

| 行 | 值 |
|---|---|
| 需求方 | 唐其熙（= 需求创建人 `creator`） |
| 需求名称 | 【紧急惠康】【星享】个人中心团购模式兼容提货码,优惠券码,时长码,积分码 |
| 提测日期 | 2026.11.4 |
| 开发分支 | dev |
| 提测分支 | pre-txnj（本次用户指定，非默认 test） |
| 是否自测通过 / 是否已实现全部需求 | 是 |
| 接口文档地址 / 特殊hosts配置 / 数据库改动 / 新增crontab / nginx配置变动 | 无 |
| 实现功能 | （空） |
| 开发备注 | 两行制品链接（userlive / vzanlivemobile 各一条） |
| 开发人员 | 前端：傅成龙 后端：曾斌（子需求按标题归类，取 owner） |
| 需求文档 | 需求名称 + `https://www.tapd.cn/tapd_fe/38260062/story/detail/1138260062001031598` |

Note the punctuation: 里程碑括号是全角，日期点号是半角，开发人员两名之间用**空格**分隔、不用逗号。

## 8. Hard rules

- 提测日期 = 对话当天，格式 `YYYY.M.D`；星期/时间不必带。
- `开发分支` / `提测分支` 不擅自改动；用户说"提测分支用 pre-txnj"才改。
- `开发备注` 默认 `无`，**绝不编造制品链接**；用户给了才填，原样保留链接。
- `实现功能` 默认留空，不主动脑补需求描述里的功能点。
- 只输出文案，不改 TAPD、不改代码、不提交。
- 用户连着给多个需求时：每个需求一张表、一封邮件，不要合并。
- **不要反问需求链接**：会话里已经在做某个需求时按 §1.5 直接定位，只在真的无法唯一确定时问。
- **绝不推剪贴板、绝不生成 HTML 备份文件**（用户 2026-11-11 明确要求）：表格 HTML 只作为 `mail.py` 的临时输入存在，用完即删；用户在对话里看 Markdown 表格。
- 出稿时若 `mail.json` 已填凭据，**默认执行 §5.6 写草稿**；未填凭据则提示一次配置方法，之后不再重复唠叨，只交付对话里的 Markdown 表格。
