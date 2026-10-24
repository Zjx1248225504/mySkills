# 端到端工作流

从「拿到一个内容项目」到「零残留交付」的完整路径，包含每阶段输入、输出、人工确认点与失败处理。规则与替换词统一存放在你维护的 SQLite 语料库中，文章产物只保留占位符。

## 总览

| 阶段 | 输入 | 输出 | 谁来拍板 |
| --- | --- | --- | --- |
| ① 建库 | 平台规则 / 团队词库 / 题材风格 | 一个或多个 `.db`（可 `--seed base` 起步） | 人（内容负责人） |
| ② 生成前约束 | 库导出的规则摘要 | 写作提示词（禁用词 + 首选替换） | Agent 执行，人抽检 |
| ③ 生成 | 约束 + 大纲/上下文 | 草稿（思考过程 + 正文） | Agent |
| ④ tokenize | 草稿 + 库 | 占位符制品 + 报告 + L3 队列 | 脚本，人看 diff |
| ⑤ render / verify | 占位符制品 + 库 | 最终纯文本 + 复查报告 | 脚本 |
| ⑥ L3 回填 | L3 队列 + 前后文 | 更新库中建议文本 → 重渲染 | Agent 起草，人确认 |

> ①⑥ 是**人工确认点**。库改错会把整本书改坏；L3 的语义责任不能交给正则。

---

## ① 建库

在内容项目根目录（不是技能目录）建库，库文件放到项目自己的 `db/`：

```bash
python <skill>/scripts/compliance_cli.py init --dest .
python <skill>/scripts/compliance_cli.py db init --db novel=./db/novel.db --seed base \
  --profile novel,urban
```

决定三件事：

- **风格**：一个库 = 一种风格。同一批文章需要两套用词时，建两个库并在命令里同时传 `--db`。
- **分类**：只用本项目会出现的类别（`--categories` 可再收窄）。
- **严重级**：生产先用 `--min-severity 2` 跑一轮，确认误伤率后再降。

给每条规则写 `note`，说明为什么这样换；`keep` 规则必须写。然后体检：

```bash
python <skill>/scripts/compliance_cli.py db check --db novel=./db/novel.db --strict
```

必须零错误。典型必须修的问题：

- 替换词自己又命中规则（破坏幂等并可能引入新违规）；
- 同一库内同优先级重复 pattern（谁生效不可预期）；
- 正则嵌套量词（灾难性回溯风险）；
- 白名单缺 `reason`。

**基线抽样**：拿 3–5 段代表性文本跑 `scan`，人工确认命中合理；误伤（如「杀死癌细胞」）加白名单或 `keep`。

### 失败处理

| 现象 | 处理 |
| --- | --- |
| `语料库不存在` | 检查 `--db 名=路径`；路径按当前工作目录解析 |
| `schema_version=1` / 版本不符 | 旧库需按 `references/db-schema.md` 手工迁移，脚本不自动改表 |
| 大量误伤 | 先缩小 `--categories`/提高 `--min-severity`，再补白名单，最后才改规则 |
| 替换后语义变弱 | 把该规则升级为 `alternatives` 或 `rewrite`，不要用更模糊的词硬顶 |

---

## ② 生成前约束

取 `assets/prompts/pre-generation-constraint.md`，填入从库导出的摘要：

```sql
SELECT category, pattern, strategy, replacement FROM rules WHERE enabled = 1 ORDER BY category;
```

- **禁用词**按分类列，最多 30 条；不要一次塞几百条。
- **首选替换表**与库中 `replacement` 一致；只给禁用词不给替换词，模型会自由发挥。
- **L3 边界**：允许为避词调整句式，但禁止删情节、改因果、换人物动机。
- **双通道声明**：思考过程与最终回答都使用替换词表。

约束提示词应短（< 500 字）；长清单改为「分类摘要 + 需要时查库」。

---

## ③ 生成

- 思考过程 / 草稿 / 最终正文使用同一套口径；不要在正文里解释「这里本来想写 X」。
- 世界观题材把替换词当**设定词**使用，首次出现自然带出，不要反复加引号。
- 流式输出按 `references/integration.md` 的「先完整落盘，再 tokenize/render」方案处理，避免跨 token 漏检。

