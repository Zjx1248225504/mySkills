# 规则包 Schema 与合并语义

规则包是一个 JSON 文件（UTF-8）。完整 JSON Schema 见 `assets/rules.schema.json`；本文解释**字段语义、合并顺序与冲突裁决**，这些是脚本真正执行的契约。

## 1. 顶层结构

```json
{
  "schemaVersion": 1,
  "extends": ["./lexicon.base.json"],
  "meta": {
    "name": "都市悬疑-项目规则",
    "language": "zh-CN",
    "profile": ["novel", "urban", "suspense"],
    "description": "用于连载正文的降敏规则"
  },
  "defaults": {
    "strategy": "replace",
    "maskChar": "*",
    "priority": 50,
    "ignoreSpaces": true,
    "rewriteMarker": "【待改写】"
  },
  "whitelist": [
    { "pattern": "杀死癌细胞", "type": "literal", "reason": "医学术语" }
  ],
  "rules": []
}
```

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `schemaVersion` | integer | 是 | 当前只支持 `1`；未来不兼容变更会递增 |
| `extends` | string[] | 否 | 相对**本文件所在目录**的规则包路径；深度优先加载，先 base 后自身 |
| `meta.name` | string | 否 | 报告里显示的规则包名 |
| `meta.language` | string | 否 | 默认 `zh-CN`，仅用于展示 |
| `meta.profile` | string[] | 否 | 题材/风格叠加键，决定 `styles` 与 `profiles` 是否生效 |
| `meta.description` | string | 否 | 用途说明 |
| `defaults.strategy` | enum | 否 | 缺省策略，默认 `replace` |
| `defaults.maskChar` | string | 否 | `mask` 策略的遮盖字符，默认 `*`（取第一个字符） |
| `defaults.priority` | integer | 否 | 缺省优先级，默认 `50`，越大越优先 |
| `defaults.ignoreSpaces` | boolean | 否 | 匹配时是否忽略空格/制表符/全角空格，默认 `true` |
| `defaults.rewriteMarker` | string | 否 | `apply --mark` 插入的标记，默认 `【待改写】` |
| `whitelist` | object[] | 否 | 全局白名单，命中整体丢弃 |
| `rules` | object[] | 是 | 规则列表（可为空数组） |

`defaults.maxPasses` 不提供：替换只做一遍，靠「已替换片段不回扫 + 自污染检查」保证幂等，避免递归替换失控。

---

## 2. 规则字段

```json
{
  "id": "violence.kill.01",
  "category": "violence",
  "severity": 3,
  "type": "literal",
  "pattern": "杀死",
  "variants": ["殺死", "杀 死"],
  "profiles": ["novel"],
  "strategy": "replace",
  "replacement": "了结",
  "alternatives": ["解决", "放倒"],
  "styles": { "xuanhuan": "斩落", "urban": "做掉" },
  "priority": 60,
  "enabled": true,
  "wordBoundary": null,
  "note": "保留致死强度，不弱化为『打伤』"
}
```

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `id` | string | 是 | **全局唯一**；`extends` 合并时同名 id 由子包整体覆盖 |
| `category` | string | 是 | 分类键，用于报告汇总与 `--categories` 过滤；建议用内置分类（见 `categories.md`） |
| `severity` | integer 0–5 | 否 | 严重级，默认 `2`；`--min-severity` 按此过滤 |
| `type` | `literal` \| `regex` | 否 | 默认 `literal` |
| `pattern` | string | 是 | 原文或正则；正则在**归一化视图**上执行（已转小写） |
| `variants` | string[] | 否 | 仅 `literal`：等价写法（繁体、加空格、异体字） |
| `profiles` | string[] | 否 | 规则生效的 profile；为空表示全部生效；与 `meta.profile` 有交集才生效 |
| `strategy` | enum | 否 | `mask` / `replace` / `alternatives` / `rewrite` / `keep`；缺省取 `defaults.strategy` |
| `replacement` | string | 视策略 | `replace` 必填；其他策略作为兜底 |
| `alternatives` | string[] | 否 | `alternatives` 策略的候选池；也用于 `rewrite` 的建议 |
| `styles` | object | 否 | `profile → 替换词`；按 `meta.profile` 顺序取**第一个命中**的键 |
| `priority` | integer | 否 | 冲突裁决用，越大越优先，缺省 `defaults.priority` |
| `enabled` | boolean | 否 | 默认 `true`；`false` 时规则完全不参与匹配 |
| `wordBoundary` | boolean \| null | 否 | `null` = 自动：纯 ASCII 字母数字开头的模式强制词边界；中文无影响 |
| `note` | string | 否 | 替换理由；`lint` 对 `keep` 策略要求填写 |

### 取值约束

