#!/usr/bin/env python3
"""内容合规降敏替换 CLI。

子命令：init / scan / apply / verify / lint。
退出码：0 成功且无残留；1 有命中/残留或规则错误；2 参数或 IO 错误。
"""

from __future__ import annotations

import argparse
import codecs
import fnmatch
import json
import os
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import compliance_core as core

SKILL_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = SKILL_ROOT / "assets"
TEMPLATE_DIR = ASSETS_DIR / "project-template" / "compliance"
BASE_LEXICON = ASSETS_DIR / "lexicon.base.json"

DEFAULT_EXTENSIONS = {
    ".txt",
    ".text",
    ".md",
    ".markdown",
    ".html",
    ".htm",
    ".srt",
    ".ass",
    ".csv",
    ".log",
    ".yaml",
    ".yml",
    ".tex",
}

DEFAULT_SKIP_DIRS = {
    ".git",
    ".svn",
    ".hg",
    ".idea",
    ".vscode",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "dist",
    "build",
    "compliance",
}

MAP_BEGIN = "<!-- BEGIN AUTO-GENERATED -->"
MAP_END = "<!-- END AUTO-GENERATED -->"


class CLIError(Exception):
    """参数/IO 错误，对应退出码 2。"""


@dataclass
class TextFile:
    path: Path
    text: str
    encoding: str
    bom: bytes


@dataclass
class Record:
    path: Path
    match: core.Match
    status: str = ""


@dataclass
class RunStats:
    files: int = 0
    chars: int = 0
    skipped: List[str] = field(default_factory=list)
    changed: int = 0


# ---------------------------------------------------------------------------
# IO
# ---------------------------------------------------------------------------


def read_text_file(path: Path) -> TextFile:
    raw = path.read_bytes()
    if raw.startswith(codecs.BOM_UTF32_LE) or raw.startswith(codecs.BOM_UTF32_BE):
        raise CLIError(f"不支持 UTF-32 编码，请先转成 UTF-8：{path}")
    if raw.startswith(codecs.BOM_UTF8):
        bom, encoding, body = codecs.BOM_UTF8, "utf-8", raw[3:]
    elif raw.startswith(codecs.BOM_UTF16_LE):
        bom, encoding, body = codecs.BOM_UTF16_LE, "utf-16-le", raw[2:]
    elif raw.startswith(codecs.BOM_UTF16_BE):
        bom, encoding, body = codecs.BOM_UTF16_BE, "utf-16-be", raw[2:]
    else:
        bom, encoding, body = b"", "utf-8", raw
    text = body.decode(encoding)
    return TextFile(path=path, text=text, encoding=encoding, bom=bom)


def encode_text_file(item: TextFile, text: str) -> bytes:
    if item.encoding == "utf-8":
        return item.bom + text.encode("utf-8")
    if item.encoding == "utf-16-le":
        return item.bom + text.encode("utf-16-le")
    if item.encoding == "utf-16-be":
        return item.bom + text.encode("utf-16-be")
    raise CLIError(f"不支持写回编码：{item.encoding}")


def _matches_patterns(path: Path, patterns: Sequence[str]) -> bool:
    name = path.name
    text = str(path).replace("\\", "/")
    return any(fnmatch.fnmatch(name, pattern) or fnmatch.fnmatch(text, pattern) for pattern in patterns)


