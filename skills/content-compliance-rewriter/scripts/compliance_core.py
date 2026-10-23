"""Content compliance matching & replacement engine.

纯函数引擎：负责规则加载/合并、归一化、Aho-Corasick 匹配、冲突消解、
分层替换与规则体检。不做任何文件 IO，也不打印内容 —— IO 与 CLI 在
``compliance_cli.py``。

Python 3.8+，仅标准库。
"""

from __future__ import annotations

import bisect
import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

SCHEMA_VERSION = 1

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


@dataclass(frozen=True)
class WhitelistEntry:
    pattern: str
    type: str = "literal"
    reason: str = ""
    profiles: Tuple[str, ...] = ()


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


@dataclass
class Match:
    """一次命中。``suggestion`` 在 replace/mask 时是最终替换文本。"""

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


@dataclass(frozen=True)
class ScanOptions:
    categories: Optional[Tuple[str, ...]] = None
    min_severity: int = 0
    ignore_spaces: Optional[bool] = None


@dataclass
class ApplyResult:
    text: str
    applied: List[Match] = field(default_factory=list)
    unresolved: List[Match] = field(default_factory=list)
    kept: List[Match] = field(default_factory=list)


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


def _make_rule(raw: Any, index: int, defaults: Dict[str, Any]) -> Rule:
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
    )


def _make_whitelist(raw: Any, index: int) -> WhitelistEntry:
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
    return WhitelistEntry(pattern=pattern, type=entry_type, reason=reason, profiles=profiles)


def _load_raw(
    path: Path,
    stack: Sequence[Path],
    issues: Optional[List[LintIssue]],
    strict: bool,
) -> Dict[str, Any]:
    """加载并合并规则包（含 extends）。返回合并后的原始 dict。"""

    resolved = path.resolve()
    if resolved in stack:
        chain = " -> ".join(str(p) for p in list(stack) + [resolved])
        raise RulePackError(f"extends 成环：{chain}")
    if not resolved.exists():
        raise RulePackError(f"规则包不存在：{resolved}")

    try:
        data = json.loads(resolved.read_text(encoding="utf-8-sig"))
    except UnicodeDecodeError as exc:
        raise RulePackError(f"规则包不是 UTF-8：{resolved}（{exc}）")
    except json.JSONDecodeError as exc:
        raise RulePackError(f"规则包 JSON 解析失败：{resolved}（{exc}）")
    if not isinstance(data, dict):
        raise RulePackError(f"规则包根节点必须是对象：{resolved}")
    if data.get("schemaVersion") != SCHEMA_VERSION:
        raise RulePackError(
            f"不支持的 schemaVersion={data.get('schemaVersion')!r}（仅支持 {SCHEMA_VERSION}）：{resolved}"
        )

    inherited_rules: Dict[str, Any] = {}
    inherited_whitelist: List[Any] = []
    inherited_defaults: Dict[str, Any] = {}
    inherited_profile: List[str] = []
    inherited_name = ""
    inherited_language = "zh-CN"
    inherited_description = ""

    extends = data.get("extends") or []
    if not isinstance(extends, list) or any(not isinstance(item, str) for item in extends):
        raise RulePackError(f"extends 必须是字符串数组：{resolved}")

    for entry in extends:
        child_path = (resolved.parent / entry).resolve()
        child = _load_raw(child_path, list(stack) + [resolved], issues, strict)
        for child_rule in child["rules"]:
            inherited_rules[child_rule["id"]] = child_rule
        inherited_whitelist.extend(child["whitelist"])
        inherited_defaults.update(child["defaults"])
        inherited_profile.extend(child["meta"].get("profile", []))
        inherited_name = inherited_name or child["meta"].get("name", "")
        inherited_language = child["meta"].get("language", inherited_language)
        inherited_description = inherited_description or child["meta"].get("description", "")

    own_rules: Dict[str, Any] = {}
    raw_rules = data.get("rules", [])
    if raw_rules is None:
        raw_rules = []
    if not isinstance(raw_rules, list):
        raise RulePackError(f"rules 必须是数组：{resolved}")
    for index, raw_rule in enumerate(raw_rules):
        if not isinstance(raw_rule, dict):
            raise RulePackError(f"rules[{index}] 必须是对象：{resolved}")
        rule_id = raw_rule.get("id")
        if not isinstance(rule_id, str) or not rule_id:
            raise RulePackError(f"rules[{index}].id 不能为空：{resolved}")
        if rule_id in own_rules:
            message = f"同一文件内 rule id 重复：{rule_id}（{resolved}）"
            if strict:
                raise RulePackError(message)
            if issues is not None:
                issues.append(LintIssue("error", "E-DUP-ID", message, str(resolved)))
            continue
        own_rules[rule_id] = raw_rule

    merged_rules = dict(inherited_rules)
    merged_rules.update(own_rules)

    raw_whitelist = data.get("whitelist", [])
    if raw_whitelist is None:
        raw_whitelist = []
    if not isinstance(raw_whitelist, list):
        raise RulePackError(f"whitelist 必须是数组：{resolved}")
    whitelist = list(inherited_whitelist) + list(raw_whitelist)

    own_defaults = data.get("defaults") or {}
    if not isinstance(own_defaults, dict):
        raise RulePackError(f"defaults 必须是对象：{resolved}")

    meta = data.get("meta") or {}
    if not isinstance(meta, dict):
        raise RulePackError(f"meta 必须是对象：{resolved}")

    own_profile = _as_str_list(meta.get("profile"), "meta.profile")
    profile = _dedupe(list(own_profile) + list(inherited_profile))

    defaults = dict(BUILTIN_DEFAULTS)
    defaults.update(inherited_defaults)
    defaults.update(own_defaults)

    return {
        "schemaVersion": SCHEMA_VERSION,
        "meta": {
            "name": meta.get("name") or inherited_name or resolved.stem,
            "language": meta.get("language") or inherited_language,
            "description": meta.get("description") or inherited_description,
            "profile": list(profile),
        },
        "defaults": defaults,
        "rules": list(merged_rules.values()),
        "whitelist": whitelist,
        "source": str(resolved),
    }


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


