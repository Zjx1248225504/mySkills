# tapd-qa-submit — 提测文案生成

给一个 TAPD 需求，产出 16 行两列「提测」表格，并可直接进入：

1. **对话里的 Markdown 表格**（评审视图）
2. **阿里邮箱**：默认写**草稿箱**（IMAP APPEND）；只有 `/tapd-qa-submit:send` 才真发出去（SMTP）

> 不推剪贴板、不落 HTML 备份文件（用户 2026-11-11 明确要求）。表格 HTML 只在 `%TEMP%` 临时存在，作为 `mail.py` 的输入，发完即删。

> AI 加载的规则文件是 `SKILL.md`；本 README 只给人看。

## 两种落地方式

| 触发方式 | 结果 |
|---|---|
| `提测` / `生成提测内容` / `/tapd-qa-submit` | Markdown 表格 + **进草稿箱**（允许带"待补充"） |
| `/tapd-qa-submit:send` | 同上，但**直接发送**；只要有任何字段不确定（需求方、开发人员、制品链接、需求不唯一…）会先停下来问你，**确认前不发** |

命令后缀统一用**冒号**（`:send`），与仓库其他 skill（`/just-stupid:mode`）一致。

## 目录组成

```text
tapd-qa-submit/
├── SKILL.md                     # AI 规则：触发词/取值口径/渲染/草稿箱
├── templates/
│   ├── qa-submit.html           # 16 行表格骨架（只取 <table>；整页/按钮已不默认使用）
│   └── mail.json.example        # 邮箱凭据配置样例
└── scripts/
    ├── copy-table.ps1           # 历史能力：表格 → 剪贴板（默认不执行）
    └── mail.py                  # 表格 → 阿里邮箱（默认草稿；--send 才发信）
```

## 依赖

| 依赖 | 用途 | 是否必须 |
|---|---|---|
| CodeBuddy（或同类支持 skill 的工具） | 触发与执行 | 必须 |
| TAPD MCP Server | 读需求 / 子需求 | 必须 |
| Python 3.9+ | 写草稿箱 / 发信 | 发邮件功能 |

脚本只用标准库，**不需要 `pip install` 或 `npm install`**。

## 同事安装（3 步）

1. 把 `tapd-qa-submit/` 整个目录拷到：

   ```text
   %USERPROFILE%\.codebuddy\skills\tapd-qa-submit
   ```

   （项目级共用可放 `<项目>/.codebuddy/skills/tapd-qa-submit`，但凭据仍应各自放用户目录）

2. 配 TAPD MCP（用**自己的** TAPD 账号授权，与分享者无关）。

3. 需要用草稿箱才配邮箱凭据：

   ```powershell
   New-Item -ItemType Directory -Force "$env:USERPROFILE\.tapd-qa-submit" | Out-Null
   Copy-Item "<skill目录>\templates\mail.json.example" "$env:USERPROFILE\.tapd-qa-submit\mail.json"
   notepad "$env:USERPROFILE\.tapd-qa-submit\mail.json"
   ```

   填：`user`（完整邮箱）、`password`（邮箱设置里生成的**客户端安全密码/授权码**，不是登录密码）、
   `to` / `cc`（固定收件人、抄送，写法 `测试部 <qa@yourdomain.com>`）。
   `host` 留空会自动尝试 `imap.qiye.aliyun.com`（企业邮箱）与 `imap.aliyun.com`（个人邮箱）。

4. 重启 IDE，说「提测」即可。

## 自检

```powershell
# 邮件链路（不进邮箱，只打印 MIME；带 --send 则模拟发送模式）
# 表格 HTML 用临时文件即可，测完删除
python scripts\mail.py --html <临时表格.html> --subject "提测-【xxx】" --dry-run
python scripts\mail.py --html <临时表格.html> --subject "提测-【xxx】" --send --dry-run
```

## 分享给同事

给这两样就够了：**整个 skill 目录**（`SKILL.md` + `templates/` + `scripts/`）+ 上面「同事安装」4 步。

- **不要**打包 `%USERPROFILE%\.tapd-qa-submit\mail.json` —— 那是个人邮箱凭据。
- 推荐用 git 仓库（与 `d:/person/skills` 同一套结构），同事 `clone` 后建 junction 或直接拷目录。
- 邮箱凭据、TAPD 授权都是**各人各配一份**，skill 目录本身不含任何密钥。

## 安全约定

- 凭据仅在 `%USERPROFILE%\.tapd-qa-submit\mail.json`，不进仓库、不进对话、不回显。
- 默认只写草稿，**不会自动发出**；发信必须显式 `/tapd-qa-submit:send`。
- 不推剪贴板、不落 HTML 备份：表格 HTML 只在临时目录存在，发完即删；剪贴板由用户自行控制。
