---
name: retinbox-autodeploy
version: 1.0.2
description: 把 Web 项目的构建产物（dist 等）接入「热铁盒网页托管（Retinbox Web Hosting）」的自动部署，覆盖配置生成与校验、一键部署、上线后比对线上与本地产物、排查部署失败（403 / 资源被注入 / 子目录资源 404 / 深链回退）。**触发条件从严：只有用户手动调用本 skill，或明确提到「热铁盒 / Retinbox / 热铁盒自动部署 / 部署到热铁盒」等指名道姓的关键词时才使用**；泛化的「部署一下 / 上线 / 静态托管 / 推送即部署 / 404 与资源不一致」**不是**触发信号，未点名平台时不要加载本 skill。
---

# 热铁盒（Retinbox）网页托管自动部署

把「本地构建产物上传到热铁盒网页托管」这件事做成一键流程，并把容易反复踩的坑固化下来。

**核心事实（先读这三行）**：

- 部署由热铁盒自己的 CLI（Deno 远程脚本，**无需安装 npm 包**）完成，要求 **Deno ≥ 2.8**；密钥统一走环境变量 **`RTH_API_KEY`**。
- **`deploy` 子命令支持全非交互参数** → 可脚本化；`init` 是纯交互向导，脚本里不要用。
- 本地部署口令是 **`pnpm run deploy`**（或 `npm run deploy`），**不要写 `pnpm deploy`** —— 那是 pnpm 的内建子命令，会覆盖同名 script。

> 细节不内联在本文件：官网口径见 `references/official-docs.md`，CLI 实测输出见 `references/cli-reference.md`，
> 端到端流程（含 monorepo / 向导回退 / CI）见 `references/workflow.md`，排查现象见 `references/troubleshooting.md`。

---

## 一、什么时候用（触发条件从严）

**只有下面两种情况才加载本 skill，其余一律不要自动加载。**

### 1. 用户手动调用

斜杠命令触发，或用户明确要求「用 retinbox-autodeploy 这个 skill 来做」。

### 2. 用户明确点到平台名

必须出现**指名道姓的关键词**：热铁盒、Retinbox（网页托管）、热铁盒自动部署、部署到热铁盒。例如：

- 「把这个项目**接入热铁盒自动部署**」「**部署到热铁盒**」「用 **Retinbox** 托管发布」「发到 `xxx.rth1.xyz`」
- 「用 `RTH_API_KEY` / `deno -Ar https://host.retiehe.com/cli` 部署」（出现这两个标识即等价于点名）
- 「**热铁盒**那边的部署失败了 / 打不开 / 页面是旧版本 / 资源对不上」（问题已明确指向该平台）

### 不要触发的情形（即使话题相近）

| 情形 | 为什么不算 |
| --- | --- |
| 「部署一下」「上线」「发布站点」「静态托管」「推送即部署」 | 泛化说法，没点名平台。先按用户实际使用的平台处理，**不要默认套用本 skill** |
| 「查一下 404 / 资源不一致 / 缓存问题」 | 通用排障，与热铁盒无关时不要加载 |
| 项目 README / 文档里出现「部署」字样 | 那是项目自身的文档，不是触发信号 |
| 「帮我写一个部署脚本」 | 未指定平台时更可能是通用需求，先问清楚再决定 |

> 触发边界收紧的原因：本 skill 的知识全部绑定在热铁盒这一家平台上（CLI 参数、注入行为、403 策略）。
> 套用到别的托管上不但无用，还会给出错误结论 —— 宁可少触发，由用户点名或用斜杠命令唤起。

## 二、先判定两件事

| 判定 | 取值与依据 |
| --- | --- |
| ① 部署范围 | **仅本地一键**（配好 `.env` + `deploy` 脚本）／**本地 + 推送自动部署**（额外配平台变量与流水线；Gitee 的变量只能在网页端加） |
| ② 执行目录 | **仓库根**（推荐）：`--build` 用根的聚合脚本名、`--outdir` 用相对仓库根的路径；**应用子目录**：`--build build` / `--outdir dist`，但流水线文件若放子目录 Gitee Go 不识别 |

