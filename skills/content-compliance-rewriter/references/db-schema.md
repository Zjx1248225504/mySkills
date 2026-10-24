# SQLite 语料库 schema 与维护

一个 `.db` 文件 = 一个**内容风格库**（都市悬疑 / 玄幻 / 营销文案 / 某平台 UGC…）。库文件位置由使用者维护，命令通过 `--db 库名=路径` 传入，可重复传入多个库。技能目录内不保存任何库文件。

建表语句：`assets/db/schema.sql`；内置种子：`assets/db/seed.base.sql`。

---

## 1. 表结构

```sql
CREATE TABLE meta (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

CREATE TABLE rules (
  id            TEXT PRIMARY KEY,
  category      TEXT NOT NULL,
  severity      INTEGER NOT NULL DEFAULT 2,
  pattern       TEXT NOT NULL,
  type          TEXT NOT NULL DEFAULT 'literal',
  strategy      TEXT NOT NULL DEFAULT 'replace',
  replacement   TEXT NOT NULL DEFAULT '',
  alternatives  TEXT NOT NULL DEFAULT '[]',   -- JSON 数组
  styles        TEXT NOT NULL DEFAULT '{}',   -- JSON 对象
  variants      TEXT NOT NULL DEFAULT '[]',   -- JSON 数组
  profiles      TEXT NOT NULL DEFAULT '[]',   -- JSON 数组
  priority      INTEGER NOT NULL DEFAULT 50,
  enabled       INTEGER NOT NULL DEFAULT 1,
  word_boundary INTEGER,                      -- NULL=自动，0/1=强制
  note          TEXT NOT NULL DEFAULT ''
);

CREATE TABLE whitelist (
  id       TEXT PRIMARY KEY,
  pattern  TEXT NOT NULL,
  type     TEXT NOT NULL DEFAULT 'literal',
  reason   TEXT NOT NULL DEFAULT '',
  profiles TEXT NOT NULL DEFAULT '[]',
  enabled  INTEGER NOT NULL DEFAULT 1
);
```

索引：`idx_rules_category(category)`、`idx_rules_enabled(enabled)`；`PRAGMA user_version = 2`。

---

## 2. `meta`

| key | 必填 | 说明 |
| --- | --- | --- |
| `schema_version` | 是 | 当前固定 `2`；不匹配时加载直接报错，不做自动升级 |
| `library_name` | 建议 | 人读库名；与 `--db` 左侧不一致时 `db check` 告警 |
| `language` | 否 | 默认 `zh-CN`，仅作元信息 |
| `profile` | 建议 | JSON 数组，库级风格键；`--profile` 可覆盖 |
| `defaults` | 否 | JSON 对象，覆盖 `strategy/maskChar/priority/ignoreSpaces/rewriteMarker` |
| `description` | 否 | 库用途备注 |

`defaults` 示例：

```json
{"strategy":"replace","maskChar":"*","priority":50,"ignoreSpaces":true,"rewriteMarker":"【待改写】"}
```

> `maskChar` 按库生效：同一篇文章引用多个库时，各库的 mask 用自己的字符。

---

## 3. `rules` 字段语义

| 字段 | 取值 | 说明 |
| --- | --- | --- |
| `id` | 文本，主键 | 规则标识，可含点号（如 `violence.kill.01`）；占位符用它定位 |
| `category` | 文本 | 分类键，见 `categories.md`；未知分类只告警 |
| `severity` | 0–5 | 0 观察、1 轻微、2 一般、3 明显、4 严重、5 硬禁 |
| `pattern` | 文本 | literal 原词或 regex 正则 |
| `type` | `literal` / `regex` | 正则必须能编译，且不能含嵌套量词 |
| `strategy` | `replace` / `alternatives` / `mask` / `rewrite` / `keep` | 见 `replacement-strategies.md` |
| `replacement` | 文本 | **库内权威替换值**；`replace` 时必填 |
| `alternatives` | JSON 数组 | `alternatives` 策略按稳定哈希选词；首项也是渲染兜底 |
| `styles` | JSON 对象 | 风格键 → 文本；仅当 `replacement` 为空时兜底 |
| `variants` | JSON 数组 | 同词的其他写法，匹配时等价（报告仍显示命中原文） |
| `profiles` | JSON 数组 | 非空时只在该 profile 下参与；与库 profile 取交集 |
| `priority` | 整数 | 同区间冲突时越大越优先，默认 50 |
| `enabled` | 0/1 | 0 完全不加载 |
| `word_boundary` | NULL/0/1 | 仅对 ASCII literal 有意义；NULL 自动判断 |
| `note` | 文本 | 为什么这样换；`keep` 必填，否则 `db check` 告警 |

### 取词顺序（关键）

渲染与报告建议**统一**为：

1. `replacement`（非空即用，库内唯一权威值）
2. `styles[profile]` 中第一个非空值
3. `alternatives[0]`
4. 都没有 → 视为不可解析（`render` 报 `E-TOKEN-MISSING`）

