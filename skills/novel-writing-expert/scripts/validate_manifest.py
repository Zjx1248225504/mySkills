#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""novel-writing-expert 结构与一致性校验（仅依赖 Python 标准库）。

用法：
    python scripts/validate_manifest.py          # 全量校验
    python scripts/validate_manifest.py --list   # 列出已注册类型
    python scripts/validate_manifest.py --strict # 把警告也视为失败
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "manifest.json"
ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")

PRESET_REQUIRED = [
    "专家人设",
    "创作要求",
    "子类型差异",
    "开篇钩子",
    "章节推进",
    "常见雷区",
    "提示词片段",
]
STYLE_REQUIRED = [
    "文风画像",
    "语言质地",
    "句式与节奏",
    "意象与词汇",
    "对白风格",
    "叙事视角",
    "原创示范段落",
    "转场与章节收束",
    "禁用与忌口",
    "可调参数",
]
LINK_RE = re.compile(r"\]\(([^)\s]+?\.md)(?:#[^)]*)?\)")
UNQUOTE_RE = re.compile(r'^["\'](.*)["\']$')

errors: list[str] = []
warnings: list[str] = []


def err(msg: str) -> None:
    errors.append(msg)


def warn(msg: str) -> None:
    warnings.append(msg)


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def parse_front_matter(text: str) -> tuple[dict[str, str], str]:
    """解析极简 YAML frontmatter（仅 key: value），返回 (meta, body)。"""
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines()
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        return {}, text
    meta: dict[str, str] = {}
    for line in lines[1:end]:
        if ":" not in line or line.lstrip().startswith("#"):
            continue
        key, value = line.split(":", 1)
        value = value.strip()
        value = UNQUOTE_RE.sub(r"\1", value)
        meta[key.strip()] = value
    return meta, "\n".join(lines[end + 1 :])


def headings(text: str) -> list[str]:
    return [ln.strip() for ln in text.splitlines() if ln.strip().startswith("#")]


def require_sections(path: Path, text: str, keywords: list[str], label: str) -> None:
    haystack = headings(text)
    for kw in keywords:
        if not any(kw in h for h in haystack):
            err(f"{label} 缺少必需章节：{kw}（{path.relative_to(ROOT)}）")


def check_links(path: Path) -> None:
    text = read(path)
    for target in LINK_RE.findall(text):
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        resolved = (path.parent / target).resolve()
        if not resolved.exists():
            err(f"{path.relative_to(ROOT)} 中的链接失效：{target}")