`--site` 取值：**热铁盒免费域名填子域名部分**（`example.rth1.xyz` → `example`）；**自有域名填完整域名**。

## 三、五步标准流程

### 1. 探测 CLI 能力（只读，一次就够）

```bash
deno --version                                                     # 需 ≥ 2.8
deno -Ar https://host.retiehe.com/cli --help                       # 顶层命令与参数
deno -Ar https://host.retiehe.com/cli deploy --help                # 确认 --site/--outdir/--build
deno -Ar https://host.retiehe.com/cli site list                    # 校验密钥 + 列出账号下站点
```

> ⚠️ 这些命令会**从互联网下载并执行第三方脚本**（`-A` = 允许全部权限，`-r` = 强制重新拉取）。
> 执行前把「要跑什么、为什么」告知用户并取得同意。

### 2. 落地配置（用脚本，别手写）

```bash
node <skill-dir>/scripts/setup-deploy.mjs \
  --site <site> --outdir <相对仓库根的产物目录> [--build <根的 scripts 键名>] \
  [--dry-run] [--skip-verify]
```

脚本做的事：探 Deno → 找密钥（`--key` > `RTH_API_KEY` > `.env`，**全程不回显**）→ **忽略规则守卫**
（`.env` 未被 gitignore 覆盖就拒绝写入）→ 可选校验站点存在 → 写 `.env` / `.env.example` →
在目标 `package.json` **只增改一个 `deploy` 脚本键**。幂等，可反复跑。

### 3. 首次部署

```bash
pnpm run deploy        # 或 npm run deploy；绝不要 pnpm deploy
```

CLI 会自动识别包管理器、安装依赖、执行 `--build` 指定的构建脚本（**构建失败即取消部署**），
再按差异上传产物并清理远端多余文件。首次通常几分钟（大头是装依赖 + 构建）。

### 4. 上线校验

```bash
node <skill-dir>/scripts/verify-deploy.mjs --url https://<site>/ --dist <产物目录> [--deep-link /settings]
```

零依赖 HTTP 校验：首页引用的资源清单是否与本地一致、逐资源状态码与字节数、入口脚本的注入告警、
可选的单页应用深链。**真浏览器渲染验证不归本技能**，交给 `webapp-testing` 技能（分工见 `references/workflow.md`）。

### 5. 排障

先读 `references/troubleshooting.md`。最常见的四类现象：非浏览器请求 403、入口脚本被注入导致体积不符、无头浏览器被拦、子目录页面 CSS/JS 404（资源引用被改写丢段）。

## 四、必须记住的六个坑

1. **`pnpm deploy` ≠ 部署脚本**：pnpm 自带同名内建子命令会覆盖同名 script → 一律写 `pnpm run deploy`。
2. **非浏览器请求返回 403**：裸 `curl` 会拿到 `Server: retinbox` 的「Request Blocked」拦截页 → 命令行校验必须带浏览器 `User-Agent`（+ `Accept`）。
3. **部分 JS 被托管方注入**：被首页引用到的较大 JS（实测入口 + `utils` + `vault`）会被**前置**一段约 160–225 KB 的混淆保护代码，路径也被改写成 `/cached-<hash>/<site>/assets/…`；**文件去空白后的尾部与本地逐字一致**，CSS 与懒加载 chunk 则逐字节相同。→ 判定规则是「**线上更大 + 尾部一致 ⇒ 同一份产物**」，别写死「只有入口 chunk 会被注入」。
4. **无头浏览器默认被拦**：默认 UA 含 `HeadlessChrome` 且走 HTTP/2 会 `ERR_HTTP2_PROTOCOL_ERROR` → 用真实 UA + `--disable-http2`（Playwright 另加 `--disable-blink-features=AutomationControlled`）。
5. **`--build` / `--outdir` 都相对「执行目录」**：monorepo 在根执行就得用根的聚合脚本名与相对根的产物路径；且**不要在部署脚本里再串一次构建**（`--build` 已代劳，失败即取消部署）。
6. **子目录页面的资源引用会被改写坏**：托管方改写 `<link>` / `<script>` 时对跨目录相对路径解析有缺陷 —— `../assets/site.<hash>.css` 被改成 `…/<site>/site.<hash>.css`（丢掉 `assets/` 段）→ 404，表现为**首页正常、`entries/` 等子目录页面丢样式与脚本**。规避：在**部署副本**里把资源引用改成站点根绝对路径 `/assets/…`（构建产物仍保持相对路径，供 `file://` 双击与子路径托管）。详见 `references/troubleshooting.md` 第 10 条。

