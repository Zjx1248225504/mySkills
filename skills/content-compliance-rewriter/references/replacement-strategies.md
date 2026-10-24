# 分层替换策略

替换不是「删除敏感词」，而是**用合规表达承担原来的叙事功能**。策略从轻到重分四层，默认只做 L1；只有词级替换会破坏语义时才升级。所有策略都落在 SQLite 规则的 `strategy` 字段上，文章里只出现占位符。

## 0. 选择器

```
命中
 ├─ 平台硬禁 / 必须消失 / 无自然替代表达 ──────→ L0 mask
 ├─ 有稳定同义或委婉表达 ────────────────────→ L1 replace
 ├─ 同一词在不同语境/风格需要不同表达 ────────→ L2 alternatives（+ styles）
 └─ 词级替换导致语法、指代、因果、强度断裂 ──→ L3 rewrite（Agent 改写）
```

辅助判断：

| 问题 | 是 → |
| --- | --- |
| 替换后句子还成立吗？（主谓宾、量词、被动） | 否 → L3 |
| 替换后「他/她/它」指代仍然唯一吗？ | 否 → L3 |
| 替换后动作强度与原文一致吗？ | 否 → L2/L3 |
| 替换词在本书其他章节有既定用法吗？ | 是 → 更新库中该规则的 `replacement` |
| 该词是角色口头禅/世界观专名吗？ | 是 → L2 + `styles`，不要逐章换 |

---

## 1. L0 等长遮盖（`mask`）

```sql
INSERT INTO rules (id, category, severity, pattern, strategy, note)
VALUES ('platform.hard.01', 'platform', 5, '违禁词', 'mask', '平台硬禁，必须消失');
```

- tokenize 输出 `${{"库"."platform.hard.01"|len=3}}`；render 输出 `maskChar × 3`。
- `len` 是本次命中的原文字数；缺 `len` 时渲染判为不可解析。
- `maskChar` 取所属库的 `defaults.maskChar`，默认 `*`；可用 `×`、`□`。
- 适用：平台硬禁、无法自然改写、必须让原词完全消失。

> 遮盖是「止损」不是「改写」。一段话出现三个 `***`，说明该段应走 L3。

---

## 2. L1 词级替换（`replace`）

```sql
UPDATE rules SET replacement = '了结' WHERE id = 'violence.kill.01';
```

要求：

- **词性一致**：动词换动词、名词换名词。
- **强度匹配**：`杀` 不能换成 `推开`；`尸体` 不能换成 `身影`。
- **搭配成立**：`捅进` → `没入`（「刀没入胸口」成立）；`砍下` → `落下` 不成立（缺施动）。
- **不引入新歧义**：`解决` 在悬疑语境可能指「杀人」，商务语境只是「处理」，按题材判断。

### 常见反例

| 原文 | 错误替换 | 问题 | 更好的做法 |
| --- | --- | --- | --- |
| 他把刀捅进对方胸口 | 他把刀放进对方胸口 | 动作不成立 | `没入` / `送入` |
| 尸体倒在血泊里 | 身体倒在红色液体里 | 语域突变、出戏 | `人倒在暗处`（L3 改句） |
| 她杀了他 | 她解决了他 | 悬疑可读，言情歧义 | 拆规则或用 `alternatives` |
| 血流了一地 | 液体流了一地 | 信息量丢失 | `地面洇开一片深色`（L3） |

> 落点是**库中的 `replacement`**。改一次，所有引用该规则的占位符在下次 `render` 时同步更新。

---

## 3. L2 短语级与风格选词（`alternatives` + `styles`）

### 3.1 `alternatives`：稳定哈希

```sql
INSERT INTO rules (id, category, severity, pattern, strategy, alternatives, note)
VALUES ('violence.hit.01', 'violence', 2, '揍', 'alternatives',
        '["教训","收拾","招呼"]', '按命中位置稳定选词');
```

