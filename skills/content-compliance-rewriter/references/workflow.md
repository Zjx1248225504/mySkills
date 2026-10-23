# 端到端工作流

本文给出从「拿到一个内容项目」到「零残留交付」的完整路径，包含每阶段的输入、输出、人工确认点与失败处理。

## 总览

| 阶段 | 输入 | 输出 | 谁来拍板 |
| --- | --- | --- | --- |
| ① 规则规划 | 平台规则/团队词库/题材与风格 | `compliance/rules.json` + `lexicon.base.json` | 人（内容负责人） |
| ② 生成前约束 | 规则摘要 | 写作提示词（禁用词 + 首选替换） | Agent 执行，人抽检 |
| ③ 生成 | 约束 + 大纲/上下文 | 草稿（思考过程 + 正文） | Agent |
| ④ 扫描/替换/复查 | 草稿 + 规则包 | 替换后文本 + 报告 + 待改写队列 | 脚本，人复核 |
| ⑤ 句级改写回填 | 待改写队列 + 前后文 | 改写句 + `rewrite-map.md` 记录 | Agent 起草，人确认 |

> ①⑤ 是**人工确认点**，不要跳。规则错了会把整本书改坏；L3 改写的语义责任不能交给正则。

---

## ① 规则规划

1. 在**内容项目根目录**执行 `init`（而不是技能目录）：

   ```bash
   python <skill>/scripts/compliance_cli.py init --dest . --profile novel,urban
   ```

2. 决定三层范围：

   - **分类**：只需处理本项目会出现的类别（`--categories` 可后续收窄）。
   - **严重级**：`0` 观察、`1` 轻微、`2` 一般、`3` 明显、`4` 严重、`5` 硬禁。生产先用 `--min-severity 2` 跑一轮，确认误伤率。
   - **风格**：`meta.profile` 决定 `styles` 叠加层；同一规则在 `xuanhuan` 与 `urban` 下可以落到不同替换词。

3. 给每条规则写 `note`，说明**为什么这样换**（保留动作强度？避免指代歧义？平台硬禁？）。`note` 会进入报告，是后续复核的依据。

4. 跑 `lint`：

   ```bash
   python <skill>/scripts/compliance_cli.py lint --rules compliance/rules.json --strict
   ```

   必须零错误。典型必须修的问题：

   - 替换词自己又命中规则（会破坏幂等，还可能引入新违规）；
   - 两条同优先级规则命同一片段（谁生效不可预期）；
   - 正则写了嵌套量词（有灾难性回溯风险）。

5. **基线抽样**：拿 3–5 段代表性文本跑 `scan`，人工看命中是否合理。误伤（如医学语境「杀死癌细胞」）加入 `whitelist` 或 `keep`。

### 失败处理

| 现象 | 处理 |
| --- | --- |
| `extends` 找不到 | `init` 会把 `lexicon.base.json` 复制到 `compliance/`；确认相对路径以 `rules.json` 所在目录为基准 |
| 大量误伤 | 先缩小 `--categories`/提高 `--min-severity`，再补白名单，最后才改规则 |
| 替换后语义变弱 | 把该规则升级为 `alternatives` 或 `rewrite`，不要用更「安全」但更模糊的词硬顶 |

---

## ② 生成前约束

取 `assets/prompts/pre-generation-constraint.md`，填入：

- **禁用词**：按分类列，最多 30 条，不要一次塞几百条（会稀释注意力）。
- **首选替换表**：`原词 → 替换词`，与 `rules.json` 一致。只给禁用词不给替换词，模型会自由发挥。
- **风格委婉语**：当前 `profile` 命中 `styles` 的条目单独列一节。
- **L3 边界**：允许为避词调整句式，但禁止删情节、改因果、换人物动机。
- **双通道声明**：思考过程与最终回答都使用替换词表。

约束提示词应短（< 500 字），长清单改用「按需查表」：告诉模型规则包路径与查询方式。

---

## ③ 生成

- 思考过程 / 草稿 / 最终正文使用同一套映射；不要在正文里解释「这里本来想写 X」。
- 需要世界内设定的题材（玄幻、科幻），把替换词当作**设定词**使用，首次出现可自然带出，不要反复加引号。
- 流式输出场景按 `references/integration.md` 的缓冲方案处理，避免跨 token 的词被拆开漏检。

---

## ④ 扫描 / 替换 / 复查

### 4.1 先体检

```bash
python <skill>/scripts/compliance_cli.py scan --rules compliance/rules.json --in chapters/ \
  --format markdown --report compliance/scan-report.md
```

有命中退出码 `1`。报告按分类汇总 + 逐条明细（文件:行:列、规则、严重级、上下文、建议）。

### 4.2 预演

```bash
python <skill>/scripts/compliance_cli.py apply --rules compliance/rules.json --in chapters/ \
  --in-place --dry-run --diff
```

`--dry-run` 不写文件，只打印 diff。逐段检查：

- 是否有**语法断裂**（量词、被动、主谓搭配）；
- 是否有**指代歧义**（「他」在两处替换后指向不明）；
- 是否**强度失真**（重伤写成擦伤、死亡写成昏迷）。

### 4.3 正式替换

```bash
python <skill>/scripts/compliance_cli.py apply --rules compliance/rules.json --in chapters/ \
  --in-place \
  --map-json compliance/rewrite-map.json \
  --rewrite-queue compliance/rewrite-queue.md \
  --report compliance/scan-report.md
```

行为：

- 就地写入前生成 `文件.bak`；编码与换行原样保留（UTF-8/BOM、CRLF/LF）。
- 已替换片段不回扫；同一输入重复执行结果一致。
- `strategy: "rewrite"` 的命中不改原文，进入待改写队列；`keep` 只统计。
- `--mark` 会在 rewrite 命中处插入 `【待改写】`（默认关闭，避免污染正文）。

### 4.4 复查

```bash
python <skill>/scripts/compliance_cli.py verify --rules compliance/rules.json --in chapters/
```

零残留退出 `0`；有残留退出 `1`。残留通常来自：

1. 替换词自身命中另一条规则（`lint` 应提前拦住）；
2. 白名单过宽，把该改的也放过了；
3. L3 项还没改；
4. 新增文本没跑过 apply。

---

## ⑤ 句级改写与回填

对队列中每一项：

1. 取**前后各 2 段**作为上下文，用 `assets/prompts/sentence-rewrite.md` 改写。
2. 检查 S1–S7（`references/narrative-continuity.md`）：指代、行为可执行、因果链、信息量、情绪强度、角色声音、无残留。
3. 在 `compliance/rewrite-map.md` 的「句级改写」表登记：章节、原句、改写、理由、情节功能、状态（待确认/已确认）。
4. 已确认的**词级**映射写入 `rewrite-map.json`（`source`/`target`），后续 `apply` 会以最高优先级使用它，保证全书一致。
5. 再跑 `verify`，直到零残留。

### 人工确认点

- L3 改写**必须**人工过一遍：脚本无法判断「这句话删掉后伏笔还在不在」。
- 涉及角色死亡/伤残/亲密关系的关键句，改写后要回看前后 3 章，确认后续情节没有悬空。

---

## 交付清单

- [ ] `lint` 零错误（`--strict` 零警告）
- [ ] `verify` 零残留
- [ ] `scan-report.md` 已归档，命中分类与数量可解释
- [ ] `rewrite-map.md` 的 L3 表全部为「已确认」
- [ ] 抽样 3 段朗读，无语法断裂与指代歧义
- [ ] 备份 `.bak` 保留到人工复核完成后再清理
- [ ] 未提交代码/未推送（除非用户明确要求）