def load_rewrite_map(path: Path) -> List[Dict[str, str]]:
    """读取 rewrite-map.json，返回 [{source,target,ruleId,category}]。"""

    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RulePackError(f"rewrite-map 解析失败：{path}（{exc}）")
    if not isinstance(data, dict):
        raise RulePackError(f"rewrite-map 根节点必须是对象：{path}")
    entries = data.get("entries") or []
    if not isinstance(entries, list):
        raise RulePackError(f"rewrite-map.entries 必须是数组：{path}")
    result: List[Dict[str, str]] = []
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise RulePackError(f"rewrite-map.entries[{index}] 必须是对象")
        source = entry.get("source")
        target = entry.get("target")
        if not isinstance(source, str) or not source or not isinstance(target, str) or not target:
            raise RulePackError(f"rewrite-map.entries[{index}] 需要非空 source/target")
        result.append(
            {
                "source": source,
                "target": target,
                "ruleId": entry.get("ruleId") or "",
                "category": entry.get("category") or "manual",
            }
        )
    return result


def _map_rules(entries: Sequence[Dict[str, str]]) -> Tuple[Rule, ...]:
    """把人工确认映射转成最高优先级的合成规则。"""

    rules: Dict[str, Rule] = {}
    for entry in entries:
        source = entry.get("source", "")
        target = entry.get("target", "")
        if not source or not target:
            continue
        digest = hashlib.sha1(source.encode("utf-8")).hexdigest()[:10]
        rule_id = f"map.{digest}"
        rules[rule_id] = Rule(
            id=rule_id,
            category=entry.get("category") or "manual",
            pattern=source,
            # 用最高严重级，避免被 --min-severity 过滤掉人工确认映射
            severity=5,
            strategy="replace",
            replacement=target,
            priority=10000,
            note="rewrite-map 人工确认",
        )
    return tuple(rules.values())


