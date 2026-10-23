"""替换策略测试：mask / replace / alternatives / rewrite / keep / map / 幂等。"""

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


def test_mask_keeps_character_count():
    tmp = make_temp_dir()
    try:
        pack = core.load_rule_pack(
            write_rule_pack(
                tmp,
                [make_rule("mask", "秘密", strategy="mask", replacement="")],
                defaults={"maskChar": "×"},
            )
        )
        matches = core.scan_text("这是秘密", pack)
        assert_eq(matches[0].suggestion, "××")
        result = core.apply_replacements("这是秘密", matches, pack)
        assert_eq(result.text, "这是××")
    finally:
        cleanup(tmp)


def test_replacement_result_is_not_rescanned():
    tmp = make_temp_dir()
    try:
        pack = core.load_rule_pack(
            write_rule_pack(
                tmp,
                [
                    make_rule("a", "甲", replacement="乙"),
                    make_rule("b", "乙", replacement="丙"),
                ],
            )
        )
        result = core.apply_replacements("甲", core.scan_text("甲", pack), pack)
        assert_eq(result.text, "乙")
    finally:
        cleanup(tmp)


def test_alternatives_are_stable():
    tmp = make_temp_dir()
    try:
        pack = core.load_rule_pack(
            write_rule_pack(
                tmp,
                [
                    make_rule(
                        "alt",
                        "动手",
                        strategy="alternatives",
                        replacement="",
                        alternatives=["出手", "行动", "上前"],
                    )
                ],
            )
        )
        first = core.scan_text("他准备动手", pack)[0].suggestion
        second = core.scan_text("他准备动手", pack)[0].suggestion
        assert_eq(first, second)
        assert_in(first, ["出手", "行动", "上前"])
    finally:
        cleanup(tmp)


def test_rewrite_leaves_text_untouched_and_can_mark():
    tmp = make_temp_dir()
    try:
        pack = core.load_rule_pack(
            write_rule_pack(
                tmp,
                [
                    make_rule(
                        "rewrite",
                        "肠子流了一地",
                        strategy="rewrite",
                        replacement="场面惨烈",
                    )
                ],
            )
        )
        text = "现场肠子流了一地。"
        matches = core.scan_text(text, pack)
        result = core.apply_replacements(text, matches, pack)
        assert_eq(result.text, text)
        assert_eq(len(result.unresolved), 1)

        marked = core.apply_replacements(text, matches, pack, mark_rewrites=True)
        assert_in("【待改写】", marked.text)
        assert_eq(marked.text.count("【待改写】"), 2)
    finally:
        cleanup(tmp)


def test_keep_does_not_modify_text():
    tmp = make_temp_dir()
    try:
        pack = core.load_rule_pack(
            write_rule_pack(
                tmp,
                [make_rule("keep", "自杀", strategy="keep", replacement="", note="人工")],
            )
        )
        result = core.apply_replacements("他自杀", core.scan_text("他自杀", pack), pack)
        assert_eq(result.text, "他自杀")
        assert_eq(len(result.kept), 1)
        assert_eq(result.applied, [])
    finally:
        cleanup(tmp)


def test_rewrite_map_overrides_rules():
    tmp = make_temp_dir()
    try:
        path = write_rule_pack(tmp, [make_rule("kill", "杀死", replacement="了结")])
        pack = core.load_rule_pack(
            path,
            map_entries=[
                {
                    "source": "杀死",
                    "target": "做掉",
                    "ruleId": "kill",
                    "category": "violence",
                }
            ],
        )
        matches = core.scan_text("杀死", pack)
        assert_eq(matches[0].suggestion, "做掉")
        assert_true(matches[0].rule_id.startswith("map."))
    finally:
        cleanup(tmp)


def test_base_lexicon_apply_is_idempotent():
    pack = core.load_rule_pack(ASSETS_DIR / "lexicon.base.json", profile=["novel", "urban"])
    text = "他杀死了对方，血泊里有具尸体。妈的，傻逼！最好加微信。"
    first = core.apply_replacements(text, core.scan_text(text, pack), pack)
    assert_true(first.text != text)

    second = core.apply_replacements(
        first.text, core.scan_text(first.text, pack), pack
    )
    assert_eq(second.text, first.text)
    assert_eq(second.applied, [])
    assert_eq(core.verify_text(first.text, pack), [])


def test_apply_keeps_unmatched_tail_and_prefix():
    tmp = make_temp_dir()
    try:
        pack = core.load_rule_pack(write_rule_pack(tmp, [make_rule("kill", "杀死", replacement="X")]))
        result = core.apply_replacements("前缀杀死后缀", core.scan_text("前缀杀死后缀", pack), pack)
        assert_eq(result.text, "前缀X后缀")
    finally:
        cleanup(tmp)
