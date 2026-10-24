"""语料库体检测试：结构、正则风险、自污染、告警升级。"""

from __future__ import annotations

import sqlite3

from support import (
    assert_eq,
    assert_in,
    assert_true,
    cleanup,
    core,
    db,
    make_rule,
    make_temp_dir,
    seed_db,
    write_rule_db,
)


def _codes(report: core.LintReport) -> list:
    return [issue.code for issue in report.issues]


def _check(directory, rules, **kwargs):
    spec = write_rule_db(directory, rules, **kwargs)
    return db.check_library(spec)


def test_seed_library_is_clean():
    tmp = make_temp_dir()
    try:
        spec = seed_db(tmp, profile=["novel", "urban"])
        report = db.check_library(spec, strict=True)
        assert_eq(report.errors, [], "内置种子库不应有错误")
        assert_eq(report.warnings, [], "内置种子库不应有告警")
        assert_true(report.stats["rules"] >= 80)
        assert_eq(report.stats["libraries"], 1)
    finally:
        cleanup(tmp)


def test_duplicate_rule_id_is_rejected_by_database():
    tmp = make_temp_dir()
    try:
        try:
            write_rule_db(tmp, [make_rule("dup"), make_rule("dup", "其他")])
        except sqlite3.IntegrityError:
            pass
        else:
            raise AssertionError("重复 rule id 应被主键约束拒绝")
    finally:
        cleanup(tmp)


def test_invalid_regex_fails_load():
    tmp = make_temp_dir()
    try:
        report = _check(tmp, [make_rule("bad", "[", type="regex")])
        assert_in("E-LOAD", _codes(report))
        assert_in("正则", report.issues[0].message)
    finally:
        cleanup(tmp)


def test_self_contamination_is_error():
    tmp = make_temp_dir()
    try:
        report = _check(
            tmp, [make_rule("blood", "血", replacement="血色", category="gore")]
        )
        assert_in("E-SELF-CONTAMINATION", _codes(report))
    finally:
        cleanup(tmp)


def test_empty_replacement_fails_load():
    tmp = make_temp_dir()
    try:
        report = _check(tmp, [make_rule("empty", replacement="")])
        assert_in("E-LOAD", _codes(report))
        assert_in("replacement", report.issues[0].message)
    finally:
        cleanup(tmp)


def test_catastrophic_regex_is_error():
    tmp = make_temp_dir()
    try:
        report = _check(tmp, [make_rule("risky", "(.*)+", type="regex")])
        assert_in("E-REGEX-RISK", _codes(report))
    finally:
        cleanup(tmp)


def test_keep_without_note_warns_and_strict_escalates():
    tmp = make_temp_dir()
    try:
        spec = write_rule_db(
            tmp,
            [make_rule("keep", "自杀", strategy="keep", replacement="")],
            profile=["novel"],
        )
        report = db.check_library(spec)
        assert_in("W-KEEP-NOTE", _codes(report))
        assert_eq(report.errors, [])

        strict_report = db.check_library(spec, strict=True)
        assert_eq(len(strict_report.errors), 1)
        assert_true(strict_report.errors[0].code.startswith("S-"))
    finally:
        cleanup(tmp)


def test_unknown_category_warns():
    tmp = make_temp_dir()
    try:
        report = _check(tmp, [make_rule("cat", category="custom-category")])
        assert_in("W-CATEGORY", _codes(report))
    finally:
        cleanup(tmp)


def test_duplicate_pattern_same_priority_warns():
    tmp = make_temp_dir()
    try:
        report = _check(
            tmp,
            [
                make_rule("a", "杀死", replacement="A", priority=50),
                make_rule("b", "杀死", replacement="B", priority=50),
            ],
        )
        assert_in("W-DUP-PATTERN", _codes(report))
    finally:
        cleanup(tmp)


def test_duplicate_pattern_across_libraries_is_allowed():
    tmp = make_temp_dir()
    try:
        left = write_rule_db(
            tmp, [make_rule("a", "杀死", replacement="A")], name="left"
        )
        right = write_rule_db(
            tmp, [make_rule("b", "杀死", replacement="B")], name="right"
        )
        pack = db.load_packs((left, right))
        report = core.lint_rule_pack(pack)
        assert_eq([issue for issue in report.issues if issue.code == "W-DUP-PATTERN"], [])
    finally:
        cleanup(tmp)


def test_duplicate_alternatives_warn():
    tmp = make_temp_dir()
    try:
        report = _check(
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
        assert_in("W-ALT-DUP", _codes(report))
    finally:
        cleanup(tmp)


def test_whitelist_without_reason_warns():
    tmp = make_temp_dir()
    try:
        report = _check(
            tmp,
            [make_rule("kill", "杀死")],
            whitelist=[{"pattern": "杀死癌细胞", "type": "literal"}],
        )
        assert_in("W-WL-REASON", _codes(report))
    finally:
        cleanup(tmp)


def test_invalid_severity_fails_load():
    tmp = make_temp_dir()
    try:
        report = _check(tmp, [make_rule("bad", severity=9)])
        assert_in("E-LOAD", _codes(report))
        assert_in("severity", report.issues[0].message)
    finally:
        cleanup(tmp)
