"""匹配算法测试：最长匹配、重叠、归一化、白名单、词边界、正则、profile。"""

from __future__ import annotations

from support import (
    assert_eq,
    assert_true,
    cleanup,
    core,
    make_rule,
    make_temp_dir,
    snippets,
    write_rule_pack,
)


def _load(tmp, rules, **kwargs):
    return core.load_rule_pack(write_rule_pack(tmp, rules, **kwargs))


def test_longest_match_at_same_start():
    tmp = make_temp_dir()
    try:
        pack = _load(
            tmp,
            [
                make_rule("short", "杀", replacement="A"),
                make_rule("long", "杀死", replacement="B"),
            ],
        )
        matches = core.scan_text("他杀死了对方", pack)
        assert_eq(snippets(matches), ["杀死"])
        assert_eq(matches[0].suggestion, "B")
        assert_eq(matches[0].rule_id, "long")
    finally:
        cleanup(tmp)


def test_earlier_start_wins_over_later_overlap():
    tmp = make_temp_dir()
    try:
        pack = _load(
            tmp,
            [
                make_rule("first", "甲乙", replacement="A"),
                make_rule("second", "乙丙丁", replacement="B"),
            ],
        )
        matches = core.scan_text("甲乙丙丁", pack)
        assert_eq(snippets(matches), ["甲乙"])
    finally:
        cleanup(tmp)


def test_priority_breaks_same_span_conflict():
    tmp = make_temp_dir()
    try:
        pack = _load(
            tmp,
            [
                make_rule("low", "杀死", replacement="LOW", priority=10),
                make_rule("high", "杀死", replacement="HIGH", priority=20),
            ],
        )
        matches = core.scan_text("杀死", pack)
        assert_eq(len(matches), 1)
        assert_eq(matches[0].rule_id, "high")
        assert_eq(matches[0].suggestion, "HIGH")
    finally:
        cleanup(tmp)


def test_nfkc_fullwidth_and_case():
    tmp = make_temp_dir()
    try:
        pack = _load(tmp, [make_rule("ascii", "ABC", replacement="X")])
        matches = core.scan_text("前缀ＡＢＣ后缀", pack)
        assert_eq(len(matches), 1)
        assert_eq(matches[0].text, "ＡＢＣ")
    finally:
        cleanup(tmp)


def test_zero_width_characters_are_ignored():
    tmp = make_temp_dir()
    try:
        pack = _load(tmp, [make_rule("zero", "杀死", replacement="X")])
        matches = core.scan_text("杀\u200b死", pack)
        assert_eq(len(matches), 1)
        assert_eq(matches[0].text, "杀\u200b死")
    finally:
        cleanup(tmp)


def test_ignore_spaces_can_be_disabled():
    tmp = make_temp_dir()
    try:
        pack = _load(tmp, [make_rule("space", "杀死", replacement="X")])
        assert_eq(len(core.scan_text("杀 死", pack)), 1)
        assert_eq(
            len(core.scan_text("杀 死", pack, core.ScanOptions(ignore_spaces=False))),
            0,
        )
    finally:
        cleanup(tmp)


def test_explicit_space_pattern_respects_ignore_spaces_flag():
    tmp = make_temp_dir()
    try:
        pack = _load(tmp, [make_rule("spaced", "杀 死", replacement="X")])
        assert_eq(len(core.scan_text("杀 死", pack, core.ScanOptions(ignore_spaces=False))), 1)
        assert_eq(len(core.scan_text("杀死", pack, core.ScanOptions(ignore_spaces=False))), 0)
        assert_eq(len(core.scan_text("杀 死", pack)), 1)
    finally:
        cleanup(tmp)


def test_ascii_word_boundary():
    tmp = make_temp_dir()
    try:
        pack = _load(tmp, [make_rule("ass", "ass", replacement="X")])
        matches = core.scan_text("class ass", pack)
        assert_eq(snippets(matches), ["ass"])
        assert_eq(matches[0].start, 6)
    finally:
        cleanup(tmp)


def test_whitelist_drops_only_covered_span():
    tmp = make_temp_dir()
    try:
        pack = _load(
            tmp,
            [make_rule("kill", "杀死", replacement="X")],
            whitelist=[{"pattern": "杀死癌细胞", "type": "literal", "reason": "医学术语"}],
        )
        matches = core.scan_text("杀死癌细胞，然后杀死他", pack)
        assert_eq(len(matches), 1)
        assert_eq(matches[0].start, 8)
    finally:
        cleanup(tmp)


def test_regex_rule_matches_after_normalization():
    tmp = make_temp_dir()
    try:
        pack = _load(
            tmp,
            [
                make_rule(
                    "digits",
                    r"\d{3,}",
                    type="regex",
                    category="platform",
                    strategy="replace",
                    replacement="[数字]",
                )
            ],
        )
        matches = core.scan_text("编号１２３４", pack)
        assert_eq(len(matches), 1)
        assert_eq(matches[0].text, "１２３４")
    finally:
        cleanup(tmp)


def test_profile_filters_rule_and_selects_style():
    tmp = make_temp_dir()
    try:
        path = write_rule_pack(
            tmp,
            [
                make_rule(
                    "styled",
                    "杀死",
                    replacement="了结",
                    profiles=["xuanhuan"],
                    styles={"xuanhuan": "斩落"},
                )
            ],
            profile=["urban"],
        )
        assert_eq(len(core.scan_text("杀死", core.load_rule_pack(path))), 0)

        path = write_rule_pack(
            tmp,
            [
                make_rule(
                    "styled",
                    "杀死",
                    replacement="了结",
                    profiles=["xuanhuan"],
                    styles={"xuanhuan": "斩落"},
                )
            ],
            profile=["xuanhuan"],
        )
        matches = core.scan_text("杀死", core.load_rule_pack(path))
        assert_eq(len(matches), 1)
        assert_eq(matches[0].suggestion, "斩落")
        assert_eq(matches[0].style, "xuanhuan")
    finally:
        cleanup(tmp)


def test_keep_strategy_is_reported_but_not_replaced():
    tmp = make_temp_dir()
    try:
        pack = _load(
            tmp,
            [make_rule("observe", "自杀", strategy="keep", replacement="", note="人工判断")],
        )
        matches = core.scan_text("他选择了自杀", pack)
        assert_eq(len(matches), 1)
        assert_eq(matches[0].action, "keep")
        assert_eq(matches[0].suggestion, "")
    finally:
        cleanup(tmp)


def test_with_positions_reports_line_and_column():
    tmp = make_temp_dir()
    try:
        pack = _load(tmp, [make_rule("kill", "杀死", replacement="X")])
        matches = core.with_positions("第一行\n他杀死", core.scan_text("第一行\n他杀死", pack))
        assert_eq(matches[0].line, 2)
        assert_eq(matches[0].column, 2)
    finally:
        cleanup(tmp)


def test_empty_text_and_no_rules():
    tmp = make_temp_dir()
    try:
        pack = _load(tmp, [])
        assert_eq(core.scan_text("", pack), [])
        assert_eq(core.scan_text("任何内容", pack), [])
        assert_true(True)
    finally:
        cleanup(tmp)
