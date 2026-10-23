# scripts/ 使用说明

执行层由两个文件组成，**只依赖 Python 3.8+ 标准库**，无需 `pip install`：

| 文件 | 职责 |
| --- | --- |
| `compliance_core.py` | 纯函数引擎：规则加载/合并、归一化、AC 自动机、白名单、冲突消解、分层替换、lint。无 IO、无打印。 |
| `compliance_cli.py` | 命令行：`init` / `scan` / `apply` / `verify` / `lint`。负责文件遍历、编码、备份、报告与退出码。 |
| `tests/` | 零依赖测试；`run_tests.py` 收集各模块的 `test_*` 函数执行。 |

> 不使用 `unittest`：部分精简版 Python 发行版缺失 `difflib`，而 `unittest` 会间接导入它。因此测试写成普通函数，由 `run_tests.py` 驱动。

---

## 1. 子命令

以下命令在**内容项目根目录**执行，`<skill>` 指技能安装目录；`compliance/...`、`chapters/` 等路径均相对项目根目录。若在技能目录执行，请把内容路径换成项目绝对路径。

### init

```bash
python <skill>/scripts/compliance_cli.py init --dest . --profile novel,urban
```

- 在 `<dest>/compliance/` 下生成：`README.md`、`rules.json`、`lexicon.base.json`、`rewrite-map.json`、`rewrite-map.md`、`scan-report.md`、`chapters/README.md`。
- 已存在文件默认跳过；`--force` 覆盖。
- `--profile` 写入 `rules.json` 的 `meta.profile`（逗号分隔）。

### scan

```bash
python <skill>/scripts/compliance_cli.py scan \
  --rules compliance/rules.json \
  --in chapters/ \
  --report compliance/scan-report.md
```

- 只读，不修改文本。
- 有 replace/mask/rewrite 命中时退出 `1`；只有 `keep` 命中时退出 `0`。
- `--format markdown|json`；`--report` 路径以 `.json` 结尾时自动用 JSON。

### apply

```bash
python <skill>/scripts/compliance_cli.py apply \
  --rules compliance/rules.json \
  --in chapters/ \
  --in-place \
  --map-json compliance/rewrite-map.json \
  --rewrite-queue compliance/rewrite-queue.md \
  --report compliance/scan-report.md
```

| 参数 | 说明 |
| --- | --- |
| `--in-place` | 就地写入；默认生成 `<file>.bak` 备份 |
| `--out DIR\|FILE` | 写入新位置；目录模式保持相对路径；与 `--in-place` 互斥 |
| `--dry-run` | 只计算与报告，不写文本/映射/队列 |
| `--diff` | 打印 unified diff（零依赖实现；行数变化时退化为整文件 diff） |
| `--no-backup` | 就地写入不生成 `.bak` |
| `--map-json` | 读取人工确认映射（最高优先级），并回写本次自动映射 |
| `--rewrite-queue` | 输出 L3 待改写清单 |
| `--mark` | 在 rewrite 命中处插入 `【待改写】`（默认关闭） |

- 替换结果**不回扫**，同一输入重复执行结果一致（幂等）。
- `rewrite` 策略不改原文，只进队列；有未处理项时退出 `1`。
- 无 `--in-place` / `--out` 时必须带 `--dry-run`。

### verify

```bash
python <skill>/scripts/compliance_cli.py verify \
  --rules compliance/rules.json \
  --in chapters/ --quiet
```

- 零残留退出 `0`，有残留退出 `1`。
- `keep` 只监控，不计入残留。
- 适合放进 CI 作为发布门禁。

### lint

```bash
python <skill>/scripts/compliance_cli.py lint --rules compliance/rules.json --strict
```

- `--strict`：警告升级为错误。
- `--json`：机器可读输出。
- 检查项：结构/类型、重复 id、空模式/空替换、非法或危险正则、替换词自污染、`extends` 缺失或成环、同分类同优先级重复 pattern、`keep` 未写 note、未知分类、白名单重复/缺 reason。

---

## 2. 退出码

| 码 | 含义 |
| --- | --- |
| `0` | 成功且无需要处理的命中/残留（`keep` 不算） |
| `1` | 有命中/残留，或规则包存在 lint 错误 |
| `2` | 参数错误、规则包加载失败、IO 错误 |

---

## 3. 文件与编码

- 支持 UTF-8（含 BOM）、UTF-16 LE/BE（含 BOM）；UTF-32 明确拒绝并提示转码。
- 以字节读取，换行 **原样保留**（CRLF/LF 不会被改写），BOM 写回时保留。
- 非 UTF-8 文件在目录模式下跳过并计入报告的 `skipped`；显式指定的单文件解码失败会报错退出。
- 目录模式默认扩展名：`.txt .text .md .markdown .html .htm .srt .ass .csv .log .yaml .yml .tex`。
- 默认跳过目录：`.git .svn .hg .idea .vscode .venv venv node_modules __pycache__ dist build compliance`。
- `--include "*.md,*.txt"` 覆盖扩展名白名单；`--exclude` 追加排除 glob。
- 自动跳过 `*.bak`。

---

## 4. 产物

| 文件 | 内容 |
| --- | --- |
| `scan-report.md` / `.json` | 分类汇总、逐条命中（文件:行:列、动作、上下文、建议）、L3 队列、结论 |
| `rewrite-map.json` | `{version, entries:[{source,target,ruleId,category}]}`；`apply` 读取并去重回写 |
| `rewrite-map.md` | 自动生成词级映射表（标记区块内）+ 人工填写的句级改写表 |
| `rewrite-queue.md` | L3 待改写清单（按文件分组，含上下文/建议/理由/操作指引） |

报告中的上下文默认截取命中前后各 12 字；表格单元格会转义 `|` 与换行。

---

## 5. 测试

```bash
python scripts/tests/run_tests.py
# 只跑某个模块
python scripts/tests/run_tests.py test_matching
```

覆盖：AC 最长匹配/重叠/优先级、NFKC/零宽/空格/ASCII 词边界、白名单、正则、profile/style、mask/replace/alternatives/rewrite/keep、map 覆盖、幂等、规则 lint 全部错误码、CLI 全链路、退出码、CRLF+BOM、目录递归与二进制跳过、20 万字符 + 500 规则性能阈值。

---

## 6. 性能

- 匹配 O(n + 命中数)，规则构建 O(Σ|pattern|)。
- 单文件读入内存；20 万字符 + 500 条规则目标 < 5 秒（实测通常 < 1 秒）。
- 多文件逐个扫描，每个文件重建一次自动机；数百章规模无明显压力。超大文件（> 50 MB）建议先分章。

---

## 7. 常见问题

| 现象 | 原因/处理 |
| --- | --- |
| `规则包错误：extends 成环` | `extends` 形成 A→B→A；改为单向继承 |
| `规则包错误：规则包不存在` | 相对路径以**声明 extends 的文件**所在目录为基准 |
| `E-SELF-CONTAMINATION` | 替换词里仍含敏感词；换成不含任何规则模式的词 |
| `E-REGEX-RISK` | 出现 `(.*)+` 这类量词套量词；改成明确字符集或拆成 literal |
| 替换后仍报残留 | 检查是否被白名单放过、L3 是否未处理、是否有新文本未跑 apply |
| `--out` 报错 | 多个输入时 `--out` 必须是目录；指向源文件请改用 `--in-place` |
| 就地写入后想回滚 | 使用同目录 `<file>.bak`，或版本控制 |
| Windows 控制台乱码 | 脚本已把 stdout 设为 UTF-8；如仍异常，先 `chcp 65001` |
