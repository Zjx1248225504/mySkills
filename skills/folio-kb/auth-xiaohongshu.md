# 小红书授权 SKILL（auth-xiaohongshu）

> 面向本地 AI Agent 与使用者。按本文档完成小红书的人工扫码登录、登录态持久化与过期重授权。
> 登录动作必须由用户本人在**交互式终端**完成；AI Agent 不得代替登录、不得读取或外传 cookie。

## 触发条件

出现以下情况时使用本 SKILL：

- 首次抓取小红书，`folio archive` 报 `AUTH_REQUIRED`；
- 之前登录过，但报 `AUTH_EXPIRED`，或提示登录态「未经人工确认」；
- 更换小红书账号、登录态文件损坏、cookie 失效；
- 用户明确说「小红书授权 / 登录小红书 / 重新登录 / auth xiaohongshu」。

## 输入

| 输入 | 是否必需 | 说明 |
|------|---------|------|
| 平台 id | 必需 | 固定为 `xiaohongshu` |
| 浏览器路径 | 视安装方式 | 使用仓库缓存安装时，设置 `PLAYWRIGHT_BROWSERS_PATH` |
| 登录超时 | 可选 | `--timeout <ms>`，默认 `300000`（5 分钟） |
| JSON 输出 | 可选 | `--json`，便于脚本读取登录态自检结果 |

## 前置事实

- `folio auth` **要求 TTY**，会打开有头浏览器让用户扫码/输入账号；CI、非交互式工具调用会报 `AUTH_REQUIRES_TTY`。
- 小红书对未登录游客也会下发 `web_session` 与 `a1`，所以 CLI **不会**检测到 cookie 就自动保存；保存时机由用户按 Enter 确认，并在文件中写入 `folio.confirmed` 标记。
- 登录态保存到 `.folio/index/browser-state/xiaohongshu.json`，含凭证，已被 Git 忽略。**只确认文件存在，不要读取、打印、复制或提交内容。**
- 抓取端 `folio.config.json` 的 `xiaohongshu` 规则为 `requiresAuth: true`、`engine: playwright`；`archive` 会自检 `missing` / `unconfirmed` / `expired`。
- 当前仓库若使用 `ingestWork/chrome-win64.zip` 安装的完整 Chromium，只有 `chromium-1255/chrome-win64/chrome.exe`，**没有 headless shell**：
  - `folio auth` 有头启动，可用；
  - `folio archive` 默认无头会报缺少 `chrome-headless-shell.exe`，需要加 `--headed`，或补装 headless shell。
- 图片默认上传 RustFS；CLI 不自动加载 `.env`，抓取前需在终端注入 `FOLIO_MEDIA_RUSTFS_*`。

## 执行步骤

### 1. 确认浏览器可执行文件

**方式 A：使用仓库缓存（当前 zip 安装方式）**

在仓库根执行：

```powershell
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path (Get-Location) ".folio\tmp\pw-browsers"
Test-Path "$env:PLAYWRIGHT_BROWSERS_PATH\chromium-1255\chrome-win64\chrome.exe"
```

必须返回 `True`。该环境变量只对当前终端会话有效，后续 `archive` 命令也要在同一窗口执行。

**方式 B：使用 Playwright 默认安装**

```powershell
pnpm exec playwright install chromium
```

此时不需要设置 `PLAYWRIGHT_BROWSERS_PATH`。

如果提示缺少 Playwright 依赖：

```powershell
pnpm add -D playwright
pnpm exec playwright install chromium
```

### 2. 启动授权

```powershell
node dist/index.js auth xiaohongshu
```

可选参数：

```powershell
node dist/index.js auth xiaohongshu --timeout 600000 --json
```

### 3. 用户手动登录

浏览器会打开：

```text
https://www.xiaohongshu.com/explore
```

请用户本人完成：

1. 扫码或账号密码登录；
2. 确认页面右上角已显示登录后的头像/账号，而不是「登录」按钮；
3. **不要关闭浏览器窗口**；
4. 回到终端按 Enter，等待 CLI 写入 storageState。

### 4. 校验登录态

正常输出应包含：

```text
登录态已保存：.folio/index/browser-state/xiaohongshu.json（cookie N 条）
关键 cookie：web_session、a1
```

`--json` 输出字段：