def collect_files(
    inputs: Sequence[str],
    include: Sequence[str],
    exclude: Sequence[str],
) -> Tuple[List[Path], List[str]]:
    files: List[Path] = []
    skipped: List[str] = []
    seen = set()

    for raw_input in inputs:
        path = Path(raw_input)
        if path.is_file():
            resolved = path.resolve()
            if resolved not in seen:
                seen.add(resolved)
                files.append(path)
            continue
        if not path.is_dir():
            raise CLIError(f"输入路径不存在：{raw_input}")

        for root, dirs, names in os.walk(path):
            pruned = []
            for directory in dirs:
                if directory in DEFAULT_SKIP_DIRS:
                    continue
                if directory.startswith("."):
                    continue
                candidate = Path(root) / directory
                if exclude and _matches_patterns(candidate, exclude):
                    continue
                pruned.append(directory)
            dirs[:] = pruned

            for name in names:
                candidate = Path(root) / name
                if name.endswith(".bak"):
                    continue
                if exclude and _matches_patterns(candidate, exclude):
                    continue
                if include:
                    if not _matches_patterns(candidate, include):
                        continue
                elif candidate.suffix.lower() not in DEFAULT_EXTENSIONS:
                    skipped.append(str(candidate))
                    continue
                resolved = candidate.resolve()
                if resolved in seen:
                    continue
                seen.add(resolved)
                files.append(candidate)

    files.sort(key=lambda item: str(item).lower())
    return files, skipped


# ---------------------------------------------------------------------------
# 参数与规则包
# ---------------------------------------------------------------------------


def split_csv(value: Optional[str]) -> Optional[Tuple[str, ...]]:
    if not value:
        return None
    items = [item.strip() for item in value.split(",") if item.strip()]
    return tuple(items) or None


def build_scan_options(args: argparse.Namespace) -> core.ScanOptions:
    return core.ScanOptions(
        categories=split_csv(getattr(args, "categories", None)),
        min_severity=getattr(args, "min_severity", 0) or 0,
        ignore_spaces=getattr(args, "ignore_spaces", None),
    )


def load_pack(args: argparse.Namespace) -> core.RulePack:
    rules_path = Path(args.rules)
    profile = split_csv(getattr(args, "profile", None))
    map_path = getattr(args, "map_json", None)
    map_entries = None
    if map_path:
        map_file = Path(map_path)
        map_entries = core.load_rewrite_map(map_file) if map_file.exists() else []
    return core.load_rule_pack(rules_path, profile=profile, map_entries=map_entries)


# ---------------------------------------------------------------------------
# 报告
# ---------------------------------------------------------------------------


def _md_cell(value: object, limit: int = 90) -> str:
    text = str(value).replace("|", "\\|").replace("\r", "").replace("\n", " ")
    if len(text) > limit:
        text = text[:limit] + "…"
    return text


def display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(path)


def summarize(records: Sequence[Record]) -> Dict[str, Dict[str, int]]:
    summary: Dict[str, Dict[str, int]] = {}
    for record in records:
        bucket = summary.setdefault(
            record.match.category,
            {"total": 0, "replace": 0, "mask": 0, "rewrite": 0, "keep": 0},
        )
        bucket["total"] += 1
        action = record.match.action
        if action in ("replace", "mask"):
            bucket[action] += 1
        elif action == "rewrite":
            bucket["rewrite"] += 1
        else:
            bucket["keep"] += 1
    return summary