def load_rule_pack(
    path: Path,
    *,
    profile: Optional[Sequence[str]] = None,
    map_entries: Optional[Sequence[Dict[str, str]]] = None,
) -> RulePack:
    """加载规则包并按 profile 过滤规则。"""

    raw = _load_raw(Path(path), [], None, strict=True)
    defaults = _validate_defaults(raw["defaults"])

    effective_profile = _dedupe(profile if profile is not None else raw["meta"].get("profile", []))
    profile_set = set(effective_profile)

    rules: List[Rule] = []
    for index, raw_rule in enumerate(raw["rules"]):
        rule = _make_rule(raw_rule, index, defaults)
        if rule.profiles and not (set(rule.profiles) & profile_set):
            continue
        rules.append(rule)

    if map_entries:
        rules.extend(_map_rules(map_entries))

    whitelist: List[WhitelistEntry] = []
    for index, raw_entry in enumerate(raw["whitelist"]):
        entry = _make_whitelist(raw_entry, index)
        if entry.profiles and not (set(entry.profiles) & profile_set):
            continue
        whitelist.append(entry)

    return RulePack(
        schema_version=SCHEMA_VERSION,
        name=raw["meta"].get("name", ""),
        language=raw["meta"].get("language", "zh-CN"),
        profile=effective_profile,
        defaults=defaults,
        whitelist=tuple(whitelist),
        rules=tuple(rules),
        source=raw.get("source", ""),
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


def _whitelist_spans(text: str, pack: RulePack, ignore_spaces: bool) -> List[Tuple[int, int]]:
    if not pack.whitelist:
        return []
    view_a, map_a, view_b, map_b = _normalize_views(text, ignore_spaces)
    views: List[Tuple[str, List[int]]] = [(view_a, map_a)]
    if view_b is not None and map_b is not None:
        views.append((view_b, map_b))

    literals = [entry for entry in pack.whitelist if entry.type == "literal"]
    regexes = [entry for entry in pack.whitelist if entry.type == "regex"]

    spans: List[Tuple[int, int]] = []
    if literals:
        automaton = _AhoCorasick()
        for entry in literals:
            normalized = _normalize_for_match(entry.pattern, ignore_spaces)
            if normalized:
                automaton.add(normalized, entry)
        for view, mapping in views:
            for start, end, _ in automaton.find(view):
                spans.append((mapping[start], mapping[end - 1] + 1))
    for entry in regexes:
        compiled = re.compile(entry.pattern, re.MULTILINE)
        for match in compiled.finditer(view_a):
            if match.end() > match.start():
                spans.append((map_a[match.start()], map_a[match.end() - 1] + 1))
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
        return "mask", pack.defaults["maskChar"][0], ""
    if rule.strategy == "rewrite":
        suggestion = rule.styles.get(style_key, "") if style_key else ""
        if not suggestion:
            suggestion = rule.replacement
        if not suggestion and rule.alternatives:
            suggestion = _stable_pick(rule, matched_text, style_key)
        return "rewrite", suggestion, style_key
    if style_key:
        return "replace", rule.styles[style_key], style_key
    if rule.strategy == "replace":
        if rule.replacement:
            return "replace", rule.replacement, ""
        if rule.alternatives:
            return "replace", _stable_pick(rule, matched_text, ""), ""
        return "mask", pack.defaults["maskChar"][0], ""
    if rule.strategy == "alternatives":
        if rule.alternatives:
            return "replace", _stable_pick(rule, matched_text, ""), ""
        if rule.replacement:
            return "replace", rule.replacement, ""
        return "mask", pack.defaults["maskChar"][0], ""
    return "keep", "", ""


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
                candidates[(rule.id, orig_start, orig_end)] = (rule, orig_start, orig_end)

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

    accepted: List[Tuple[Rule, int, int]] = []
    last_end = -1
    ordered = sorted(
        candidates.values(),
        key=lambda item: (
            item[1],
            -item[0].priority,
            -(item[2] - item[1]),
            -item[0].severity,
            item[0].id,
        ),
    )
    for rule, start, end in ordered:
        if start < last_end:
            continue
        if containers and _inside_any((start, end), containers):
            continue
        accepted.append((rule, start, end))
        last_end = end

    results: List[Match] = []
    for rule, start, end in accepted:
        matched_text = text[start:end]
        action, suggestion, style_key = _resolve_action(rule, pack, matched_text)
        if action == "mask":
            suggestion = pack.defaults["maskChar"][0] * max(1, end - start)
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


def apply_replacements(
    text: str,
    matches: Sequence[Match],
    pack: RulePack,
    *,
    mark_rewrites: bool = False,
) -> ApplyResult:
    """按已扫描结果替换；已替换片段不参与后续匹配。"""

    result = ApplyResult(text=text)
    if not matches:
        return result

    parts: List[str] = []
    cursor = 0
    marker = pack.defaults["rewriteMarker"]

    for match in sorted(matches, key=lambda item: item.start):
        if match.start < cursor:
            continue  # 防御：重叠区间不重复处理
        parts.append(text[cursor : match.start])
        if match.action in ("replace", "mask"):
            parts.append(match.suggestion)
            result.applied.append(match)
        elif match.action == "rewrite":
            if mark_rewrites:
                parts.append(f"{marker}{text[match.start:match.end]}{marker}")
            else:
                parts.append(text[match.start:match.end])
            result.unresolved.append(match)
        else:
            parts.append(text[match.start:match.end])
            result.kept.append(match)
        cursor = match.end

    parts.append(text[cursor:])
    result.text = "".join(parts)
    return result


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


def lint_rule_pack(path: Path, *, strict: bool = False) -> LintReport:
    """规则包体检，返回错误与告警。"""

    issues: List[LintIssue] = []
    try:
        raw = _load_raw(Path(path), [], issues, strict=False)
    except RulePackError as exc:
        issues.append(LintIssue("error", "E-LOAD", str(exc)))
        return LintReport(issues=issues, stats={})

    defaults: Dict[str, Any]
    try:
        defaults = _validate_defaults(raw["defaults"])
    except RulePackError as exc:
        issues.append(LintIssue("error", "E-DEFAULTS", str(exc)))
        defaults = dict(BUILTIN_DEFAULTS)

    valid_rules: List[Rule] = []
    for index, raw_rule in enumerate(raw["rules"]):
        try:
            rule = _make_rule(raw_rule, index, defaults)
        except RulePackError as exc:
            issues.append(LintIssue("error", "E-RULE", str(exc), str(index)))
            continue
        valid_rules.append(rule)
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

    # 同分类同优先级下重复 pattern，命中结果不可预期
    seen_patterns: Dict[Tuple[str, int, str], str] = {}
    for rule in valid_rules:
        if rule.type != "literal" or not rule.enabled:
            continue
        key = (rule.category, rule.priority, normalize_text(rule.pattern))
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

    # 白名单重复
    seen_whitelist = set()
    for entry in raw["whitelist"]:
        try:
            parsed = _make_whitelist(entry, 0)
        except RulePackError as exc:
            issues.append(LintIssue("error", "E-WHITELIST", str(exc)))
            continue
        if not parsed.reason:
            issues.append(
                LintIssue("warning", "W-WL-REASON", f"白名单「{parsed.pattern}」未写 reason", parsed.pattern)
            )
        key = (parsed.type, parsed.pattern)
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
        "whitelist": len(raw["whitelist"]),
        "categories": len({rule.category for rule in valid_rules}),
    }

    if strict:
        for issue in issues:
            if issue.level == "warning":
                issue.level = "error"
                issue.code = "S-" + issue.code

    return LintReport(issues=issues, stats=stats)
