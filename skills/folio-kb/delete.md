# 删除与回收站 SKILL（delete）

> 面向本地 AI Agent。删除分两级：**移入回收站**（可恢复，不碰对象存储）与**彻底删除**（删除本地批次，并清理对象存储中不再被其他条目引用的图片）。行为与 `apps/admin-web` 的回收站实现一致；所有写操作走管理端 API，不手工搬 `vault/` 文件，不直写 SQLite。

## 触发条件

用户出现以下意图时使用本 SKILL：

- 「删除 / 移除 / 不要了 / 清理掉」某篇或某批条目；
- 「彻底删除 / 永久删除 / 连图片一起删 / 清空回收站」；
- 「恢复 / 找回刚才删掉的那篇」；
- 删除后需要同步清理 rustfs 等 S3 存储桶里的图片。

## 前置事实（先读，避免误删）

- **先软删除，再彻底删除**：软删除把条目移到 `.folio/index/trash/<trashId>/<原相对路径>` 并写 `manifest.json`，随后由管理端调用 `folio maintain` 清索引；彻底删除才移除批次目录。
- **软删除后即从检索消失**：索引已清，`search` 不再命中；重新 `export` 后站点也不再包含（默认 prune）。恢复时 API 会逐条 `ingest` 重新入库。
- **软删除不动对象存储**：图片仍在桶里，引用仍在 `.folio/index/media.db` 台账。只有彻底删除会调用 `folio media purge`。
- **清理范围有限**：`media purge` 只删除「仅被本条目引用」的 S3 对象；仍被其他条目引用的对象保留（`skippedShared`）。只处理 `type: "s3"` 的提供方（RustFS / MinIO / AWS S3），`qiniu` 会跳过（`skippedUnsupported`），`local` 没有桶台账（本地 `assets/` 只能随整目录删除清理）。
- **失败不阻断本地删除**：远端清理失败、凭据缺失、CLI 未构建时，本地批次仍会被删除；但必须在汇报里说明「远端未清理」，不能宣称已清桶。
- **台账可缺失**：`media.db` 是派生数据，缺失时 `ledgerMissing: true` 并跳过远端清理，不要创建空库。
- **时间窗**：彻底删除用 `manifest.createdAt` 作为 `--before`，避免原路径被新条目复用时误删新引用。

## 输入

| 输入 | 是否必需 | 说明 |
|------|---------|------|
| 目标条目 | 必需 | `vault/` 相对的 `.md` 路径，或可唯一定位的关键词 / 标题 |
| 删除级别 | 可选 | 默认软删除；用户明确说「彻底 / 永久 / 连图片一起清」才进入永久删除 |
| 是否整目录 | 可选 | 目录型条目传 `removeDir=true`（管理端 UI 默认勾选）；用户要求保留图片时传 `false` |
| 批量范围 | 可选 | 单次最多 200 条；每条独立生成 `trashId` |
| 用户确认 | 必需 | 删除前复述标题、路径、级别与影响 |

## 执行步骤

> 示例用 Windows 的 `curl.exe`；Linux/macOS 换成 `curl`。多行命令按 bash 续行书写，PowerShell 可写成一行或用反引号续行。

### 0. 确认管理端与数据根

> 若改过 `KB_HOST` / `KB_PORT`，把下面的 `127.0.0.1:8787` 换成实际地址。

```bash
curl.exe -sS http://127.0.0.1:8787/api/health
curl.exe -sS http://127.0.0.1:8787/api/system
curl.exe -sS http://127.0.0.1:8787/api/auth/state
```

