"""SQLite 语料库读写层。

一个 ``.db`` 文件对应一个内容风格库；库路径完全由使用者通过
``--db 库名=路径`` 指定，本模块不读取任何 JSON 规则包。

运行期只以只读 URI 打开数据库；只有 ``init_library`` 会写入。
Python 3.8+，仅标准库。
"""

from __future__ import annotations

import json
import re
import sqlite3
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import compliance_core as core

SKILL_ROOT = Path(__file__).resolve().parent.parent
DB_ASSETS = SKILL_ROOT / "assets" / "db"
SCHEMA_PATH = DB_ASSETS / "schema.sql"
SEED_BASE_PATH = DB_ASSETS / "seed.base.sql"

DB_SCHEMA_VERSION = 2
LIBRARY_NAME_RE = re.compile(r"^[0-9A-Za-z_\u4e00-\u9fff][0-9A-Za-z_.\-\u4e00-\u9fff]*$")
DEFAULT_META = {
    "schema_version": str(DB_SCHEMA_VERSION),
    "language": "zh-CN",
    "profile": "[]",
    "defaults": json.dumps(core.BUILTIN_DEFAULTS, ensure_ascii=False),
}


@dataclass(frozen=True)
class LibrarySpec:
    """``--db 库名=路径`` 解析结果。"""

    name: str
    path: Path


# ---------------------------------------------------------------------------
# 参数解析
# ---------------------------------------------------------------------------


def parse_specs(values: Optional[Sequence[str]]) -> Tuple[LibrarySpec, ...]:
    if not values:
        return ()
    if isinstance(values, str):
        values = [values]
    specs: List[LibrarySpec] = []
    names = set()
    paths = set()
    for raw in values:
        text = (raw or "").strip()
        if not text:
            continue
        if "=" not in text:
            raise core.RulePackError(f"--db 需要「库名=路径」格式，收到：{raw!r}")
        name, path_text = text.split("=", 1)
        name = name.strip()
        path_text = path_text.strip()
        if not name or not path_text:
            raise core.RulePackError(f"--db 需要「库名=路径」格式，收到：{raw!r}")
        if not LIBRARY_NAME_RE.match(name):
            raise core.RulePackError(
                f"库名「{name}」不合法：只允许中英文、数字、下划线、点与连字符"
            )
        if name in names:
            raise core.RulePackError(f"库名重复：{name}")
        path = Path(path_text).expanduser().resolve()
        if str(path) in paths:
            raise core.RulePackError(f"同一个库文件被重复传入：{path}")
        names.add(name)
        paths.add(str(path))
        specs.append(LibrarySpec(name=name, path=path))
    if not specs:
        raise core.RulePackError("至少需要一个 --db 库名=路径")
    return tuple(specs)


def require_single(specs: Sequence[LibrarySpec]) -> LibrarySpec:
    if len(specs) != 1:
        raise core.RulePackError("该命令一次只能操作一个库（仅传一个 --db）")
    return specs[0]


# ---------------------------------------------------------------------------
# 连接
# ---------------------------------------------------------------------------


def _connect(path: Path, *, readonly: bool) -> sqlite3.Connection:
    if not path.exists():
        raise core.RulePackError(f"语料库不存在：{path}")
    if not path.is_file():
        raise core.RulePackError(f"语料库路径不是文件：{path}")
    if readonly:
        uri = "file:" + urllib.parse.quote(path.as_posix(), safe="/:") + "?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
    else:
        conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    return conn


def _read_meta(conn: sqlite3.Connection) -> Dict[str, str]:
    try:
        rows = conn.execute("SELECT key, value FROM meta").fetchall()
    except sqlite3.DatabaseError as exc:
        raise core.RulePackError(f"不是有效的语料库（缺少 meta 表）：{exc}")
    return {str(row["key"]): str(row["value"]) for row in rows}


def _decode_json(text: str, where: str, fallback: Any) -> Any:
    if not text:
        return fallback
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise core.RulePackError(f"{where} 不是合法 JSON：{exc}")


def _as_bool(value: Any) -> bool:
    return bool(value)


