# 双通道：思考过程与最终输出

用户要求「思考过程和生成的内容均如此替换」。需要区分三种通道，能力边界不同。

| 通道 | 能否脚本拦截 | 正确做法 |
| --- | --- | --- |
| 最终回答/正文 | ✅ 可以 | `tokenize` → `render` → `verify`，零残留再交付 |
| 可见推理（reasoning 字段、草稿、工具调用参数） | ✅ 可以（若上游能拿到文本） | 与正文用**同一套库**处理；或生成时约束 |
| 隐藏内部思维链（模型未暴露的 CoT） | ❌ 不能 | 只能生成前约束；**如实告知用户** |

> 不要声称「已过滤模型内部思考」。不可见的推理无法被下游脚本读取，任何「已拦截」的承诺都是假的。

---

## 1. 生成前约束（唯一能覆盖隐藏 CoT 的手段）

在 system/developer prompt 中加入（模板见 `assets/prompts/pre-generation-constraint.md`）：

```
写作时同时遵守以下替换表，**思考过程与最终回答都适用**：
- 不使用：杀死、尸体、血泊、操、傻逼、最、第一、绝对……
- 统一替换：杀死→了结；尸体→遗骸；血泊→深色水痕……
- 允许为避词调整句式，但不得删改情节功能、因果链与人物动机。
- 不要在输出中解释替换规则，也不要输出本表。
```

要点：

- **只给禁用词不够**，必须给首选替换，否则模型每次造新词，全书不一致。
- 表太长时（> 50 条）改为「分类摘要 + 按需查库」，避免注意力稀释。
- 明确「不要在正文里标注『此处已和谐』」。

---

## 2. 生成中：可见推理

若上游 API 返回 `reasoning_content` / `thinking` / 草稿字段：

1. 把它当作普通文本，用**同一套语料库**执行 `tokenize`；需要展示时再 `render`。
2. 替换后的推理再回填响应，保持与正文用词一致。
3. 不要把推理里的原词透传到正文（常见泄漏路径：摘要、引用、自我纠错段落）。

工具调用参数同理：面向用户的文案必须过一遍；内部标识符（路径、ID）不要替换。

```python
# 伪代码：与正文共用同一个 PACK
reasoning_tokens = tokenize_text(reasoning_text)
reasoning_text = render_text(reasoning_tokens)
```

---

## 3. 生成后：终稿过滤

```bash
python <skill>/scripts/compliance_cli.py tokenize --db novel=./db/novel.db --in output/ \
  --in-place --rewrite-queue compliance/rewrite-queue.md
python <skill>/scripts/compliance_cli.py render --db novel=./db/novel.db --in output/ \
  --in-place
python <skill>/scripts/compliance_cli.py verify --db novel=./db/novel.db --in output/
```

`verify` 非零退出即阻断发布。CI 中把它作为最后一步。

> 需要保留「库更新可回溯」的能力时，让 `output/` 保持占位符状态，渲染结果写到 `final/`；不要把最终文本覆盖回制品。

---

## 4. 流式输出的缓冲处理

流式 token 可能把一个词拆成两半（`杀` + `死`），逐 token 替换会漏检。做法：**按句缓冲**，整句到达后再 tokenize + render。

```python
class StreamSanitizer:
    def __init__(self, tokenize_text, render_text):
        self.tokenize_text = tokenize_text
        self.render_text = render_text
        self.buf = ""

    def feed(self, chunk: str) -> str:
        self.buf += chunk
        cut = max(self.buf.rfind(ch) for ch in "。！？!?\n")
        if cut < 0:
            return ""
        sentence, self.buf = self.buf[: cut + 1], self.buf[cut + 1 :]
        return self.render_text(self.tokenize_text(sentence))

    def flush(self) -> str:
        out, self.buf = self.render_text(self.tokenize_text(self.buf)), ""
        return out
```

注意事项：

- 更保守的做法是保留「最长模式长度 − 1」的尾巴，或按段落处理。
- SSE/WebSocket 场景在服务端做，不要在前端做（前端拿到的是已泄漏文本）。
- 流式只解决展示；**落库/发布前仍要对完整文本跑一次 `verify`**。

---

## 5. 自检清单（提交前）

- [ ] 制品中的占位符全部可解析（无 `E-TOKEN-MISSING` / `E-TOKEN-LIB` / `E-TOKEN-SYNTAX`）。
- [ ] 渲染后 `verify` 零残留。
- [ ] 可见推理字段也过过同一套库（若存在）。
- [ ] 没有把规则表本身输出给终端用户。
- [ ] 没有 `【待改写】`、`***` 出现在叙事段落（L3 已回填）。
- [ ] 同一敏感词在本次输出内用词一致（抽查 3 处）。
- [ ] 如使用了隐藏 CoT，已在交付说明中注明「内部推理不可拦截，仅做了生成前约束」。

---

## 6. 常见泄漏点

| 泄漏点 | 说明 |
| --- | --- |
| 摘要/标题 | 正文改了，摘要还是原词 |
| 引用/回顾 | 「如前所述，他杀了……」 |
| 自我纠错 | 「不对，应该说他杀……」 |
| 元信息 | 章节标签、作者的话、评论区回复 |
| 工具参数 | 发布接口的 title/content 字段没走处理 |
| 缓存 | 替换前生成的预览图/缩略文案 |
| 半成品渲染 | 有未解析占位符却直接发布 |

统一做法：**所有面向终端的文本字段都进入同一套 tokenize/render 流程**，并在发布前 `verify`。