- `mask`：`replacement`/`alternatives` 可省略，输出 `maskChar` 重复「原命中长度」次。
- `replace`：`replacement` 或 `styles` 至少一个；`styles` 命中时优先于 `replacement`。
- `alternatives`：候选池至少 1 项；按稳定哈希选词（见下）。
- `rewrite`：不改原文，只进待改写队列；建议给 `replacement` 或 `alternatives` 作为「建议替换」。
- `keep`：只统计。用于观察期或「语义敏感但词面可接受」的条目，**必须**写 `note`。

---

## 3. `extends` 合并语义

加载顺序：深度优先解析 `extends`（按数组顺序），再合并自身。

| 部分 | 合并规则 |
| --- | --- |
| `schemaVersion` | 必须全部为 `1`，否则报错 |
| `rules` | 按 `id` 合并：子包覆盖 base 同 id 规则（**整体替换，不做字段级 merge**）；新 id 追加到末尾 |
| `whitelist` | 拼接（base 在前）；重复项由 `lint` 告警，扫描阶段重复无害 |
| `defaults` | 逐键覆盖：子包显式写的键覆盖 base |
| `meta` | 逐键覆盖；`profile` 拼接去重（子包在前） |
| `extends` | 不继承；只用于加载期 |

**成环检测**：解析路径栈中出现重复的绝对路径立即报错（`E-EXTENDS-CYCLE`）。
**缺失文件**：报错并终止加载（`E-EXTENDS-MISSING`），不要静默跳过——静默跳过会让规则悄悄失效。

> 相对路径以**声明 `extends` 的那个文件**所在目录为基准，不是 CWD。这样规则包整体搬目录仍然可用。

---

## 4. 冲突裁决

同一段原文可能同时命中多条规则（如「杀死」同时命中「杀」和「杀死」）。裁决顺序：

1. **白名单优先**：命中区间完全落在任一白名单区间内 → 丢弃。
2. **起点升序**：越靠前的命中优先（避免后出现的长词抢走前面的短词）。
3. **优先级降序**：`priority` 大的优先。
4. **长度降序**：同起点同优先级取最长（「杀死」优于「杀」）。
5. **严重级降序**：更严重的先处理。
6. **id 升序**：最后兜底，保证结果确定。

选中的区间之间不重叠；一旦接受某区间，与之重叠的后续候选全部丢弃。**不做多轮替换**。

### 示例

原文：`他一刀杀死了对方。`

| 规则 | pattern | priority | 结果 |
| --- | --- | --- | --- |
| `violence.kill.01` | 杀死 | 60 | ✅ 命中 |
| `violence.kill.02` | 杀 | 50 | ❌ 与上一区间重叠 |
| `violence.kill.03` | 死了 | 80 | ❌ 起点在后，且与已接受区间重叠 |

> 若希望「死了」优先，应提高其 `priority` 并让它从更早的起点匹配，或改写规则模式。裁决不会为了高优先级而回退已接受的更早起点——这是刻意的确定性取舍。

---

## 5. `alternatives` 稳定选词

目的：同一敏感词在同一项目内**永远**落到同一个替换词，避免「这章叫放倒、下章叫解决」。

```
index = int(sha1(f"{rule.id}|{归一化命中文本}|{命中的 style 键 或空串}").hexdigest(), 16) % len(alternatives)
```

- 使用 SHA-1 而非 Python `hash()`（后者进程间随机化，结果不可复现）。
- 参与哈希的是**归一化后的命中文本**（全半角/大小写/零宽已折叠），所以「杀 死」与「杀死」选到同一个词。
- 人工不满意时，不要改哈希；把最终选择写入 `rewrite-map.json`（`source → target`），映射优先级高于所有规则。

---

## 6. 白名单

```json
{ "pattern": "杀死癌细胞", "type": "literal", "reason": "医学术语" }
```

| 字段 | 说明 |
| --- | --- |
| `pattern` | literal 或 regex |
| `type` | `literal`（默认）/ `regex` |
| `reason` | 必填（`lint` 告警），解释为什么放过 |
| `profiles` | 可选；为空表示全局 |

白名单区间**覆盖式**丢弃：只要命中完整落在白名单区间内就丢弃。跨出白名单边界的命中不会被放过（例如白名单「杀死癌细胞」，原文「杀死癌细胞后自杀」中的「自杀」仍会命中）。

规则级白名单不存在——统一放全局，便于审计。需要「只在某题材放过」时用 `profiles`。

---

## 7. 版本迁移

- `schemaVersion` 不匹配 → 直接报错，不做猜测性兼容。
- 新增字段必须可选且有默认值；删除/重命名字段才递增版本。
- 迁移步骤：复制旧包 → 改 `schemaVersion` → `lint` → 抽样 `scan` → 替换项目 `compliance/rules.json`。
- `lexicon.base.json` 可以整体替换为团队词库；只要保持 schema 一致，`extends` 无需改动。
