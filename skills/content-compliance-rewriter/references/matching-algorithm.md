# 匹配算法

目标：在**不改变原文其他字符**的前提下，稳定地找出所有需要替换的区间，并能把归一化视图上的位置精确映射回原文。

## 1. 为什么需要归一化视图

直接对原文匹配会漏掉常见规避写法：

- 全角/半角：`ＡＢＣ` vs `ABC`
- 大小写：`Kill` vs `kill`
- 零宽字符：`杀\u200b死`
- 插入空格：`杀 死`
- 异体/繁体：`殺死`（用 `variants` 显式声明，不做自动繁简转换）

做法：构造归一化字符串，并维护 `norm_index → orig_index` 映射。

```python
ZERO_WIDTH = "\u200b\u200c\u200d\u2060\ufeff\u00ad"

def normalize_with_map(text):
    chars, index_map = [], []
    for i, ch in enumerate(text):
        if ch in ZERO_WIDTH:
            continue
        folded = unicodedata.normalize("NFKC", ch).lower()
        for c in folded:
            if c in ZERO_WIDTH:
                continue
            chars.append(c)
            index_map.append(i)
    return "".join(chars), index_map
```

### 关键约束

- **逐字符折叠**：`NFKC` 可能把 1 个字符扩成多个（如连字），所以不能假设 `len(norm) == len(text)`，必须用映射。
- **映射粒度是字符索引**：命中 `[n_start, n_end)` 回落到原文 `[index_map[n_start], index_map[n_end-1] + 1)`。
- **不跨段落**：归一化只跳过零宽与（可选的）行内空格，不跳过 `\r\n`。跨行匹配会把两段无关文本连起来，风险远大于收益。

### 两个视图

| 视图 | 处理 | 用途 |
| --- | --- | --- |
| `view_a` | NFKC + 小写 + 去零宽，**保留空格** | 主匹配、正则、ASCII 词边界 |
| `view_b` | 在 `view_a` 基础上再去掉 `空格 / \t / \u3000 / \u00a0` | 仅当 `ignoreSpaces=true` 时构造，对抗「杀 死」 |

两个视图各自带映射。同一 `(rule, orig_start, orig_end)` 只保留一次。

> `view_b` 不会跨行：`\r\n` 不在忽略集合里，所以「上一段结尾 + 下一段开头」不会被拼成一个词。

---

## 2. Aho–Corasick 多模式匹配

规则数可能上百，逐条 `str.find` 是 O(规则数 × 文本长度)。改用 AC 自动机：

- **构建**：所有 literal 模式（含 `variants`）插入 Trie；BFS 建 `fail` 指针；节点汇聚输出列表。
- **匹配**：单次扫描文本，沿 `fail` 链收集所有在该位置结束的模式。
- **复杂度**：构建 `O(Σ|pattern|)`，匹配 `O(n + 命中数)`。
- **负载**：每个模式携带 `(rule, pattern_text)`，同一条规则可有多个模式。

归一化后 ASCII 已转小写，所以 AC 天然大小写不敏感。

### 词边界（仅 ASCII）

模式以 `[A-Za-z0-9_]` 开头或结尾时，检查原文相邻字符：

- 前一个字符是 `[A-Za-z0-9_]` → 不成立；
- 后一个字符是 `[A-Za-z0-9_]` → 不成立。

这样 `ass` 不会命中 `class`，`kill` 不会命中 `skillful`。中文模式不受影响。
可用规则字段 `wordBoundary: false` 关闭，或 `true` 对非 ASCII 也强制（一般不需要）。

---

## 3. 正则规则

- 在 `view_a` 上执行（NFKC + 小写 + 去零宽），因此**正则里不要写大写字母**。
- 命中区间同样经映射回落原文。
- 不使用 `re.IGNORECASE`（已小写），避免 Unicode 大小写折叠差异；固定启用 `re.MULTILINE`，因此 `^` / `$` 按行匹配。
- 正则规则不参与 AC；逐条 `finditer`。规则数量应控制（建议 < 50 条），否则考虑改写成 literal + variants。
- `lint` 会拒绝明显危险的嵌套量词（如 `(.*)+`、`(.+)*`、`(a|b)+` 外层再套量词），并限制单条长度。