因此**改库里的 `replacement` 就会让所有引用该规则的占位符同步更新**；`styles` 只在一个库需要多风格共存且 `replacement` 留空时使用。一个库通常对应一种风格，不建议依赖 `styles`。

### `strategy` 与占位符

| strategy | tokenize 行为 | render 行为 |
| --- | --- | --- |
| `replace` | 写 `${{"库"."规则id"}}` | 输出取词结果 |
| `alternatives` | 同上 | 输出取词结果（replacement 优先，否则首项） |
| `styles` | 同上（styles 属于字段，不是 strategy） | 输出取词结果 |
| `mask` | 写 `${{"库"."规则id"|len=N}}` | `maskChar × N` |
| `rewrite` | 写 `${{"库"."规则id"}}`，并进 L3 队列 | 输出库中建议文本；`verify` 仍要求人工复核 |
| `keep` | 保留原文 | 不参与渲染，仅报告监控 |

---

## 4. `whitelist`

| 字段 | 说明 |
| --- | --- |
| `pattern` | literal 原词或 regex |
| `type` | `literal` / `regex` |
| `reason` | 必填（建议），缺失时 `db check` 告警 |
| `profiles` | 非空时只在对应 profile 生效 |
| `enabled` | 0 不加载 |

**白名单只在所属库生效**：`base.db` 放行的词不会让 `novel.db` 的规则跟着放行。这是多库隔离的核心收益之一。

---

## 5. 多库加载

```
--db base=./db/base.db --db novel=./db/novel.db
```

- 库名规则：中英文、数字、下划线、点、连字符；不能含空格或等号。占位符用它做命名空间。
- 同一库名/同一路径重复传入直接报错。
- 跨库允许规则 id 重名；冲突按 `priority` → 命中长度 → `--db` 顺序裁决。
- 合并后的 `profile` 为各库并集；`--profile` 覆盖全部库。

---

## 6. 维护 SQL

```sql
-- 改替换词（最常用；重渲染即全文生效）
UPDATE rules SET replacement = '了结' WHERE id = 'violence.kill.01';

-- 调整严重级 / 优先级
UPDATE rules SET severity = 4, priority = 80 WHERE id = 'gore.corpse.01';

-- 停用（比删除安全，便于回滚）
UPDATE rules SET enabled = 0 WHERE id = 'platform.trade.02';
UPDATE rules SET enabled = 1 WHERE id = 'platform.trade.02';

-- 新增规则
INSERT INTO rules (id, category, severity, pattern, strategy, replacement, priority, note)
VALUES ('team.insult.07', 'insult', 2, '废物', 'replace', '没用的家伙', 60, '团队词库');

-- 新增白名单
INSERT INTO whitelist (id, pattern, type, reason) VALUES
  ('wl.medical.09', '杀死癌细胞', 'literal', '医学科普语境');

-- 灰度观察：先 keep，看命中合理再改 replace
UPDATE rules SET strategy = 'keep', note = '灰度观察中' WHERE id = 'team.insult.07';

-- 导出规则摘要，供生成前约束使用
SELECT category, pattern, strategy, replacement FROM rules WHERE enabled = 1 ORDER BY category;
```

### 注意

- **不要随手改 `id`**：制品占位符按 id 定位，改 id 会让旧文章渲染失败（`E-TOKEN-MISSING`）。需要改语义时新增规则并停用旧规则。
- `id` 在库内唯一；跨库可重名，但渲染时必须传对库。
- `alternatives` / `styles` / `variants` / `profiles` 必须是合法 JSON 文本，否则加载报错并指出规则 id。
- 正则规则避免 `.*` 兜底与嵌套量词；`db check` 会拦截高风险写法。
- 替换词不能再次命中任何启用规则（自污染），`db check` 直接报错。

---

## 7. 备份、并发与版本

- 运行期全部以只读 URI（`mode=ro`）打开，只有 `db init` 写入。
- 备份：直接复制 `.db` 文件；SQLite 的 `-wal/-shm` 若存在需一起复制，或先 `VACUUM INTO 'backup.db'`。
- 并发：不要在多进程写入同一库；写库用 SQL 客户端串行执行，脚本侧无需加锁。
- schema 升级：目前只有 v2。未来升级会提升 `PRAGMA user_version`，旧库需手工迁移，脚本不会自动改表。

---

## 8. 从旧 JSON 规则包迁移

不提供自动迁移。手工步骤：

1. `db init --db 名=路径` 建表（可加 `--seed base`）。
2. 把 `rules.json` 中每条规则按上表字段 `INSERT`；`extends` 的内容先合并再插入。
3. `rewrite-map.json` 的人工映射转成规则：`priority = 10000` 的 `replace`。
4. 跑 `db check --strict`，修完自污染/重复/正则风险。
5. 用旧文章抽样 `tokenize` → `render` → `verify`，对比替换结果。