- `/api/health` 不通：按 `SKILL.md` 3.8 启动管理端（`pnpm admin:pm2:start`，或 `pnpm admin:prod`）；仍不通就停止并告知用户。**不要**改用 `rm` 直接删 `vault/`。
- `/api/system` 的 `root` 必须是当前项目根；不一致说明管理端指向了别的 vault，停止操作。
- `/api/auth/state` 的 `enabled: true` 时先登录，后续命令补 `-b .folio/tmp/admin.cookie`：

  ```bash
  curl.exe -sS -c .folio/tmp/admin.cookie \
    -H "content-type: application/json" \
    -d "{\"token\":\"$KB_ADMIN_TOKEN\"}" \
    http://127.0.0.1:8787/api/auth/login
  ```

  口令由用户提供，不写入文档/日志，不打印 cookie（PowerShell 读取环境变量用 `$env:KB_ADMIN_TOKEN`）。
- 删除前先探测批量路由是否已加载（空请求，不会删除任何东西；启用鉴权时补 `-b .folio/tmp/admin.cookie`）：

  ```bash
  curl.exe -sS -X POST "http://127.0.0.1:8787/api/entries/batch-delete" \
    -H "content-type: application/json" \
    -d '{"paths":[]}'
  ```

  返回 `1001 请选择要删除的条目` 说明路由已加载；返回 `1003 接口不存在` 说明进程是旧版本，先 `pnpm admin:pm2:restart` 再继续。
- 任何删除接口报 `1003 接口不存在`，或 `DELETE /api/trash` 成功但响应没有 `media` 字段，通常是**管理端进程还是旧版本**（pm2 不热重载）：执行 `pnpm admin:pm2:restart` 后重试，不要改走别的删除方式。

### 1. 定位条目

```bash
curl.exe -sS -G "http://127.0.0.1:8787/api/entries" \
  --data-urlencode "keyword=<关键词>" \
  --data-urlencode "page=1" \
  --data-urlencode "size=20"
```

从 `data.items[]` 取 `path`（vault 相对路径）、`title`、`dirMode`。命中多条时列给用户选，不要猜。也可以用 `node dist/index.js search "<词>" --json` 交叉验证。

### 2. 软删除（默认，可恢复）

单条：

```bash
REL='<vault相对路径，含 .md 后缀>'
curl.exe -sS -G -X DELETE "http://127.0.0.1:8787/api/entries" \
  --data-urlencode "path=$REL" \
  --data-urlencode "removeDir=true"
```

- 目录型条目（`vault/<slug>/<slug>.md`）传 `removeDir=true`，整目录（含 `assets/`、`snapshot.html`）一起移入回收站；只传 `false` 时仅移动 Markdown，图片留在 `vault/`，容易变成孤儿。
- `dirPath` 是 Markdown 所在目录；同目录若有多篇条目，`removeDir=true` 会把整个目录一起移入回收站。删除前确认该目录只属于目标条目；否则传 `removeDir=false`（或先拆分目录）。
- 平铺条目（`vault/<name>.md`）没有同级目录，`removeDir` 无影响。
- 返回 `data.trashId` 与 `data.indexCleanup`。`indexCleanup: "failed"` 时手动补一次：

  ```bash
  node dist/index.js maintain --json
  ```

  仍失败则保留回收站、停止后续操作，并如实报告。

批量（`entryDirOf` 非空的条目一律整目录移入，不能按单文件选择；同目录多条目时不要用批量接口删其中一篇）：

```bash
curl.exe -sS -X POST "http://127.0.0.1:8787/api/entries/batch-delete" \
  -H "content-type: application/json" \
  -d '{"paths":["<vault相对路径A>","<vault相对路径B>"]}'
```

读 `data.deleted` / `data.failed` / `data.indexCleanup`：单条失败不回滚其他条目；`failed[]` 带 `path` 与 `message`。批量只执行一次 `maintain`。

### 3. 彻底删除（不可恢复，清理存储桶）

先列出回收站，确认 `trashId`：

```bash
curl.exe -sS http://127.0.0.1:8787/api/trash
```

