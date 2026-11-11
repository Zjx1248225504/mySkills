# 排障清单（热铁盒网页托管自动部署）

按「现象 → 判定 → 规避」组织。每条都来自实测，不是推测；推测项会显式标注「未验证」。

---

## 1. 用 curl / wget 请求站点得到 **403 Request Blocked**

**现象**：命令行请求返回 `HTTP/1.1 403 Forbidden` + `Server: retinbox`，正文是一段 HTML，可见文本类似：

> Request Blocked … If you are using a VPN, please turn it off. Alternatively, you can complete this captcha …
> Possible causes: You are using a VPN, proxy, or cloud server；Your request was not initiated by a browser；
> A browser extension you modified your request；…

**判定**：这是托管方 CDN 的**反自动化拦截**，**不是**部署失败、也不是站点坏了。
裸 `curl` 的默认 UA（`curl/8.x`）会被判定为「不是浏览器发起的请求」。

**规避**：带浏览器请求头重试，通常立刻 200：

```bash
curl -sS -o /dev/null -w "%{http_code}\n" \
  -A "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36" \
  -H "Accept: text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8" \
  -H "Accept-Language: zh-CN,zh;q=0.9" \
  "https://<site>/"
```

→ 本技能的 `verify-deploy.mjs` 已默认带这套请求头，不必手写。

**注意**：若同一台机器上**真实浏览器**打开也 403，那是 IP 层面被拦（VPN / 代理 / 云服务器 IP / 出口 IP 被滥用），
只能换网络或按页面提示过验证码，与部署无关。

## 2. 线上部分 JS 比本地大很多（数十到两百多 KB）——**属预期**

**现象**：线上某个 `assets/*.js` 明显大于本地同名文件（实测 `index-*.js` +214 KB、`utils-*.js` +224 KB、`vault-*.js` +161 KB）。

**判定**：托管方会在**部分 JS 前面注入一段混淆保护脚本**（形如 `const _0x273c4d=_0x1f68;(function(…){…})(…)`），
并把它服务的路径改写成 `/cached-<hash>/<site>/assets/…`（`index.html` 里的引用同步被改写）。

实测口径（同一站点、同一份产物）：

| 资源 | 是否被注入 | 证据 |
| --- | --- | --- |
| `index-*.js`（入口）、`utils-*.js`、`vault-*.js` | ✅ 被注入 | 线上比本地大 160–225 KB，**去空白后的尾部 300 字符与本地逐字一致** |
| `button-*.js`、`rolldown-runtime-*.js`、`index-*.css` | ❌ 未注入 | 线上字节数 = 本地字节数 |
| `HomeView-*.js`、`jsQR-*.js`（按需加载） | ❌ 未注入 | 线上字节数 = 本地字节数 |

> 结论要按**证据**而不是「哪个文件是入口」来下：被注入的是「首页引用到的、较大的 JS」这一集合，
> 而平台策略可能变化 —— 因此判定规则应为「**线上更大 + 尾部一致 ⇒ 同一份产物**」，
> 别写死成「只有入口 chunk 会被注入」。

**规避**：

- `verify-deploy.mjs` 默认按上面的规则判定（尾部一致即视为等价），`--strict-size` 可切换为要求字节完全一致；
- 手工比对时，优先用 **`index.html` 的哈希文件名集合** 判断「是不是这份产物」，再对 CSS 与懒加载 chunk 比字节数。

## 3. 无头浏览器打不开站点：`net::ERR_HTTP2_PROTOCOL_ERROR`

**现象**：Playwright / Puppeteer headless 直接 `goto` 报 HTTP/2 协议错误。

**判定**：默认无头 UA 含 `HeadlessChrome`，加上 HTTP/2 与该保护层的交互，握手被打断。

**规避**（Playwright 示例）：

```python
context = browser.new_context(
    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
               "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36",
    locale="zh-CN",
)
browser = p.chromium.launch(headless=True,
    args=["--disable-http2", "--disable-blink-features=AutomationControlled"])
```

改完后可正常加载并跑通业务（实测：能新增条目并算出 6 位验证码）。
若仍被拦，检查是否触发了验证码（页面正文含 `Request Blocked`）。

## 4. `pnpm deploy` 跑出来的不是部署脚本

**现象**：`pnpm deploy` 报出与 pnpm workspace 部署相关的参数错误或行为，跟部署无关。

**判定**：pnpm **自带** `deploy` 内建子命令（把 workspace 包部署到目标目录），
它会优先于同名 script 执行。

**规避**：本地与 CI 统一写 **`pnpm run deploy`**（`npm run deploy` 同样安全）。
若团队坚持要用 `pnpm deploy` 这种短写，就把脚本改名为 `deploy:site` 之类避开内建名。

## 5. 部署成功但页面还是旧版本 / 资源 404

**判定顺序**：

1. **远端清理**：`deploy` 结束时若有 `Deleting: …`，说明清理了远端多余文件 —— 若被删的是你（或控制台）配置的回退页（如 `404.html`），
   深链或错误页行为会变，需要重新配置。
2. **边缘缓存**：加时间戳绕过缓存再看：`https://<site>/?v=<timestamp>`。
   若带参数是新版、不带是旧版，就是缓存问题；等待回源或换路径验证。
3. **看哈希是否真的换了**：`index.html` 里引用的 `assets/index-<hash>.js` 是否与本地 `dist/index.html` 一致；
   不一致说明部署的不是这份产物（构建产物被覆盖 / 上传的是别的目录）。
4. **`--outdir` 指错**：指向了空的或旧目录（例如构建输出在 `apps/web/dist` 却写了 `dist`）。