def render_markdown(
    records: Sequence[Record],
    stats: RunStats,
    pack: core.RulePack,
    title: str,
    mode: str,
) -> str:
    summary = summarize(records)
    lines: List[str] = [f"# {title}", ""]
    lines.append(f"- 规则包：`{pack.source}`")
    lines.append(f"- profile：{', '.join(pack.profile) if pack.profile else '（未设置）'}")
    lines.append(f"- 处理文件：{stats.files} 个，{stats.chars} 字符")
    lines.append(f"- 命中：{len(records)}")
    if stats.skipped:
        lines.append(f"- 跳过文件：{len(stats.skipped)}（扩展名不匹配、非 UTF-8 或不可读）")
    lines.append("")

    lines.append("## 分类汇总")
    lines.append("")
    lines.append("| 分类 | 命中 | replace | mask | rewrite | keep |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    if summary:
        for category in sorted(summary):
            bucket = summary[category]
            lines.append(
                f"| {category} | {bucket['total']} | {bucket['replace']} | {bucket['mask']} | "
                f"{bucket['rewrite']} | {bucket['keep']} |"
            )
    else:
        lines.append("| — | 0 | 0 | 0 | 0 | 0 |")
    lines.append("")

    lines.append("## 命中明细")
    lines.append("")
    if records:
        lines.append("| # | 文件 | 行:列 | 规则 | 分类 | 严重级 | 动作 | 状态 | 上下文 | 建议 |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for index, record in enumerate(records, 1):
            match = record.match
            cached = _text_cache.get(str(record.path))
            context = (
                core.context_snippet(cached, match.start, match.end)
                if cached is not None
                else match.text
            )
            lines.append(
                "| {index} | {file} | {line}:{column} | {rule} | {category} | {severity} | "
                "{action} | {status} | {context} | {suggestion} |".format(
                    index=index,
                    file=_md_cell(display_path(record.path)),
                    line=match.line,
                    column=match.column,
                    rule=_md_cell(match.rule_id, 40),
                    category=_md_cell(match.category, 20),
                    severity=match.severity,
                    action=match.action,
                    status=record.status or "—",
                    context=_md_cell(context, 70),
                    suggestion=_md_cell(match.suggestion, 40),
                )
            )
    else:
        lines.append("无命中。")
    lines.append("")

    unresolved = [record for record in records if record.match.action == "rewrite"]
    lines.append("## 待改写（L3）")
    lines.append("")
    if unresolved:
        lines.append("| # | 文件 | 行:列 | 原文 | 建议 | 理由 |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for index, record in enumerate(unresolved, 1):
            match = record.match
            lines.append(
                "| {index} | {file} | {line}:{column} | {text} | {suggestion} | {note} |".format(
                    index=index,
                    file=_md_cell(display_path(record.path)),
                    line=match.line,
                    column=match.column,
                    text=_md_cell(match.text, 50),
                    suggestion=_md_cell(match.suggestion, 40),
                    note=_md_cell(match.note, 50),
                )
            )
    else:
        lines.append("无。")
    lines.append("")

    actionable = [record for record in records if record.match.action != "keep"]
    replaced = [record for record in records if record.match.action in ("replace", "mask")]
    lines.append("## 结论")
    lines.append("")
    if mode == "scan":
        lines.append(f"- 命中 {len(records)} 处（可处理 {len(actionable)} 处，仅监控 {len(records) - len(actionable)} 处）；本模式不修改文件。")
    elif mode == "verify":
        if actionable:
            lines.append(f"- 发现 {len(actionable)} 处残留，未达到零残留。")
        else:
            lines.append("- 零残留（按当前规则包）。")
    else:
        lines.append(f"- 已替换 {len(replaced)} 处；待改写 {len(unresolved)} 处。")
        if unresolved:
            lines.append("- 存在待改写项，处理完再跑 verify。")
        else:
            lines.append("- 无待改写项。")
    lines.append("")
    return "\n".join(lines)


def records_to_json(
    records: Sequence[Record], stats: RunStats, pack: core.RulePack
) -> Dict[str, object]:
    return {
        "rules": pack.source,
        "profile": list(pack.profile),
        "summary": {
            "files": stats.files,
            "chars": stats.chars,
            "matches": len(records),
            "byCategory": summarize(records),
            "byAction": {
                action: sum(1 for record in records if record.match.action == action)
                for action in ("replace", "mask", "rewrite", "keep")
            },
            "unresolved": sum(1 for record in records if record.match.action == "rewrite"),
            "skipped": len(stats.skipped),
        },
        "matches": [
            {
                "file": display_path(record.path),
                "line": record.match.line,
                "column": record.match.column,
                "ruleId": record.match.rule_id,
                "category": record.match.category,
                "severity": record.match.severity,
                "action": record.match.action,
                "status": record.status,
                "text": record.match.text,
                "suggestion": record.match.suggestion,
                "style": record.match.style,
                "note": record.match.note,
            }
            for record in records
        ],
    }


_text_cache: Dict[str, str] = {}


def write_report(
    path: Path,
    format_name: str,
    records: Sequence[Record],
    stats: RunStats,
    pack: core.RulePack,
    title: str,
    mode: str,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if format_name == "json":
        payload = records_to_json(records, stats, pack)
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    else:
        path.write_text(render_markdown(records, stats, pack, title, mode), encoding="utf-8")


def emit_report(
    args: argparse.Namespace,
    records: Sequence[Record],
    stats: RunStats,
    pack: core.RulePack,
    title: str,
    mode: str,
) -> None:
    format_name = getattr(args, "format", None)
    report = getattr(args, "report", None)
    if format_name is None:
        format_name = "json" if report and str(report).lower().endswith(".json") else "markdown"
    if format_name == "md":
        format_name = "markdown"
    if report:
        write_report(Path(report), format_name, records, stats, pack, title, mode)
    if not getattr(args, "quiet", False):
        if not report:
            if format_name == "json":
                print(json.dumps(records_to_json(records, stats, pack), ensure_ascii=False, indent=2))
            else:
                print(render_markdown(records, stats, pack, title, mode))
        else:
            print(
                f"[{mode}] 文件 {stats.files} / 字符 {stats.chars} / 命中 {len(records)} / "
                f"待改写 {sum(1 for r in records if r.match.action == 'rewrite')}"
            )


# ---------------------------------------------------------------------------
# 命令：init
# ---------------------------------------------------------------------------


def cmd_init(args: argparse.Namespace) -> int:
    dest = Path(args.dest).expanduser().resolve()
    target = dest / "compliance"
    target.mkdir(parents=True, exist_ok=True)

    template_files = [
        "README.md",
        "rules.json",
        "rewrite-map.json",
        "rewrite-map.md",
        "scan-report.md",
        os.path.join("chapters", "README.md"),
    ]
    for relative in template_files:
        source = TEMPLATE_DIR / relative
        output = target / relative
        output.parent.mkdir(parents=True, exist_ok=True)
        if output.exists() and not args.force:
            print(f"skip（已存在）：{display_path(output)}")
            continue
        shutil.copyfile(source, output)
        print(f"created：{display_path(output)}")

    lexicon_target = target / "lexicon.base.json"
    if lexicon_target.exists() and not args.force:
        print(f"skip（已存在）：{display_path(lexicon_target)}")
    else:
        shutil.copyfile(BASE_LEXICON, lexicon_target)
        print(f"created：{display_path(lexicon_target)}")

    profile = split_csv(args.profile)
    if profile:
        rules_path = target / "rules.json"
        data = json.loads(rules_path.read_text(encoding="utf-8-sig"))
        data.setdefault("meta", {})["profile"] = list(profile)
        rules_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"profile：{', '.join(profile)}")

    print(f"完成：{display_path(target)}")
    return 0


# ---------------------------------------------------------------------------
# 命令：scan / verify
# ---------------------------------------------------------------------------


def _collect_and_scan(args: argparse.Namespace, pack: core.RulePack) -> Tuple[List[Record], RunStats]:
    include = [item for item in (split_csv(args.include) or ()) if item]
    exclude = [item for item in (split_csv(args.exclude) or ()) if item]
    files, skipped = collect_files(args.inputs, include, exclude)
    options = build_scan_options(args)
    records: List[Record] = []
    stats = RunStats(skipped=skipped)

    for path in files:
        try:
            item = read_text_file(path)
        except UnicodeDecodeError:
            stats.skipped.append(str(path))
            continue
        except CLIError:
            stats.skipped.append(str(path))
            continue
        except OSError as exc:
            raise CLIError(f"读取失败：{path}（{exc}）")
        stats.files += 1
        stats.chars += len(item.text)
        _text_cache[str(path)] = item.text
        matches = core.with_positions(item.text, core.scan_text(item.text, pack, options))
        for match in matches:
            if args.command == "verify" and match.action == "keep":
                continue
            if args.command == "verify":
                status = "residual"
            elif match.action == "keep":
                status = "kept"
            elif match.action == "rewrite":
                status = "unresolved"
            else:
                status = ""
            records.append(Record(path=path, match=match, status=status))
    return records, stats


def cmd_scan(args: argparse.Namespace) -> int:
    pack = load_pack(args)
    records, stats = _collect_and_scan(args, pack)
    emit_report(args, records, stats, pack, "合规扫描报告", "scan")
    return 1 if any(record.match.action != "keep" for record in records) else 0


def cmd_verify(args: argparse.Namespace) -> int:
    pack = load_pack(args)
    records, stats = _collect_and_scan(args, pack)
    emit_report(args, records, stats, pack, "合规残留复查", "verify")
    return 1 if records else 0


# ---------------------------------------------------------------------------
# 命令：apply
# ---------------------------------------------------------------------------


def _build_output_map(files: Sequence[Path], inputs: Sequence[str], out: Path) -> Dict[Path, Path]:
    if not files:
        return {}
    out_is_dir = out.is_dir() or len(files) > 1 or not out.suffix
    if not out_is_dir:
        if len(files) > 1:
            raise CLIError("多个输入文件时 --out 必须是目录")
        return {files[0]: out}

    single_dir = None
    if len(inputs) == 1 and Path(inputs[0]).is_dir():
        single_dir = Path(inputs[0])
    mapping: Dict[Path, Path] = {}
    for path in files:
        if single_dir is not None:
            try:
                relative = path.resolve().relative_to(single_dir.resolve())
            except ValueError:
                relative = Path(path.name)
        else:
            relative = Path(path.name)
        mapping[path] = out / relative
    return mapping


def _diff_line(prefix: str, line: str) -> str:
    if line.endswith("\n"):
        return prefix + line
    return prefix + line + "\n\\ No newline at end of file\n"


def _diff_text(old: str, new: str, name: str, context: int) -> str:
    """零依赖 unified diff。

    绝大多数合规替换是同行内改写，因此按行等长比较即可精确呈现；
    行数变化时退化为整文件 diff（仍然可读，只是更啰嗦）。
    不依赖 ``difflib``（部分精简版 Python 发行版缺失该模块）。
    """

    old_lines = old.splitlines(keepends=True)
    new_lines = new.splitlines(keepends=True)
    output: List[str] = [f"--- {name} (before)\n", f"+++ {name} (after)\n"]

    if len(old_lines) != len(new_lines):
        output.append(f"@@ -1,{len(old_lines)} +1,{len(new_lines)} @@\n")
        for line in old_lines:
            output.append(_diff_line("-", line))
        for line in new_lines:
            output.append(_diff_line("+", line))
    else:
        total = len(old_lines)
        index = 0
        blocks: List[Tuple[int, int]] = []
        while index < total:
            if old_lines[index] == new_lines[index]:
                index += 1
                continue
            end = index
            while end < total and old_lines[end] != new_lines[end]:
                end += 1
            blocks.append((index, end))
            index = end

        for start, end in blocks:
            ctx_start = max(0, start - context)
            ctx_end = min(total, end + context)
            output.append(
                f"@@ -{ctx_start + 1},{ctx_end - ctx_start} "
                f"+{ctx_start + 1},{ctx_end - ctx_start} @@\n"
            )
            for position in range(ctx_start, start):
                output.append(_diff_line(" ", old_lines[position]))
            for position in range(start, end):
                output.append(_diff_line("-", old_lines[position]))
            for position in range(start, end):
                output.append(_diff_line("+", new_lines[position]))
            for position in range(end, ctx_end):
                output.append(_diff_line(" ", new_lines[position]))

    if len(output) > 400:
        output = output[:400]
        output.append("... (diff 已截断，完整内容见报告)\n")
    return "".join(output)


def _update_map_markdown(path: Path, entries: Sequence[Dict[str, str]], counts: Dict[str, int]) -> None:
    rows = [
        "| 原词 | 替换 | 规则 | 分类 | 次数 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for entry in entries:
        source = entry.get("source", "")
        rows.append(
            "| {source} | {target} | {rule} | {category} | {count} |".format(
                source=_md_cell(source, 40),
                target=_md_cell(entry.get("target", ""), 40),
                rule=_md_cell(entry.get("ruleId", ""), 40),
                category=_md_cell(entry.get("category", ""), 20),
                count=counts.get(source, 0),
            )
        )
    if path.exists():
        text = path.read_text(encoding="utf-8-sig")
    else:
        text = "# 统一替换映射\n\n"

    newline = "\r\n" if "\r\n" in text else "\n"
    block = newline.join([MAP_BEGIN, *rows, MAP_END])

    if MAP_BEGIN in text and MAP_END in text:
        start = text.index(MAP_BEGIN)
        end = text.index(MAP_END) + len(MAP_END)
        text = text[:start] + block + text[end:]
    else:
        text = text.rstrip() + newline + newline + block + newline
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.rstrip() + newline, encoding="utf-8")


def _write_rewrite_queue(
    path: Path,
    unresolved: Sequence[Record],
    pack: core.RulePack,
) -> None:
    lines = ["# 待改写队列（L3）", ""]
    lines.append(f"- 规则包：`{pack.source}`")
    lines.append(f"- 共 {len(unresolved)} 项")
    lines.append("")
    if not unresolved:
        lines.append("无待改写项。")
    else:
        current = None
        for record in unresolved:
            file_label = display_path(record.path)
            if file_label != current:
                current = file_label
                lines.append(f"## {file_label}")
                lines.append("")
            match = record.match
            context = core.context_snippet(
                _text_cache.get(str(record.path), match.text), match.start, match.end
            )
            lines.append(f"### {match.line}:{match.column} · {match.rule_id}")
            lines.append("")
            lines.append(f"- 分类：{match.category}（严重级 {match.severity}）")
            escaped = match.text.replace("`", "\\`")
            lines.append(f"- 原文：`{escaped}`")
            lines.append(f"- 上下文：{context}")
            lines.append(f"- 建议：{match.suggestion or '（无）'}")
            lines.append(f"- 理由：{match.note or '（未填写）'}")
            lines.append("")
            lines.append(
                "按 `assets/prompts/sentence-rewrite.md` 改写后，登记到 "
                "`compliance/rewrite-map.md` 的句级表，再重跑 `verify`。"
            )
            lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def cmd_apply(args: argparse.Namespace) -> int:
    if args.in_place and args.out:
        raise CLIError("--in-place 与 --out 不能同时使用")
    if not args.in_place and not args.out and not args.dry_run:
        raise CLIError("需要 --in-place、--out 或 --dry-run 之一")

    map_path = Path(args.map_json) if args.map_json else None
    if map_path and map_path.exists():
        map_entries = core.load_rewrite_map(map_path)
    else:
        map_entries = []

    pack = core.load_rule_pack(
        Path(args.rules), profile=split_csv(args.profile), map_entries=map_entries
    )
    options = build_scan_options(args)

    include = [item for item in (split_csv(args.include) or ()) if item]
    exclude = [item for item in (split_csv(args.exclude) or ()) if item]
    files, skipped = collect_files(args.inputs, include, exclude)
    if not files:
        raise CLIError("没有找到可处理的文本文件")

    output_map: Dict[Path, Path] = {}
    if args.out:
        output_map = _build_output_map(files, args.inputs, Path(args.out))

    stats = RunStats(skipped=skipped)
    records: List[Record] = []
    applied_entries: Dict[str, Dict[str, str]] = {}
    applied_counts: Dict[str, int] = {}
    changed_paths: List[Path] = []

    for path in files:
        try:
            item = read_text_file(path)
        except UnicodeDecodeError:
            stats.skipped.append(str(path))
            continue
        except CLIError:
            stats.skipped.append(str(path))
            continue
        except OSError as exc:
            raise CLIError(f"读取失败：{path}（{exc}）")

        stats.files += 1
        stats.chars += len(item.text)
        _text_cache[str(path)] = item.text

        matches = core.with_positions(item.text, core.scan_text(item.text, pack, options))
        result = core.apply_replacements(
            item.text, matches, pack, mark_rewrites=args.mark
        )

        for match in result.applied:
            records.append(Record(path=path, match=match, status="applied"))
            source = item.text[match.start : match.end]
            rule_id = match.rule_id
            if rule_id.startswith("map."):
                continue
            applied_entries.setdefault(
                source,
                {
                    "source": source,
                    "target": match.suggestion,
                    "ruleId": rule_id,
                    "category": match.category,
                },
            )
            applied_counts[source] = applied_counts.get(source, 0) + 1
        for match in result.unresolved:
            records.append(Record(path=path, match=match, status="unresolved"))
        for match in result.kept:
            records.append(Record(path=path, match=match, status="kept"))

        changed = result.text != item.text
        if changed:
            stats.changed += 1
            changed_paths.append(path)

        if args.diff and changed and not args.quiet:
            sys.stdout.write(_diff_text(item.text, result.text, display_path(path), args.diff_context))

        if args.dry_run:
            continue

        if args.in_place:
            destination = path
        else:
            destination = output_map[path]
            if destination.resolve() == path.resolve():
                raise CLIError(f"--out 指向了源文件，请改用 --in-place：{path}")

        if not changed and args.out:
            # 构建场景下也要保持目录结构完整
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(encode_text_file(item, item.text))
            continue

        if not changed:
            continue

        destination.parent.mkdir(parents=True, exist_ok=True)
        if args.in_place and not args.no_backup:
            backup = path.with_name(path.name + ".bak")
            shutil.copyfile(path, backup)
        destination.write_bytes(encode_text_file(item, result.text))

    if args.dry_run:
        if not args.quiet:
            print("预演模式：未写入文本、映射与队列。")
    else:
        if map_path:
            existing = {
                entry["source"]: entry
                for entry in map_entries
                if entry.get("source")
            }
            for source, entry in applied_entries.items():
                existing.setdefault(source, entry)
            merged = list(existing.values())
            map_path.parent.mkdir(parents=True, exist_ok=True)
            map_path.write_text(
                json.dumps({"version": 1, "entries": merged}, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            markdown_path = map_path.with_suffix(".md")
            _update_map_markdown(markdown_path, merged, applied_counts)

        if args.rewrite_queue:
            unresolved_records = [record for record in records if record.status == "unresolved"]
            _write_rewrite_queue(Path(args.rewrite_queue), unresolved_records, pack)

    emit_report(args, records, stats, pack, "合规替换报告", "apply")

    if not args.quiet and stats.changed:
        action = "预演（未写入）" if args.dry_run else "已写入"
        print(f"{action} {stats.changed} 个文件，备份 {'关闭' if args.no_backup else '开启'}")

    return 1 if any(record.status == "unresolved" for record in records) else 0


# ---------------------------------------------------------------------------
# 命令：lint
# ---------------------------------------------------------------------------


def cmd_lint(args: argparse.Namespace) -> int:
    report = core.lint_rule_pack(Path(args.rules), strict=args.strict)
    if args.json:
        print(
            json.dumps(
                {
                    "errors": [
                        {"code": issue.code, "message": issue.message, "where": issue.where}
                        for issue in report.errors
                    ],
                    "warnings": [
                        {"code": issue.code, "message": issue.message, "where": issue.where}
                        for issue in report.warnings
                    ],
                    "stats": report.stats,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 1 if report.errors else 0

    if not args.quiet:
        print(f"规则包：{args.rules}")
        stats = report.stats
        if stats:
            print(
                "统计：{rules} 条（启用 {enabled} / literal {literal} / regex {regex}），"
                "白名单 {whitelist}，分类 {categories}".format(**stats)
            )
        for issue in report.issues:
            mark = "✗" if issue.level == "error" else "⚠"
            print(f"{mark} [{issue.code}] {issue.message}")
        print(f"结论：{len(report.errors)} error / {len(report.warnings)} warning")
    return 1 if report.errors else 0


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="compliance_cli.py",
        description="内容合规降敏替换：规则包体检、扫描、替换、残留复查。",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="在项目下初始化 compliance/ 目录")
    init_parser.add_argument("--dest", default=".", help="项目根目录（默认当前目录）")
    init_parser.add_argument("--profile", default=None, help="题材/风格键，逗号分隔，如 novel,urban")
    init_parser.add_argument("--force", action="store_true", help="覆盖已存在文件")
    init_parser.set_defaults(func=cmd_init, command="init")

    def add_common(sub: argparse.ArgumentParser, with_inputs: bool = True) -> None:
        sub.add_argument("--rules", required=True, help="规则包路径")
        if with_inputs:
            sub.add_argument("--in", dest="inputs", nargs="+", required=True, help="文件或目录")
        sub.add_argument("--profile", default=None, help="覆盖 meta.profile，逗号分隔")
        sub.add_argument("--map-json", dest="map_json", default=None, help="rewrite-map.json 路径")
        sub.add_argument("--categories", default=None, help="只处理指定分类，逗号分隔")
        sub.add_argument("--min-severity", dest="min_severity", type=int, default=0, help="最低严重级 0-5")
        sub.add_argument("--no-ignore-spaces", dest="ignore_spaces", action="store_false", default=None,
                         help="关闭「忽略空格」容错匹配")
        sub.add_argument("--include", default=None, help="目录模式下包含的 glob，逗号分隔，如 *.md,*.txt")
        sub.add_argument("--exclude", default=None, help="排除的 glob，逗号分隔")
        sub.add_argument("--report", default=None, help="报告输出路径（.md 或 .json）")
        sub.add_argument("--format", choices=("markdown", "md", "json"), default=None, help="报告格式")
        sub.add_argument("--quiet", action="store_true", help="不打印正文报告")

    scan_parser = subparsers.add_parser("scan", help="只扫描并出报告")
    add_common(scan_parser)
    scan_parser.set_defaults(func=cmd_scan, command="scan")

    verify_parser = subparsers.add_parser("verify", help="复查残留（keep 不计）")
    add_common(verify_parser)
    verify_parser.set_defaults(func=cmd_verify, command="verify")

    apply_parser = subparsers.add_parser("apply", help="应用 L0-L2 替换")
    add_common(apply_parser)
    apply_parser.add_argument("--in-place", dest="in_place", action="store_true", help="就地写入")
    apply_parser.add_argument("--out", default=None, help="输出目录或单文件")
    apply_parser.add_argument("--dry-run", dest="dry_run", action="store_true", help="不写文件")
    apply_parser.add_argument("--diff", action="store_true", help="打印 unified diff")
    apply_parser.add_argument("--diff-context", dest="diff_context", type=int, default=2, help="diff 上下文行数")
    apply_parser.add_argument("--no-backup", dest="no_backup", action="store_true", help="就地写入时不生成 .bak")
    apply_parser.add_argument("--rewrite-queue", dest="rewrite_queue", default=None, help="待改写队列输出路径")
    apply_parser.add_argument("--mark", action="store_true", help="在 rewrite 命中处插入【待改写】标记")
    apply_parser.set_defaults(func=cmd_apply, command="apply")

    lint_parser = subparsers.add_parser("lint", help="规则包体检")
    lint_parser.add_argument("--rules", required=True, help="规则包路径")
    lint_parser.add_argument("--strict", action="store_true", help="警告也视为错误")
    lint_parser.add_argument("--json", action="store_true", help="JSON 输出")
    lint_parser.add_argument("--quiet", action="store_true", help="不打印")
    lint_parser.set_defaults(func=cmd_lint, command="lint")

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:  # pragma: no cover - 老版本 Python
        pass

    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except core.RulePackError as exc:
        print(f"规则包错误：{exc}", file=sys.stderr)
        return 2
    except CLIError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"IO 错误：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
