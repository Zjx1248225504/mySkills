"""占位符化与渲染测试：replace / mask / rewrite / keep / 幂等 / 转义。"""

from __future__ import annotations

from support import (
    assert_eq,
    assert_in,
    assert_not_in,
    assert_true,
    core,
    make_pack,
    make_rule,
    ph,
)


def _tokenize(text: str, pack) -> ph.TokenizeResult:
    matches = core.with_positions(text, core.scan_text(text, pack))
    return ph.tokenize(text, matches)


def _render(text: str, pack, **kwargs) -> ph.RenderResult:
    return ph.render(text, ph.make_resolver(pack), libraries=pack.libraries, **kwargs)


def test_replace_outputs_exact_placeholder():
    pack = make_pack([make_rule("kill", "杀死", replacement="了结")], library="novel")
    result = _tokenize("他杀死了对方", pack)
    assert_eq(result.text, '他${{"novel"."kill"}}了对方')
    assert_eq(len(result.tokens), 1)
    assert_eq(result.tokens[0].library, "novel")
    assert_eq(result.tokens[0].rule_id, "kill")

    rendered = _render(result.text, pack)
    assert_eq(rendered.text, "他了结了对方")
    assert_eq(rendered.resolved, 1)
    assert_eq(rendered.unresolved, 0)


def test_mask_placeholder_carries_length():
    pack = make_pack(
        [make_rule("secret", "秘密", strategy="mask", replacement="")],
        defaults={"maskChar": "×"},
        library="novel",
    )
    result = _tokenize("这是秘密", pack)
    assert_eq(result.text, '这是${{"novel"."secret"|len=2}}')
    assert_eq(result.tokens[0].length, 2)

    rendered = _render(result.text, pack)
    assert_eq(rendered.text, "这是××")


def test_mask_without_length_is_unresolved():
    pack = make_pack(
        [make_rule("secret", "秘密", strategy="mask", replacement="")],
        defaults={"maskChar": "×"},
    )
    text = '${{"test"."secret"}}'
    rendered = _render(text, pack)
    assert_eq(rendered.unresolved, 1)
    assert_in("E-TOKEN-MISSING", [issue.code for issue in rendered.issues])


def test_rewrite_is_tokenized_and_renders_suggestion():
    pack = make_pack(
        [
            make_rule(
                "gore.l3",
                "肠子流了一地",
                category="gore",
                strategy="rewrite",
                replacement="场面惨烈",
            )
        ],
        library="novel",
    )
    text = "现场肠子流了一地。"
    result = _tokenize(text, pack)
    assert_eq(result.text, '现场${{"novel"."gore.l3"}}。')

    rendered = _render(result.text, pack)
    assert_eq(rendered.text, "现场场面惨烈。")
    assert_eq(rendered.unresolved, 0)


def test_keep_preserves_original_text():
    pack = make_pack(
        [make_rule("observe", "自杀", strategy="keep", replacement="", note="人工判断")],
        library="novel",
    )
    result = _tokenize("他选择了自杀", pack)
    assert_eq(result.text, "他选择了自杀")
    assert_eq(result.kept, 1)
    assert_eq(len(result.tokens), 0)


def test_alternatives_render_uses_replacement_then_first_alternative():
    with_replacement = make_pack(
        [
            make_rule(
                "alt",
                "动手",
                strategy="alternatives",
                replacement="出手",
                alternatives=["行动", "上前"],
            )
        ],
        library="novel",
    )
    result = _tokenize("他准备动手", with_replacement)
    assert_eq(_render(result.text, with_replacement).text, "他准备出手")

    without_replacement = make_pack(
        [
            make_rule(
                "alt2",
                "动手",
                strategy="alternatives",
                replacement="",
                alternatives=["行动", "上前"],
            )
        ],
        library="novel",
    )
    result = _tokenize("他准备动手", without_replacement)
    assert_eq(_render(result.text, without_replacement).text, "他准备行动")


def test_tokenize_is_idempotent():
    pack = make_pack([make_rule("kill", "杀死", replacement="了结")], library="novel")
    first = _tokenize("他杀死了对方", pack)
    second = _tokenize(first.text, pack)
    assert_eq(second.text, first.text)
    assert_eq(len(second.tokens), 0)


def test_existing_dollar_brace_is_escaped_and_restored():
    pack = make_pack([make_rule("kill", "杀死", replacement="了结")], library="novel")
    text = "原文有 ${{ 字样，他杀死了对方"
    result = _tokenize(text, pack)
    assert_in("\\${{", result.text)
    assert_eq(result.escaped, 1)

    rendered = _render(result.text, pack)
    assert_eq(rendered.text, "原文有 ${{ 字样，他了结了对方")
    assert_eq(rendered.escaped, 1)


def test_tokenize_keeps_prefix_and_tail():
    pack = make_pack([make_rule("kill", "杀死", replacement="了结")], library="novel")
    result = _tokenize("前缀杀死后缀", pack)
    assert_true(result.text.startswith("前缀${{"))
    assert_true(result.text.endswith("}}后缀"))
    assert_not_in("杀死", result.text)
