# 发布部署 SKILL（deploy）

> 面向本地 AI Agent。按本文档执行「静态站构建 → 资源优化 → 推送远程」的完整发布流程。
> 产物链路固定为：`vault/` → `.folio/site/`（export）→ `.folio/tmp/deploy-site/`（optimize）→ 线上站点（deploy）。

## 触发条件

用户出现以下意图时使用本 SKILL：

- 「发布 / 部署 / 上线 / 推到线上 / 推送静态资源」；
- 「更新网站」「把新内容发布到热铁盒」；
- 条目增删改后，需要让线上站点与 `vault/` 同步；
- 需要重新生成 `.folio/tmp/deploy-site/` 部署副本或单独校验资源体积。

## 输入

| 输入 | 是否必需 | 说明 |
|------|---------|------|
| 部署模式 | 可选 | 小批量增量用 `pnpm run deploy`（默认）；一次变更上百页面用 `pnpm run deploy:long` |
| 构建范围 | 可选 | 默认增量；怀疑状态损坏时用 `export --full` |
| 站点名 | 可选 | 默认 `zsk.webmeng.top`，写在 `package.json` 的 deploy 脚本中；改站点需改脚本 |
| 跳过构建 | 可选 | 刚导出过、只想重新推送时可跳过步骤 2，但**不得跳过**步骤 3 的产物校验 |

## 前置事实（务必先确认）

- **export 默认输出 `.folio/site/`**（不是项目根的 `site/`）；以 `src/commands/export.ts` 为准，`export.md` 中旧的 `site/` 说法已过时。
- **optimize 只写副本**：`scripts/optimize-site-assets.mjs` 只写 `.folio/tmp/deploy-site/`，不修改 `.folio/site/` 与 `vault/`；幂等，并会删除副本中已不在 `site/` 的陈旧文件（避免旧图被反复上传）。
- **`pnpm run deploy` 内部已包含 optimize**：`node scripts/optimize-site-assets.mjs && deno ... deploy`。单独执行 optimize 仅用于门禁与体积预览。
- **必须写 `pnpm run deploy`**：pnpm 10 内置同名 `deploy` 命令，直接 `pnpm deploy` 会报 `ERR_PNPM_CANNOT_DEPLOY`。
- **前置**：`dist/index.js` 已构建、本机有 `deno`（或设置 `DENO_BIN`）、已登录热铁盒账号；无登录态时 CLI 会失败。
- **单文件上限约 4MB**：超过会被托管方拒绝；optimize 会把超限图片压缩（GIF 转动态 WebP，但保留 `.gif` 扩展名，HTML 无需改写）。
- **资源引用改写**：optimize 把 `assets/…` 与 `../assets/…` 统一改成站点根绝对路径 `/assets/…`，规避热铁盒 `../` 解析缺陷；直接上传 `.folio/site/` 会导致 `entries/`、`tags/` 页面丢样式。
- **大批量用 `deploy:long`**：它下载官方 bundle 并把 CLI 最终提交超时从 10 秒延长到 120 秒，避免上百页面同时变更时被 `AbortError` 中断。

## 执行步骤

1. **前置检查**（只读）：

   ```bash
   node dist/index.js status --json
   deno --version
   ```

   - `dist/index.js` 不存在 → 先 `pnpm build`；
   - `indexMissing: true` → 先 `node dist/index.js init` 或 `rebuild`；
   - `orphanFiles > 0` 或 `staleEntries > 0` → 先 `node dist/index.js maintain`；
   - `deno` 不可用 → 安装 Deno 2.8+ 或设置 `DENO_BIN`，**不要**改用其他方式上传；
   - 未登录热铁盒 → 提示用户先在本机完成登录（CLI 复用已保存凭据），不要伪造成功。

2. **构建静态站**：

   ```bash
   node dist/index.js export --json
   ```

   - 读报告字段：`entries` / `written` / `aggregates` / `warnings` / `pruned`；
   - `written = 0` 且 `aggregates = []` → 站点已最新；若只是重新部署可继续，否则可结束；
   - `warnings` 非空 → 逐条汇报，**不要**为了「构建干净」去修改 `vault/`。

3. **生成并校验部署副本**：

   ```bash
   node scripts/optimize-site-assets.mjs
   ```

   - 默认参数：`--src .folio/site --out .folio/tmp/deploy-site --max-mb 4`，可按需覆盖；
   - **退出码非 0 必须停止**：
     - 有图片压不到 4MB → 先人工处理原图或降低质量参数，不要强行部署；
     - `leftoverRefs > 0`（仍有未改写的 `../assets/`）→ 不得继续，否则子目录页面 404；
   - 记录：复制 / 压缩 / 复用 / 清理数量，以及体积 `in → out`。

4. **推送远程**：

   ```bash
   pnpm run deploy        # 小批量增量：optimize + deno CLI 部署到 zsk.webmeng.top
   # 或
   pnpm run deploy:long   # 大批量：延长提交超时后部署
   ```

   - 该命令会再次执行 optimize（幂等，可忽略重复）；
   - 部署退出码 `0` 才算成功；非 0 按 stderr（登录态 / 超时 / 网络）定位，不要盲目重试。

5. **验证**：
   - 部署命令退出码为 `0`；
   - 可选：`curl -I https://zsk.webmeng.top/` 期望 `200`（网络受限时跳过并说明未验证）；
   - 确认 `.folio/tmp/deploy-site/` 文件数与体积合理，无陈旧残留。

6. **汇报**：条目数、写入/清理页数、图片压缩与清理数、部署站点、耗时、失败项。

## 输出

- 终端摘要：`条目 N（写入 x / 清理 y）`、`副本：压缩 a / 清理 b / 体积 in→out`、`已部署 → zsk.webmeng.top`、耗时；
- 退出码：`0` 成功、`1` 任一环节失败（构建 / 优化 / 部署）；
- 产物：`.folio/site/`（导出源）、`.folio/tmp/deploy-site/`（部署副本，资源引用已改为 `/assets/` 绝对路径）。

## 安全约束

- **推送远程需明确指令**：仅在用户要求发布/部署时执行；不要在日常构建后擅自部署到线上。
- **只写派生目录**：仅写 `.folio/site/` 与 `.folio/tmp/deploy-site/`；不修改 `vault/`、`.folio/index/`，不删除 `.folio/site/`。
- **门禁不可绕过**：optimize 退出码非 0（图片超限 / 引用未改写）时停止，不得跳过校验或手工拼接产物强行部署。
- **不伪造成功**：deno 缺失、未登录、网络失败如实报告，不得用其他上传方式绕过或谎报已上线。
- **大批量用 `deploy:long`**：上百页面同时变更时用延长超时的脚本，避免 `AbortError` 中断。
- **清理范围受限**：副本清理只发生在 `.folio/tmp/deploy-site/`；不删除 `vault/`、`.folio/site/` 或 Git 内容。
- **失败先读错误**：部署失败不要盲目重试，先按 stderr 区分登录态、超时与网络问题，再决定是否重试。
