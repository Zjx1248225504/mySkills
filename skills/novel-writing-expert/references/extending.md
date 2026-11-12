# 扩展指南

本技能的扩展点有四类：新增类型、新增子类型、新增同类型文风变体、修订语料。**任何扩展都必须让 `manifest.json` 与文件保持一致，并通过校验脚本。**

## 一、新增类型（三步）

### 第 1 步：登记 manifest

在 `genres` 数组追加一条，字段含义：

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | ✅ | 小写字母开头，仅 `a-z0-9-`，与文件名一致 |
| `name` | ✅ | 中文类型名，用于人设句与展示 |
| `enabled` | ✅ | `false` 时识别阶段跳过（文件可暂缺） |
| `persona` | ✅ | 必须等于 `conventions.personaTemplate` 把 `{name}` 替换后的结果 |
| `preset` | ✅ | 固定 `presets/<id>.md` |
| `style` | ✅ | 固定 `styles/<id>.md` |
| `aliases` | ✅ | 用户可能直接说出的类型名，含简称与俗称 |
| `keywords` | ✅ | ≥ 8 个辨识词，避免与其它类型重复 |
| `subgenres` | ✅ | 3~8 个子类型，与 preset 的子类型表一致 |
| `styleVariants` | ⬜ | 可选，同类型多套文风（见第三节） |

追加后同步更新 `updatedAt`，并提升 `skill.version`（新增类型属于次版本 +0.1.0）。

### 第 2 步：建两个文件

推荐以预留的模板类型 `demo` 为蓝本（结构写满、可直接对照）：

```bash
cp presets/demo.md  presets/<id>.md
cp styles/demo.md   styles/<id>.md
```

也可以用空白表单：

```bash
cp assets/PRESET-TEMPLATE.md presets/<id>.md
cp assets/STYLE-TEMPLATE.md  styles/<id>.md
```

无论用哪种，都要**替换全部占位内容**（`{{占位符}}` 或示例题材/末世废土相关语句），**不要删章节**：校验脚本会检查必需章节。

> 两者分工：`presets/demo.md` + `styles/demo.md` 是**完整样例**（预留类型 `demo`，`enabled: false`，不参与识别，每节标出「要求 + 本例怎么填」）；`assets/PRESET-TEMPLATE.md` / `assets/STYLE-TEMPLATE.md` 是**空白表单**。颗粒度与语料要求以本文件第四节为准。

### 第 3 步：校验

```bash
python scripts/validate_manifest.py
```

0 错误才算完成。警告（如 `enabled: false` 缺文件）可以保留，但要在提交说明里写清。

## 二、新增子类型（只改两处）

1. `manifest.json` 的该类型 `subgenres` 追加。
2. 同类型 `presets/<id>.md` 的「三、子类型差异表」追加一行（侧重/规则/节奏/起点/读者期待五列都要填）。

不需要新建文件，跑一次校验即可。

## 三、新增同类型文风变体

同一类型需要多种味道时（例如「仙侠·古典」与「仙侠·轻喜」），用变体而不是新类型：

1. 新建 `styles/<id>-<variant>.md`（variant 用小写短横线）。
2. 在该类型条目加：

```json
"styleVariants": [
  { "id": "classical", "name": "古典雅正", "file": "styles/xianxia-classical.md" }
]
```

3. 主 `style` 保持不变，继续作为默认；变体仅在用户明确要求时加载。
4. 校验脚本会检查变体文件是否存在、frontmatter 的 `id` 是否等于 `<id>-<variant>`。

**一次只能加载一个变体**（主 style 或某一个变体，不叠加）。

## 四、语料写作规范

- **必须原创**：不得摘录、改写、拼接任何已有作品；不得使用真实人物与真实案件的可识别信息。
- **每类型 3~5 段**，单段 120~400 字；四段时优先覆盖：动作/冲突、环境/氛围、情绪/内心、对白交锋。
- **每段只展示 2~3 个风格特征**，不要把全部技巧堆在一段里。
- **不出现专有名词堆砌**：示范段落用「他/她/那人」或自造名字，避免让读者以为这是某部作品的片段。
- **禁用清单必须与示范段落一致**：示范里出现的写法，不能出现在自己的「禁用与忌口」里。

### 辨识度测试（写完必做）

把示范段落的类型名遮住，交给另一个模型或自己隔天重读，问：

1. 能猜出类型吗？（猜不出 → 特征不足）
2. 能猜错成另一个类型吗？（猜错 → 特征越界，检查意象词表）
3. 段落里有几句可以直接搬进任何类型？（>30% → 空话过多）

## 五、修订与兼容

| 变更 | 版本位 | manifest 处理 |
|---|---|---|
| 修错别字、调示范段落 | patch `+0.0.1` | 只改 `updatedAt` |
| 新增类型 / 新增变体 / 调整字段结构 | minor `+0.1.0` | 追加条目，保留旧 id |
| 删除或重命名类型 id | major `+1.0.0` | 需在 README 记录迁移说明；旧 id 建议保留 `enabled: false` 一段时间 |

- 字段结构变化时提升 `schemaVersion`，并在本节补一条迁移说明。
- 不允许删除仍在使用中的 id：先置 `enabled: false`，下一个大版本再移除。

## 六、校验脚本能查出什么

- manifest 结构错误、id 重复/非法、`persona` 与模板不一致。
- 声明了文件但文件不存在；有文件但没登记（孤儿文件）。
- frontmatter 的 `id` / `name` 与 manifest 不符。
- preset / style 缺必需章节；示范段落数量不在 3~5。
- `styleVariants` 路径失效。

查不出的（需人审）：文风是否真的像该类型、示范段落是否原创、关键词是否足够区分。这三项按第四节自查。
