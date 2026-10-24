"""Content compliance matching engine.

纯函数引擎：负责规则包构建/多库合并、归一化、Aho-Corasick 匹配、冲突消解
与规则体检。不做任何文件 IO，也不打印内容 —— IO、SQLite 与 CLI 分别在
``compliance_db.py`` 与 ``compliance_cli.py``。

Python 3.8+，仅标准库。
"""

from __future__ import annotations

import bisect
import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

SCHEMA_VERSION = 2

STRATEGIES = ("mask", "replace", "alternatives", "rewrite", "keep")
MATCH_TYPES = ("literal", "regex")

KNOWN_CATEGORIES = (
    "violence",
    "gore",
    "sexual",
    "insult",
    "horror",
    "advertising",
    "platform",
    "manual",
)

BUILTIN_DEFAULTS: Dict[str, Any] = {
    "strategy": "replace",
    "maskChar": "*",
    "priority": 50,
    "ignoreSpaces": True,
    "rewriteMarker": "【待改写】",
}

ZERO_WIDTH = "\u200b\u200c\u200d\u2060\ufeff\u00ad"
SPACE_CHARS = " \t\u3000\u00a0"

_ASCII_WORD_RE = re.compile(r"[A-Za-z0-9_]")


class RulePackError(Exception):
    """规则包不可用（结构错误、extends 缺失/成环、字段非法）。"""


# ---------------------------------------------------------------------------
# 数据模型
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Rule:
    id: str
    category: str
    pattern: str
    type: str = "literal"
    severity: int = 2
    strategy: str = "replace"
    replacement: str = ""
    alternatives: Tuple[str, ...] = ()
    styles: Dict[str, str] = field(default_factory=dict)
    variants: Tuple[str, ...] = ()
    profiles: Tuple[str, ...] = ()
    priority: int = 50
    enabled: bool = True
    word_boundary: Optional[bool] = None
    note: str = ""
    library: str = ""
    mask_char: str = "*"


@dataclass(frozen=True)
class WhitelistEntry:
    pattern: str
    type: str = "literal"
    reason: str = ""
    profiles: Tuple[str, ...] = ()
    library: str = ""


@dataclass(frozen=True)
class RulePack:
    schema_version: int
    name: str
    language: str
    profile: Tuple[str, ...]
    defaults: Dict[str, Any]
    whitelist: Tuple[WhitelistEntry, ...]
    rules: Tuple[Rule, ...]
    source: str = ""
    libraries: Tuple[str, ...] = ()


@dataclass
class Match:
    """一次命中。``suggestion`` 是库中当前建议文本（仅用于报告）。"""

    rule_id: str
    category: str
    severity: int
    start: int
    end: int
    text: str
    action: str = "replace"
    suggestion: str = ""
    style: str = ""
    note: str = ""
    priority: int = 0
    line: int = 0
    column: int = 0
    library: str = ""


@dataclass(frozen=True)
class ScanOptions:
    categories: Optional[Tuple[str, ...]] = None
    min_severity: int = 0
    ignore_spaces: Optional[bool] = None


@dataclass
class LintIssue:
    level: str  # "error" | "warning"
    code: str
    message: str
    where: str = ""


@dataclass
class LintReport:
    issues: List[LintIssue] = field(default_factory=list)
    stats: Dict[str, int] = field(default_factory=dict)

    @property
    def errors(self) -> List[LintIssue]:
        return [i for i in self.issues if i.level == "error"]

    @property
    def warnings(self) -> List[LintIssue]:
        return [i for i in self.issues if i.level == "warning"]


# ---------------------------------------------------------------------------
# 归一化
# ---------------------------------------------------------------------------


def normalize_text(text: str) -> str:
    """折叠为匹配视图：NFKC + 小写 + 去零宽 + 去行内空格。用于哈希与 lint。"""

    out: List[str] = []
    for ch in text:
        if ch in ZERO_WIDTH:
            continue
        for folded in unicodedata.normalize("NFKC", ch).lower():
            if folded in ZERO_WIDTH or folded in SPACE_CHARS:
                continue
            out.append(folded)
    return "".join(out)


