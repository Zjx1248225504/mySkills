"""SQLite 语料库测试：参数、建库、加载、多库合并与体检。"""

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


def test_parse_specs_accepts_single_and_multiple():
    specs = db.parse_specs("base=./base.db")
    assert_eq(len(specs), 1)
    assert_eq(specs[0].name, "base")

    specs = db.parse_specs(["a=./a.db", "b=./b.db"])
    assert_eq([spec.name for spec in specs], ["a", "b"])


def test_parse_specs_rejects_bad_input():
    for bad in ("base", "=./x.db", "base=", "base db=./x.db"):
        try:
            db.parse_specs([bad])
        except core.RulePackError:
            continue
        raise AssertionError(f"非法 --db 应报错：{bad!r}")


def test_parse_specs_rejects_duplicates():
    for values in (["a=./x.db", "a=./y.db"], ["a=./x.db", "b=./x.db"]):
        try:
            db.parse_specs(values)
        except core.RulePackError as exc:
            assert_in("重复", str(exc))
            continue
        raise AssertionError(f"重复输入应报错：{values!r}")


def test_init_seed_library():
    tmp = make_temp_dir()
    try:
        spec = seed_db(tmp, profile=["novel", "urban"])
        assert_true(spec.path.exists())
        pack = db.load_packs((spec,))
        assert_true(len(pack.rules) >= 80)
        assert_eq(pack.libraries, ("base",))
        assert_eq(pack.profile, ("novel", "urban"))

        stats = db.stats_library(spec)
        assert_eq(stats["schema_version"], "2")
        assert_true(stats["rules"] >= 80)
        assert_true(stats["whitelist"] >= 5)
    finally:
        cleanup(tmp)


def test_init_without_seed_is_empty_with_warning():
    tmp = make_temp_dir()
    try:
        spec = db.LibrarySpec("empty", tmp / "empty.db")
        counts = db.init_library(spec)
        assert_eq(counts, {"rules": 0, "whitelist": 0})
        report = db.check_library(spec)
        assert_in("W-LIB-EMPTY", [issue.code for issue in report.issues])
        assert_in("W-LIB-PROFILE", [issue.code for issue in report.issues])
    finally:
        cleanup(tmp)


def test_init_existing_database_requires_force():
    tmp = make_temp_dir()
    try:
        spec = db.LibrarySpec("base", tmp / "base.db")
        db.init_library(spec)
        try:
            db.init_library(spec)
        except core.RulePackError as exc:
            assert_in("已存在", str(exc))
        else:
            raise AssertionError("重复建库应报错")

        db.init_library(spec, force=True, seed=True)
        assert_true(len(db.load_packs((spec,)).rules) >= 80)
    finally:
        cleanup(tmp)


def test_load_missing_database():
    tmp = make_temp_dir()
    try:
        try:
            db.load_packs((db.LibrarySpec("gone", tmp / "gone.db"),))
        except core.RulePackError as exc:
            assert_in("不存在", str(exc))
        else:
            raise AssertionError("缺失语料库应报错")
    finally:
        cleanup(tmp)


def test_schema_version_mismatch_is_rejected():
    tmp = make_temp_dir()
    try:
        spec = write_rule_db(tmp, [make_rule("kill", "杀死", replacement="了结")])
        conn = sqlite3.connect(str(spec.path))
        conn.execute("UPDATE meta SET value='1' WHERE key='schema_version'")
        conn.commit()
        conn.close()
        try:
            db.load_packs((spec,))
        except core.RulePackError as exc:
            assert_in("schema_version", str(exc))
        else:
            raise AssertionError("schema 版本不符应报错")
    finally:
        cleanup(tmp)


def test_corrupt_file_is_rejected():
    tmp = make_temp_dir()
    try:
        path = tmp / "broken.db"
        path.write_bytes(b"not a sqlite database")
        try:
            db.load_packs((db.LibrarySpec("broken", path),))
        except core.RulePackError as exc:
            assert_in("不是有效的语料库", str(exc))
        else:
            raise AssertionError("损坏文件应报错")
    finally:
        cleanup(tmp)


