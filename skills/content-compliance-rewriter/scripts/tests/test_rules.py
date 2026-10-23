"""规则包加载与 lint 测试。"""

from __future__ import annotations

from support import (
    ASSETS_DIR,
    assert_eq,
    assert_in,
    assert_true,
    cleanup,
    core,
    make_rule,
    make_temp_dir,
    write_rule_pack,
)


def _codes(report: core.LintReport) -> list:
    return [issue.code for issue in report.issues]


def test_base_lexicon_is_clean():
    report = core.lint_rule_pack(ASSETS_DIR / "lexicon.base.json", strict=True)
    assert_eq(report.errors, [], "内置词库不应有错误")
    assert_eq(report.warnings, [], "内置词库不应有告警")
    assert_true(report.stats["rules"] > 50)


def test_duplicate_id_is_error():
    tmp = make_temp_dir()
    try:
        path = write_rule_pack(tmp, [make_rule("dup"), make_rule("dup", "其他")])
        report = core.lint_rule_pack(path)
        assert_in("E-DUP-ID", _codes(report))
    finally:
        cleanup(tmp)


def test_invalid_regex_is_error():
    tmp = make_temp_dir()
    try:
        path = write_rule_pack(tmp, [make_rule("bad", "[", type="regex")])
        report = core.lint_rule_pack(path)
        assert_in("E-RULE", _codes(report))
    finally:
        cleanup(tmp)


def test_self_contamination_is_error():
    tmp = make_temp_dir()
    try:
        path = write_rule_pack(
            tmp,
            [
                make_rule("blood", "血", replacement="血色", category="gore"),
            ],
        )
        report = core.lint_rule_pack(path)
        assert_in("E-SELF-CONTAMINATION", _codes(report))
    finally:
        cleanup(tmp)


def test_empty_replacement_is_error():
    tmp = make_temp_dir()
    try:
        path = write_rule_pack(tmp, [make_rule("empty", replacement="")])
        report = core.lint_rule_pack(path)
        assert_in("E-RULE", _codes(report))
    finally:
        cleanup(tmp)


def test_catastrophic_regex_is_error():
    tmp = make_temp_dir()
    try:
        path = write_rule_pack(tmp, [make_rule("risky", "(.*)+", type="regex")])
        report = core.lint_rule_pack(path)
        assert_in("E-REGEX-RISK", _codes(report))
    finally:
        cleanup(tmp)


def test_missing_extends_is_error():
    tmp = make_temp_dir()
    try:
        path = write_rule_pack(tmp, [], extends=["./missing.json"])
        report = core.lint_rule_pack(path)
        assert_in("E-LOAD", _codes(report))
    finally:
        cleanup(tmp)


def test_extends_cycle_is_error():
    tmp = make_temp_dir()
    try:
        write_rule_pack(tmp, [], extends=["./b.json"], filename="a.json")
        write_rule_pack(tmp, [], extends=["./a.json"], filename="b.json")
        report = core.lint_rule_pack(tmp / "a.json")
        assert_in("E-LOAD", _codes(report))
        assert_in("成环", report.errors[0].message)
    finally:
        cleanup(tmp)


def test_keep_without_note_warns_and_strict_escalates():
    tmp = make_temp_dir()
    try:
        path = write_rule_pack(
            tmp,
            [make_rule("keep", "自杀", strategy="keep", replacement="")],
        )
        report = core.lint_rule_pack(path)
        assert_in("W-KEEP-NOTE", _codes(report))
        assert_eq(report.errors, [])

        strict_report = core.lint_rule_pack(path, strict=True)
        assert_eq(len(strict_report.errors), 1)
        assert_true(strict_report.errors[0].code.startswith("S-"))
    finally:
        cleanup(tmp)


def test_unknown_category_warns():
    tmp = make_temp_dir()
    try:
        path = write_rule_pack(tmp, [make_rule("cat", category="custom-category")])
        report = core.lint_rule_pack(path)
        assert_in("W-CATEGORY", _codes(report))
    finally:
        cleanup(tmp)


def test_duplicate_pattern_same_priority_warns():
    tmp = make_temp_dir()
    try:
        path = write_rule_pack(
            tmp,
            [
                make_rule("a", "杀死", replacement="A", priority=50),
                make_rule("b", "杀死", replacement="B", priority=50),
            ],
        )
        report = core.lint_rule_pack(path)
        assert_in("W-DUP-PATTERN", _codes(report))
    finally:
        cleanup(tmp)


def test_duplicate_alternatives_warn():
    tmp = make_temp_dir()
    try:
        path = write_rule_pack(
            tmp,
            [
                make_rule(
                    "alt",
                    "动手",
                    strategy="alternatives",
                    replacement="",
                    alternatives=["出手", "出手"],
                )
            ],
        )
        report = core.lint_rule_pack(path)
        assert_in("W-ALT-DUP", _codes(report))
    finally:
        cleanup(tmp)


def test_whitelist_without_reason_warns():
    tmp = make_temp_dir()
    try:
        path = write_rule_pack(
            tmp,
            [make_rule("kill", "杀死")],
            whitelist=[{"pattern": "杀死癌细胞", "type": "literal"}],
        )
        report = core.lint_rule_pack(path)
        assert_in("W-WL-REASON", _codes(report))
    finally:
        cleanup(tmp)


def test_invalid_severity_fails_load():
    tmp = make_temp_dir()
    try:
        path = write_rule_pack(tmp, [make_rule("bad", severity=9)])
        try:
            core.load_rule_pack(path)
        except core.RulePackError as exc:
            assert_in("severity", str(exc))
        else:
            raise AssertionError("非法 severity 应当加载失败")
    finally:
        cleanup(tmp)


def test_extends_override_and_whitelist_concat():
    tmp = make_temp_dir()
    try:
        write_rule_pack(
            tmp,
            [make_rule("kill", "杀死", replacement="【base】")],
            whitelist=[{"pattern": "杀死癌细胞", "reason": "医学"}],
            filename="base.json",
        )
        path = write_rule_pack(
            tmp,
            [make_rule("kill", "杀死", replacement="【child】")],
            extends=["./base.json"],
        )
        pack = core.load_rule_pack(path)
        assert_eq(len(pack.rules), 1)
        matches = core.scan_text("杀死", pack)
        assert_eq(matches[0].suggestion, "【child】")
        assert_eq(len(pack.whitelist), 1)
    finally:
        cleanup(tmp)