def _normalize_views(
    text: str, ignore_spaces: bool
) -> Tuple[str, List[int], Optional[str], Optional[List[int]]]:
    """构造匹配视图与偏移映射。

    ``view_a`` 保留行内空格；``view_b`` 去掉行内空格（不跨行）。
    映射元素是「归一化字符下标 → 原文下标」。
    """

    a_chars: List[str] = []
    a_map: List[int] = []
    b_chars: List[str] = []
    b_map: List[int] = []

    for orig_index, ch in enumerate(text):
        if ch in ZERO_WIDTH:
            continue
        for folded in unicodedata.normalize("NFKC", ch).lower():
            if folded in ZERO_WIDTH:
                continue
            a_chars.append(folded)
            a_map.append(orig_index)
            if not ignore_spaces:
                continue
            if folded in SPACE_CHARS:
                continue
            b_chars.append(folded)
            b_map.append(orig_index)

    view_a = "".join(a_chars)
    if not ignore_spaces:
        return view_a, a_map, None, None
    return view_a, a_map, "".join(b_chars), b_map


# ---------------------------------------------------------------------------
# Aho-Corasick
# ---------------------------------------------------------------------------


class _AhoCorasick:
    """多模式匹配。payload 由调用方定义，按添加顺序输出。"""

    __slots__ = ("_goto", "_fail", "_out", "_built")

    def __init__(self) -> None:
        self._goto: List[Dict[str, int]] = [{}]
        self._fail: List[int] = [0]
        self._out: List[List[Tuple[str, Any]]] = [[]]
        self._built = False

    def add(self, pattern: str, payload: Any) -> None:
        if not pattern:
            return
        state = 0
        for ch in pattern:
            nxt = self._goto[state].get(ch)
            if nxt is None:
                nxt = len(self._goto)
                self._goto[state][ch] = nxt
                self._goto.append({})
                self._fail.append(0)
                self._out.append([])
            state = nxt
        self._out[state].append((pattern, payload))
        self._built = False

    def build(self) -> None:
        from collections import deque

        queue: deque = deque()
        for nxt in self._goto[0].values():
            self._fail[nxt] = 0
            queue.append(nxt)

        while queue:
            node = queue.popleft()
            for ch, child in self._goto[node].items():
                fail = self._fail[node]
                while fail and ch not in self._goto[fail]:
                    fail = self._fail[fail]
                candidate = self._goto[fail].get(ch, 0)
                self._fail[child] = candidate if candidate != child else 0
                queue.append(child)
        self._built = True

    def find(self, text: str) -> Iterable[Tuple[int, int, Any]]:
        """产出 ``(start, end, payload)``，end 为开区间。"""

        if not self._built:
            self.build()
        state = 0
        for index, ch in enumerate(text):
            while state and ch not in self._goto[state]:
                state = self._fail[state]
            state = self._goto[state].get(ch, 0)
            node = state
            while True:
                for pattern, payload in self._out[node]:
                    yield index + 1 - len(pattern), index + 1, payload
                if node == 0:
                    break
                node = self._fail[node]


# ---------------------------------------------------------------------------
# 规则加载
# ---------------------------------------------------------------------------


def _dedupe(values: Iterable[str]) -> Tuple[str, ...]:
    seen = set()
    result = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return tuple(result)


def _as_str_list(value: Any, where: str) -> Tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, (list, tuple)):
        raise RulePackError(f"{where} 必须是字符串数组")
    result = []
    for item in value:
        if not isinstance(item, str) or not item:
            raise RulePackError(f"{where} 必须是字符串数组")
        result.append(item)
    return tuple(result)


def _as_int(value: Any, where: str, default: int) -> int:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int):
        raise RulePackError(f"{where} 必须是整数")
    return value


