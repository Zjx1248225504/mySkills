# compliance/ 项目合规目录

每个内容项目一份，随项目进版本控制。职责：

| 文件 | 职责 | 何时更新 |
| --- | --- | --- |
| `rules.json` | 项目规则包（`extends` 基础词库 + 项目专用规则） | 词库调整、题材切换 |
| `lexicon.base.json` | 基础词库副本（来自 skill 的 `assets/lexicon.base.json`） | 团队词库升级时整体替换 |
| `rewrite-map.json` | 机器可读的已确认替换（优先级最高） | 人工拍板「这本书一律用某个词」 |
| `rewrite-map.md` | 人读映射与 L3 改写理由 | 每次 L3 改写后 |
| `scan-report.md` | 命中/残留报告 | 每次 `scan`/`apply` |
| `chapters/` | 分章处理记录与复核签名 | 每章处理完 |

## 常用命令

```bash
# 规则体检
python <skill>/scripts/compliance_cli.py lint --rules compliance/rules.json --strict

# 只扫描
python <skill>/scripts/compliance_cli.py scan --rules compliance/rules.json --in chapters/ \
  --report compliance/scan-report.md

# 预演
python <skill>/scripts/compliance_cli.py apply --rules compliance/rules.json --in chapters/ \
  --in-place --dry-run --diff

# 正式替换
python <skill>/scripts/compliance_cli.py apply --rules compliance/rules.json --in chapters/ \
  --in-place --map-json compliance/rewrite-map.json \
  --rewrite-queue compliance/rewrite-queue.md \
  --report compliance/scan-report.md

# 复查
python <skill>/scripts/compliance_cli.py verify --rules compliance/rules.json --in chapters/
```

## 注意

- `scan-report.md` 会被覆盖，手工记录放 `chapters/`。
- `lexicon.base.json` 被替换后先跑 `lint` 与抽样 `scan`，确认替换词没有自污染。
- `rules.json`、`lexicon.base.json` 一律 UTF-8，不要用 Excel 另存为 GBK。