---

## ④ tokenize（生成占位符制品）

### 4.1 先扫描

```bash
python <skill>/scripts/compliance_cli.py scan --db novel=./db/novel.db --in chapters/ \
  --report compliance/scan-report.md
```

有可处理命中退出 `1`；只有 `keep` 命中退出 `0`。报告含「文件:行:列、库、规则、分类、动作、上下文、建议」。

### 4.2 预演

```bash
python <skill>/scripts/compliance_cli.py tokenize --db novel=./db/novel.db --in chapters/ \
  --in-place --dry-run --diff
```

`--dry-run` 不写文件，只打印 diff。逐段检查：

- 是否有**语法断裂**（量词、被动、主谓搭配）；
- 是否有**指代歧义**（两个「他」替换后指向不明）；
- 是否**强度失真**（重伤写成擦伤、死亡写成昏迷）。

### 4.3 正式产出

```bash
python <skill>/scripts/compliance_cli.py tokenize --db novel=./db/novel.db --in chapters/ \
  --in-place --report compliance/token-report.md \
  --rewrite-queue compliance/rewrite-queue.md
```

行为：

- 命中内容写成 `${{"novel"."规则id"}}`；mask 写成 `${{"novel"."规则id"|len=N}}`。
- 就地写入前生成 `文件.bak`；编码与换行原样保留（UTF-8/BOM、CRLF/LF）。
- `rewrite` 也占位，并进入待复核队列；`keep` 保留原文，只统计。
- 原文中的 `${{` 转义为 `\${{`；重复执行结果一致（幂等）。
- 有 L3 项退出 `1`，提示人工复核。

---

## ⑤ render / verify

```bash
# 渲染为最终文本
python <skill>/scripts/compliance_cli.py render --db novel=./db/novel.db --in chapters/ \
  --out final/

# 复查：先渲染，再对渲染结果重新扫描
python <skill>/scripts/compliance_cli.py verify --db novel=./db/novel.db --in chapters/
```

零残留退出 `0`；有残留、未解析占位符或 L3 待复核退出 `1`。残留通常来自：

1. 替换词自身命中另一条规则（`db check` 应提前拦住）；
2. 白名单过宽或过窄；
3. L3 项还没处理；
4. 新增文本没跑过 `tokenize`。

> `render` 默认遇到不可解析占位符时**不写文件**；加 `--keep-unresolved` 才输出（仍退出 1）。

---

## ⑥ L3 句级改写与回填

对队列中每一项：

1. 取**前后各 2 段**作为上下文，用 `assets/prompts/sentence-rewrite.md` 改写。
2. 检查 S1–S7（`references/narrative-continuity.md`）：指代、行为可执行、因果链、信息量、情绪强度、角色声音、无残留。
3. **更新数据库**该规则的建议文本，而不是改文章里的占位符：

```sql
UPDATE rules SET replacement = '场面惨烈' WHERE id = 'gore.intestine.01';
-- 或补充备选，让渲染取首项
UPDATE rules SET alternatives = '["场面惨烈","满地狼藉"]' WHERE id = 'gore.intestine.01';
```

4. 重跑 `render` / `verify`，直到零残留。

### 人工确认点

- L3 改写**必须**人工过一遍：脚本无法判断「这句话删掉后伏笔还在不在」。
- 涉及角色死亡/伤残/亲密关系的关键句，改写后回看前后 3 章，确认后续情节没有悬空。
- 同一规则在全书应只有一个权威替换值；需要按场景区分时，拆成多条规则或用 `alternatives`。

---

## 交付清单

- [ ] `db check --strict` 零错误
- [ ] `verify` 零残留、无 `E-TOKEN-*`
- [ ] `scan-report.md` / `token-report.md` 已归档，命中与占位数量可解释
- [ ] L3 队列全部为「已确认」，且已回写数据库
- [ ] 抽样 3 段朗读，无语法断裂与指代歧义
- [ ] `.bak` 保留到人工复核完成后再清理
- [ ] 记录本次使用的库文件与备份位置
- [ ] 未提交代码/未推送（除非用户明确要求）
