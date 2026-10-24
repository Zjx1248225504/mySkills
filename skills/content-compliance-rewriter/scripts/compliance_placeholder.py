"""占位符引擎：编码、解析、转义、保护区间与渲染。

制品格式（精确形式）::

    ${{"库名"."规则id"}}              普通替换 / L3 建议
    ${{"库名"."规则id"|len=4}}        mask 遮盖（渲染为 maskChar × 4）

渲染器同时接受简写 ``${{库名.规则id}}``。原文中本就存在的 ``${{`` 在
tokenize 时写成 ``\\${{``，渲染时还原，避免被误当作占位符。

Python 3.8+，仅标准库。
"""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import compliance_core as core

TOKEN_OPEN = "${{"
ESCAPED_OPEN = "\\${{"

TOKEN_RE = re.compile(
    r"(?<!\\)\$\{\{\s*"
    r'(?:"(?P<quoted_lib>[^"]+)"|(?P<bare_lib>[^"{}.\s]+))\s*\.\s*'
    r'(?:"(?P<quoted_rule>[^"]+)"|(?P<bare_rule>[^"{}\s|]+?))'
    r"\s*(?:\|\s*len\s*=\s*(?P<length>\d+)\s*)?\}\}"
)

_OPEN_RE = re.compile(r"(?<!\\)\$\{\{")


@dataclass(frozen=True)
class Placeholder:
    library: str
    rule_id: str
    start: int
    end: int
    raw: str
    length: Optional[int] = None

    @property
    def key(self) -> Tuple[str, str]:
        return (self.library, self.rule_id)


@dataclass
class PlaceholderIssue:
    level: str  # "error" | "warning"
    code: str
    message: str
    line: int = 0
    column: int = 0
    token: str = ""


@dataclass
class RenderResult:
    text: str
    resolved: int = 0
    unresolved: int = 0
    escaped: int = 0
    issues: List[PlaceholderIssue] = field(default_factory=list)


@dataclass
class TokenizeResult:
    text: str
    tokens: List[Placeholder] = field(default_factory=list)
    kept: int = 0
    escaped: int = 0


# ---------------------------------------------------------------------------
# 生成与转义
# ---------------------------------------------------------------------------


def format_token(library: str, rule_id: str, *, length: Optional[int] = None) -> str:
    """精确形式：``${{"库名"."规则id"}}``；mask 追加 ``|len=N``。"""

    token = '${{"%s"."%s"}}' % (library, rule_id)
    if length is not None:
        token = token[:-2] + "|len=%d}}" % max(1, length)
    return token


def format_bare_token(library: str, rule_id: str, *, length: Optional[int] = None) -> str:
    """简写形式：``${{库名.规则id}}``。"""

    token = "${{%s.%s}}" % (library, rule_id)
    if length is not None:
        token = token[:-2] + "|len=%d}}" % max(1, length)
    return token


def escape_text(text: str) -> Tuple[str, int]:
    """把原文里的 ``${{`` 转义为 ``\\${{``，返回 (文本, 转义次数)。"""

    if TOKEN_OPEN not in text:
        return text, 0
    parts: List[str] = []
    cursor = 0
    count = 0
    for match in _OPEN_RE.finditer(text):
        parts.append(text[cursor : match.start()])
        parts.append(ESCAPED_OPEN)
        cursor = match.end()
        count += 1
    parts.append(text[cursor:])
    return "".join(parts), count


def _escape_chunk(
    text: str, start: int, end: int, spans: Sequence[Tuple[int, int]]
) -> Tuple[str, int]:
    """只转义 ``[start, end)`` 内不属于受保护区间的 ``${{``。"""

    if start >= end:
        return "", 0
    parts: List[str] = []
    cursor = start
    count = 0
    for span_start, span_end in spans:
        if span_end <= start or span_start >= end:
            continue
        span_start = max(span_start, start)
        span_end = min(span_end, end)
        if span_start < cursor:
            continue
        chunk, escaped = escape_text(text[cursor:span_start])
        parts.append(chunk)
        count += escaped
        parts.append(text[span_start:span_end])
        cursor = span_end
    chunk, escaped = escape_text(text[cursor:end])
    parts.append(chunk)
    count += escaped
    return "".join(parts), count


def unescape_text(text: str) -> Tuple[str, int]:
    if ESCAPED_OPEN not in text:
        return text, 0
    count = text.count(ESCAPED_OPEN)
    return text.replace(ESCAPED_OPEN, TOKEN_OPEN), count


# ---------------------------------------------------------------------------
# 解析
# ---------------------------------------------------------------------------


def find_tokens(text: str) -> List[Placeholder]:
    """返回所有合法占位符（按出现顺序）。"""

    tokens: List[Placeholder] = []
    for match in TOKEN_RE.finditer(text):
        library = match.group("quoted_lib") or match.group("bare_lib") or ""
        rule_id = match.group("quoted_rule") or match.group("bare_rule") or ""
        length_text = match.group("length")
        tokens.append(
            Placeholder(
                library=library,
                rule_id=rule_id,
                start=match.start(),
                end=match.end(),
                raw=match.group(0),
                length=int(length_text) if length_text else None,
            )
        )
    return tokens


def protected_spans(text: str) -> List[Tuple[int, int]]:
    """tokenize 时不可参与匹配的区间：已有占位符与 ``\\${{`` 转义。"""

    spans = [(token.start, token.end) for token in find_tokens(text)]
    for match in re.finditer(r"\\\$\{\{", text):
        spans.append((match.start(), match.end()))
    spans.sort()
    return spans


