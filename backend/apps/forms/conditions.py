"""Conditional visibility.

Rules are declarative and evaluated identically on the server and in the browser::

    "visibility": {
        "match": "all",
        "conditions": [
            {"field": "taking_medication", "operator": "equals", "value": true}
        ]
    }

A field is hidden when its own rule fails *or* when any field it depends on is itself
hidden, so a hidden branch can never make a nested field required.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

MATCH_ALL = "all"
MATCH_ANY = "any"


def _is_empty(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    if isinstance(value, (list, dict)):
        return len(value) == 0
    return False


def _normalise(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "false"}:
            return lowered == "true"
        return value.strip()
    return value


def _numeric(value: Any) -> float | None:
    try:
        if isinstance(value, bool):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _compare_numeric(left: Any, right: Any, op: Callable[[float, float], bool]) -> bool:
    a, b = _numeric(left), _numeric(right)
    if a is None or b is None:
        return _compare_text(left, right, op)
    return op(a, b)


def _compare_text(left: Any, right: Any, op: Callable[[Any, Any], bool]) -> bool:
    if left is None or right is None:
        return False
    try:
        return op(str(left), str(right))
    except TypeError:
        return False


def _as_list(value: Any) -> list:
    if isinstance(value, list):
        return value
    if value is None:
        return []
    return [value]


OPERATORS: dict[str, Callable[[Any, Any], bool]] = {
    "equals": lambda left, right: _normalise(left) == _normalise(right),
    "not_equals": lambda left, right: _normalise(left) != _normalise(right),
    "is_empty": lambda left, right: _is_empty(left),
    "is_not_empty": lambda left, right: not _is_empty(left),
    "gt": lambda left, right: _compare_numeric(left, right, lambda a, b: a > b),
    "gte": lambda left, right: _compare_numeric(left, right, lambda a, b: a >= b),
    "lt": lambda left, right: _compare_numeric(left, right, lambda a, b: a < b),
    "lte": lambda left, right: _compare_numeric(left, right, lambda a, b: a <= b),
    "before": lambda left, right: _compare_text(left, right, lambda a, b: a < b),
    "after": lambda left, right: _compare_text(left, right, lambda a, b: a > b),
    "contains": lambda left, right: (
        any(_normalise(item) == _normalise(right) for item in left)
        if isinstance(left, list)
        else (str(right).lower() in str(left or "").lower())
    ),
    "not_contains": lambda left, right: not OPERATORS["contains"](left, right),
    "in": lambda left, right: any(_normalise(left) == _normalise(item) for item in _as_list(right)),
    "not_in": lambda left, right: not any(
        _normalise(left) == _normalise(item) for item in _as_list(right)
    ),
}

OPERATOR_NAMES = tuple(OPERATORS)
OPERATORS_WITHOUT_VALUE = ("is_empty", "is_not_empty")


def evaluate_condition(condition: dict[str, Any], answers: dict[str, Any]) -> bool:
    operator = condition.get("operator")
    handler = OPERATORS.get(operator)
    if handler is None:
        return True
    return bool(handler(answers.get(condition.get("field")), condition.get("value")))


def evaluate_rule(rule: dict[str, Any] | None, answers: dict[str, Any]) -> bool:
    if not rule:
        return True
    conditions = rule.get("conditions") or []
    if not conditions:
        return True
    results = [evaluate_condition(condition, answers) for condition in conditions]
    if str(rule.get("match", MATCH_ALL)).lower() == MATCH_ANY:
        return any(results)
    return all(results)


def visible_field_keys(schema: dict[str, Any], answers: dict[str, Any]) -> set[str]:
    """Keys of every field currently visible, honouring chained dependencies."""
    visible: set[str] = set()
    by_key = {
        field["key"]: field
        for section in schema.get("sections", [])
        for field in section.get("fields", [])
    }

    def resolve(key: str, seen: frozenset[str]) -> bool:
        field = by_key.get(key)
        if field is None or key in seen:
            return False
        rule = field.get("visibility")
        if not evaluate_rule(rule, answers):
            return False
        for condition in (rule or {}).get("conditions", []):
            parent = condition.get("field")
            if parent and parent in by_key and not resolve(parent, seen | {key}):
                return False
        return True

    for section in schema.get("sections", []):
        section_visible = evaluate_rule(section.get("visibility"), answers)
        for field in section.get("fields", []):
            if section_visible and resolve(field["key"], frozenset()):
                visible.add(field["key"])
    return visible


def visible_sections(schema: dict[str, Any], answers: dict[str, Any]) -> list[str]:
    return [
        section["key"]
        for section in schema.get("sections", [])
        if evaluate_rule(section.get("visibility"), answers)
    ]