## 6. 单页应用（history 路由）深链直接访问 404

**判定**：应用用 history 模式（`createWebHistory`），深链需要**托管侧回退到 `index.html`**。
实测该项目所在托管**已支持回退**（`GET /settings` 返回应用外壳，200）。

**规避**：

- 若你的站点深链 404：先确认部署确实成功且首页正常，再检查托管控制台是否有「回退到 index.html / 404 页」设置项。
- **不要**为了让深链可用就把应用改成 hash 模式 —— 那是产品行为变更（URL 形态、分享链接全变），
  应作为独立需求评估。

## 7. 首次部署很慢（几分钟）

**判定**：`--build` 会触发「装依赖 + 构建」，这一步是耗时的主体（实测 monorepo 前端项目全量约 237s），
上传本身很快（且按差异跳过未变文件）。

**规避**：本地已构建好时也难以完全跳过（CLI 会再跑一次构建以保证产物新鲜）。
把构建缓存放进 CI 缓存（GitHub Actions `actions/setup-node` 的 cache、GitLab `cache:`）能显著改善 CI 时长。

## 8. 密钥相关

| 现象 | 判定与规避 |
| --- | --- |
| 提示未授权 / 取站点列表失败 | `RTH_API_KEY` 未设置、已失效或被删除；优先级是 `--key` > 环境变量 > **当前目录** `.env`（换目录执行会读不到） |
| CI 上失败、本地正常 | CI 里没有 `.env`（它被 gitignore 了）→ 必须在平台侧配置同名环境变量 |
| 担心密钥泄漏 | 生成后只在管理页显示一次；泄漏只能**删除旧密钥并新建**；本地只放 `.env` 且确认 `git check-ignore .env` 命中 |
| `.env` 被误提交 | 立刻在平台删旧密钥、把 `.env` 从版本历史中清除（`git rm --cached` 只能救未来，历史里的仍要视为已泄漏） |

## 9. 命令执行环境的两个小坑

1. **`deno -Ar …` 不是只读命令**：它会下载并执行远程脚本（输出里两行 `Download …` 属正常）。
   在受控环境执行前应说明并取得同意。
2. **PowerShell 下 NativeCommandError 噪音**：`deno` 把进度写到 stderr，`2>&1` 后会被 PowerShell 包装成
   `NativeCommandError` 红字；只要 `exitCode=0` 就不是失败，可用 `2>$null` 或在调用后显式检查 `$LASTEXITCODE`。

## 10. 子目录页面的 CSS / JS 404（跨目录相对路径被改写丢段）

**现象**：站点首页正常，但 `entries/`、`tags/` 这类**子目录下的页面**丢样式、主题脚本不生效；DevTools 里资源请求 404，
URL 形如 `https://cdn.rthe.cn/uncached-<ts>/<site>/site.<hash>.css` —— 注意路径里**没有 `assets/` 段**。

**判定**：托管方会把页面内的本地 `<link>` / `<script>` 引用改写到自家 CDN，但对**跨目录相对路径**（`../`）解析有缺陷，
会把 `assets/` 段一并吞掉。同一次部署的实测对照：

| 页面 | 本地 HTML 引用 | 线上改写结果 | 结果 |
| --- | --- | --- | --- |
| 根页面（`index.html`） | `assets/site.<hash>.css` | `cdn.rthe.cn/cached-<hash>/<site>/assets/site.<hash>.css` | 200 ✅ |
| 子目录页面（`entries/x.html`） | `../assets/site.<hash>.css` | `cdn.rthe.cn/uncached-<ts>/<site>/site.<hash>.css`（丢 `assets/`） | 404 ❌ |

补充判定线索：被正确改写的资源走 `cached-<hash>` 前缀，解析失败的回退成 `uncached-<时间戳>`（每次请求都变）——
看到 `uncached-` + 路径少了目录段，基本就是这个坑。

**规避**：**部署副本**里把资源引用统一改成**站点根绝对路径** `/assets/…`，两种改写结果都能命中：

```js
// 逐页 HTML 改写（只动部署副本，不动构建产物）
html.replace(/((?:href|src)=["'])(?:\.\.\/)+assets\//g, '$1/assets/')
    .replace(/((?:href|src)=["'])assets\//g, '$1/assets/');
```

- 托管方继续改写 → `…/<site>/assets/…`（200，实测）；
- 托管方不改写 → 浏览器回源 `/assets/…`（200，实测）。

要点：

- **只在部署用的中转目录里改**（如 `.tmp/deploy-site`），构建产物保持相对路径 —— 否则 `file://` 双击打开会指向磁盘根、
  部署到子路径也会失效。
- 只改写 `href` / `src` 里的 `assets/`，**站内导航**（`../index.html`、`../tags/…`）不要动，浏览器本就能正确解析。
- 改写后做一次兜底断言：副本里不应残留 `../assets/`，残留即报错退出。
- 校验方式：抓一张子目录页面 HTML，确认资源是 `/assets/…` 或 `…/<site>/assets/…`，再 `curl -I` 该 URL 得 200。

## 11. 未验证项（不要当成结论）

- Gitee Go 流水线文件的**确切语法与触发配置**：官网只给了「在哪里配变量」，模板 `assets/gitee-go.deploy.yml` 为骨架，落地前需按 Gitee Go 文档校准并跑一次真实提交。
- GitHub / GitLab 两套模板的**实际运行**：按官方语法书写，但在本技能编写时**未在真实 CI 上执行过**。
- 托管方的注入策略与 403 策略**可能随时调整**：升级/失效时优先更新本文件与 `verify-deploy.mjs` 的判定。
