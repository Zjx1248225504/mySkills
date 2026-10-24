"""占位符语法、转义与渲染错误处理测试。"""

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


def test_format_exact_and_bare_forms():
    assert_eq(ph.format_token("novel", "violence.kill.01"), '${{"novel"."violence.kill.01"}}')
    assert_eq(ph.format_bare_token("novel", "violence.kill.01"), "${{novel.violence.kill.01}}")
    assert_eq(
        ph.format_token("novel", "gore.mask", length=3),
        '${{"novel"."gore.mask"|len=3}}',
    )


def test_parse_accepts_quoted_bare_and_mixed():
    text = (
        '${{"novel"."a.b"}}'
        "${{novel.c.d}}"
        '${{novel."e.f"}}'
        '${{  "novel"  .  "g.h"  }}'
    )
    tokens = ph.find_tokens(text)
    assert_eq(
        [(token.library, token.rule_id) for token in tokens],
        [("novel", "a.b"), ("novel", "c.d"), ("novel", "e.f"), ("novel", "g.h")],
    )


def test_parse_mask_length():
    tokens = ph.find_tokens('${{"novel"."gore.mask"|len=4}}')
    assert_eq(len(tokens), 1)
    assert_eq(tokens[0].length, 4)
    assert_eq(tokens[0].raw, '${{"novel"."gore.mask"|len=4}}')


def test_invalid_tokens_are_not_parsed():
    assert_eq(ph.find_tokens("${{novel}}"), [])
    assert_eq(ph.find_tokens("${{.rule}}"), [])
    assert_eq(ph.find_tokens("${{novel.}}"), [])
    assert_eq(ph.find_tokens("{{novel.rule}}"), [])


def test_escape_and_unescape_roundtrip():
    escaped, count = ph.escape_text("a ${{ b")
    assert_eq(count, 1)
    assert_eq(escaped, "a \\${{ b")

    restored, count = ph.unescape_text(escaped)
    assert_eq(count, 1)
    assert_eq(restored, "a ${{ b")

    # 已转义的不会被重复转义
    again, count = ph.escape_text(escaped)
    assert_eq(count, 0)
    assert_eq(again, escaped)


def test_protected_spans_cover_tokens_and_escapes():
    text = '前${{"novel"."a"}}后\\${{尾'
    spans = ph.protected_spans(text)
    assert_eq(len(spans), 2)
    assert_true(spans[0][0] < spans[0][1])
    assert_true(spans[1][0] < spans[1][1])


def test_syntax_issue_reports_position():
    issues = ph.syntax_issues("第一行\n坏 ${{oops}}")
    assert_eq(len(issues), 1)
    assert_eq(issues[0].code, "E-TOKEN-SYNTAX")
    assert_eq(issues[0].line, 2)


def test_render_unknown_library():
    pack = make_pack([make_rule("kill", "杀死", replacement="了结")], library="novel")
    result = ph.render(
        '${{"ghost"."kill"}}', ph.make_resolver(pack), libraries=pack.libraries
    )
    assert_eq(result.unresolved, 1)
    assert_in("E-TOKEN-LIB", [issue.code for issue in result.issues])
    assert_in("ghost", result.issues[0].message)


def test_render_unknown_rule():
    pack = make_pack([make_rule("kill", "杀死", replacement="了结")], library="novel")
    result = ph.render(
        '${{"novel"."missing"}}', ph.make_resolver(pack), libraries=pack.libraries
    )
    assert_eq(result.unresolved, 1)
    assert_in("E-TOKEN-MISSING", [issue.code for issue in result.issues])


def test_render_keep_unresolved_downgrades_but_counts():
    pack = make_pack([], library="novel")
    result = ph.render(
        '${{"novel"."missing"}}',
        ph.make_resolver(pack),
        libraries=pack.libraries,
        keep_unresolved=True,
    )
    assert_eq(result.text, '${{"novel"."missing"}}')
    assert_eq(result.unresolved, 1)
    assert_eq(result.issues[0].level, "warning")


def test_render_multiple_tokens_and_plain_text():
    pack = make_pack(
        [
            make_rule("a", "甲", replacement="A"),
            make_rule("b", "乙", replacement="B"),
        ],
        library="novel",
    )
    text = '开头${{"novel"."a"}}中间${{novel.b}}结尾'
    result = ph.render(text, ph.make_resolver(pack), libraries=pack.libraries)
    assert_eq(result.text, "开头A中间B结尾")
    assert_eq(result.resolved, 2)
    assert_eq(result.issues, [])


def test_resolver_prefers_replacement_then_style():
    pack = make_pack(
        [
            make_rule(
                "styled",
                "杀死",
                replacement="了结",
                styles={"xuanhuan": "斩落"},
            )
        ],
        profile=["xuanhuan"],
        library="novel",
    )
    token = ph.find_tokens('${{"novel"."styled"}}')[0]
    assert_eq(ph.make_resolver(pack)(token), "了结")

    fallback = make_pack(
        [make_rule("styled", "杀死", replacement="", styles={"xuanhuan": "斩落"})],
        profile=["xuanhuan"],
        library="novel",
    )
    assert_eq(ph.make_resolver(fallback)(token), "斩落")


def test_render_does_not_treat_escaped_token_as_placeholder():
    pack = make_pack([make_rule("kill", "杀死", replacement="了结")], library="novel")
    text = "字面量 \\${{novel.kill}}"
    result = ph.render(text, ph.make_resolver(pack), libraries=pack.libraries)
    assert_eq(result.text, "字面量 ${{novel.kill}}")
    assert_eq(result.resolved, 0)
    assert_not_in("E-TOKEN-MISSING", [issue.code for issue in result.issues])
