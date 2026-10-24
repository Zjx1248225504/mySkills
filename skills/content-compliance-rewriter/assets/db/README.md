# assets/db

本目录只放**建库资产**，不放任何实际使用的语料库文件。

| 文件 | 用途 |
| --- | --- |
| `schema.sql` | 建表 DDL、索引、`PRAGMA user_version = 2`；`db init` 使用 |
| `seed.base.sql` | 内置基础词库种子（85 条规则 / 7 分类 / 8 条白名单）；`db init --seed base` 使用 |

## 库文件放哪

**不要放在技能目录**。建议放在内容项目自己的目录，例如：

```
<内容项目>/
├── db/
│   ├── base.db        # 通用词库（可选）
│   └── novel.db       # 本书/本风格库
├── chapters/
└── compliance/
```

命令里用绝对或相对路径传入：

```bash
python <skill>/scripts/compliance_cli.py db init --db novel=./db/novel.db --seed base --profile novel,urban
```

## 设计约束

- 一个 `.db` = 一种内容风格；不同风格不要混在同一个库里。
- 库名由 `--db 库名=路径` 决定，作为占位符命名空间；改名会让旧制品失效。
- 种子词库是示例规模，生产请以团队/平台词库为准，用 SQL 增删改。
- 修改 `schema.sql` 必须同步提升 `PRAGMA user_version` 与 `compliance_db.DB_SCHEMA_VERSION`，否则旧库加载会被拒绝。
