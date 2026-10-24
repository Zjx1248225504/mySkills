# compliance/ 项目合规目录

每个内容项目一份，随项目进版本控制。规则与替换词**不在**这里，而在你自行维护的 SQLite 语料库里；本目录只放流程产物与人工记录。

| 文件 | 职责 | 何时更新 |
| --- | --- | --- |
| `README.md` | 项目合规约定（库路径、风格、责任人） | 项目初始化 / 换库 |
| `scan-report.md` | 最近一次 `scan` / `tokenize` / `verify` 的报告 | 每次执行 |
| `rewrite-queue.md` | L3 待复核清单 | `tokenize --rewrite-queue` |
| `chapters/` | 分章处理记录与复核签名 | 每章处理完 |

## 语料库

- 库文件放在项目 `db/` 或其他你管理的位置，**不要放进技能目录**。
- 一个库对应一种内容风格；本项目使用：

```text
库名：novel
路径：./db/novel.db
profile：novel,urban,suspense
```

- 建库与维护见技能 `references/db-schema.md`；常用命令：

```bash
# 首次建库（内置基础词库）
python <skill>/scripts/compliance_cli.py db init --db novel=./db/novel.db --seed base \
  --profile novel,urban,suspense

# 体检 / 统计
python <skill>/scripts/compliance_cli.py db check --db novel=./db/novel.db --strict
python <skill>/scripts/compliance_cli.py db stats --db novel=./db/novel.db
```

## 常用命令

```bash
# 只扫描
python <skill>/scripts/compliance_cli.py scan --db novel=./db/novel.db --in chapters/ \
  --report compliance/scan-report.md

# 预演（不写文件，只看 diff）
python <skill>/scripts/compliance_cli.py tokenize --db novel=./db/novel.db --in chapters/ \
  --in-place --dry-run --diff

# 生成占位符制品
python <skill>/scripts/compliance_cli.py tokenize --db novel=./db/novel.db --in chapters/ \
  --in-place --report compliance/scan-report.md \
  --rewrite-queue compliance/rewrite-queue.md

# 渲染为最终文本
python <skill>/scripts/compliance_cli.py render --db novel=./db/novel.db --in chapters/ \
  --out final/

# 复查（渲染后仍零残留才交付）
python <skill>/scripts/compliance_cli.py verify --db novel=./db/novel.db --in chapters/
```

## 注意

- `scan-report.md` 会被覆盖，手工记录放 `chapters/`。
- 制品里的 `${{"novel"."规则id"}}` **不要手工改替换词**；要改就改库里的 `replacement`，再重跑 `render`。
- 改库前先备份 `.db`；改完跑 `db check --strict`，再抽样 `tokenize` 看 diff。
- L3（`rewrite`）必须人工复核：更新库中该规则的建议文本后重渲染，`verify` 才会回到零残留。