def _make_rule(raw: Any, index: int, defaults: Dict[str, Any], library: str = "") -> Rule:
    where = f"rules[{index}]"
    if not isinstance(raw, dict):
        raise RulePackError(f"{where} 必须是对象")

    rule_id = raw.get("id")
    if not isinstance(rule_id, str) or not rule_id.strip():
        raise RulePackError(f"{where}.id 不能为空")
    category = raw.get("category")
    if not isinstance(category, str) or not category.strip():
        raise RulePackError(f"{rule_id}.category 不能为空")
    pattern = raw.get("pattern")
    if not isinstance(pattern, str) or not pattern:
        raise RulePackError(f"{rule_id}.pattern 不能为空")

    match_type = raw.get("type", "literal")
    if match_type not in MATCH_TYPES:
        raise RulePackError(f"{rule_id}.type 必须是 literal 或 regex")

    strategy = raw.get("strategy", defaults["strategy"])
    if strategy not in STRATEGIES:
        raise RulePackError(f"{rule_id}.strategy 非法：{strategy}")

    replacement = raw.get("replacement", "")
    if replacement is None:
        replacement = ""
    if not isinstance(replacement, str):
        raise RulePackError(f"{rule_id}.replacement 必须是字符串")

    alternatives = _as_str_list(raw.get("alternatives"), f"{rule_id}.alternatives")

    styles_raw = raw.get("styles") or {}
    if not isinstance(styles_raw, dict):
        raise RulePackError(f"{rule_id}.styles 必须是对象")
    styles: Dict[str, str] = {}
    for key, value in styles_raw.items():
        if not isinstance(key, str) or not isinstance(value, str) or not value:
            raise RulePackError(f"{rule_id}.styles 的键值必须是非空字符串")
        styles[key] = value

    if strategy == "replace" and not replacement and not styles:
        raise RulePackError(f"{rule_id} 使用 replace 策略时必须提供 replacement 或 styles")
    if strategy == "alternatives" and not alternatives:
        raise RulePackError(f"{rule_id} 使用 alternatives 策略时 alternatives 不能为空")

    severity = _as_int(raw.get("severity"), f"{rule_id}.severity", 2)
    if not 0 <= severity <= 5:
        raise RulePackError(f"{rule_id}.severity 必须在 0-5 之间")

    priority = _as_int(raw.get("priority"), f"{rule_id}.priority", defaults["priority"])

    enabled = raw.get("enabled", True)
    if not isinstance(enabled, bool):
        raise RulePackError(f"{rule_id}.enabled 必须是布尔值")

    word_boundary = raw.get("wordBoundary", None)
    if word_boundary is not None and not isinstance(word_boundary, bool):
        raise RulePackError(f"{rule_id}.wordBoundary 必须是布尔值或 null")

    variants = _as_str_list(raw.get("variants"), f"{rule_id}.variants")
    profiles = _as_str_list(raw.get("profiles"), f"{rule_id}.profiles")

    if match_type == "regex":
        try:
            re.compile(pattern)
        except re.error as exc:
            raise RulePackError(f"{rule_id}.pattern 不是合法正则：{exc}")
        if variants:
            raise RulePackError(f"{rule_id} 是 regex 规则，不支持 variants")
        if len(pattern) > 200:
            raise RulePackError(f"{rule_id}.pattern 正则过长（>200）")

    note = raw.get("note", "")
    if not isinstance(note, str):
        raise RulePackError(f"{rule_id}.note 必须是字符串")

    return Rule(
        id=rule_id,
        category=category,
        pattern=pattern,
        type=match_type,
        severity=severity,
        strategy=strategy,
        replacement=replacement,
        alternatives=alternatives,
        styles=styles,
        variants=variants,
        profiles=profiles,
        priority=priority,
        enabled=enabled,
        word_boundary=word_boundary,
        note=note,
        library=library,
        mask_char=defaults["maskChar"][0],
    )


def _make_whitelist(raw: Any, index: int, library: str = "") -> WhitelistEntry:
    where = f"whitelist[{index}]"
    if not isinstance(raw, dict):
        raise RulePackError(f"{where} 必须是对象")
    pattern = raw.get("pattern")
    if not isinstance(pattern, str) or not pattern:
        raise RulePackError(f"{where}.pattern 不能为空")
    entry_type = raw.get("type", "literal")
    if entry_type not in MATCH_TYPES:
        raise RulePackError(f"{where}.type 必须是 literal 或 regex")
    if entry_type == "regex":
        try:
            re.compile(pattern)
        except re.error as exc:
            raise RulePackError(f"{where}.pattern 不是合法正则：{exc}")
    reason = raw.get("reason", "")
    if reason is None:
        reason = ""
    if not isinstance(reason, str):
        raise RulePackError(f"{where}.reason 必须是字符串")
    profiles = _as_str_list(raw.get("profiles"), f"{where}.profiles")
    return WhitelistEntry(
        pattern=pattern, type=entry_type, reason=reason, profiles=profiles, library=library
    )