---

## 4. 白名单

白名单与规则同样构造 literal AC（或逐条正则），得到一组原文区间。

取舍：**命中区间完全落在某个白名单区间内才丢弃**。

```
cand.start >= wl.start and cand.end <= wl.end  → drop
```

不做「部分重叠就放过」——那会让「杀死癌细胞」白名单把紧邻的「杀死」也放过。

白名单在冲突裁决**之前**应用，减少候选数量。

### 多库隔离

白名单带 `library` 标记：候选命中只与**同库**白名单区间比较。`base.db` 放行「杀死癌细胞」不会让 `novel.db` 的「杀死」也漏过。

---

## 5. 冲突消解

多库合并后，候选集来自不同库，键必须带库名：`(rule.library, rule.id, orig_start, orig_end)`，按此四元组去重（跨库允许 id 重名，不能只用 `rule.id`）。

排序键（升序）：

```
(start, -priority, -(end - start), -severity, library_rank, rule.id)
```

`library_rank` 是 `--db` 的出现顺序：同优先级、同长度、同严重级时，先传入的库优先，保证结果稳定可解释。

贪心扫描：

```python
accepted = []
last_end = -1
for cand in sorted(candidates, key=sort_key):
    if cand.start < last_end:
        continue          # 与已接受区间重叠
    accepted.append(cand)
    last_end = cand.end
```

因为已按起点升序，只需比较 `last_end`；已接受区间之间不会重叠。

### 为什么不是「按优先级全局排序」

若按优先级全局排序，一个高优先级的长词可能从中间截断前面的短词，导致前文语义被撕开。**起点优先**保证文本从左到右稳定推进，符合「最小改动、可解释」的要求。

---

## 6. 占位符化与保护区间

`tokenize` 不把替换词写进文章，而是按命中区间切片拼接占位符：

```python
parts, cursor = [], 0
for m in accepted:
    parts.append(escape(text[cursor:m.start]))
    parts.append(f'${{{{"{m.library}"."{m.rule_id}"}}}}' if m.action != "keep" else text[m.start:m.end])
    cursor = m.end
parts.append(escape(text[cursor:]))
```

因此**占位符内部不会被二次匹配**，保证：

- ASCII 规则 id（如 `kill`）不会触发新命中；
- 原文已有的 `${{` 与 `\${{` 视为保护区间，重复 `tokenize` 结果一致（幂等）；
- `keep` 保留原文，仅报告监控。

渲染阶段单独执行：

- 解析占位符 → 查 `(库名, 规则id)` → 取 `replacement`/`styles`/`alternatives`；
- 渲染结果**不再回扫**。如果替换词本身违规，脚本不会自动纠正，用 `db check` 的「自污染检查」在规则阶段拦住：
  - `replacement` / `alternatives` / `styles` 的每个值，归一化后不得包含任何**启用的 literal 规则模式**（含自身模式）。
  - 正则规则无法做完整判定，只做「字面包含」启发式检查并告警。

---

## 7. 边界与性能

| 场景 | 行为 |
| --- | --- |
| 空文本 / 无规则 | 返回空结果，不报错 |
| 命中长度 0（正则） | 丢弃，避免无限插入 |
| 文本含 `\r\n` | 原样保留，不参与跨行匹配 |
| 20 万字符 + 500 条规则 | 目标 < 5 秒（AC 线性扫描；实际通常 < 1 秒） |
| 超大文件（> 50 MB） | 建议先分章；脚本按文件整体读入，不做流式 |

### 调试建议

- `scan --format json` 看 `library/ruleId/start/end/text`，确认区间与归属是否正确。
- 命中异常时先检查：是否被同库白名单覆盖、是否被同起点更长规则抢走、是否 `profiles` 未命中、是否被更高优先级库抢走。
- 归一化问题用「全角 + 零宽 + 空格」三种变体各造一条用例回归。
- 占位符无法渲染时，用 `db list --db 库名=路径` 确认规则 id 是否存在。
