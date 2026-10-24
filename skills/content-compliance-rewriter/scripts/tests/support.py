"""测试辅助：临时 SQLite 语料库、内存规则包与轻量断言。"""

from __future__ import annotations

import json
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent
SKILL_ROOT = SCRIPTS_DIR.parent
ASSETS_DIR = SKILL_ROOT / "assets"
CLI_PATH = SCRIPTS_DIR / "compliance_cli.py"

sys.path.insert(0, str(SCRIPTS_DIR))

import compliance_core as core  # noqa: E402
import compliance_db as db  # noqa: E402
import compliance_placeholder as ph  # noqa: E402


def make_temp_dir() -> Path:
    return Path(tempfile.mkdtemp(prefix="ccr-test-"))


def cleanup(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)


def make_rule(rule_id: str = "r1", pattern: str = "杀死", **overrides: Any) -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "id": rule_id,
        "category": "violence",
        "severity": 3,
        "pattern": pattern,
        "strategy": "replace",
        "replacement": "X",
    }
    data.update(overrides)
    return data


def make_whitelist(pattern: str, **overrides: Any) -> Dict[str, Any]:
    data: Dict[str, Any] = {"pattern": pattern, "type": "literal", "reason": "测试白名单"}
    data.update(overrides)
    return data


def make_pack(
    rules: Sequence[Dict[str, Any]],
    *,
    whitelist: Optional[Sequence[Dict[str, Any]]] = None,
    profile: Optional[Sequence[str]] = None,
    defaults: Optional[Dict[str, Any]] = None,
    library: str = "test",
) -> core.RulePack:
    """不落盘的内存规则包，用于纯匹配/占位测试。"""

    raw = {
        "meta": {"name": library, "language": "zh-CN", "profile": list(profile or [])},
        "defaults": dict(defaults or {}),
        "rules": list(rules),
        "whitelist": list(whitelist or []),
        "source": f"memory://{library}",
    }
    return core.build_rule_pack(raw, profile=profile, library=library)


def _rule_values(rule: Dict[str, Any]) -> tuple:
    word_boundary = rule.get("wordBoundary")
    return (
        rule["id"],
        rule.get("category", "violence"),
        int(rule.get("severity", 2)),
        rule["pattern"],
        rule.get("type", "literal"),
        rule.get("strategy", "replace"),
        rule.get("replacement") or "",
        json.dumps(rule.get("alternatives") or [], ensure_ascii=False),
        json.dumps(rule.get("styles") or {}, ensure_ascii=False),
        json.dumps(rule.get("variants") or [], ensure_ascii=False),
        json.dumps(rule.get("profiles") or [], ensure_ascii=False),
        int(rule.get("priority", 50)),
        1 if rule.get("enabled", True) else 0,
        None if word_boundary is None else (1 if word_boundary else 0),
        rule.get("note") or "",
    )


def write_rule_db(
    directory: Path,
    rules: Sequence[Dict[str, Any]],
    *,
    whitelist: Optional[Sequence[Dict[str, Any]]] = None,
    profile: Optional[Sequence[str]] = None,
    defaults: Optional[Dict[str, Any]] = None,
    name: str = "test",
) -> db.LibrarySpec:
    """建一个只用测试规则的 SQLite 库。"""

    spec = db.LibrarySpec(name=name, path=Path(directory) / f"{name}.db")
    db.init_library(spec, profile=profile or ())
    conn = sqlite3.connect(str(spec.path))
    try:
        if defaults:
            merged = dict(core.BUILTIN_DEFAULTS)
            merged.update(defaults)
            conn.execute(
                "UPDATE meta SET value=? WHERE key='defaults'",
                (json.dumps(merged, ensure_ascii=False),),
            )
        for rule in rules:
            conn.execute(
                "INSERT INTO rules (id,category,severity,pattern,type,strategy,replacement,"
                "alternatives,styles,variants,profiles,priority,enabled,word_boundary,note) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                _rule_values(rule),
            )
        for index, entry in enumerate(whitelist or [], start=1):
            conn.execute(
                "INSERT INTO whitelist (id,pattern,type,reason,profiles,enabled) "
                "VALUES (?,?,?,?,?,1)",
                (
                    f"wl.{index:02d}",
                    entry["pattern"],
                    entry.get("type", "literal"),
                    entry.get("reason", ""),
                    json.dumps(entry.get("profiles") or [], ensure_ascii=False),
                ),
            )
        conn.commit()
    finally:
        conn.close()
    return spec


def seed_db(
    directory: Path, *, profile: Optional[Sequence[str]] = None, name: str = "base"
) -> db.LibrarySpec:
    spec = db.LibrarySpec(name=name, path=Path(directory) / f"{name}.db")
    db.init_library(spec, seed=True, profile=profile or ())
    return spec


def db_arg(spec: db.LibrarySpec) -> str:
    return f"{spec.name}={spec.path}"


def assert_eq(actual: Any, expected: Any, message: str = "") -> None:
    if actual != expected:
        raise AssertionError(f"{message}：expected {expected!r}, got {actual!r}")


def assert_true(value: Any, message: str = "") -> None:
    if not value:
        raise AssertionError(message or "expected truthy value")


def assert_in(needle: Any, haystack: Any, message: str = "") -> None:
    if needle not in haystack:
        raise AssertionError(f"{message}：{needle!r} not in {haystack!r}")


def assert_not_in(needle: Any, haystack: Any, message: str = "") -> None:
    if needle in haystack:
        raise AssertionError(f"{message}：{needle!r} unexpectedly in {haystack!r}")


def snippets(matches: List[core.Match]) -> List[str]:
    return [match.text for match in matches]
