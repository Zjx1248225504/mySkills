# 题材专项登记索引（GENRES）

webnovel-crafter 定位为**通用化小说生成器**，内置创作规范是通用的（见 `SKILL.md`）。
不同题材的**专属要素、套路、节奏、禁忌**以"专项"形式提供，按需加载，互不干扰。

## 专项登记表

| 专项 | 适用题材 | 参考文件 | 状态 |
|------|---------|---------|------|
| 爽文 | 都市爽文、修仙爽文、系统流、废柴逆袭等以"情绪爽感"为核心的题材 | references/genre-shuangwen.md | 已就绪 |
| 言情 | 现代言情、古言、甜宠、虐恋 | references/genre-romance.md | 预留占位 |
| 悬疑 | 推理、悬疑、烧脑反转 | references/genre-mystery.md | 预留占位 |
| 科幻 | 星际、机甲、赛博、硬科幻 | references/genre-scifi.md | 预留占位 |
| 历史 | 历史穿越、架空王朝、权谋 | references/genre-history.md | 预留占位 |
| 西幻 | 西式奇幻、DND、魔法学院 | references/genre-western.md | 预留占位 |
| 玄幻 | 东方玄幻、洪荒、神话 | references/genre-xuanhuan.md | 预留占位 |

> 表中"预留占位"表示尚未编写专项参考，生成时暂以 `SKILL.md` 的通用规范为准；如需启用，按下方"如何新增"创建即可。

## 如何在项目中启用专项

1. 第一步补全提示词后，参考本索引询问用户需要启用哪些专项题材。
2. 将启用列表与增减记录写入项目级 `.learnings/题材配置.md`（模板见 `assets/LEARNINGS-TEMPLATE.md`）。
3. 每次生成新章节前读取 `.learnings/题材配置.md`，按启用列表加载对应 `references/genre-*.md`。

## 如何新增一个题材专项

1. 创建 `references/genre-<slug>.md`，写入该题材的：
   - 核心要素 / 情绪高点设计
   - 专属套路（可复用模板）
   - 节奏公式（微观 / 中观 / 宏观）
   - 禁忌事项
   - 篇幅建议（可覆盖 `SKILL.md` 的默认 5 档）
2. 在本索引表格新增一行，状态标为「已就绪」。
3. 在 `.learnings/题材配置.md` 将该专项加入本项目启用列表。

> 专项参考只描述"该题材特有的写法"，通用创作规范（强代入感、快节奏、层层递进、伏笔呼应等）仍以 `SKILL.md` 为准，勿重复。
