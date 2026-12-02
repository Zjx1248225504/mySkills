# 维护 SKILL（maintain）

> 面向本地 AI Agent。按本文档执行「索引重建与健康维护」的流程；维护只处理 `.folio/index/`，事实来源永远是 `vault/`。

## 触发条件

用户出现以下意图时使用本 SKILL：

- 「维护 / 整理 / 修复索引 / 重建索引」；
- 检索结果与预期不符、刚写入的条目搜不到、怀疑索引损坏；
- 定期巡检（例如每次批量摄入之后）。

## 输入

| 输入 | 是否必需 | 说明 |
|------|---------|------|
| 检查模式 | 可选 | 默认执行安全修复；`--check` 只检查不修改 |
| 维护范围 | 固定 | 全量 `vault/`，不支持部分范围（MVP） |

## 执行步骤

1. **先体检**：执行 `folio maintain --check`。
   - 退出码 `0`：无异常，维护结束；
   - 退出码 `3`：发现问题，进入下一步；
   - 退出码 `1`：命令本身失败（如索引不可读），按错误提示处理，不要继续。
2. **读懂问题类型**：
   | kind | 含义 | 是否可自动修复 |
   |------|------|----------------|
   | `orphan` | vault 有文件、索引没记录 | 是（补建索引） |
   | `stale` | 索引有记录、文件已删除 | 是（删除索引行） |
   | `outdated` | 文件在索引之后被修改 | 是（重新索引该文件） |
   | `tags` | 标签存在空白或重复 | 是（规范化后回写 frontmatter） |
   | `index` | FTS 与 entries 行数不一致 | 是（回填/清理 FTS） |
   | `archive` | `archived` 指向的快照缺失 | 否（仅报告，需重新 `folio archive`） |
   | `layout` | 旧布局残留（`archive/` 目录或 `archived` 指向它） | 否（提示执行 `folio migrate --layout folders`） |
3. **执行修复**：把 `--check` 去掉，运行 `folio maintain`；逐条报告修复结果与未修复项。
4. **需要彻底重建时**：执行 `folio rebuild`。
   - 会删除 `.folio/index/index.db`（含 `-wal` / `-shm`）并遍历 `vault/` 重建；
   - 不会删除或改写 `vault/` 的任何内容；
   - 网页存档记录会按 `url` 自动重新关联到条目。
5. **验证**：修复后执行 `folio maintain --check`（应退出 0）与 `folio status`（孤儿/失效为 0）。
6. **汇报**：列出修复项、未修复项及原因；`archive` 类问题需告知用户重新抓取对应 URL；`layout` 类问题提示用户执行 `folio migrate --layout folders`（需先确认工作区干净，运行前可用 `--dry-run` 预演）。

## 输出

- 终端：vault 文件数 / 索引条数、问题清单（kind + 描述 + 路径）、已修复清单；
- `--json`：`{ checkedAt, check, entries, vaultFiles, issues[], fixed[], counts }`；
- 退出码：`0` 正常、`1` 运行错误、`3` `--check` 发现异常。

## 安全约束

- **只碰索引**：`rebuild` 只删除 `.folio/index/` 下的派生产物，绝不删除 `vault/`（含条目目录内的 `assets/` 与 `snapshot.html`）。
- **不做破坏性推断**：`archived` 指向的快照缺失只报告不删除条目；不擅自移除用户内容。
- **删除走回收站**：需要删除条目时按 `delete.md` 走管理端软删除，不要用 `rm` 或 `maintain` 直接清理 `vault/` 文件；否则对象存储中的图片会变成孤儿对象（台账引用仍在，但没有删除入口触发清理）。
- **迁移需用户确认**：`folio migrate` 会移动 `vault/` 内文件，必须由用户明确同意后再执行，且先跑 `--dry-run`。
- **改动最小化**：标签整理只去空白/去重，不改变标签语义；不重命名文件、不移动目录。
- **写前留痕**：执行任何修复前先跑 `--check` 并保留报告，便于 Git 审计对比。
- **不直接编辑 SQLite**：所有维护动作经由 `folio` 命令，保证 schema 与 FTS 一致。

## 容量体检（存储增长评估）

当用户问「占了多少 / 3K~5K 条会占多少 / 空间够不够」时，按以下流程执行：

1. `folio status --storage --json`（需要含 Git 结论时加 `--git`，遍历版本库较慢）。
2. 读 `storage` 对象：
   - `buckets`：分项占用（`vaultMd` / `vaultAssets` / `vaultSnapshot` / `vaultOther` / `index` / `site` / `dist` / `git` / `other`），**加和等于 `totalBytes`**；
   - `archivedItems`（`source=url` 的抓取条数）与 `snapshotItems`（实际存了 `snapshot.html` 的条数）分开统计——快照默认不保存，不能用「有无 HTML」判断是否抓取条目；
   - `topItems`：占用最大的前 N 条（含来源、平台与图片张数），用于发现异常大条目；
   - `platforms`：按平台分层的单条均值（微信长文与小红书笔记差异可达数倍）；
   - `projections`：目标条数的外推，`estimated: true` 表示推算值。
3. 解读口径：
   - `confidence` 为 `low`（样本 <5）时必须明确告知「样本不足，结论仅供参考」；
   - `withGitBytes` 为 `null` 表示未统计 `.git`，不要臆造含 Git 的结论；
   - 图片占比较高时优先建议「安装 `sharp` 后重新抓取」或「降低 `capture.compress.quality`」。
4. **只读**：`status --storage` 不写任何文件，可以随时执行，不需要先 `--check`。