def _validate_defaults(defaults: Dict[str, Any]) -> Dict[str, Any]:
    strategy = defaults.get("strategy", "replace")
    if strategy not in STRATEGIES:
        raise RulePackError(f"defaults.strategy 非法：{strategy}")
    mask_char = defaults.get("maskChar", "*")
    if not isinstance(mask_char, str) or not mask_char:
        raise RulePackError("defaults.maskChar 必须是非空字符串")
    priority = defaults.get("priority", 50)
    if isinstance(priority, bool) or not isinstance(priority, int):
        raise RulePackError("defaults.priority 必须是整数")
    ignore_spaces = defaults.get("ignoreSpaces", True)
    if not isinstance(ignore_spaces, bool):
        raise RulePackError("defaults.ignoreSpaces 必须是布尔值")
    marker = defaults.get("rewriteMarker", "【待改写】")
    if not isinstance(marker, str) or not marker:
        raise RulePackError("defaults.rewriteMarker 必须是非空字符串")
    return {
        "strategy": strategy,
        "maskChar": mask_char,
        "priority": priority,
        "ignoreSpaces": ignore_spaces,
        "rewriteMarker": marker,
    }


def build_rule_pack(
    raw: Dict[str, Any],
    *,
    profile: Optional[Sequence[str]] = None,
    library: str = "",
) -> RulePack:
    """从「已解析的库数据」构建规则包。

    ``raw`` 结构与旧 JSON 规则包一致（meta/defaults/rules/whitelist/source），
    由 ``compliance_db`` 负责从 SQLite 组装；本函数不接触任何存储。
    """

    if not isinstance(raw, dict):
        raise RulePackError("规则数据根节点必须是对象")

    raw_defaults = raw.get("defaults") or {}
    if not isinstance(raw_defaults, dict):
        raise RulePackError("defaults 必须是对象")
    merged_defaults = dict(BUILTIN_DEFAULTS)
    merged_defaults.update(raw_defaults)
    defaults = _validate_defaults(merged_defaults)

    meta = raw.get("meta") or {}
    if not isinstance(meta, dict):
        raise RulePackError("meta 必须是对象")

    effective_profile = _dedupe(
        profile if profile is not None else _as_str_list(meta.get("profile"), "meta.profile")
    )
    profile_set = set(effective_profile)

    rules: List[Rule] = []
    seen_ids = set()
    for index, raw_rule in enumerate(raw.get("rules") or []):
        rule = _make_rule(raw_rule, index, defaults, library=library)
        if rule.profiles and not (set(rule.profiles) & profile_set):
            continue
        if rule.id in seen_ids:
            raise RulePackError(f"库「{library}」内 rule id 重复：{rule.id}")
        seen_ids.add(rule.id)
        rules.append(rule)

    whitelist: List[WhitelistEntry] = []
    for index, raw_entry in enumerate(raw.get("whitelist") or []):
        entry = _make_whitelist(raw_entry, index, library=library)
        if entry.profiles and not (set(entry.profiles) & profile_set):
            continue
        whitelist.append(entry)

    return RulePack(
        schema_version=SCHEMA_VERSION,
        name=meta.get("name") or library,
        language=meta.get("language") or "zh-CN",
        profile=effective_profile,
        defaults=defaults,
        whitelist=tuple(whitelist),
        rules=tuple(rules),
        source=raw.get("source", ""),
        libraries=(library,) if library else (),
    )


