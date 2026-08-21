"""Field type registry — the extension point of the form engine.

A field type is described by one `FieldSpec`. Adding a new type (signature, calculated,
scale, ...) means appending one registry entry: the schema validator, the answer
validator, the conditional-logic operators and the OpenAPI description all read from here,
and no other module needs to change.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from typing import Any

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?[0-9 ()\-]{6,32}$")


class FieldType:
    TEXT = "text"
    TEXTAREA = "textarea"
    NUMBER = "number"
    DECIMAL = "decimal"
    DATE = "date"
    TIME = "time"
    DATETIME = "datetime"
    EMAIL = "email"
    PHONE = "phone"
    YES_NO = "yes_no"
    RADIO = "radio"
    CHECKBOX = "checkbox"
    SELECT = "select"
    MULTISELECT = "multiselect"
    FILE = "file"
    RATING = "rating"
    HEADING = "heading"
    DESCRIPTION = "description"


class AnswerError(ValueError):
    """Raised by a coercer when a submitted answer cannot be accepted."""


TEXT_OPERATORS = ("equals", "not_equals", "contains", "is_empty", "is_not_empty", "in", "not_in")
NUMERIC_OPERATORS = (
    "equals",
    "not_equals",
    "gt",
    "gte",
    "lt",
    "lte",
    "is_empty",
    "is_not_empty",
)
CHOICE_OPERATORS = ("equals", "not_equals", "in", "not_in", "is_empty", "is_not_empty")
BOOLEAN_OPERATORS = ("equals", "not_equals", "is_empty", "is_not_empty")
DATE_OPERATORS = (
    "equals",
    "not_equals",
    "before",
    "after",
    "is_empty",
    "is_not_empty",
)
MULTI_OPERATORS = ("contains", "not_contains", "is_empty", "is_not_empty")


@dataclass(frozen=True)
class FieldSpec:
    """Everything the engine needs to know about one field type."""

    type: str
    label: str
    captures_value: bool = True
    requires_options: bool = False
    allows_options: bool = False
    multi_value: bool = False
    allowed_validation_keys: tuple[str, ...] = ()
    condition_operators: tuple[str, ...] = dataclass_field(default=TEXT_OPERATORS)
    coerce: Callable[[Any], Any] | None = None
    empty_values: tuple[Any, ...] = (None, "", [], {})

    def is_empty(self, value: Any) -> bool:
        if value is None:
            return True
        if isinstance(value, str):
            return value.strip() == ""
        if isinstance(value, (list, dict)):
            return len(value) == 0
        return False


# ---------------------------------------------------------------------------------------
# Coercers. Each returns the canonical JSON-serialisable representation of an answer.
# ---------------------------------------------------------------------------------------


def coerce_text(value: Any) -> str:
    if isinstance(value, (int, float, Decimal)):
        return str(value)
    if not isinstance(value, str):
        raise AnswerError("Enter text.")
    return value.strip()


def coerce_integer(value: Any) -> int:
    if isinstance(value, bool):
        raise AnswerError("Enter a number.")
    if isinstance(value, int):
        return value
    try:
        parsed = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise AnswerError("Enter a whole number.") from exc
    if parsed != parsed.to_integral_value():
        raise AnswerError("Enter a whole number.")
    return int(parsed)


def coerce_decimal(value: Any) -> float:
    if isinstance(value, bool):
        raise AnswerError("Enter a number.")
    try:
        parsed = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise AnswerError("Enter a number.") from exc
    if not parsed.is_finite():
        raise AnswerError("Enter a number.")
    return float(parsed)


def coerce_boolean(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "yes", "1"}:
            return True
        if lowered in {"false", "no", "0"}:
            return False
    if value in (0, 1):
        return bool(value)
    raise AnswerError("Choose Yes or No.")


def coerce_date(value: Any) -> str:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value.isoformat()
    try:
        return date.fromisoformat(str(value).strip()[:10]).isoformat()
    except ValueError as exc:
        raise AnswerError("Enter a valid date.") from exc


def coerce_time(value: Any) -> str:
    raw = str(value).strip()
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(raw, fmt).time().strftime("%H:%M")
        except ValueError:
            continue
    if isinstance(value, time):
        return value.strftime("%H:%M")
    raise AnswerError("Enter a valid time.")


def coerce_datetime(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    raw = str(value).strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(raw).isoformat()
    except ValueError as exc:
        raise AnswerError("Enter a valid date and time.") from exc


def coerce_email(value: Any) -> str:
    text = coerce_text(value).lower()
    if not EMAIL_RE.match(text):
        raise AnswerError("Enter a valid email address.")
    return text


def coerce_phone(value: Any) -> str:
    text = coerce_text(value)
    if not PHONE_RE.match(text):
        raise AnswerError("Enter a valid phone number.")
    return text


def coerce_choice(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if not isinstance(value, (str, int, float)):
        raise AnswerError("Choose one of the available options.")
    return str(value).strip()


def coerce_multi(value: Any) -> list[str]:
    if isinstance(value, (str, int, float)):
        value = [value]
    if not isinstance(value, list):
        raise AnswerError("Choose one or more options.")
    cleaned: list[str] = []
    for item in value:
        item = coerce_choice(item)
        if item and item not in cleaned:
            cleaned.append(item)
    return cleaned


def coerce_files(value: Any) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        raise AnswerError("Upload a file.")
    cleaned: list[str] = []
    for item in value:
        if isinstance(item, dict) and "id" in item:
            item = item["id"]
        if not isinstance(item, str) or not item.strip():
            raise AnswerError("Upload a file.")
        if item not in cleaned:
            cleaned.append(item.strip())
    return cleaned


def coerce_rating(value: Any) -> int:
    parsed = coerce_integer(value)
    if parsed < 0:
        raise AnswerError("Choose a rating.")
    return parsed


REGISTRY: dict[str, FieldSpec] = {
    FieldType.TEXT: FieldSpec(
        type=FieldType.TEXT,
        label="Short text",
        allowed_validation_keys=("min_length", "max_length", "pattern"),
        condition_operators=TEXT_OPERATORS,
        coerce=coerce_text,
    ),
    FieldType.TEXTAREA: FieldSpec(
        type=FieldType.TEXTAREA,
        label="Long text",
        allowed_validation_keys=("min_length", "max_length"),
        condition_operators=TEXT_OPERATORS,
        coerce=coerce_text,
    ),
    FieldType.NUMBER: FieldSpec(
        type=FieldType.NUMBER,
        label="Whole number",
        allowed_validation_keys=("min", "max"),
        condition_operators=NUMERIC_OPERATORS,
        coerce=coerce_integer,
    ),
    FieldType.DECIMAL: FieldSpec(
        type=FieldType.DECIMAL,
        label="Decimal number",
        allowed_validation_keys=("min", "max", "decimal_places"),
        condition_operators=NUMERIC_OPERATORS,
        coerce=coerce_decimal,
    ),
    FieldType.DATE: FieldSpec(
        type=FieldType.DATE,
        label="Date",
        allowed_validation_keys=("min_date", "max_date"),
        condition_operators=DATE_OPERATORS,
        coerce=coerce_date,
    ),
    FieldType.TIME: FieldSpec(
        type=FieldType.TIME,
        label="Time",
        condition_operators=DATE_OPERATORS,
        coerce=coerce_time,
    ),
    FieldType.DATETIME: FieldSpec(
        type=FieldType.DATETIME,
        label="Date and time",
        allowed_validation_keys=("min_date", "max_date"),
        condition_operators=DATE_OPERATORS,
        coerce=coerce_datetime,
    ),
    FieldType.EMAIL: FieldSpec(
        type=FieldType.EMAIL,
        label="Email address",
        allowed_validation_keys=("max_length",),
        condition_operators=TEXT_OPERATORS,
        coerce=coerce_email,
    ),
    FieldType.PHONE: FieldSpec(
        type=FieldType.PHONE,
        label="Phone number",
        allowed_validation_keys=("max_length",),
        condition_operators=TEXT_OPERATORS,
        coerce=coerce_phone,
    ),
    FieldType.YES_NO: FieldSpec(
        type=FieldType.YES_NO,
        label="Yes / No",
        condition_operators=BOOLEAN_OPERATORS,
        coerce=coerce_boolean,
    ),
    FieldType.CHECKBOX: FieldSpec(
        type=FieldType.CHECKBOX,
        label="Single checkbox",
        condition_operators=BOOLEAN_OPERATORS,
        coerce=coerce_boolean,
    ),
    FieldType.RADIO: FieldSpec(
        type=FieldType.RADIO,
        label="Single choice",
        requires_options=True,
        allows_options=True,
        condition_operators=CHOICE_OPERATORS,
        coerce=coerce_choice,
    ),
    FieldType.SELECT: FieldSpec(
        type=FieldType.SELECT,
        label="Dropdown",
        requires_options=True,
        allows_options=True,
        condition_operators=CHOICE_OPERATORS,
        coerce=coerce_choice,
    ),
    FieldType.MULTISELECT: FieldSpec(
        type=FieldType.MULTISELECT,
        label="Multiple choice",
        requires_options=True,
        allows_options=True,
        multi_value=True,
        allowed_validation_keys=("min_selected", "max_selected"),
        condition_operators=MULTI_OPERATORS,
        coerce=coerce_multi,
    ),
    FieldType.FILE: FieldSpec(
        type=FieldType.FILE,
        label="File upload",
        multi_value=True,
        allowed_validation_keys=("max_files", "max_file_size_mb", "allowed_file_types"),
        condition_operators=MULTI_OPERATORS,
        coerce=coerce_files,
    ),
    FieldType.RATING: FieldSpec(
        type=FieldType.RATING,
        label="Rating",
        allowed_validation_keys=("max_rating",),
        condition_operators=NUMERIC_OPERATORS,
        coerce=coerce_rating,
    ),
    FieldType.HEADING: FieldSpec(
        type=FieldType.HEADING,
        label="Section heading",
        captures_value=False,
        condition_operators=(),
    ),
    FieldType.DESCRIPTION: FieldSpec(
        type=FieldType.DESCRIPTION,
        label="Information text",
        captures_value=False,
        condition_operators=(),
    ),
}

FIELD_TYPES = tuple(REGISTRY)
VALUE_FIELD_TYPES = tuple(key for key, spec in REGISTRY.items() if spec.captures_value)


def get_spec(field_type: str) -> FieldSpec:
    try:
        return REGISTRY[field_type]
    except KeyError as exc:
        raise AnswerError(f"Unknown field type: {field_type}") from exc


def describe_registry() -> list[dict[str, Any]]:
    """Machine readable palette used by the form builder UI."""
    return [
        {
            "type": spec.type,
            "label": spec.label,
            "captures_value": spec.captures_value,
            "requires_options": spec.requires_options,
            "multi_value": spec.multi_value,
            "validation_keys": list(spec.allowed_validation_keys),
            "condition_operators": list(spec.condition_operators),
        }
        for spec in REGISTRY.values()
    ]
