# scripts/ 使用说明

执行层由四个文件组成，**只依赖 Python 3.8+ 标准库**，无需 `pip install`：

| 文件 | 职责 |
| --- | --- |
| `compliance_core.py` | 纯函数引擎：规则包构建/多库合并、归一化、AC 自动机、白名单、冲突消解、体检。无 IO、无打印。 |
| `compliance_db.py` | SQLite 读写：建库、种子、只读多库加载、体检与统计。 |
| `compliance_placeholder.py` | 占位符：编码/解析/转义/保护区间/渲染取值。 |
| `compliance_cli.py` | 命令行：`init` / `db` / `scan` / `tokenize` / `render` / `verify` / `lint`。 |
| `tests/` | 零依赖测试；`run_tests.py` 收集各模块的 `test_*` 函数执行。 |

> 不使用 `unittest`：部分精简版 Python 发行版缺失 `difflib`，而 `unittest` 会间接导入它。

---

## 0. 库参数

所有业务命令都通过 `--db 库名=路径` 指定语料库：

- 可重复传入多个库（`db init` / `db list` 除外，只接受一个）。
- 库名只允许中英文、数字、下划线、点与连字符；占位符用它做命名空间。
- 路径可为相对/绝对；技能不会创建或移动你的库文件（`db init` 除外）。
- 不读取任何配置文件、环境变量。

---

## 1. 子命令

### init

```bash
python <skill>/scripts/compliance_cli.py init --dest .
```

- 生成 `compliance/README.md`、`compliance/scan-report.md`、`compliance/chapters/README.md`。
- **不生成任何 JSON 规则文件**；规则在 SQLite 里。

### db

```bash
# 建库：--seed base 写入内置词库；--profile 写入库级风格键
python compliance_cli.py db init --db novel=./db/novel.db --seed base --profile novel,urban
python compliance_cli.py db init --db empty=./db/empty.db --force   # 空库（--force 覆盖已有文件）

python compliance_cli.py db check  --db novel=./db/novel.db [--strict] [--json]
python compliance_cli.py db stats  --db novel=./db/novel.db [--json]
python compliance_cli.py db list   --db novel=./db/novel.db [--category violence] [--json]
```

`db check` 检查：schema 版本、库名一致性、空库、未声明 profile、规则字段合法性、正则风险、替换词自污染、白名单 reason/重复。`--strict` 把告警升级为错误。

### scan

```bash
python compliance_cli.py scan --db novel=./db/novel.db --in chapters/ \
  --report compliance/scan-report.md
```

- 只读；有 replace/mask/rewrite 命中退出 `1`，只有 `keep` 命中退出 `0`。
- `--format markdown|json`；`--report` 以 `.json` 结尾自动用 JSON。
- 报告含「库 / 规则 / 分类 / 动作 / 状态 / 上下文 / 建议」，不倾倒大段正文。

### tokenize

```bash
python compliance_cli.py tokenize --db novel=./db/novel.db --in chapters/ \
  --in-place --report compliance/token-report.md \
  --rewrite-queue compliance/rewrite-queue.md
```

| 参数 | 说明 |
| --- | --- |
| `--in-place` | 就地写入；默认生成 `<file>.bak` |
| `--out DIR\|FILE` | 写入新位置；目录模式保持相对路径；与 `--in-place` 互斥 |
| `--dry-run` | 只计算与报告，不写文本/报告/队列 |
| `--diff` | 打印 unified diff |
| `--no-backup` | 就地写入不生成 `.bak` |
| `--rewrite-queue` | 输出 L3 待复核清单 |
| `--report` | 占位符化报告（.md/.json） |

- 产出：命中内容 → `${{"库名"."规则id"}}`；mask → `${{"库名"."规则id"|len=N}}`。
- `keep` 保留原文；`rewrite` 也占位（渲染取库中建议文本），同时列入待复核。
- 原文 `${{` 转义为 `\${{`；重复执行结果一致（幂等）。
- 有 L3 项时退出 `1`，提示人工复核。

### render

```bash
python compliance_cli.py render --db novel=./db/novel.db --in chapters/ --out final/
python compliance_cli.py render --db novel=./db/novel.db --in chapters/ --in-place --profile suspense
```