```json
{
  "platform": "xiaohongshu",
  "stateFile": ".folio/index/browser-state/xiaohongshu.json",
  "cookies": 12,
  "matched": ["web_session", "a1"],
  "status": "ok",
  "durationMs": 0
}
```

`cookies` 数值仅示例，以实际输出为准。

判定标准：

- `status` 必须是 `ok`；
- `matched` 应包含 `web_session` 与 `a1`；
- 不要用「cookie 条数」单独判断登录成功（游客也有 cookie）。

若提示「登录态自检未通过」，重新执行 `folio auth xiaohongshu`，不要手改 JSON。

### 5. 登录后抓取

以下以 Git Bash 为例（Agent 执行时使用）：

```bash
export PLAYWRIGHT_BROWSERS_PATH="$(pwd)/.folio/tmp/pw-browsers"
set -a; . ./.env; set +a
node dist/index.js archive "完整小红书链接" --headed --json
```

若在 PowerShell 中执行，先设置：

```powershell
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path (Get-Location) ".folio\tmp\pw-browsers"
```

并为当前会话设置 `.env` 中的两个 `FOLIO_MEDIA_RUSTFS_*` 变量后再执行 `archive`。

链接必须包含 `xsec_token` 与 `xsec_source`，尽量现取现抓。

> 小红书链接通常含多个 `&`。在 PowerShell / cmd 中必须整体加引号；批量脚本应使用 `spawn` / `execFile` 的**参数数组**调用 CLI，不要把 URL 拼进 shell 命令字符串。否则 `&` 后的参数会被当成新命令，`xsec_token` 被截断，表现为 `PAGE_NOT_FOUND`。

## 错误分支

| 报错/现象 | 处理 |
|---|---|
| `AUTH_REQUIRES_TTY` | 在用户本机交互式终端运行，不要在 CI/Agent 工具里执行 |
| `PLAYWRIGHT_NOT_INSTALLED` | 安装 `playwright` 依赖并执行 `pnpm exec playwright install chromium` |
| `browserType.launch: Executable doesn't exist ... ms-playwright\chromium-1255...` | 未设置 `PLAYWRIGHT_BROWSERS_PATH` 或路径不正确；按步骤 1 设置并用 `Test-Path` 校验 |
| 缺少 `chrome-headless-shell.exe` | 当前 zip 不含 headless shell；抓取加 `--headed`，或补装 headless shell |
| `AUTH_TIMEOUT` | 登录耗时超过默认 5 分钟；用 `--timeout 600000` 重试 |
| `AUTH_FAILED`（浏览器已关闭/无法读取 cookie） | 按 Enter 前不要关闭浏览器；重新执行 `auth` |
| `AUTH_REQUIRED`（`missing`） | 登录态文件不存在；执行 `folio auth xiaohongshu` |
| `AUTH_REQUIRED`（`unconfirmed`） | 文件不是人工确认写入的游客态；重新授权，不要手改 |
| `AUTH_EXPIRED` | 关键 cookie 过期；重新执行 `auth` |
| `CAPTCHA_DETECTED` / 登录弹窗 | 停止抓取，由用户人工完成验证；不得绕过 |
| `PAGE_NOT_FOUND` / `EXTRACT_EMPTY` | 链接删除、地区受限、`xsec_token` 过期，或 URL 被 shell 在 `&` 处截断；重新复制完整分享链接，并用参数数组调用 CLI |
| `UNKNOWN_PLATFORM` | `folio.config.json` 中没有 `xiaohongshu` 规则；检查配置 |

## 安全约束

- **必须用户本人登录**：AI Agent 只负责启动命令和解释输出，不得代扫码、代输密码、代按确认。
- **不碰凭证**：不得读取、打印、复制、提交 `.folio/index/browser-state/xiaohongshu.json`；不得把 cookie 发到聊天或远程服务。
- **不绕过风控**：验证码、登录墙、地区限制一律人工处理；命中即停止。
- **不手改状态**：不要直接编辑 storageState 或 SQLite；登录态只能由 `folio auth` 写入。
- **不改正文**：授权与抓取流程不修改 `vault/` 条目正文。
- **环境变量不落库**：`FOLIO_MEDIA_RUSTFS_*` 只放 `.env` 或当前终端，禁止写入 `folio.config.json`。

## 输出

- 授权成功：登录态文件路径、cookie 数量、命中的关键 cookie、`status: ok`；
- 授权失败：原始错误码 + 上表对应处理方式；
- 不输出任何 cookie 值。