def merge_packs(packs: Sequence[RulePack]) -> RulePack:
    """合并多个库的规则包（规则与白名单均带 library 标记）。"""

    packs = [pack for pack in packs if pack is not None]
    if not packs:
        raise RulePackError("没有可用的语料库")
    if len(packs) == 1:
        return packs[0]

    libraries: List[str] = []
    for pack in packs:
        for name in pack.libraries:
            if name not in libraries:
                libraries.append(name)

    if len({pack.schema_version for pack in packs}) > 1:
        raise RulePackError("多个语料库的 schema 版本不一致，请先统一升级")

    rules: List[Rule] = []
    for pack in packs:
        rules.extend(pack.rules)
    whitelist: List[WhitelistEntry] = []
    for pack in packs:
        whitelist.extend(pack.whitelist)

    profile: List[str] = []
    for pack in packs:
        for key in pack.profile:
            if key not in profile:
                profile.append(key)

    return RulePack(
        schema_version=packs[0].schema_version,
        name=" + ".join(pack.name for pack in packs),
        language=packs[0].language,
        profile=tuple(profile),
        defaults=packs[0].defaults,
        whitelist=tuple(whitelist),
        rules=tuple(rules),
        source=";".join(pack.source for pack in packs if pack.source),
        libraries=tuple(libraries),
    )


# ---------------------------------------------------------------------------
# 匹配
# ---------------------------------------------------------------------------


def _normalize_for_match(text: str, ignore_spaces: bool) -> str:
    """按匹配视图规则归一化模式；``ignore_spaces=False`` 时保留行内空格。"""

    out: List[str] = []
    for ch in text:
        if ch in ZERO_WIDTH:
            continue
        for folded in unicodedata.normalize("NFKC", ch).lower():
            if folded in ZERO_WIDTH:
                continue
            if ignore_spaces and folded in SPACE_CHARS:
                continue
            out.append(folded)
    return "".join(out)


def _pattern_forms(rule: Rule, ignore_spaces: bool) -> List[str]:
    """literal 规则的匹配形式（归一化后）。"""

    forms: List[str] = []
    if rule.type == "literal":
        candidates = [rule.pattern] + list(rule.variants)
    else:
        candidates = [rule.pattern]
    for candidate in candidates:
        normalized = _normalize_for_match(candidate, ignore_spaces)
        if normalized:
            forms.append(normalized)
    return _dedupe(forms)


def _is_ascii_word_char(ch: str) -> bool:
    return bool(ch) and bool(_ASCII_WORD_RE.match(ch))


def _boundary_ok(text: str, start: int, end: int, pattern: str, mode: Optional[bool]) -> bool:
    if mode is False or not pattern:
        return True
    first, last = pattern[0], pattern[-1]
    if mode is None and not (_is_ascii_word_char(first) or _is_ascii_word_char(last)):
        return True
    if _is_ascii_word_char(first) and start > 0 and _is_ascii_word_char(text[start - 1]):
        return False
    if _is_ascii_word_char(last) and end < len(text) and _is_ascii_word_char(text[end]):
        return False
    return True


def _whitelist_spans(
    text: str, pack: RulePack, ignore_spaces: bool
) -> Dict[str, List[Tuple[int, int]]]:
    """按库收集白名单区间：不同库的白名单互不影响。"""

    spans: Dict[str, List[Tuple[int, int]]] = {}
    if not pack.whitelist:
        return spans
    view_a, map_a, view_b, map_b = _normalize_views(text, ignore_spaces)
    views: List[Tuple[str, List[int]]] = [(view_a, map_a)]
    if view_b is not None and map_b is not None:
        views.append((view_b, map_b))

    literals = [entry for entry in pack.whitelist if entry.type == "literal"]
    regexes = [entry for entry in pack.whitelist if entry.type == "regex"]

    if literals:
        automaton = _AhoCorasick()
        for entry in literals:
            normalized = _normalize_for_match(entry.pattern, ignore_spaces)
            if normalized:
                automaton.add(normalized, entry)
        for view, mapping in views:
            for start, end, entry in automaton.find(view):
                spans.setdefault(entry.library, []).append(
                    (mapping[start], mapping[end - 1] + 1)
                )
    for entry in regexes:
        compiled = re.compile(entry.pattern, re.MULTILINE)
        for match in compiled.finditer(view_a):
            if match.end() > match.start():
                spans.setdefault(entry.library, []).append(
                    (map_a[match.start()], map_a[match.end() - 1] + 1)
                )
    return spans