def _rule_row(row: sqlite3.Row) -> Dict[str, Any]:
    rule_id = str(row["id"])
    word_boundary = row["word_boundary"]
    return {
        "id": rule_id,
        "category": str(row["category"]),
        "severity": int(row["severity"]),
        "pattern": str(row["pattern"]),
        "type": str(row["type"]),
        "strategy": str(row["strategy"]),
        "replacement": str(row["replacement"] or ""),
        "alternatives": _decode_json(row["alternatives"], f"{rule_id}.alternatives", []),
        "styles": _decode_json(row["styles"], f"{rule_id}.styles", {}),
        "variants": _decode_json(row["variants"], f"{rule_id}.variants", []),
        "profiles": _decode_json(row["profiles"], f"{rule_id}.profiles", []),
        "priority": int(row["priority"]),
        "enabled": _as_bool(row["enabled"]),
        "wordBoundary": None if word_boundary is None else bool(word_boundary),
        "note": str(row["note"] or ""),
    }


def _whitelist_row(row: sqlite3.Row) -> Dict[str, Any]:
    entry_id = str(row["id"])
    return {
        "pattern": str(row["pattern"]),
        "type": str(row["type"]),
        "reason": str(row["reason"] or ""),
        "profiles": _decode_json(row["profiles"], f"{entry_id}.profiles", []),
    }


# ---------------------------------------------------------------------------
# 初始化
# ---------------------------------------------------------------------------


def init_library(
    spec: LibrarySpec,
    *,
    seed: bool = False,
    profile: Sequence[str] = (),
    force: bool = False,
) -> Dict[str, int]:
    """创建空库（可选写入内置种子词库），返回写入数量。"""

    if not SCHEMA_PATH.exists():
        raise core.RulePackError(f"缺少 schema 文件：{SCHEMA_PATH}")
    if spec.path.exists():
        if not force:
            raise core.RulePackError(f"语料库已存在（如需重建请加 --force）：{spec.path}")
        spec.path.unlink()
    spec.path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(spec.path))
    try:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        meta = dict(DEFAULT_META)
        meta["library_name"] = spec.name
        meta["profile"] = json.dumps(list(profile), ensure_ascii=False)
        conn.executemany(
            "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", list(meta.items())
        )
        if seed:
            if not SEED_BASE_PATH.exists():
                raise core.RulePackError(f"缺少内置种子词库：{SEED_BASE_PATH}")
            conn.executescript(SEED_BASE_PATH.read_text(encoding="utf-8"))
        conn.commit()
    except sqlite3.DatabaseError as exc:
        raise core.RulePackError(f"创建语料库失败：{exc}")
    finally:
        conn.close()

    counts = stats_library(spec)
    return {
        "rules": int(counts.get("rules", 0)),
        "whitelist": int(counts.get("whitelist", 0)),
    }


# ---------------------------------------------------------------------------
# 加载
# ---------------------------------------------------------------------------


def load_pack(spec: LibrarySpec, *, profile: Optional[Sequence[str]] = None) -> core.RulePack:
    """按库构建单个规则包；``profile`` 为空时使用库内 meta.profile。"""

    conn = _connect(spec.path, readonly=True)
    try:
        meta = _read_meta(conn)
        version = meta.get("schema_version", "0")
        if version != str(DB_SCHEMA_VERSION):
            raise core.RulePackError(
                f"库「{spec.name}」schema_version={version}，当前仅支持 {DB_SCHEMA_VERSION}"
            )
        defaults = _decode_json(meta.get("defaults", ""), "meta.defaults", {})
        if not isinstance(defaults, dict):
            raise core.RulePackError(f"库「{spec.name}」meta.defaults 必须是对象")
        try:
            rules = [_rule_row(row) for row in conn.execute("SELECT * FROM rules ORDER BY rowid")]
            whitelist = [
                _whitelist_row(row) for row in conn.execute("SELECT * FROM whitelist ORDER BY rowid")
            ]
        except sqlite3.DatabaseError as exc:
            raise core.RulePackError(f"库「{spec.name}」表结构异常：{exc}")
    finally:
        conn.close()

    raw = {
        "meta": {
            "name": meta.get("library_name") or spec.name,
            "language": meta.get("language") or "zh-CN",
            "description": meta.get("description", ""),
            "profile": _decode_json(meta.get("profile", ""), "meta.profile", []),
        },
        "defaults": defaults,
        "rules": rules,
        "whitelist": whitelist,
        "source": str(spec.path),
    }
    try:
        return core.build_rule_pack(raw, profile=profile, library=spec.name)
    except core.RulePackError as exc:
        raise core.RulePackError(f"库「{spec.name}」：{exc}")