- 选词：`sha1(rule.id | 归一化命中文本 | style键)` 取模，**跨章节稳定**。
- 同一词在不同语境需要不同词时，不要靠随机；用 `styles` 或拆成多条不同 `pattern` 的规则。
- 渲染时若 `replacement` 非空，优先用 `replacement`；因此需要哈希轮换时把 `replacement` 留空。

### 3.2 `styles`：题材/风格叠加

```sql
UPDATE rules SET styles = '{"xuanhuan":"斩落","urban":"做掉","suspense":"除掉"}'
WHERE id = 'violence.kill.01';
```

- 按 `profile` 顺序取第一个命中的键。
- **仅当 `replacement` 为空时** `styles` 才生效（一个库 = 一种风格，通常直接改 `replacement` 更直观）。
- 风格词必须符合世界观：玄幻用 `斩落`，都市用 `做掉`，不要反过来。

### 3.3 一致性的两道保险

1. `alternatives` 的稳定哈希（自动、无需维护）；
2. 库中唯一 `replacement`（人工拍板，所有文章共用）。

不再有 `rewrite-map.json`：需要「这本书一律用某个词」时，直接改该规则的 `replacement`。

---

## 4. L3 句级改写（`rewrite`）

```sql
INSERT INTO rules (id, category, severity, pattern, strategy, replacement, note)
VALUES ('gore.intestine.01', 'gore', 4, '肠子流了一地', 'rewrite',
        '场面惨烈', '词级替换无法保留画面，需整句改写');
```

脚本行为：

- tokenize 也写占位符（`${{"库"."gore.intestine.01"}}`），并写入 `rewrite-queue.md`（文件:行:列、上下文、库中建议）。
- render 输出库中建议文本；`verify` 因存在 `rewrite` 占位符而退出 `1`，要求人工复核。
- Agent 按 `assets/prompts/sentence-rewrite.md` 改写，人工确认后**更新库中该规则的 `replacement`**，再重渲染。

### 什么时候必须升级到 L3

- 替换后**动作不可执行**（缺施动者/工具/对象）。
- 替换后**指代不唯一**（两个「他」变一个）。
- 替换后**因果断裂**（因为 A 所以 B，A 被换没了）。
- 替换后**信息量丢失**（死/伤/失踪的差别影响后续剧情）。
- 替换后**情绪强度失真**（高潮写成日常）。
- 一句话需要同时换 3 个以上词，读起来像机器翻译。

### L3 改写的最小要求

1. 保留该句在场景中的**功能**（推进/转折/揭示/情绪）。
2. 保留**人物动机与关系**。
3. 保留**可被后文引用的信息**（谁受伤、丢了什么、谁看见）。
4. 不新增原文没有的信息。
5. 改写长度与原文同量级（±50%），避免破坏章节节奏。

---

## 5. `keep`：只监控

```sql
UPDATE rules SET strategy = 'keep', note = '历史引用，删改会破坏时间线；仅统计'
WHERE id = 'observe.01';
```

- 不修改文本，只在报告里计数；tokenize 保留原文。
- 必须有 `note`，否则 `db check --strict` 告警。
- 适合灰度上线、观察误伤、处理法条引用/医学语境。

---

## 6. 自污染与幂等

`db check` 会检查每个替换词（`replacement` / `alternatives` / `styles`）归一化后是否包含**任何启用规则的模式**：

```
pattern "杀"  replacement "杀手"   → 替换后仍含「杀」→ 错误
pattern "血"  replacement "血色"   → 同样错误
```

原因：渲染结果不再回扫，含敏感词的替换词会直接漏到终稿；`verify` 会报残留，但那时已经渲染过。

修复方式：

- 换成不含任何模式的词（`杀手` → `刺客`）；
- 或把冲突规则设为 `keep`/更低优先级（慎用，容易掩盖问题）；
- 或把替换词加入白名单（仅当它确实应被放过）。

**幂等自检**：

1. `tokenize` 两次，第二次 `changed == false`、占位符数量不变；
2. `render` 后再次 `tokenize`，应只剩 `keep` 命中（或零命中）。

回归测试必须覆盖。