def match_text(text: str, genres: list[dict]) -> dict:
    """按 references/genre-index.md 的规则粗排类型，仅做字符串命中，供人工核对。

    带 modifier: true 的类型（只管文风与性场面、不管时代）命中后不抢主类型，
    而是被提升为叠加层，避免「玄幻+奸杀」这类需求丢掉情色语料。

    两条例外（否则会被子串误伤或整条哑火）：
    1. 某次别名命中被另一类型更长的别名覆盖时（「犯罪情色」里的「犯罪」），这次出现不算。
       逐次按区间判定，因此「犯罪小说的提示词」仍算犯罪命中。
    2. 修饰类型自身得分 ≥ 4、且没有其它非修饰类型达到该分时，它自己当主类型。
    """
    def covered(start: int, alias: str, longer: list[str]) -> bool:
        return any(
            other in text
            for other in longer
            if alias in other
            and text.find(other) <= start < text.find(other) + len(other)
            and len(other) > len(alias)
        )

    all_aliases = [a for g in genres if g.get("enabled", True) for a in g.get("aliases", [])]

    def scan_aliases(aliases: list[str]) -> list[tuple[int, str]]:
        hits: list[tuple[int, str]] = []
        for a in aliases:
            if not a:
                continue
            start = text.find(a)
            if start < 0:
                continue
            if covered(start, a, all_aliases):
                continue
            hits.append((start, a))
        return hits

    candidates: list[dict] = []
    for g in genres:
        if not g.get("enabled", True):
            continue
        alias_hits = scan_aliases(g.get("aliases", []))
        kw_hits = [k for k in g.get("keywords", []) if k and k in text]
        sub_hits = [s for s in g.get("subgenres", []) if s and s in text]
        if not (alias_hits or kw_hits or sub_hits):
            continue
        score = len(alias_hits) * 3 + len(kw_hits) + len(sub_hits) * 2
        first_alias = min(pos for pos, _ in alias_hits) if alias_hits else 10**6
        candidates.append(
            {
                "id": g.get("id", ""),
                "name": g.get("name", ""),
                "score": score,
                "alias_pos": first_alias,
                "modifier": bool(g.get("modifier")),
                "alias": "、".join(a for _, a in sorted(alias_hits)) or "-",
                "keyword": "、".join(kw_hits[:5]) or "-",
                "sub": "、".join(sub_hits) or "-",
                "alias_hits": [a for _, a in sorted(alias_hits)],
                "kw_hits": kw_hits,
            }
        )

    if not candidates:
        return {"primary": "未识别", "secondary": "无", "evidence": "无命中，按 references/genre-index.md 第五节处理", "ranking": []}

    candidates.sort(key=lambda c: (-c["score"], c["alias_pos"]))

    # 修饰类型自己得分够高、且无人能压过它时，由它当主类型（保留情色语料）。
    top_mod = next((c for c in candidates if c["modifier"]), None)
    promo = top_mod is not None and top_mod["score"] >= 4 and top_mod["score"] >= candidates[0]["score"]

    if promo:
        best = top_mod
        stacked = []
        rest = [c for c in candidates if c is not top_mod]
        secondary = [c["name"] for c in rest if c["score"] >= 2 and best["score"] - c["score"] <= 1][:2]
    else:
        non_modifier = [c for c in candidates if not c["modifier"]]
        modifiers = [c for c in candidates if c["modifier"]]
        pool = non_modifier or modifiers
        best = pool[0]
        stacked = modifiers if non_modifier else []
        secondary = [
            c["name"]
            for c in pool[1:]
            if c["score"] >= 2 and best["score"] - c["score"] <= 1
        ][:2]
        secondary += [f"{c['name']}（叠加）" for c in stacked[:1]]

    evidence = "、".join((best["alias_hits"] + best["kw_hits"])[:5]) or "子类型命中"
    result = {
        "primary": f"{best['name']}（{best['id']}）",
        "secondary": "、".join(secondary) or "无",
        "evidence": evidence,
        "ranking": candidates[:5],
    }
    if stacked:
        result["note"] = (
            f"命中修饰类型 {stacked[0]['id']}：它只定文风与性场面，场景与世界观仍取 {best['id']}；"
            f"只加载 {best['id']} 的 style，{stacked[0]['id']} 只取三件套与器官词。"
        )
    return result


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except Exception:
            pass

    if not MANIFEST.exists():
        print(f"[FATAL] 找不到 {MANIFEST}")
        return 1

    try:
        manifest = json.loads(read(MANIFEST))
    except json.JSONDecodeError as exc:
        print(f"[FATAL] manifest.json 不是合法 JSON：{exc}")
        return 1

    genres = manifest.get("genres")
    if not isinstance(genres, list) or not genres:
        print("[FATAL] manifest.genres 必须是非空数组")
        return 1

    if "--list" in argv:
        print(f"{'id':<14}{'类型':<10}{'启用':<6}子类型")
        for g in genres:
            sub = " / ".join(g.get("subgenres", []))
            flag = "是" if g.get("enabled", True) else "否"
            print(f"{g.get('id', '?'):<14}{g.get('name', '?'):<10}{flag:<6}{sub}")
        print(f"\n共 {len(genres)} 个类型")
        return 0

    if "--match" in argv:
        idx = argv.index("--match")
        text = " ".join(argv[idx + 1 :]).strip()
        if not text:
            print("用法：--match \"用户的一句话需求\"")
            return 1
        result = match_text(text, genres)
        print(f"输入：{text}")
        print(f"主类型：{result['primary']}｜副类型：{result['secondary']}｜依据：{result['evidence']}")
        if result.get("note"):
            print(f"注意：{result['note']}")
        print("候选：")
        for row in result["ranking"]:
            print(
                f"  {row['id']:<14}{row['name']:<10}得分 {row['score']:<3}"
                f"别名 {row['alias']}｜关键词 {row['keyword']}｜子类型 {row['sub']}"
            )
        return 0

    skill = manifest.get("skill", {})
    if skill.get("name") != "novel-writing-expert":
        warn(f"skill.name 建议为 novel-writing-expert，当前为 {skill.get('name')!r}")
    if not manifest.get("schemaVersion"):
        err("manifest 缺少 schemaVersion")

    template = (manifest.get("conventions") or {}).get("personaTemplate", "")
    if "{name}" not in template:
        err("conventions.personaTemplate 必须包含 {name} 占位符")

    seen_ids: set[str] = set()
    seen_names: set[str] = set()
    enabled_ids: set[str] = set()

    for index, g in enumerate(genres, start=1):
        gid = g.get("id", "")
        name = g.get("name", "")
        where = f"genres[{index}]（{gid or '无 id'}）"

        for field in ("id", "name", "enabled", "persona", "preset", "style", "aliases", "keywords", "subgenres"):
            if field not in g:
                err(f"{where} 缺少字段 {field}")

        if not ID_RE.match(gid):
            err(f"{where} id 不合法，必须匹配 {ID_RE.pattern}")
        if gid in seen_ids:
            err(f"{where} id 重复")
        seen_ids.add(gid)

        if name in seen_names:
            err(f"{where} 类型名重复：{name}")
        seen_names.add(name)

        expected_persona = template.replace("{name}", name)
        if g.get("persona") and g["persona"] != expected_persona:
            err(f"{where} persona 与模板不一致，应为：{expected_persona}")

        if g.get("preset") != f"presets/{gid}.md":
            err(f"{where} preset 应为 presets/{gid}.md")
        if g.get("style") != f"styles/{gid}.md":
            err(f"{where} style 应为 styles/{gid}.md")

        aliases = g.get("aliases") or []
        if not isinstance(aliases, list) or not aliases:
            err(f"{where} aliases 必须是非空数组")
        keywords = g.get("keywords") or []
        if not isinstance(keywords, list) or len(keywords) < 8:
            err(f"{where} keywords 至少需要 8 个")
        subs = g.get("subgenres") or []
        if not isinstance(subs, list) or len(subs) < 3:
            err(f"{where} subgenres 至少需要 3 个")

        enabled = bool(g.get("enabled"))
        if enabled:
            enabled_ids.add(gid)

        preset_path = ROOT / g.get("preset", f"presets/{gid}.md")
        style_path = ROOT / g.get("style", f"styles/{gid}.md")

        for path, label in ((preset_path, "preset"), (style_path, "style")):
            if not path.exists():
                (err if enabled else warn)(f"{where} 声明的 {label} 不存在：{path.relative_to(ROOT)}")

        if preset_path.exists():
            meta, body = parse_front_matter(read(preset_path))
            if meta.get("id") != gid:
                err(f"{preset_path.relative_to(ROOT)} frontmatter id 应为 {gid}")
            if meta.get("name") != name:
                err(f"{preset_path.relative_to(ROOT)} frontmatter name 应为 {name}")
            if g.get("persona") and g["persona"] not in body:
                err(f"{preset_path.relative_to(ROOT)} 未出现专家人设原句")
            require_sections(preset_path, body, PRESET_REQUIRED, f"{gid} preset")
            if name not in body:
                warn(f"{preset_path.relative_to(ROOT)} 正文未出现类型名「{name}」")

        if style_path.exists():
            meta, body = parse_front_matter(read(style_path))
            if meta.get("id") != gid:
                err(f"{style_path.relative_to(ROOT)} frontmatter id 应为 {gid}")
            if meta.get("type") != "style":
                err(f"{style_path.relative_to(ROOT)} frontmatter type 应为 style")
            require_sections(style_path, body, STYLE_REQUIRED, f"{gid} style")
            demo_count = sum(1 for h in headings(body) if h.startswith("###") and "示范" in h)
            if not 3 <= demo_count <= 5:
                err(f"{style_path.relative_to(ROOT)} 示范段落数量为 {demo_count}，要求 3~5")
            for block in re.findall(r"```text\n(.*?)```", body, flags=re.S):
                if len(block.strip()) < 120:
                    warn(f"{style_path.relative_to(ROOT)} 存在过短的示范段落（<120 字）")
                    break

        for variant in g.get("styleVariants") or []:
            if not isinstance(variant, dict) or not variant.get("file"):
                err(f"{where} styleVariants 条目缺少 file")
                continue
            vpath = ROOT / variant["file"]
            if not vpath.exists():
                err(f"{where} styleVariants 文件不存在：{variant['file']}")
                continue
            vmeta, _ = parse_front_matter(read(vpath))
            expected = f"{gid}-{variant.get('id', '')}"
            if vmeta.get("id") != expected:
                err(f"{variant['file']} frontmatter id 应为 {expected}")

    for combo in manifest.get("combos") or []:
        primary = combo.get("primary")
        if primary not in seen_ids:
            err(f"combos 引用了不存在的 primary：{primary}")
        for sid in combo.get("secondary") or []:
            if sid not in seen_ids:
                err(f"combos 引用了不存在的 secondary：{sid}")
        if not combo.get("note"):
            warn(f"combos（{primary}）缺少 note 说明")

    for folder, label in (("presets", "preset"), ("styles", "style")):
        directory = ROOT / folder
        if not directory.exists():
            err(f"缺少目录 {folder}/")
            continue
        for file in sorted(directory.glob("*.md")):
            stem = file.stem
            base = stem.split("-")[0]
            if stem.startswith("_"):
                continue
            if stem in seen_ids:
                continue
            if label == "style" and base in seen_ids:
                continue  # 文风变体
            err(f"{folder}/{file.name} 未在 manifest 中登记（{label} 孤儿文件）")

    for md in [ROOT / "SKILL.md", ROOT / "README.md", *sorted((ROOT / "references").glob("*.md"))]:
        if md.exists():
            check_links(md)
        elif md.name in {"SKILL.md", "README.md"}:
            err(f"缺少 {md.name}")

    print("=" * 60)
    print(f"类型总数：{len(genres)}｜启用：{len(enabled_ids)}｜id：{', '.join(sorted(enabled_ids))}")
    print(f"错误：{len(errors)}｜警告：{len(warnings)}")
    if errors:
        print("\n[错误]")
        for item in errors:
            print(f"  - {item}")
    if warnings:
        print("\n[警告]")
        for item in warnings:
            print(f"  - {item}")
    print("=" * 60)

    strict = "--strict" in argv
    if errors or (strict and warnings):
        print("校验失败。")
        return 1
    print("校验通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