def load_packs(
    specs: Sequence[LibrarySpec], *, profile: Optional[Sequence[str]] = None
) -> core.RulePack:
    if not specs:
        raise core.RulePackError("至少需要一个 --db 库名=路径")
    packs = [load_pack(spec, profile=profile) for spec in specs]
    return core.merge_packs(packs)


# ---------------------------------------------------------------------------
# 体检与统计
# ---------------------------------------------------------------------------


def check_library(spec: LibrarySpec, *, strict: bool = False) -> core.LintReport:
    issues: List[core.LintIssue] = []
    try:
        pack = load_pack(spec)
    except core.RulePackError as exc:
        return core.LintReport(
            issues=[core.LintIssue("error", "E-LOAD", str(exc))], stats={}
        )

    report = core.lint_rule_pack(pack, strict=False)
    issues.extend(report.issues)

    meta_name = pack.name
    if meta_name != spec.name:
        issues.append(
            core.LintIssue(
                "warning",
                "W-LIB-NAME",
                f"库名「{spec.name}」与 meta.library_name「{meta_name}」不一致",
                spec.name,
            )
        )
    if not pack.rules:
        issues.append(
            core.LintIssue("warning", "W-LIB-EMPTY", f"库「{spec.name}」没有规则", spec.name)
        )
    if not pack.profile:
        issues.append(
            core.LintIssue(
                "warning",
                "W-LIB-PROFILE",
                f"库「{spec.name}」未声明 profile，styles 变体不会被选中",
                spec.name,
            )
        )

    if strict:
        for issue in issues:
            if issue.level == "warning":
                issue.level = "error"
                issue.code = "S-" + issue.code

    stats = dict(report.stats)
    stats["library"] = 1
    return core.LintReport(issues=issues, stats=stats)


def stats_library(spec: LibrarySpec) -> Dict[str, Any]:
    conn = _connect(spec.path, readonly=True)
    try:
        meta = _read_meta(conn)
        total = int(conn.execute("SELECT COUNT(*) FROM rules").fetchone()[0])
        enabled = int(conn.execute("SELECT COUNT(*) FROM rules WHERE enabled=1").fetchone()[0])
        whitelist = int(conn.execute("SELECT COUNT(*) FROM whitelist").fetchone()[0])
        by_category = {
            str(row["category"]): int(row["count"])
            for row in conn.execute(
                "SELECT category, COUNT(*) AS count FROM rules GROUP BY category ORDER BY category"
            )
        }
        by_strategy = {
            str(row["strategy"]): int(row["count"])
            for row in conn.execute(
                "SELECT strategy, COUNT(*) AS count FROM rules GROUP BY strategy ORDER BY strategy"
            )
        }
    except sqlite3.DatabaseError as exc:
        raise core.RulePackError(f"库「{spec.name}」统计失败：{exc}")
    finally:
        conn.close()

    return {
        "name": spec.name,
        "path": str(spec.path),
        "library_name": meta.get("library_name", ""),
        "schema_version": meta.get("schema_version", ""),
        "rules": total,
        "enabled": enabled,
        "whitelist": whitelist,
        "by_category": by_category,
        "by_strategy": by_strategy,
    }


def list_rules(spec: LibrarySpec, *, category: Optional[str] = None) -> List[Dict[str, Any]]:
    """供 ``db list`` 输出规则清单（不加载匹配引擎）。"""

    conn = _connect(spec.path, readonly=True)
    try:
        if category:
            rows = conn.execute(
                "SELECT id, category, strategy, severity, enabled, pattern, replacement, note "
                "FROM rules WHERE category=? ORDER BY id",
                (category,),
            )
        else:
            rows = conn.execute(
                "SELECT id, category, strategy, severity, enabled, pattern, replacement, note "
                "FROM rules ORDER BY id"
            )
        return [
            {
                "id": str(row["id"]),
                "category": str(row["category"]),
                "strategy": str(row["strategy"]),
                "severity": int(row["severity"]),
                "enabled": bool(row["enabled"]),
                "pattern": str(row["pattern"]),
                "replacement": str(row["replacement"] or ""),
                "note": str(row["note"] or ""),
            }
            for row in rows
        ]
    finally:
        conn.close()
