# Changelog

## 1.0.2

### 变更

- 新增排障条目「子目录页面的 CSS / JS 404（跨目录相对路径被改写丢段）」（`references/troubleshooting.md` 第 10 条）：
  托管方改写 `<link>` / `<script>` 时对 `../` 解析有缺陷，会把 `assets/` 段吞掉
  （`../assets/site.<hash>.css` → `…/<site>/site.<hash>.css` → 404）。
- `SKILL.md`：必记的坑由五个扩到六个，排障入口由「三类现象」改为「四类现象」，`description` 补「子目录资源 404」。
- `references/workflow.md`：§4 上线校验补子页面抽查说明，§8 落地检查清单补对应检查项。

### 原因

- 真实案例：静态站（根 `index.html` + 子目录 `entries/`、`tags/`）部署后**首页完全正常，子页面丢样式、主题脚本 404**。
  根因不在构建产物，而在托管方的资源改写规则 —— 这类现象极易被误判成「缓存 / 产物不对 / 部署没成功」。
- 只有存在子目录页面的站点才会踩，且与「JS 被注入」是两套完全不同的机制，不写清楚会反复排查。

### 规避口径（已写进文档）

- **部署副本**里把资源引用改成站点根绝对路径 `/assets/…`：托管方继续改写 → `…/<site>/assets/…`（200）；
  不改写 → 回源 `/assets/…`（200）。
- 构建产物保持相对路径（`file://` 双击、子路径托管都要用），只在中转目录改。
- 只改 `href` / `src` 里的 `assets/`，站内导航（`../index.html` 等）不动；改完兜底断言副本里不残留 `../assets/`。

## 1.0.1

### 变更

- **收窄触发条件**：只有「用户手动调用本 skill」或「用户明确提到热铁盒 / Retinbox / 热铁盒自动部署」时才触发；
  从 `description` 里移除了会造成误触发的泛化关键词（部署上线、静态站点托管、站点上线、推送即部署、
  部署后 403 或资源不一致 等），并在 `SKILL.md` 的「什么时候用」里显式列出**不该触发的情形**与原因。

### 原因

- 原描述堆了过多泛化触发词，任何涉及「部署 / 上线 / 静态托管」的话题都会被加载成噪声。
- 本 skill 的知识全部绑定热铁盒一家平台（CLI 参数、注入行为、403 策略），
  套用到别的托管上会给出错误结论 —— 宁可少触发，由用户点名或用斜杠命令唤起。

## 1.0.0

首个版本。知识来源：一次真实接入（pnpm monorepo 的 Vite + Vue3 应用部署到热铁盒免费域名站点）
+ 官网「自动部署」文档 + 对 CLI 的只读探测与实测。

### 能力

- `SKILL.md`：触发条件、两条判定（部署范围 / 执行目录）、五步流程、五个必记的坑、脚本速查、CI 模板入口、实践案例口径。
- `references/official-docs.md`：官网文档要点（Deno ≥ 2.8、`RTH_API_KEY`、`.env` 不可提交、三条命令、
  `--site` / `--build` / `--outdir` 取值口径、向导交互序列、三平台变量配置位置）。
- `references/cli-reference.md`：CLI 顶层与子命令帮助**实测原文**（`deploy` 支持全非交互、`init` 无参数、
  `site list` 语义）、上传输出语义（`Skipped` / `Uploading` / `Cleaning remote files` / `Done.`）、退出码与耗时量级。
- `references/workflow.md`：端到端流程（前置检查 → 执行目录判定 → 配置落地 → 部署 → 校验 → 推送部署 → 密钥轮换 → 落地清单）。
- `references/troubleshooting.md`：403 反自动化、JS 注入、无头浏览器被拦、`pnpm deploy` 同名坑、
  旧版本/缓存、深链回退、首次部署慢、密钥问题、PowerShell stderr 噪音，以及一组「未验证项」的诚实标注。
- `scripts/setup-deploy.mjs`：幂等接入（参数校验 → Deno 探测 → 密钥解析且不回显 → 忽略规则守卫 →
  可选在线校验站点 → 写 `.env` / `.env.example` → 只增改一个 `package.json` 脚本键 → 打印下一步）。
  支持 `--dry-run` / `--skip-verify` / `--force` / `--script-name` / `--cwd`。
- `scripts/verify-deploy.mjs`：零依赖上线校验（首页引用清单按文件名比对、逐资源状态码与字节数、
  注入文件的尾部一致性判定、可选深链检查），失败非零退出，可放进 CI。
- `assets/`：GitHub Actions / GitLab CI / Gitee Go 三套推送部署模板。

### 实现期发现并固化的现场事实

- **`pnpm deploy` 不可用**：pnpm 内建同名子命令会覆盖同名 script → 统一 `pnpm run deploy`。
- **非浏览器请求 403**：`Server: retinbox` 的反自动化层拦截裸 curl / fetch 默认 UA → 校验脚本默认带浏览器 UA。
- **注入不是「只有入口 chunk」**：实测被首页引用到的较大 JS（入口 + `utils` + `vault`）都会被前置注入
  约 160–225 KB 保护脚本，且路径被改写为 `/cached-<hash>/<site>/assets/…`；CSS 与懒加载 chunk 不受影响。
  → 判定规则改为「线上更大 + **尾部逐字一致** ⇒ 同一份产物」，`--strict-size` 可切回严格比对。
- **无头浏览器默认被拦**：需真实 UA + `--disable-http2`（Playwright 另加 `--disable-blink-features=AutomationControlled`）。
- **`--build` / `--outdir` 相对「执行目录」**：monorepo 在仓库根执行时用根的聚合脚本名与相对根的产物路径；
  且部署脚本内**不要**再串一次构建（CLI 已代劳，失败即取消部署）。
- **换行风格**：Windows 仓库里 `.env` 常为 CRLF，脚本写回时保留原风格，否则幂等性失效（实现期踩到并修正）。

### 未验证项（明确标注，勿当结论）

- GitHub Actions / GitLab CI 两套模板**未在真实 CI 运行过**。
- Gitee Go 的流水线 YAML 语法官网未给出，`assets/gitee-go.deploy.yml` 为骨架 + 待校准说明。
