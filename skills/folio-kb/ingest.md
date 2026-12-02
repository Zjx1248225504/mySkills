# 摄入 SKILL（ingest）

> 面向本地 AI Agent。按本文档执行「把内容写入知识库」的流程；流程中的命令均可直接运行，不需要额外脚本。

## 触发条件

用户出现以下意图时使用本 SKILL：

- 「摄入 / 保存 / 记录 / 归档」某段知识、某个文件或某个网页；
- 明确给出 `vault/` 下的 `.md` 文件路径或目录，要求写入索引；
- 要求给已有条目补充标签或摘要并落盘。

## 输入

| 输入 | 是否必需 | 说明 |
|------|---------|------|
| 目标路径 | 必需 | `vault/` 内的 Markdown 文件或目录（事实来源限定在 `vault/`） |
| 是否递归 | 可选 | 目录默认递归（含 `vault/<条目>/`）；只要单层时加 `--no-recursive` |
| 标签 / 摘要 | 可选 | 仅当人工已确认时才传 `--tags` / `--summary` |
| 网页 URL | 可选 | 网页走 `folio archive <url>`，不要直接把网页正文手抄进 vault |

## 执行步骤

1. **确认事实来源位置**：内容必须落在 `vault/` 下的 `.md` 文件中；不在则先落到该目录，再摄入。
2. **校验 frontmatter**：确保有 `title`（必填）；`tags`、`summary`、`source`、`url`、`archived`、`created`、`updated` 可选。
3. **干跑校验**：先执行 `folio ingest <path> --dry-run`，确认解析通过、无遗漏文件。
4. **写入索引**：执行 `folio ingest <path>`（目录默认递归）；重复摄入同一路径为幂等更新（按路径 upsert）。
5. **需要补标签/摘要时**：
   - 先执行 `folio suggest <path>` 获取本地 Ollama 建议（**只打印，不写入**）；
   - 把建议原文呈给用户，等待人工确认；
   - 用户确认后才执行 `folio suggest <path> --apply`（交互确认）或
     `folio ingest <path> --tags "标签1,标签2" --summary "摘要"` 落盘。
6. **网页内容**：执行 `folio archive <url>`，引擎由 `folio.config.json` 的平台规则自动选择（微信公众号 → `http`，小红书 → `playwright`，其余 → `monolith`）。按报错分支处理：
   - `MONOLITH_NOT_FOUND`：按提示安装 Monolith 后重试，**不要改用其它方式伪造存档**；
   - `AUTH_REQUIRED` / `AUTH_EXPIRED`：告知用户执行 `folio auth <platform>` 由**本人**完成登录，**不得代替用户登录、不得复用他人 cookie**；
   - `CAPTCHA_DETECTED`：停止抓取，请用户在浏览器人工访问该链接完成验证后重试，**不得尝试绕过验证码**；
   - `PLAYWRIGHT_NOT_INSTALLED`：按提示安装 Playwright 与 Chromium，或改用 `--engine http` 等可用引擎；
   - `EXTRACT_EMPTY`：平台可能改版，提示用户更新 `folio.config.json` 中的 `contentSelector` / `titleSelector`，不要猜测内容。
7. **汇报结果**：报告新增/更新条数、失败文件与原因；失败时不要重试写入，先修文件。

## 输出

- 终端/对话中给出：摄入条数（新增/更新）、失败清单（文件 + 原因）；
- `--json` 模式下输出单一 JSON 文档，字段：`root`、`scanned`、`indexed`、`created`、`updated`、`failures[]`、`dryRun`；
- 网页摄入额外产出：`vault/<条目>/` 下的条目草稿与 `assets/` 图片（默认不写 HTML 快照；`--keep-html` 时多一个 `snapshot.html`）；
- 当 `media.active` 不是 `local`（如 `rustfs` / `qiniu`）时，图片上传对象存储、Markdown 写绝对 URL，`vault/<条目>/` 下**不生成 `assets/`**；对象与引用记录在 `.folio/index/media.db` 台账，可用 `folio status --storage` 查看远端占用。

## 安全约束

- **不自动批准 AI 建议**：`folio suggest` 的标签/摘要必须经人工确认后才可写入。
- **不改写正文**：除补充 `tags` / `summary` / `updated` 外，不得修改条目正文内容。
- **不越过 vault**：摄入目标必须在 `vault/` 内；命令会拒绝 `vault/` 之外的路径。
- **不直接写 SQLite**：索引只能由 CLI 写入；`.folio/index/` 可随时删除重建。
- **不引入远程 AI**：打标只使用本地 Ollama，不把正文发送到远程服务。
- **失败即停**：文件解析失败时保留原文件不动，把错误原样报告给用户。
- **不碰凭证**：登录态只存在于 `.folio/index/browser-state/`（不入 Git），不得读取、打印或外传 cookie 内容；`folio auth` 必须由用户本人在交互式终端执行。
- **不绕过平台风控**：验证码、登录墙、付费墙一律不绕过；命中即停止并交由用户处理。
