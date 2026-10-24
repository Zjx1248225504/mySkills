# Changelog

## 2.0.0

破坏性版本：规则来源改为 SQLite 多语料库，文章产物改为可回渲染的占位符。

### 新增

- **SQLite 语料库**（`scripts/compliance_db.py`）：
  - 一个 `.db` = 一个内容风格库；`--db 库名=路径` 传入，可重复；不读配置文件、不读 JSON 规则。
  - `db init` 建库（`--seed base` 写入内置 85 条规则 / 8 条白名单）、`db check` 体检、`db stats` 统计、`db list` 查看规则。
  - 运行期只读 URI（`mode=ro`）打开；schema 版本不匹配直接报错。
  - 多库合并：规则与白名单带 `library` 标记；白名单只在所属库生效；跨库冲突按 `priority` → 命中长度 → `--db` 顺序裁决。
- **占位符引擎**（`scripts/compliance_placeholder.py`）：
  - 输出 `${{\"库名\".\"规则id\"}}`，mask 带 `|len=N`，渲染兼容 `${{库名.规则id}}`。
  - 原文 `${{` 转义为 `\${{`，渲染还原；重复 `tokenize` 幂等（保护区间）。
  - 渲染取值顺序：`replacement`（库内权威值）→ `styles[profile]` → `alternatives[0]`。
  - 缺失库/规则/语法错误定位到「行:列」，`--keep-unresolved` 容错。
- **命令族**：`tokenize`（生成占位符）、`render`（本地渲染）、`verify`（渲染后复查）、`db`；`apply` 保留为 `tokenize` 别名并打印更名提示。
- **测试**：新增 `test_db.py`、`test_placeholder.py`，重写其余用例；覆盖多库冲突、库隔离、占位符转义/幂等、渲染取值顺序、损坏库、CLI 全链路、BOM/CRLF、20 万字符性能；共 81 项。
- **文档**：新增 `references/db-schema.md`、`assets/db/README.md`；项目模板改为文档骨架。

### 变更

- `scan` 报告增加「库」列与语料库来源；`tokenize` 报告区分 `tokenized` / `l3` / `kept`。
- L3 处理方式：`rewrite` 也写成占位符，人工复核后**更新数据库**再重渲染（不再维护 `rewrite-map.json/.md`）。
- `verify` 改为「先渲染、再扫描」：能发现渲染后仍命中的残留与未解析占位符。

### 移除（breaking）

- 不再读取 `rules.json` / `lexicon.base.json`；不提供 JSON→SQLite 自动迁移。
- 移除 `--rules`（改用 `--db`）、`--map-json`、`--mark`、`extends`、`rewrite-map.json/.md` 产物。
- 删除 `assets/rules.schema.json`、`assets/lexicon.base.json`、`assets/project-template/compliance/rules.json`、`rewrite-map.*`。

### 迁移

1. `db init --db 名=路径` 建库（可 `--seed base`）。
2. 把旧 JSON 规则按 `rules` 表字段手工 `INSERT`；人工映射转为 `priority = 10000` 的 `replace` 规则。
3. `db check --strict` 修完问题后，对旧文章重新 `tokenize` → `render` → `verify`。

## 1.0.0

首个版本。面向「AI 生成内容的合规降敏替换」场景：小说/剧本/UGC/营销文案在输出前按规则包把敏感词替换为合规表达，并保证同一词全书一致、剧情与指代不断裂。

### 能力

- **规则包**：`schemaVersion: 1`，支持 `extends` 继承、`meta.profile` 风格叠加、`styles` 按风格选词、全局/规则级白名单、`priority` 冲突消解、`severity` 过滤。
- **匹配引擎**（`scripts/compliance_core.py`，纯函数）：
  - 归一化视图 + `norm_to_orig` 偏移映射（NFKC 全半角、大小写、零宽字符），保证命中能精确回落原文；
  - Aho–Corasick 多模式匹配，同起点最长匹配，重叠按「起点 → 优先级 → 长度 → 严重级 → id」消解；
  - 可选忽略空格视图（对抗「杀 死」式插入），ASCII 模式自动词边界；
  - 正则规则独立通道；白名单（literal/regex）覆盖的命中整体丢弃；
  - 已替换片段不回扫，`apply` 幂等。
- **分层替换**：`mask`（等长遮盖）、`replace`（词级）、`alternatives`（稳定哈希选词）、`rewrite`（进 L3 队列）、`keep`（只监控）；`rewrite-map.json` 人工映射优先于规则，保证全书统一。
- **CLI**（`scripts/compliance_cli.py`）：`init` / `scan` / `apply` / `verify` / `lint`；支持文件与目录递归、`--dry-run`、`--diff`、`.bak` 备份、Markdown/JSON 报告、待改写队列、编码与换行保持（UTF-8/UTF-8 BOM、CRLF/LF 原样写回）、退出码 `0/1/2`。
- **规则体检**：重复 id、空模式/空替换、非法或危险正则（嵌套量词）、替换词自污染（替换结果又命中任何规则）、`extends` 缺失或成环、`keep` 未写理由告警。
- **Agent 资产**：生成前约束、生成后自检、句级改写三份提示词；`compliance/` 项目模板；剧情完整度 S1–S7 检查表。
- **测试**：`scripts/tests/` 四组零依赖用例（匹配 / 替换 / 规则 / CLI 全链路），由 `run_tests.py` 驱动，共 48 项；含幂等、CRLF+BOM、目录递归、二进制跳过、20 万字符性能冒烟。

### 已知限制

- 隐藏的内部思维链无法被脚本拦截，只能靠生成前约束；可见 reasoning 字段可一并处理。
- L3 句级改写需要 Agent/人工参与，脚本只产出待改写清单。
- 内置词库为示例规模；生产请替换为团队/平台词库。
- 仅做词面规则匹配，不做语义审核；反讽、医学语境、引用需用白名单或 `keep` 策略处理。
