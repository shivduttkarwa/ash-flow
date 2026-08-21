"""Answer validation — the authoritative check.

The browser runs the same rules for immediate feedback, but nothing is trusted until it
has passed through here. Hidden fields are never required and their answers are dropped,
so a client cannot smuggle values into a branch the patient never saw.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import date
from typing import Any

from apps.forms.conditions import visible_field_keys
from apps.forms.fields import REGISTRY, AnswerError, FieldType, get_spec
from apps.forms.schema import field_map

MAX_TEXT_ANSWER = 10000

FileResolver = Callable[[list[str]], dict[str, Any]]


class AnswerValidationResult:
    def __init__(self, cleaned: dict[str, Any], errors: dict[str, list[str]]) -> None:
        self.cleaned = cleaned
        self.errors = errors

    @property
    def is_valid(self) -> bool:
        return not self.errors


def clean_draft(schema: dict[str, Any], answers: Any) -> dict[str, Any]:
    """Sanitise a partially completed form for storage as a draft.

    Drafts are intentionally permissive — a patient may leave a number half typed — but
    unknown keys are dropped and text is capped so a draft cannot be used as free storage.
    """
    if not isinstance(answers, dict):
        return {}
    known = field_map(schema)
    cleaned: dict[str, Any] = {}
    for key, value in answers.items():
        field = known.get(key)
        if field is None or not REGISTRY[field["type"]].captures_value:
            continue
        cleaned[key] = _cap(value)
    return cleaned


def _cap(value: Any) -> Any:
    if isinstance(value, str):
        return value[:MAX_TEXT_ANSWER]
    if isinstance(value, list):
        return [_cap(item) for item in value[:100]]
    if isinstance(value, dict):
        return {str(k)[:80]: _cap(v) for k, v in list(value.items())[:50]}
    return value


def validate_answers(
    schema: dict[str, Any],
    answers: Any,
    *,
    file_resolver: FileResolver | None = None,
) -> AnswerValidationResult:
    """Validate a complete submission against the exact schema it was rendered from."""
    errors: dict[str, list[str]] = {}
    if not isinstance(answers, dict):
        return AnswerValidationResult({}, {"answers": ["Expected an object of answers."]})

    known = field_map(schema)
    unknown = [key for key in answers if key not in known]
    for key in unknown:
        errors.setdefault(key, []).append("This question is not part of this form version.")

    visible = visible_field_keys(schema, answers)
    cleaned: dict[str, Any] = {}
    file_ids: list[str] = []

    for key, field in known.items():
        spec = get_spec(field["type"])
        if not spec.captures_value:
            continue
        if key not in visible:
            continue

        raw = answers.get(key, None)
        if spec.is_empty(raw):
            if field.get("required"):
                errors.setdefault(key, []).append("This field is required.")
            continue

        try:
            value = spec.coerce(raw) if spec.coerce else raw
        except AnswerError as exc:
            errors.setdefault(key, []).append(str(exc))
            continue

        field_errors = _apply_rules(field, spec, value)
        if field_errors:
            errors.setdefault(key, []).extend(field_errors)
            continue

        if field["type"] == FieldType.FILE:
            file_ids.extend(value)

        cleaned[key] = value

    if file_ids and file_resolver is not None:
        documents = file_resolver(file_ids)
        for key, field in known.items():
            if field["type"] != FieldType.FILE or key not in cleaned:
                continue
            for document_id in cleaned[key]:
                document = documents.get(document_id)
                problem = _validate_document(document, field)
                if problem:
                    errors.setdefault(key, []).append(problem)
    elif file_ids and file_resolver is None:
        for key, field in known.items():
            if field["type"] == FieldType.FILE and key in cleaned:
                errors.setdefault(key, []).append("File attachments could not be verified.")

    return AnswerValidationResult(cleaned, errors)


def _apply_rules(field: dict[str, Any], spec, value: Any) -> list[str]:
    rules = field.get("validation") or {}
    problems: list[str] = []

    if field["type"] in {FieldType.NUMBER, FieldType.DECIMAL, FieldType.RATING}:
        if "min" in rules and value < rules["min"]:
            problems.append(f"Must be {_pretty(rules['min'])} or more.")
        if "max" in rules and value > rules["max"]:
            problems.append(f"Must be {_pretty(rules['max'])} or less.")
        if field["type"] == FieldType.RATING:
            ceiling = int(rules.get("max_rating", 5))
            if value < 1 or value > ceiling:
                problems.append(f"Choose a rating between 1 and {ceiling}.")
        if field["type"] == FieldType.DECIMAL and "decimal_places" in rules:
            places = int(rules["decimal_places"])
            if round(value, places) != value:
                problems.append(f"Use at most {places} decimal place(s).")

    if isinstance(value, str) and field["type"] not in {FieldType.RADIO, FieldType.SELECT}:
        if "min_length" in rules and len(value) < rules["min_length"]:
            problems.append(f"Enter at least {rules['min_length']} characters.")
        if "max_length" in rules and len(value) > rules["max_length"]:
            problems.append(f"Enter at most {rules['max_length']} characters.")
        if len(value) > MAX_TEXT_ANSWER:
            problems.append("This answer is too long.")
        pattern = rules.get("pattern")
        if pattern and not re.match(pattern, value):
            problems.append("This value is not in the expected format.")

    if field["type"] in {FieldType.RADIO, FieldType.SELECT}:
        allowed = {option["value"] for option in field.get("options", [])}
        if value not in allowed:
            problems.append("Choose one of the available options.")

    if field["type"] == FieldType.MULTISELECT:
        allowed = {option["value"] for option in field.get("options", [])}
        invalid = [item for item in value if item not in allowed]
        if invalid:
            problems.append("One or more selections are not available options.")
        if "min_selected" in rules and len(value) < rules["min_selected"]:
            problems.append(f"Choose at least {rules['min_selected']} option(s).")
        if "max_selected" in rules and len(value) > rules["max_selected"]:
            problems.append(f"Choose at most {rules['max_selected']} option(s).")

    if field["type"] in {FieldType.DATE, FieldType.DATETIME}:
        problems.extend(_date_bounds(value, rules))

    if field["type"] == FieldType.FILE:
        max_files = int(rules.get("max_files", 3))
        if len(value) > max_files:
            problems.append(f"Attach at most {max_files} file(s).")

    return problems


def _date_bounds(value: str, rules: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    parsed = _as_date(value)
    if parsed is None:
        return problems
    minimum = _as_date(rules.get("min_date"))
    maximum = _as_date(rules.get("max_date"))
    if minimum and parsed < minimum:
        problems.append(f"Must be on or after {minimum.isoformat()}.")
    if maximum and parsed > maximum:
        problems.append(f"Must be on or before {maximum.isoformat()}.")
    return problems


def _as_date(value: Any) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _validate_document(document: Any, field: dict[str, Any]) -> str | None:
    rules = field.get("validation") or {}
    if document is None:
        return "An attached file could not be found."
    if not document.is_available:
        return "An attached file has not finished uploading."
    max_size = int(rules.get("max_file_size_mb", 10)) * 1024 * 1024
    if document.size_bytes and document.size_bytes > max_size:
        return f"Each file must be {rules.get('max_file_size_mb', 10)}MB or smaller."
    allowed = rules.get("allowed_file_types") or []
    if allowed and document.content_type not in allowed:
        return "That file type is not accepted for this question."
    return None


def _pretty(number: Any) -> str:
    value = float(number)
    return str(int(value)) if value.is_integer() else str(value)