def syntax_issues(text: str) -> List[PlaceholderIssue]:
    """报告 ``${{`` 既不是合法占位符、也不是转义序列的位置。"""

    issues: List[PlaceholderIssue] = []
    valid_starts = {token.start for token in find_tokens(text)}
    for match in _OPEN_RE.finditer(text):
        if match.start() in valid_starts:
            continue
        line, column = line_column(text, match.start())
        snippet = text[match.start() : match.start() + 40].replace("\n", " ")
        issues.append(
            PlaceholderIssue(
                level="error",
                code="E-TOKEN-SYNTAX",
                message=f"占位符语法错误：{snippet}",
                line=line,
                column=column,
                token=snippet,
            )
        )
    return issues


def line_column(text: str, index: int) -> Tuple[int, int]:
    line_starts = [0]
    for position, char in enumerate(text):
        if char == "\n":
            line_starts.append(position + 1)
    line = bisect.bisect_right(line_starts, index)
    return line, index - line_starts[line - 1] + 1


# ---------------------------------------------------------------------------
# tokenize
# ---------------------------------------------------------------------------


def tokenize(
    text: str,
    matches: Sequence[core.Match],
    *,
    quote: bool = True,
) -> TokenizeResult:
    """把命中替换为占位符；``keep`` 保留原文，其余一律占位。"""

    formatter = format_token if quote else format_bare_token
    result = TokenizeResult(text=text)
    spans = protected_spans(text)
    ordered = sorted(matches, key=lambda item: item.start)
    parts: List[str] = []
    cursor = 0
    escaped_total = 0

    for match in ordered:
        if match.start < cursor:
            continue
        if any(start <= match.start and match.end <= end for start, end in spans):
            continue  # 已在占位符/转义区间内，跳过
        chunk, count = _escape_chunk(text, cursor, match.start, spans)
        parts.append(chunk)
        escaped_total += count
        if match.action == "keep":
            result.kept += 1
            chunk, count = _escape_chunk(text, match.start, match.end, spans)
            parts.append(chunk)
            escaped_total += count
        else:
            length = match.end - match.start if match.action == "mask" else None
            token = formatter(match.library, match.rule_id, length=length)
            parts.append(token)
            result.tokens.append(
                Placeholder(
                    library=match.library,
                    rule_id=match.rule_id,
                    start=match.start,
                    end=match.end,
                    raw=token,
                    length=length,
                )
            )
        cursor = match.end

    tail, count = _escape_chunk(text, cursor, len(text), spans)
    parts.append(tail)
    escaped_total += count
    result.text = "".join(parts)
    result.escaped = escaped_total
    return result


# ---------------------------------------------------------------------------
# 渲染
# ---------------------------------------------------------------------------

Resolver = Callable[[Placeholder], Optional[str]]


def make_resolver(
    pack: core.RulePack,
    *,
    profile: Sequence[str] = (),
) -> Resolver:
    """基于规则包构建解析器：styles → replacement → alternatives[0]。"""

    index: Dict[Tuple[str, str], core.Rule] = {}
    for rule in pack.rules:
        index[(rule.library, rule.id)] = rule

    effective_profile = tuple(profile) or pack.profile

    def resolve(placeholder: Placeholder) -> Optional[str]:
        rule = index.get(placeholder.key)
        if rule is None:
            return None
        value, _style = core.resolve_replacement(rule, effective_profile)
        if rule.strategy == "mask":
            if placeholder.length is None:
                return None
            return rule.mask_char * placeholder.length
        if not value:
            return None
        return value

    return resolve


def render(
    text: str,
    resolver: Resolver,
    *,
    keep_unresolved: bool = False,
    libraries: Optional[Sequence[str]] = None,
) -> RenderResult:
    """渲染占位符；缺失规则时给出可定位的错误。"""

    known = set(libraries) if libraries is not None else None
    result = RenderResult(text=text)
    tokens = find_tokens(text)
    result.issues.extend(syntax_issues(text))

    parts: List[str] = []
    cursor = 0
    for token in tokens:
        chunk, escaped = unescape_text(text[cursor : token.start])
        parts.append(chunk)
        result.escaped += escaped

        if known is not None and token.library not in known:
            line, column = line_column(text, token.start)
            result.issues.append(
                PlaceholderIssue(
                    level="error",
                    code="E-TOKEN-LIB",
                    message=f"占位符引用了未传入的语料库「{token.library}」：{token.raw}",
                    line=line,
                    column=column,
                    token=token.raw,
                )
            )
            parts.append(token.raw)
            result.unresolved += 1
            cursor = token.end
            continue

        value = resolver(token)
        if value is None:
            line, column = line_column(text, token.start)
            result.unresolved += 1
            result.issues.append(
                PlaceholderIssue(
                    level="error",
                    code="E-TOKEN-MISSING",
                    message=f"占位符无法解析（库或规则不存在 / 无可渲染文本）：{token.raw}",
                    line=line,
                    column=column,
                    token=token.raw,
                )
            )
            parts.append(token.raw)
        else:
            result.resolved += 1
            parts.append(value)
        cursor = token.end

    tail, escaped = unescape_text(text[cursor:])
    parts.append(tail)
    result.escaped += escaped
    result.text = "".join(parts)

    if result.unresolved and keep_unresolved:
        for issue in result.issues:
            if issue.code in ("E-TOKEN-MISSING", "E-TOKEN-LIB"):
                issue.level = "warning"
    return result


def count_tokens(text: str) -> int:
    return len(find_tokens(text))