def _inside_any(span: Tuple[int, int], containers: Sequence[Tuple[int, int]]) -> bool:
    start, end = span
    for c_start, c_end in containers:
        if c_start <= start and end <= c_end:
            return True
    return False


def _resolve_action(rule: Rule, pack: RulePack, matched_text: str) -> Tuple[str, str, str]:
    """返回 (action, suggestion, style_key)。"""

    style_key = ""
    for key in pack.profile:
        if key in rule.styles:
            style_key = key
            break

    if rule.strategy == "keep":
        return "keep", "", ""
    if rule.strategy == "mask":
        return "mask", rule.mask_char, ""
    if rule.strategy == "rewrite":
        if rule.replacement:
            return "rewrite", rule.replacement, ""
        if style_key and rule.styles.get(style_key):
            return "rewrite", rule.styles[style_key], style_key
        if rule.alternatives:
            return "rewrite", _stable_pick(rule, matched_text, style_key), ""
        return "rewrite", "", ""
    if rule.replacement:
        return "replace", rule.replacement, ""
    if style_key:
        return "replace", rule.styles[style_key], style_key
    if rule.alternatives:
        return "replace", _stable_pick(rule, matched_text, ""), ""
    return "mask", rule.mask_char, ""


def _stable_pick(rule: Rule, matched_text: str, style_key: str) -> str:
    if not rule.alternatives:
        return rule.replacement
    basis = f"{rule.id}|{normalize_text(matched_text)}|{style_key}"
    digest = hashlib.sha1(basis.encode("utf-8")).hexdigest()
    return rule.alternatives[int(digest, 16) % len(rule.alternatives)]


def scan_text(text: str, pack: RulePack, options: Optional[ScanOptions] = None) -> List[Match]:
    """扫描文本，返回按原文位置排序的命中（已含 action / suggestion）。"""

    opts = options or ScanOptions()
    if not text or not pack.rules:
        return []

    ignore_spaces = pack.defaults["ignoreSpaces"] if opts.ignore_spaces is None else opts.ignore_spaces
    view_a, map_a, view_b, map_b = _normalize_views(text, ignore_spaces)
    views: List[Tuple[str, List[int]]] = [(view_a, map_a)]
    if view_b is not None and map_b is not None:
        views.append((view_b, map_b))

    categories = set(opts.categories) if opts.categories else None
    active_rules = [
        rule
        for rule in pack.rules
        if rule.enabled
        and (categories is None or rule.category in categories)
        and rule.severity >= opts.min_severity
    ]
    if not active_rules:
        return []

    literals = [rule for rule in active_rules if rule.type == "literal"]
    regexes = [rule for rule in active_rules if rule.type == "regex"]

    candidates: Dict[Tuple[str, int, int], Tuple[Rule, int, int]] = {}

    if literals:
        automaton = _AhoCorasick()
        for rule in literals:
            for form in _pattern_forms(rule, ignore_spaces):
                automaton.add(form, (rule, form))
        for view, mapping in views:
            for start, end, payload in automaton.find(view):
                rule, form = payload
                orig_start = mapping[start]
                orig_end = mapping[end - 1] + 1
                if not _boundary_ok(text, orig_start, orig_end, form, rule.word_boundary):
                    continue
                candidates[(rule.library, rule.id, orig_start, orig_end)] = (
                    rule,
                    orig_start,
                    orig_end,
                )

    for rule in regexes:
        compiled = re.compile(rule.pattern, re.MULTILINE)
        for match in compiled.finditer(view_a):
            if match.end() <= match.start():
                continue
            orig_start = map_a[match.start()]
            orig_end = map_a[match.end() - 1] + 1
            candidates[(rule.id, orig_start, orig_end)] = (rule, orig_start, orig_end)

    if not candidates:
        return []

    containers = _whitelist_spans(text, pack, ignore_spaces)
    library_rank = {name: index for index, name in enumerate(pack.libraries)}

    accepted: List[Tuple[Rule, int, int]] = []
    last_end = -1
    ordered = sorted(
        candidates.values(),
        key=lambda item: (
            item[1],
            -item[0].priority,
            -(item[2] - item[1]),
            -item[0].severity,
            library_rank.get(item[0].library, len(library_rank)),
            item[0].id,
        ),
    )
    for rule, start, end in ordered:
        if start < last_end:
            continue
        if _inside_any((start, end), containers.get(rule.library, ())):
            continue
        accepted.append((rule, start, end))
        last_end = end

    results: List[Match] = []
    for rule, start, end in accepted:
        matched_text = text[start:end]
        action, suggestion, style_key = _resolve_action(rule, pack, matched_text)
        if action == "mask":
            suggestion = rule.mask_char * max(1, end - start)
        results.append(
            Match(
                rule_id=rule.id,
                category=rule.category,
                severity=rule.severity,
                start=start,
                end=end,
                text=matched_text,
                action=action,
                suggestion=suggestion,
                style=style_key,
                note=rule.note,
                priority=rule.priority,
                library=rule.library,
            )
        )
    return results


