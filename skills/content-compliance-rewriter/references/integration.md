# 集成方式

执行层是「零依赖 Python 脚本 + SQLite 语料库 + 占位符渲染」，可以嵌入四种位置：写作技能、生成流水线、API 中间件、CI。

## 1. 与写作技能组合（推荐）

以 `webnovel-crafter` 为例，在「生成前」与「生成后」各插一步：

```
读取大纲/记忆
  → 从语料库导出规则摘要（SQL）
  → 用 pre-generation-constraint.md 组装约束
  → 逐章生成（思考过程 + 正文同口径）
  → 写入 output/
  → tokenize --db ... --in output/ --out tokenized/ --rewrite-queue ...
  → 处理 rewrite-queue（sentence-rewrite.md）→ 更新数据库 replacement
  → render --db ... --in tokenized/ --out final/
  → verify --db ... --in tokenized/（零残留才继续下一章）
```

要点：

- 规则摘要不要全量注入；只注入当前 profile 命中的分类 + Top 30 高频词。
- 每章生成后立即 `tokenize`，不要等全书写完——越晚处理，L3 的上下文代价越大。
- **库文件跟着内容项目走**（放项目 `db/`），换机器/换会话仍然一致；不要放技能目录。
- 换风格就换库，不要在一个库里混两套用词。

## 2. 生成流水线（批处理）

```bash
# 生成占位符制品
python <skill>/scripts/compliance_cli.py tokenize \
  --db novel=./db/novel.db \
  --in drafts/ \
  --out tokenized/ \
  --report build/token-report.md

# 渲染最终文本
python <skill>/scripts/compliance_cli.py render \
  --db novel=./db/novel.db \
  --in tokenized/ \
  --out build/
```

- 输入目录递归，输出目录保持相对结构。
- 不写原目录就不需要 `.bak`；`--out` 与 `--in-place` 互斥。
- 先 `--dry-run --diff` 预演，再正式跑。
- 想同时用多个库：`--db base=./db/base.db --db novel=./db/novel.db`。

## 3. API 中间件（非流式）

```python
from compliance_db import LibrarySpec, load_packs
from compliance_core import scan_text, with_positions
from compliance_placeholder import make_resolver, tokenize, render

PACK = load_packs((LibrarySpec("novel", "./db/novel.db"),))
RESOLVER = make_resolver(PACK)

def tokenize_text(text: str) -> str:
    matches = with_positions(text, scan_text(text, PACK))
    return tokenize(text, matches).text

def render_text(text: str) -> str:
    result = render(text, RESOLVER, libraries=PACK.libraries)
    if result.unresolved:
        raise ValueError([issue.message for issue in result.issues])
    return result.text

def sanitize(text: str) -> str:
    return render_text(tokenize_text(text))
```

- `RulePack` 在进程启动时加载一次，不要每个请求读库。
- 库更新后用文件 mtime 或业务版本号触发 `load_packs` 重载。
- `RulePack` 只读、纯函数，可并发使用；SQLite 连接只在加载阶段短时持有。
- 不要直接写 `replacement` 进文章：保留占位符才能在未来同步改词。

## 4. 流式中间件

按 token 直接替换会漏检（`杀` + `死` 被拆开）。正确做法：

1. **按句缓冲**（`。！？!?\n`），整句到达后 `tokenize_text` + `render_text`；
2. 需要低延迟时，保留「最长模式长度 − 1」的尾巴，只处理安全前缀；
3. 落库/发布前对完整文本再 `verify` 一次。

流式只是体验优化，不是合规保证。

## 5. CI 门禁

```yaml
- name: compliance db check
  run: python skills/content-compliance-rewriter/scripts/compliance_cli.py db check \
       --db novel=${{ env.COMPLIANCE_DB }} --strict

- name: compliance verify
  run: python skills/content-compliance-rewriter/scripts/compliance_cli.py verify \
       --db novel=${{ env.COMPLIANCE_DB }} --in content/ --quiet
```

- 退出码 `1` 即阻断合并。
- 把 `scan --format json --report compliance/scan-report.json` 作为构建产物归档。
- 库变更也要跑 `db check --strict`；库文件不要提交进业务仓库（除非团队约定版本化）。

## 6. 多语言

- 归一化用 `NFKC + lower`，对拉丁/全角有效；CJK 基本不受影响。
- 英文模式自动词边界（避免 `ass` 命中 `class`）。
- 日文假名/韩文不做额外折叠；需要时在 `variants` 里显式列等价写法。
- 从右到左语言未做特殊处理，替换区间仍按字符索引工作，排版需自行验证。

## 7. 与编辑器/Agent 工具链

- 用任意 SQLite 客户端（DB Browser、`sqlite3` CLI、VS Code 插件）维护规则。
- `db list --json` 适合喂给 Agent 做「逐条判断是否误伤」。
- `rewrite-queue.md` 是 Agent 的输入清单；处理完更新数据库 `replacement`，再重渲染，否则下次仍会进队列。

## 8. 常见集成错误

| 错误 | 后果 | 修正 |
| --- | --- | --- |
| 每个请求重新 `load_packs` | IO 放大、延迟抖动 | 进程级缓存 |
| 直接把 `replacement` 写进文章 | 库更新后无法同步 | 保留占位符，发布前 `render` |
| 把库文件放进技能目录 | 升级技能时丢失/污染 | 放内容项目 `db/` |
| 一个库混多种风格 | 用词互相打架 | 分库，用多个 `--db` |
| 用 `--in-place` 且不看 diff | 误改难回滚 | 先 `--dry-run --diff`，保留 `.bak` |
| 流式逐 token 替换 | 跨 token 词漏检 | 按句/窗口缓冲 |
| 改规则 `id` | 旧制品渲染失败 | 新增规则并停用旧规则 |
| 只处理正文，不处理标题/摘要 | 元信息泄漏 | 所有面向终端字段都过 tokenize/render |
