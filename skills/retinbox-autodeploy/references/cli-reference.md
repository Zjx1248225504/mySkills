# CLI 实测参考（Retinbox Web Hosting CLI）

本文件记录**实际运行** `deno -Ar https://host.retiehe.com/cli …` 得到的帮助输出与行为，
用于在不开向导、不翻文档的情况下直接写出正确命令。

实测环境：Windows + PowerShell、`deno 2.8.3 (stable, x86_64-pc-windows-msvc)`、`node v24`、`pnpm 10.26.2`。
CLI 会从 `https://host.retiehe.com/cli` 下载入口，再拉取实际 bundle（`https://dl.retiehe.com/host-cli/bundle.mjs`）。

> ⚠️ 每次调用都会执行第三方远程脚本（`-A` 允许全部权限、`-r` 强制重新拉取）。
> 这不是「只读命令」，执行前应取得用户同意，并在输出里注意到 `Download …` 两行属正常。

---

## 1. 顶层帮助（实测原文）

```
Usage: deno -Ar https://host.retiehe.com/cli [options] [command]

Retinbox Web Hosting CLI

Options:
  -v, --version         output the version number
  --site <domain>       domain name of the site to deploy
  --outdir <directory>  directory containing the files to deploy
  --build <script>      script to run before deploying
  -h, --help            display help for command

Commands:
  init                  set up a new deployment in the current directory
  deploy [options]      build and upload the site to Retinbox Web Hosting
  watch [options]       watch local changes and deploy cloud functions
                        automatically
  site                  manage the sites in your account
```

## 2. 各子命令的实测结论

| 子命令 | 帮助内容 | 能否脚本化 | 说明 |
| --- | --- | --- | --- |
| `deploy [options]` | `--site <domain>` / `--outdir <directory>` / `--build <script>` / `-h` | ✅ **全非交互** | 接入与 CI 都用它；**不需要**先跑 `init` |
| `site` | 子命令：`create <domain>`、`list`、`help [command]` | ✅ | `list`：`print the domain name of each of your sites` |
| `init [options]` | **只有 `-h`**（无任何配置参数） | ❌ 纯交互向导 | 需要「AI 自动检测构建配置 / 选站点 / 建站点 / 配 Git 集成」时用它；脚本里不要调 |
| `watch [options]` | 监听云函数（`.php` / `.node.js` / `.py`） | — | 与纯静态前端部署无关 |

`deploy --help` 原文：

```
Usage: deno -Ar https://host.retiehe.com/cli deploy [options]

build and upload the site to Retinbox Web Hosting

Options:
  --site <domain>       domain name of the site to deploy
  --outdir <directory>  directory containing the files to deploy
  --build <script>      script to run before deploying
  -h, --help            display help for command
```

`site --help` 原文：

```
Usage: deno -Ar https://host.retiehe.com/cli site [options] [command]

manage the sites in your account

Options:
  -h, --help       display help for command

Commands:
  create <domain>  create a new site
  list             print the domain name of each of your sites
  help [command]   display help for command
```

## 3. `site list` 的输出语义（实测）

- 每行一个站点名，**免费域名的站点直接显示为子域名本身**（例：站点的完整域名是 `demo-site.rth1.xyz`，列表里就是 `demo-site`）；
  自有域名站点显示完整域名（例：`blog.example.com`）。
- 因此校验「`--site` 取值是否正确」时，直接检查该值是否出现在 `site list` 的输出行里。
- 密钥无效时会报错而不是返回空列表 → 可用它做「密钥有效性」探针。

## 4. `deploy` 输出语义（实测）

```
Skipped: assets/button-xxxxxxxx.js - not changed      # 远端已有相同内容 → 跳过（省流量的关键）
Uploading: assets/HomeView-xxxxxxxx.js                # 内容变化 → 上传
Uploading site content...
All files uploaded.
Cleaning remote files...
Deleting: assets/HomeView-oooooooo.js                 # 清理远端多余文件（本地已不存在的旧产物）
Remote files cleaned.
Done.
```

要点：

- 上传是**按差异**进行的（内容未变则 `Skipped`）。产物文件名带内容哈希时，未改动的 chunk 会被整体跳过。
- 结束阶段会**删除远端多余文件** —— 之前部署留下、本地已不存在的文件（例如旧的 `404.html`、旧哈希 chunk）会被清掉。若托管控制台里配置过 `404.html` 之类的回退文件，注意它是否被清理。
- 退出码 0 表示成功；构建失败会在构建阶段中止（不会上传）。
- 首次或依赖有变化时，主要耗时在 `安装依赖 + 构建`：monorepo 前端项目实测一次全量约 **237s**（其中上传只占很小一部分）。

## 5. 退出码与判定建议

| 现象 | 判定 |
| --- | --- |
| `exitCode=0` 且出现 `All files uploaded.` + `Done.` | 部署成功 |
| 构建阶段报错、无 `Uploading site content` | 构建失败（部署被取消）→ 先本地跑一次构建脚本定位 |
| 提示缺少密钥 / 鉴权失败 | `RTH_API_KEY` 未提供、失效或放错位置（`--key` > 环境变量 > 当前目录 `.env`） |
| 站点不存在 | `--site` 取值不对（免费域名应填**子域名**；可先 `site list` 核对） |
| 网络错误 / 长时间无响应 | 到 `host.retiehe.com` 或 `dl.retiehe.com` 的连接被拦（公司网络 / 代理），先验证连通性 |