## 五、脚本用法速查

```bash
# 接入（幂等；--dry-run 只看不改）
node scripts/setup-deploy.mjs --site my-site --outdir dist --build build
node scripts/setup-deploy.mjs --site my-site --outdir apps/web/dist --build build:web --dry-run

# 上线校验
node scripts/verify-deploy.mjs --url https://my-site.rth1.xyz/ --dist dist
node scripts/verify-deploy.mjs --url https://my-site.rth1.xyz/ --dist dist --deep-link /settings
```

常用参数：`setup-deploy` → `--key`（不回显）/ `--script-name`（默认 `deploy`）/ `--skip-verify` / `--force` / `--dry-run`；
`verify-deploy` → `--ua` / `--timeout` / `--no-assets` / `--no-entry-warn` / `--strict-size`（要求字节完全一致）/ `--deep-link`。

## 六、推送即部署（可选，模板在 assets/）

| 平台 | 变量配置位置（**网页端手动**） | 模板 |
| --- | --- | --- |
| Gitee | 项目页「流水线」→ 开通 Gitee Go（提示建默认流水线时选「不创建」）→ 流水线 → 通用变量 → 添加 `RTH_API_KEY`（类型：文本） | `assets/gitee-go.deploy.yml` |
| GitHub | Settings → Secrets and variables → Actions → New repository secret，Name = `RTH_API_KEY` | `assets/github-actions.deploy.yml` |
| GitLab | Settings → CI/CD → 变量 → 添加 `RTH_API_KEY`（建议 Masked / Protected） | `assets/gitlab-ci.deploy.yml` |

> 三套模板**按各平台官方语法书写，未在真实 CI 上运行过**；Gitee Go 的流水线语法官网文档未给出，
> 模板内已标注「需按 Gitee Go 文档校准」，落地前请先用一条测试提交验证。

## 七、本次实践案例（脱敏，供参考取值）

- 项目形态：pnpm monorepo，仓库根执行；Web 应用 `apps/totp-manager-web`（Vite + Vue3 + TS），产物 `apps/totp-manager-web/dist`，`vite.config.ts` 未设 `base`（默认 `/`，适配根域部署）。
- 站点：某免费域名下的子域名站点 → `--site <子域名>`。
- 落地脚本：`"deploy": "deno -Ar https://host.retiehe.com/cli deploy --site <子域名> --build build:web --outdir apps/totp-manager-web/dist"`（`build:web` = 根的聚合构建脚本）。
- 实测结果：部署 exitCode=0、约 237s；线上首页引用的 6 个哈希资源与本地 `index.html` 完全一致；
  CSS 与懒加载 chunk 字节数逐字节相同，而入口与两个大 chunk 被注入（尾部逐字一致，属预期）；
  真浏览器校验能正常渲染并跑通业务；单页应用深链可直接访问（该托管已支持回退到 `index.html`）。
- 复现校验：`node scripts/verify-deploy.mjs --url https://<子域名>.rth1.xyz/ --dist apps/totp-manager-web/dist --deep-link /settings` → 10/10 通过。
- 环境：Windows + PowerShell、Deno 2.8.3、Node 24、pnpm 10。

## 八、维护约定

- 只固化「平台 + CLI + 坑」，**不写入具体业务项目的构建细节**（那些属于项目自己的 README）。
- 平台行为变化（如注入策略、403 策略、CLI 参数）优先更新 `references/troubleshooting.md` 与 `references/cli-reference.md`，并记 `CHANGELOG.md`。
- 任何地方都**不写入真实密钥**；示例一律用 `<YOUR_RTH_API_KEY>` / `<site>` / `<outdir>` 占位。
