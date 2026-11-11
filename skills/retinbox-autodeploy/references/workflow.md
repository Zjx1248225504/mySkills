# 端到端流程：把 Web 项目接入热铁盒网页托管

目标：一条命令部署构建产物，且「配置怎么来、参数为什么这么填、什么时候该用向导」都有依据。

---

## 0. 前置条件检查

```bash
deno --version                                                  # 必须 ≥ 2.8（缺失则去 deno.com 安装）
node --version                                                  # 仅本技能的辅助脚本需要 Node 18+
git check-ignore -v .env 2>/dev/null || echo "未忽略 .env"        # 密钥文件必须被忽略
```

密钥准备：热铁盒管理页 → 右上角菜单 → **API 密钥** → **新密钥**（**只显示一次**，立即保存）。

## 1. 判定执行目录（决定 `--build` / `--outdir` 取值）

| 项目形态 | 执行目录 | `--build` | `--outdir` |
| --- | --- | --- | --- |
| 单包前端项目（根就是应用） | 仓库根 | `build`（根 `package.json` 的 scripts 键名） | `dist` |
| monorepo（应用在子目录） | **仓库根**（推荐） | 根的聚合脚本名，如 `build:web`（= `pnpm --filter @app/web build`） | 相对仓库根，如 `apps/web/dist` |
| monorepo | 应用子目录 | `build` | `dist` |
| 纯静态站点（无需构建） | 仓库根 | 省略 `--build` | 站点文件夹路径；上传根下全部文件用 `.` |

两个硬约束（来自官方文档）：

- `--outdir` **必须相对路径**（以 `/` 开头会被拒绝）；自动部署时**相对仓库根**。
- 若给出 `--build`，CLI 会**先装依赖再构建**，**构建失败即取消部署** → 部署脚本里**不要再串一次构建**。

> 关于「仓库根 vs 子目录」：选仓库根的理由是 **CI 配置**（Gitee Go 的流水线、GitHub Actions 的 workflow 都只在仓库根被识别）。
> 若本轮只做本地一键部署，子目录方案也能跑，但将来加推送部署时要挪。

## 2. 落地配置（推荐用脚本，幂等）

```bash
node <skill-dir>/scripts/setup-deploy.mjs \
  --site <site> \
  --outdir <相对仓库根的产物目录> \
  [--build <根的 scripts 键名>] \
  [--script-name deploy] [--dry-run] [--skip-verify] [--force]
```

脚本产物（等价于手工做这四件事）：

1. 仓库根 **`.env`**：`RTH_API_KEY=<密钥>`（**仅在 `.gitignore` 已覆盖 `.env` 时才会写入**）。
2. 仓库根 **`.env.example`**：只有 `RTH_API_KEY=` + 注释（可入库，供他人照抄）。
3. 根 **`package.json`** 新增一个脚本（默认名 `deploy`）：
   `"deploy": "deno -Ar https://host.retiehe.com/cli deploy --site <site> --build <build> --outdir <outdir>"`
4. 打印下一步与注意事项。

手工等价做法（不想用脚本时）：

```bash
# 1) .env（确认 .gitignore 已含 .env！）
printf 'RTH_API_KEY=%s\n' '<YOUR_RTH_API_KEY>' > .env

# 2) 加脚本（用任意编辑器写进 package.json 的 scripts）
#    "deploy": "deno -Ar https://host.retiehe.com/cli deploy --site <site> --build <build> --outdir <outdir>"
```

## 3. 首次部署

```bash
pnpm run deploy     # 或 npm run deploy —— 绝不要 pnpm deploy（pnpm 内建同名命令）
```

预期输出见 `cli-reference.md` 第 4 节（`Skipped` / `Uploading` / `All files uploaded.` / `Cleaning remote files…` / `Done.`）。
首次耗时可达数分钟（装依赖 + 构建是大头）。

## 4. 上线校验

```bash
node <skill-dir>/scripts/verify-deploy.mjs --url https://<site>/ --dist <产物目录> [--deep-link /settings] [--no-entry-warn]
```

校验内容与判定标准见脚本 `--help`。**分工边界**：

| 校验层次 | 用什么 | 说明 |
| --- | --- | --- |
| 产物是否真的上去了（资源清单 / 字节数） | 本技能的 `verify-deploy.mjs` | 零依赖 HTTP，可放进 CI |
| 页面是否真的能跑（渲染、交互、业务逻辑） | `webapp-testing` 技能（Playwright） | 需要真浏览器；注意无头 UA / HTTP2 两个坑 |

> 站点含**子目录页面**（`entries/`、`docs/`、`tags/` 等）时，首页通过不代表没事：托管方改写资源时对 `../` 解析有缺陷，
> 子页面会丢 CSS / JS。抽查一张子页面的资源请求（`troubleshooting.md` 第 10 条）。

## 5. 推送即部署（可选）

需要**两件事**都做完：

1. **网页端加变量**（见 `official-docs.md` 第 6 节：Gitee / GitHub / GitLab 的具体位置）。
2. **仓库里加流水线文件**（模板见 `assets/`）：
   - GitHub → `.github/workflows/deploy.yml`
   - GitLab → `.gitlab-ci.yml`
   - Gitee → `.workflow/`（**语法官网未给出，模板已标注待校准**）

流水线要做三件事：装 Deno（≥2.8）→ 装项目依赖 → 跑同一条 `deploy` 命令（密钥从平台变量读）。

> 注意：CI 里**不要**依赖本地 `.env`（它不在仓库里）；用平台注入的环境变量 `RTH_API_KEY` 即可，
> CLI 读环境变量的优先级高于 `.env`。

## 6. 密钥轮换与撤销

1. 管理页生成新密钥 → 更新本地 `.env`（或 CI 变量）→ 重新部署一次验证通过。
2. 到管理页**删除旧密钥**（密钥只在生成时显示一次，无法查看，只能重发）。
3. 只改了本地 `.env` 而 CI 还是旧值时，推送部署会失败 —— 两处都要更新。

## 7. 多站点 / 多环境

- 同一仓库要部署多个站点：加多个脚本（`deploy`、`deploy:docs`），各自带不同 `--site` / `--outdir`。
- 想区分「预览 / 生产」：热铁盒侧建两个站点（例如 `app-dev` / `app`），分别给一条脚本，用参数或环境变量选择。
  注意**没有**「按分支临时预览环境」这种能力，别照搬 Vercel 的预览部署预期。

## 8. 落地检查清单

- [ ] `deno --version` ≥ 2.8
- [ ] `.env` 已存在且被 `.gitignore` 覆盖；`git status` 里看不到 `.env`
- [ ] `site list` 能列出目标站点（说明密钥 + `--site` 都对）
- [ ] `pnpm run deploy` 退出码 0，输出含 `All files uploaded.` 与 `Done.`
- [ ] `verify-deploy.mjs` 通过（入口 chunk 的体积告警属预期）
- [ ] 站点含子目录页面时：子页面（如 `entries/x.html`）的 CSS / JS 无 404 —— 资源引用为 `/assets/…` 或 `…/<site>/assets/…`
- [ ] 真浏览器打开站点，能渲染并跑通一个业务动作（交给 `webapp-testing`）
- [ ] 若启用推送部署：平台变量已加 + 流水线已提交 + 用一次真实提交验证过
