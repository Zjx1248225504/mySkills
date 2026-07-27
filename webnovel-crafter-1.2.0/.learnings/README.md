# `.learnings/`（示例数据）

> **说明：本目录仅为文档示例（template / 占位示例），并不代表真实小说记忆。**

按照设计，记忆目录 `.learnings/` 与章节输出 `output/` **应当创建在「小说项目根目录」（即你运行创作任务的工作目录）下**，而不是技能安装目录里。技能目录本身应保持为只读资产，不写入任何具体小说的数据。

本目录中的文件（`CHARACTERS.md`、`LOCATIONS.md`、`PLOT_POINTS.md`、`STORY_BIBLE.md`、`ERRORS.md`）仅用于：
- 展示记忆文件的结构与字段规范（参见 `assets/LEARNINGS-TEMPLATE.md`）；
- 作为仓库文档 / 模板示例，便于使用者理解格式。

**真实创作时请勿将数据写入此处**，而应让 AI 代理在小说项目根目录自动初始化，或使用：

```bash
./scripts/init-novel.sh 我的小说名 --project /path/to/my-novel
```

若你希望技能目录保持纯净，可随时删除本目录；它不影响技能的正常运行。