def test_multi_library_merge_tags_rules():
    tmp = make_temp_dir()
    try:
        left = write_rule_db(
            tmp, [make_rule("kill", "杀死", replacement="了结")], name="left"
        )
        right = write_rule_db(
            tmp, [make_rule("blood", "血泊", replacement="暗痕", category="gore")], name="right"
        )
        pack = db.load_packs((left, right))
        assert_eq(pack.libraries, ("left", "right"))
        matches = core.scan_text("他杀死后倒进血泊", pack)
        assert_eq([match.library for match in matches], ["left", "right"])
        assert_eq([match.rule_id for match in matches], ["kill", "blood"])
    finally:
        cleanup(tmp)


def test_cross_library_conflict_uses_priority_then_db_order():
    tmp = make_temp_dir()
    try:
        low = write_rule_db(
            tmp,
            [make_rule("kill", "杀死", replacement="低", priority=10)],
            name="low",
        )
        high = write_rule_db(
            tmp,
            [make_rule("kill", "杀死", replacement="高", priority=90)],
            name="high",
        )
        pack = db.load_packs((low, high))
        matches = core.scan_text("杀死", pack)
        assert_eq(len(matches), 1)
        assert_eq(matches[0].library, "high")

        first = write_rule_db(
            tmp, [make_rule("kill", "杀死", replacement="先")], name="first"
        )
        second = write_rule_db(
            tmp, [make_rule("kill", "杀死", replacement="后")], name="second"
        )
        pack = db.load_packs((first, second))
        matches = core.scan_text("杀死", pack)
        assert_eq(matches[0].library, "first")
    finally:
        cleanup(tmp)


def test_whitelist_is_library_scoped():
    tmp = make_temp_dir()
    try:
        guarded = write_rule_db(
            tmp,
            [make_rule("kill", "杀死", replacement="了结")],
            whitelist=[{"pattern": "杀死癌细胞", "reason": "医学"}],
            name="guarded",
        )
        plain = write_rule_db(
            tmp, [make_rule("blade", "刀刃", replacement="锋刃")], name="plain"
        )
        pack = db.load_packs((guarded, plain))
        # guarded 库的规则被白名单放过；plain 库没有该白名单，但也没有「杀死」规则
        assert_eq(core.scan_text("杀死癌细胞", pack), [])

        merged = db.load_packs((plain, guarded))
        assert_eq(core.scan_text("杀死癌细胞", merged), [])
    finally:
        cleanup(tmp)


def test_stats_and_list_rules():
    tmp = make_temp_dir()
    try:
        spec = write_rule_db(
            tmp,
            [
                make_rule("kill", "杀死", replacement="了结"),
                make_rule("blood", "血泊", replacement="暗痕", category="gore", strategy="mask"),
            ],
            name="stats",
        )
        stats = db.stats_library(spec)
        assert_eq(stats["rules"], 2)
        assert_eq(stats["by_category"], {"gore": 1, "violence": 1})
        assert_eq(stats["by_strategy"], {"mask": 1, "replace": 1})

        rows = db.list_rules(spec)
        assert_eq(len(rows), 2)
        gore_rows = db.list_rules(spec, category="gore")
        assert_eq(len(gore_rows), 1)
        assert_eq(gore_rows[0]["id"], "blood")
    finally:
        cleanup(tmp)


def test_check_library_name_mismatch_warns():
    tmp = make_temp_dir()
    try:
        spec = write_rule_db(tmp, [make_rule("kill", "杀死", replacement="了结")], name="mine")
        conn = sqlite3.connect(str(spec.path))
        conn.execute("UPDATE meta SET value='other' WHERE key='library_name'")
        conn.commit()
        conn.close()
        report = db.check_library(spec)
        assert_in("W-LIB-NAME", [issue.code for issue in report.issues])
    finally:
        cleanup(tmp)


def test_seed_library_scans_known_word():
    tmp = make_temp_dir()
    try:
        spec = seed_db(tmp)
        pack = db.load_packs((spec,))
        matches = core.scan_text("他杀死了对方", pack)
        assert_eq(len(matches), 1)
        assert_eq(matches[0].library, "base")
        assert_eq(matches[0].rule_id, "violence.kill.01")
    finally:
        cleanup(tmp)
