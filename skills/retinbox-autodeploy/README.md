# retinbox-autodeploy

把 Web 项目的构建产物接入**热铁盒网页托管（Retinbox Web Hosting）自动部署**的复用技能。

解决的问题：接入这件事第一次做要翻官网、试命令、踩几个不明所以的坑（403、体积对不上、`pnpm deploy` 跑错东西、
子目录页面 CSS/JS 404），第二次做还得重来一遍。这个技能把这些知识固化进 `SKILL.md` + `references/`，
并把「配置落地」和「上线校验」做成两个零依赖脚本，**下次只需一句话**。

## 触发方式（刻意收窄）

**只在两种情况下加载**：① 用户手动调用（斜杠命令）；② 用户明确点到平台名 ——
「热铁盒」「Retinbox（网页托管）」「热铁盒自动部署」「部署到热铁盒」，或用 `RTH_API_KEY` /
`host.retiehe.com/cli` 这类等价标识。

泛化的「部署一下 / 上线 / 静态托管 / 推送即部署 / 排查 404 与资源不一致」**不是**触发信号：
本 skill 的知识全部绑定热铁盒这一家平台（CLI 参数、资源注入行为、403 策略），
套到别的托管上会给出错误结论 —— 宁可少触发。判定细则与「不该触发的情形」见 `SKILL.md` 第一节。

## 安装

技能的源目录是 `my-skills/skills/retinbox-autodeploy`（进 git）。要让 CodeBuddy 能加载它，复制到技能目录即可：

```powershell
# 用户级（所有项目可用）
Copy-Item -Recurse -Force "F:\Develop\www\myTools\my-skills\skills\retinbox-autodeploy" "$env:USERPROFILE\.codebuddy\skills\"
```

> 本技能**没有**自动安装到 `~/.codebuddy/skills/`（避免两份副本漂移）；安装与同步由使用者决定。

## 目录

```
retinbox-autodeploy/
├── SKILL.md                          # 触发条件 / 决策分支 / 五步流程 / 六个坑 / 脚本用法
├── references/
│   ├── official-docs.md              # 官网「自动部署」文档要点（命令、参数、向导、CI 变量位置）
│   ├── cli-reference.md              # CLI 实测帮助输出、非交互能力、输出语义、退出码与耗时
│   ├── workflow.md                   # 端到端流程（单包 / monorepo / 向导回退 / CI / 密钥轮换）
│   └── troubleshooting.md            # 403、注入、headless、pnpm deploy、子目录资源 404、深链回退 等排障清单
├── scripts/
│   ├── setup-deploy.mjs              # 幂等接入：探测 → 密钥 → 忽略守卫 → 写 .env / 注入 deploy 脚本
│   └── verify-deploy.mjs             # 上线校验：线上 vs 本地产物比对（零依赖，可进 CI）
└── assets/
    ├── github-actions.deploy.yml     # GitHub Actions 推送部署模板（未在真实 CI 实测）
    ├── gitlab-ci.deploy.yml          # GitLab CI 推送部署模板（未在真实 CI 实测）
    └── gitee-go.deploy.yml           # Gitee Go 骨架 + 待校准说明
```

## 脚本速查

```bash
# 1) 接入（幂等；--dry-run 只看计划不改文件）
node scripts/setup-deploy.mjs --site my-site --outdir dist --build build
#    monorepo：在仓库根执行，产物在子应用里
node scripts/setup-deploy.mjs --site my-site --outdir apps/web/dist --build build:web

# 2) 部署（大写注意：pnpm run deploy，不是 pnpm deploy）
pnpm run deploy

# 3) 上线校验
node scripts/verify-deploy.mjs --url https://my-site.rth1.xyz/ --dist dist --deep-link /settings
```

前提：**Deno ≥ 2.8**（部署 CLI 的运行环境）、**Node 18+**（脚本自身，零依赖）、
目标目录的 `.env` **已被 git 忽略**（`setup-deploy` 会检查，不满足就拒绝写入密钥）。

## 三条设计红线

1. **密钥永不回显**：脚本只报「来源 + 长度」，不打印密钥；技能文档里不出现任何真实密钥。
2. **忽略规则守卫优先于可用性**：`.env` 没被 git 忽略时**拒绝写入**，而不是「先写了再说」。
3. **不谎称已验证**：三套 CI 模板都标注了实测状态；平台行为变化时先更新 `references/troubleshooting.md`。

## 版本

见 `CHANGELOG.md`。