| 参数 | 说明 |
| --- | --- |
| `--out DIR\|FILE` | 输出目录或单文件 |
| `--in-place` | 就地写回（生成 `.bak`） |
| `--dry-run` | 只解析与统计，不写文件 |
| `--profile` | 覆盖库内 profile（影响 styles 兜底选词） |
| `--keep-unresolved` | 无法解析的占位符原样保留；仍退出 1 |
| `--no-backup` | 就地写入不生成 `.bak` |

- 取值顺序：`replacement` → `styles[profile]` → `alternatives[0]`。
- `mask` 占位符按 `|len=N` 输出 `maskChar × N`；缺 `len` 视为不可解析。
- **默认遇到不可解析占位符时不写任何文件**（避免产出半成品）；加 `--keep-unresolved` 才写。

### verify

```bash
python compliance_cli.py verify --db novel=./db/novel.db --in chapters/ --quiet
```

- 先把占位符渲染为内存文本，再对渲染结果重新扫描。
- 三类问题导致退出 `1`：渲染后仍有残留、占位符无法解析/语法错误、存在 `rewrite` 占位符（待复核）。
- `keep` 不计残留。

### apply（兼容别名）

`apply` 等同 `tokenize`，会在 stderr 打印更名提示；下个大版本移除。

### lint

`lint` 等同 `db check`，便于旧脚本迁移：

```bash
python compliance_cli.py lint --db novel=./db/novel.db --strict
```

---

## 2. 退出码

| 码 | 含义 |
| --- | --- |
| `0` | 成功且无需要处理的命中/残留/未解析 |
| `1` | 有命中/残留/未解析占位符/L3 待复核，或库体检有错误 |
| `2` | 参数错误、库加载失败、IO 错误 |

---

## 3. 占位符契约

```
${{"库名"."规则id"}}          replace / alternatives / rewrite 建议
${{"库名"."规则id"|len=4}}    mask（渲染为 4 个 maskChar）
${{库名.规则id}}              简写（仅渲染器接受）
```

- 解析以「库名后的第一个点」分隔库名与规则 id；规则 id 可含点号。
- 转义：`\${{` 表示字面量 `${{`；tokenize 幂等依赖保护区间（已有占位符 + 转义）。
- 缺库 `E-TOKEN-LIB`、缺规则/无值 `E-TOKEN-MISSING`、语法错误 `E-TOKEN-SYNTAX`，均带行:列。

---

## 4. 文件与编码

- 支持 UTF-8（含 BOM）、UTF-16 LE/BE（含 BOM）；UTF-32 明确拒绝。
- 以字节读取，换行 **原样保留**（CRLF/LF 不被改写），BOM 写回时保留。
- 非 UTF-8 文件在目录模式下跳过并计入 `skipped`。
- 目录模式默认扩展名：`.txt .text .md .markdown .html .htm .srt .ass .csv .log .yaml .yml .tex`。
- 默认跳过目录：`.git .svn .hg .idea .vscode .venv venv node_modules __pycache__ dist build compliance`。
- `--include` / `--exclude` 覆盖；自动跳过 `*.bak`。

---

## 5. 数据库只读与并发

- `scan` / `tokenize` / `render` / `verify` / `db check` / `db stats` / `db list` 全部以 `mode=ro` 打开库。
- 只有 `db init` 会写入。清理/备份/并发写入由使用者负责。
- schema 版本不匹配会直接报错，不会尝试自动升级。

---

## 6. 测试

```bash
python scripts/tests/run_tests.py
python scripts/tests/run_tests.py test_db test_placeholder
```

覆盖：AC 最长匹配/重叠/优先级、NFKC/零宽/空格/ASCII 边界、白名单（含库隔离）、正则、replace/alternatives/mask/rewrite/keep、多库合并与冲突、占位符精确/简写/长度/转义/幂等、渲染取值顺序与错误定位、SQLite 建库/种子/schema/损坏库、CLI 全链路、BOM+CRLF、目录递归与二进制跳过、20 万字符 + 500 规则性能阈值。

---

## 7. 性能

- 匹配 O(n + 命中数)；规则构建 O(Σ|pattern|)；每个库建一次自动机。
- 20 万字符 + 500 条规则目标 < 5 秒（实测通常 < 1 秒）。
- 库内规则量级建议 < 5 万条；超大库按风格拆分。