`data.items[]` 每项含 `trashId`、`path`、`mode`、`sizeBytes`、`deletedAt`（`path` 是 vault 相对路径，不带 `vault/` 前缀）。按 `path` + `deletedAt` 找到目标；有歧义时让用户选，不要猜 `trashId`。

彻底删除前先做一次只读预估（CLI 的 `media purge` 与彻底删除用的是同一份台账）：

```bash
node dist/index.js media purge \
  --entry "vault/<path>/" \
  --before "<deletedAt>" \
  --dry-run --json
```

- 目录型 `path` 末尾加 `/`；单文件不加。
- 读 `objects` / `deleted` / `bytes` / `skippedShared` / `skippedUnsupported` / `skippedMissing` / `warnings`，把「预计删除 N 个对象、保留 M 个共享对象」报给用户确认。
- `ledgerMissing: true` 说明远端清理会被跳过，先告知用户。

执行彻底删除：

```bash
curl.exe -sS --max-time 300 -G -X DELETE "http://127.0.0.1:8787/api/trash" \
  --data-urlencode "trashId=<trashId>"
```

彻底删除会逐个删除桶对象，可能耗时数十秒；不要因等待中断。返回 `data.removed` 与 `data.media`，按下表汇报（HTTP 200 不代表桶已清理）：

| `media` 字段 | 含义 | 汇报口径 |
|---|---|---|
| `executed` | CLI 是否被调用 | `false`：明确说「远端未清理」；`true` 仍需看 `warnings` / `failed` |
| `ledgerMissing` | 媒体台账缺失 | 说明无法定位桶对象 |
| `deleted` / `bytes` | 实际删除的对象数 / 字节数 | 正常结果 |
| `skippedShared` | 仍被其他条目引用而保留 | 保留是正常保护，不是失败 |
| `skippedUnsupported` | 提供方不是 S3 兼容类型 | 说明「该提供方不支持清理」 |
| `failed[]` | 删除失败明细（`provider` / `key` / `reason`） | 逐条列出 key 与原因 |
| `warnings[]` | 告警（CLI 未构建、凭据缺失等） | 原样转述，不省略 |

- 本地批次目录在远端清理尝试后删除；即使 `failed` 非空也会删除（与管理端一致）。失败对象的 key 已返回，需按 key 人工核对/清理；重跑同一 `--entry` 不会再次命中（引用已移除）。
- `skippedShared > 0` 时不要重试或强制删除共享对象。

### 4. 恢复

```bash
curl.exe -sS -X POST "http://127.0.0.1:8787/api/trash/restore" \
  -H "content-type: application/json" \
  -d '{"trashId":"<trashId>"}'
```

- 返回 `data.restored`（vault 相对路径数组）与 `data.indexErrors`；`indexErrors` 非空时补 `node dist/index.js maintain --json` 并报告。
- 目标路径已存在时返回 `1004 CONFLICT`：先让用户处理同名文件，**不要覆盖**。
- 恢复只还原文件；已经彻底删除的桶对象无法随恢复找回。

### 5. 删除后（可选）

- 需要对外站点同步：正文图片由彻底删除清桶；站点的旧页面/旧图片由 `export` 的 prune 清理，再按 `deploy.md` 部署（必须由用户明确指令）。
- 需要核对体积：`node dist/index.js status --storage --json`，看 `buckets` / `topItems` 是否下降。

## 回收站结构（只读了解，不要手改）

```
.folio/index/trash/<trashId>/
├── manifest.json                 # { batchId, createdAt, items:[{ path, mode, sizeBytes }] }
└── <原 vault 相对路径>            # 文件或整个条目目录
```

`trashId` 形如 `yyyyMMdd-HHmmss-xxxx`。`manifest.json` 由管理端写入；不要手工编辑或伪造，损坏的 manifest 会导致远端清理被跳过。

## 输出与汇报