def with_positions(text: str, matches: Sequence[Match]) -> List[Match]:
    """补齐行号/列号（1 基）。"""

    if not matches:
        return []
    line_starts = [0]
    for index, ch in enumerate(text):
        if ch == "\n":
            line_starts.append(index + 1)
    for match in matches:
        line = bisect.bisect_right(line_starts, match.start)
        match.line = line
        match.column = match.start - line_starts[line - 1] + 1
    return list(matches)


def resolve_replacement(rule: Rule, profile: Sequence[str] = ()) -> Tuple[str, str]:
    """渲染期取值顺序：``replacement`` → ``styles[profile]`` → ``alternatives[0]``。

    ``replacement`` 是库内权威值：改库即可让所有占位符同步更新。``styles``
    仅在 ``replacement`` 为空时兜底（一个库文件对应一种风格，通常无需变体）。

    返回 ``(文本, 命中的风格键)``；都没有时返回空串，由渲染器判定为未解析。
    """

    if rule.replacement:
        return rule.replacement, ""
    for key in profile:
        value = rule.styles.get(key, "")
        if value:
            return value, key
    if rule.alternatives:
        return rule.alternatives[0], ""
    return "", ""


def verify_text(text: str, pack: RulePack, options: Optional[ScanOptions] = None) -> List[Match]:
    """复查残留：``keep`` 策略不计入残留（只监控）。"""

    return [match for match in scan_text(text, pack, options) if match.action != "keep"]


def context_snippet(text: str, start: int, end: int, radius: int = 12) -> str:
    """生成 ``前文[命中]后文`` 的单行上下文。"""

    left = text[max(0, start - radius) : start]
    right = text[end : end + radius]
    left = left.replace("\r", "").replace("\n", " ")
    right = right.replace("\r", "").replace("\n", " ")
    matched = text[start:end].replace("\r", "").replace("\n", " ")
    return f"{left}[{matched}]{right}"


# ---------------------------------------------------------------------------
# 规则体检
# ---------------------------------------------------------------------------


_GROUP_WITH_QUANTIFIER = re.compile(r"\(([^()]*)\)\s*([+*]|\{\d+,\d*\})")
_INNER_QUANTIFIER = re.compile(r"[+*]|\{\d+,\d*\}")


def _looks_catastrophic(pattern: str) -> bool:
    """检测「量词套量词」的典型灾难性回溯写法，如 ``(.*)+``、``(a+)*``。"""

    for match in _GROUP_WITH_QUANTIFIER.finditer(pattern):
        body = match.group(1)
        if _INNER_QUANTIFIER.search(body):
            return True
    return False


def _replacement_values(rule: Rule) -> List[str]:
    values = []
    if rule.replacement:
        values.append(rule.replacement)
    values.extend(rule.alternatives)
    values.extend(rule.styles.values())
    return values


