"""测试辅助：临时目录、规则包构造与轻量断言。"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent
SKILL_ROOT = SCRIPTS_DIR.parent
ASSETS_DIR = SKILL_ROOT / "assets"
CLI_PATH = SCRIPTS_DIR / "compliance_cli.py"

sys.path.insert(0, str(SCRIPTS_DIR))

import compliance_core as core  # noqa: E402


def make_temp_dir() -> Path:
    return Path(tempfile.mkdtemp(prefix="ccr-test-"))


def cleanup(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)


def write_rule_pack(
    directory: Path,
    rules: List[Dict[str, Any]],
    *,
    whitelist: Optional[List[Dict[str, Any]]] = None,
    profile: Optional[List[str]] = None,
    defaults: Optional[Dict[str, Any]] = None,
    extends: Optional[List[str]] = None,
    filename: str = "rules.json",
) -> Path:
    data: Dict[str, Any] = {
        "schemaVersion": 1,
        "meta": {"name": "test-pack", "profile": profile or []},
        "rules": rules,
    }
    if whitelist is not None:
        data["whitelist"] = whitelist
    if defaults:
        data["defaults"] = defaults
    if extends:
        data["extends"] = extends
    path = Path(directory) / filename
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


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
