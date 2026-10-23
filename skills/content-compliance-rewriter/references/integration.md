# 集成方式

本 skill 的执行层是「零依赖 Python 脚本 + 纯函数引擎」，可以嵌入四种位置：写作技能、生成流水线、API 中间件、CI。

## 1. 与写作技能组合（推荐）

以 `webnovel-crafter` 为例，在「生成前」与「生成后」各插一步：

```
读取大纲/记忆
  → 读取 compliance/rules.json（生成规则摘要）
  → 用 pre-generation-constraint.md 组装约束
  → 逐章生成（思考过程 + 正文同口径）
  → 写入 output/
  → apply --in output/ --in-place --map-json ... --rewrite-queue ...
  → 处理 rewrite-queue（sentence-rewrite.md）→ 回填 rewrite-map.md
  → verify --in output/（零残留才继续下一章）
```

要点：

- 规则摘要不要每次全量注入；只注入当前 `profile` 命中的分类 + Top 30 高频词。
- 每章生成后立即 `apply`，不要等全书写完——越晚改，L3 的上下文代价越大。
- `rewrite-map.json` 跟着项目走，换机器/换会话仍然一致。

## 2. 生成流水线（批处理）

```bash
python <skill>/scripts/compliance_cli.py apply \
  --rules compliance/rules.json \
  --in drafts/ \
  --out build/ \
  --report build/scan-report.md \
  --format markdown
```

- 输入目录递归，输出目录保持相对结构。
- 不写原目录就不需要 `.bak`；`--out` 与 `--in-place` 互斥。
- 先 `--dry-run --diff` 预演，再正式跑。

## 3. API 中间件（非流式）

```python
from compliance_core import load_rule_pack, scan_text, apply_replacements

PACK = load_rule_pack("compliance/rules.json")

def sanitize(text: str) -> str:
    matches = scan_text(text, PACK)
    return apply_replacements(text, matches, PACK).text
```

- `RulePack` 在进程启动时加载一次，不要每个请求读盘。
- 规则包更新后用文件 mtime 或版本号触发重载。
- 纯函数、无全局状态，可并发调用（`RulePack` 只读）。

## 4. 流式中间件（按句/按窗口）

见 `output-channels.md` 第 4 节的 `StreamSanitizer`。生产建议：

- 优先**按句缓冲**（`。！？!?\n`）：实现简单，漏检率最低，代价是延迟一个句子。
- 需要低延迟时用「最长模式长度 − 1」窗口，并把窗口尾部与下一次输入拼接后再判定。
- 无论哪种方案，**最后都要在落库/发布前对完整文本再 `verify` 一次**，流式只是体验优化，不是合规保证。

## 5. CI 门禁

```yaml
- name: compliance verify
  run: python skills/content-compliance-rewriter/scripts/compliance_cli.py verify \
       --rules compliance/rules.json --in content/ --quiet
```

- 退出码 `1` 即阻断合并。
- 同时把 `scan --format json --report compliance/scan-report.json` 作为构建产物归档，便于追溯。
- 规则包变更也要跑 `lint --strict`。

## 6. 多语言

- 归一化用 `NFKC + lower`，对拉丁/全角有效；CJK 基本不受影响。
- 英文模式自动词边界（避免 `ass` 命中 `class`）。
- 日文假名/韩文不做额外折叠；需要时在 `variants` 里显式列等价写法。
- 从右到左语言（阿拉伯语/希伯来语）未做特殊处理，替换区间仍按字符索引工作，但排版需自行验证。

## 7. 与编辑器/Agent 工具链

- `assets/rules.schema.json` 可被 VS Code JSON Schema 引用，编辑时实时校验字段。
- `scan --format json` 的输出适合喂给 Agent 做「逐条判断是否误伤」。
- `rewrite-queue.md` 是 Agent 的输入清单；处理完记得回写 `rewrite-map.md`，否则下次还会进队列。

## 8. 常见集成错误

| 错误 | 后果 | 修正 |
| --- | --- | --- |
| 每个请求重新 `load_rule_pack` | IO 放大、延迟抖动 | 进程级缓存 |
| 只处理正文，不处理标题/摘要 | 元信息泄漏 | 所有面向终端字段都过引擎 |
| 在替换前做分词/高亮 | 索引错位 | 先替换再渲染 |
| 把 `--in-place` 用在 git 工作区且不看 diff | 误改难回滚 | 先 `--dry-run --diff`，保留 `.bak` |
| 流式逐 token 替换 | 跨 token 词漏检 | 缓冲窗口/按句 |
| 规则包用 CRLF 手改后 JSON 解析失败 | 启动报错 | 用 `lint` 预检，编辑器保存为 UTF-8 |