def lint_rule_pack(pack: RulePack, *, strict: bool = False) -> LintReport:
    """规则包体检（已加载的库 → 错误与告警）。"""

    issues: List[LintIssue] = []
    valid_rules: List[Rule] = list(pack.rules)

    for rule in valid_rules:
        where = f"{rule.library}.{rule.id}" if rule.library else rule.id
        if rule.strategy == "keep" and not rule.note:
            issues.append(
                LintIssue("warning", "W-KEEP-NOTE", f"{rule.id} 使用 keep 策略但未写 note", rule.id)
            )
        if rule.category not in KNOWN_CATEGORIES:
            issues.append(
                LintIssue(
                    "warning",
                    "W-CATEGORY",
                    f"{rule.id} 使用未知分类「{rule.category}」，报告汇总时会单列",
                    rule.id,
                )
            )
        if len(rule.alternatives) != len(set(rule.alternatives)):
            issues.append(
                LintIssue("warning", "W-ALT-DUP", f"{rule.id} 的 alternatives 有重复项", rule.id)
            )
        if rule.type == "regex":
            if len(rule.pattern) > 120:
                issues.append(
                    LintIssue("warning", "W-REGEX-LONG", f"{rule.id} 正则较长，注意回溯性能", rule.id)
                )
            if _looks_catastrophic(rule.pattern):
                issues.append(
                    LintIssue(
                        "error",
                        "E-REGEX-RISK",
                        f"{rule.id} 正则可能存在灾难性回溯：{rule.pattern}",
                        rule.id,
                    )
                )

    # 同库同分类同优先级下重复 pattern，命中结果不可预期
    seen_patterns: Dict[Tuple[str, str, int, str], str] = {}
    for rule in valid_rules:
        if rule.type != "literal" or not rule.enabled:
            continue
        key = (rule.library, rule.category, rule.priority, normalize_text(rule.pattern))
        if key in seen_patterns:
            issues.append(
                LintIssue(
                    "warning",
                    "W-DUP-PATTERN",
                    f"{rule.id} 与 {seen_patterns[key]} 使用相同 pattern/优先级",
                    rule.id,
                )
            )
        else:
            seen_patterns[key] = rule.id

    # 替换词自污染：替换结果不得再命中任何启用的 literal 规则
    literal_rules = [rule for rule in valid_rules if rule.enabled and rule.type == "literal"]
    if literal_rules:
        automaton = _AhoCorasick()
        for rule in literal_rules:
            for form in _pattern_forms(rule, True):
                automaton.add(form, rule)
        reported = set()
        for rule in valid_rules:
            for value in _replacement_values(rule):
                normalized_value = normalize_text(value)
                if not normalized_value:
                    continue
                for start, end, hit_rule in automaton.find(normalized_value):
                    key = (rule.id, value, hit_rule.id)
                    if key in reported:
                        continue
                    reported.add(key)
                    issues.append(
                        LintIssue(
                            "error",
                            "E-SELF-CONTAMINATION",
                            f"{rule.id} 的替换词「{value}」仍命中规则 {hit_rule.id}"
                            f"（{hit_rule.pattern}），会破坏幂等并留下残留",
                            rule.id,
                        )
                    )

    # 白名单重复与缺 reason（同库内比较）
    seen_whitelist = set()
    for parsed in pack.whitelist:
        if not parsed.reason:
            issues.append(
                LintIssue(
                    "warning",
                    "W-WL-REASON",
                    f"白名单「{parsed.pattern}」未写 reason",
                    parsed.pattern,
                )
            )
        key = (parsed.library, parsed.type, parsed.pattern)
        if key in seen_whitelist:
            issues.append(
                LintIssue("warning", "W-WL-DUP", f"白名单重复：{parsed.pattern}", parsed.pattern)
            )
        seen_whitelist.add(key)

    stats = {
        "rules": len(valid_rules),
        "enabled": sum(1 for rule in valid_rules if rule.enabled),
        "literal": sum(1 for rule in valid_rules if rule.type == "literal"),
        "regex": sum(1 for rule in valid_rules if rule.type == "regex"),
        "whitelist": len(pack.whitelist),
        "categories": len({rule.category for rule in valid_rules}),
        "libraries": len(pack.libraries),
    }

    if strict:
        for issue in issues:
            if issue.level == "warning":
                issue.level = "error"
                issue.code = "S-" + issue.code

    return LintReport(issues=issues, stats=stats)