- 软删除：`标题`、`path`、`trashId`、`indexCleanup`；批量附 `deleted` / `failed` 数量与首条失败原因。
- 彻底删除：本地 `removed`，远端「删除 N 个（X MB）/ 保留共享 M 个 / 跳过非 S3 K 个 / 失败 F 个」及 `warnings`。
- 恢复：`restored` 列表与 `indexErrors`。
- 模板：

  ```
  已移入回收站：《标题》（path），trashId=…，索引=maintain。
  已彻底删除：《标题》（path）；桶清理：删除 3 个（1.2 MB），保留共享 2 个，失败 0 个。
  ```

## 错误对照

| 现象 | 处理 |
|---|---|
| `/api/health` 不通 | 启动管理端；仍不通停止并告知用户 |
| `1002` / HTTP 401 | 需要登录；让用户提供口令或先在浏览器登录，不绕过 |
| `1003` 条目/回收站不存在 | 重新定位；不要重复删除或猜 `trashId` |
| `1003 接口不存在` / 响应缺 `media` | 管理端进程是旧版本：`pnpm admin:pm2:restart` 后重试 |
| `1004` / `CONFLICT` | 恢复目标已存在；先处理同名文件，不覆盖 |
| `1005` / `INVALID_PATH` | 路径越界或不是 `.md`；只用 vault 相对路径 |
| CLI 未构建 / `warnings[]` 含「未执行」 | 先 `pnpm build` 后重试；否则 `media.executed` 为 `false`，如实报告 |
| `warnings[]` 含「台账缺失」 | `ledgerMissing: true`，远端未清理；不要创建空台账 |
| API 5xx（彻底删除） | 本地批次可能未删；`GET /api/trash` 确认后再重试，不要重复删 |
| `executed: false` / `ledgerMissing` | 远端未清理；如实报告，不宣称已清桶 |
| `failed[]` 非空 | 列 `provider` / `key` / `reason`；本地已删除，桶对象需人工核对 |
| `skippedUnsupported > 0` | 非 S3 提供方（如 qiniu）不支持清理；说明原因 |
| `skippedShared > 0` | 共享对象保留，正常结果 |
| `indexCleanup: failed` / `indexErrors` 非空 | 补 `folio maintain`；仍失败则保留回收站并报告 |

## 安全约束

- **先软删除**：任何删除都先移入回收站；禁止 `rm -rf vault/...`，禁止手工搬文件或手写 `manifest.json`。
- **二次确认**：删除前复述标题、路径、目录模式与级别；用户没有明确说「彻底 / 永久 / 连图片一起清」时不得永久删除。
- **彻底删除前先 dry-run**：把预计删除与保留的对象数报给用户；`executed: false` / `ledgerMissing` 时不得声称桶已清理。
- **共享对象不误删**：`skippedShared` 是保护结果，不是失败；不得重试强制删除。
- **失败如实报告**：`failed[]`、`warnings[]`、`indexErrors` 原样转述；本地删除成功也不能掩盖远端失败。
- **不碰凭据**：不打印、不写入文档/日志、不提交 `KB_ADMIN_TOKEN`、登录 cookie 与 `FOLIO_MEDIA_*`；桶凭据只由服务端读取。
- **不绕约束**：管理端不可用时停下告知，不用手工删除代替；不伪造「已清理」结果。
- **批量上限**：单次最多 200 条，超过分批。

## 与 admin-web 的对应关系

| 动作 | 接口 | 服务端实现 |
|---|---|---|
| 单条软删除 | `DELETE /api/entries` | `deleteEntry` → `moveToTrash` → `maintain` |
| 批量软删除 | `POST /api/entries/batch-delete` | `deleteEntries`（逐条 move，只 `maintain` 一次） |
| 回收站列表 | `GET /api/trash` | `listTrash`（读 manifest） |
| 恢复 | `POST /api/trash/restore` | `restoreTrash` → 逐条 `ingest` |
| 彻底删除 | `DELETE /api/trash` | `readManifest` → `purgeMediaForEntries` → `purgeTrash` |
