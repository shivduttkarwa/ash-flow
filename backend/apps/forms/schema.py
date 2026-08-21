"""Form schema validation and normalisation.

The schema is the contract between the builder, the renderer and the answer validator.
It is validated here on every draft save, so a malformed definition can never reach a
published version.
"""

from __future__ import annotations

import re
from typing import Any

from apps.common.exceptions import FormValidationError
from apps.forms.conditions import MATCH_ALL, MATCH_ANY, OPERATORS_WITHOUT_VALUE
from apps.forms.fields import REGISTRY, FieldType, get_spec

KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,48}$")
MAX_SECTIONS = 50
MAX_FIELDS_PER_SECTION = 100
MAX_OPTIONS = 200
MAX_LABEL = 300
MAX_TEXT = 2000

EMPTY_SCHEMA: dict[str, Any] = {"sections": []}


class SchemaErrors(dict):
    """Path -> list of messages."""

    def add(self, path: str, message: str) -> None:
        self.setdefault(path, []).append(message)


def blank_schema() -> dict[str, Any]:
    return {
        "sections": [{"key": "section_1", "title": "Section 1", "description": "", "fields": []}]
    }


def validate_schema(schema: Any, *, require_fields: bool = False) -> dict[str, Any]:
    """Validate and normalise a schema, or raise FormValidationError.

    `require_fields` is used at publish time: a published version must actually collect
    at least one answer.
    """
    errors = SchemaErrors()

    if not isinstance(schema, dict):
        raise FormValidationError(
            "The form definition is invalid.", fields={"schema": ["Expected an object."]}
        )

    sections = schema.get("sections")
    if not isinstance(sections, list) or not sections:
        raise FormValidationError(
            "Add at least one section to the form.",
            fields={"sections": ["At least one section is required."]},
        )
    if len(sections) > MAX_SECTIONS:
        raise FormValidationError(
            f"A form may not have more than {MAX_SECTIONS} sections.",
            fields={"sections": [f"Maximum {MAX_SECTIONS} sections."]},
        )

    normalised_sections: list[dict[str, Any]] = []
    seen_section_keys: set[str] = set()
    seen_field_keys: set[str] = set()
    field_types: dict[str, str] = {}
    ordered_keys: list[str] = []
    value_field_count = 0

    for section_index, raw_section in enumerate(sections):
        path = f"sections[{section_index}]"
        keys_before_section = set(ordered_keys)
        if not isinstance(raw_section, dict):
            errors.add(path, "Expected an object.")
            continue

        key = str(raw_section.get("key", "") or "").strip()
        if not KEY_RE.match(key):
            errors.add(f"{path}.key", "Use lowercase letters, numbers and underscores.")
        elif key in seen_section_keys:
            errors.add(f"{path}.key", "Section keys must be unique.")
        seen_section_keys.add(key)

        title = str(raw_section.get("title", "") or "").strip()
        if not title:
            errors.add(f"{path}.title", "A section title is required.")
        if len(title) > MAX_LABEL:
            errors.add(f"{path}.title", f"Maximum {MAX_LABEL} characters.")

        raw_fields = raw_section.get("fields")
        if not isinstance(raw_fields, list):
            errors.add(f"{path}.fields", "Expected a list of fields.")
            raw_fields = []
        if len(raw_fields) > MAX_FIELDS_PER_SECTION:
            errors.add(f"{path}.fields", f"Maximum {MAX_FIELDS_PER_SECTION} fields per section.")

        normalised_fields: list[dict[str, Any]] = []
        for field_index, raw_field in enumerate(raw_fields):
            field_path = f"{path}.fields[{field_index}]"
            normalised = _validate_field(
                raw_field,
                field_path,
                errors,
                seen_field_keys=seen_field_keys,
                field_types=field_types,
                ordered_keys=ordered_keys,
            )
            if normalised is None:
                continue
            normalised_fields.append(normalised)
            if REGISTRY[normalised["type"]].captures_value:
                value_field_count += 1

        normalised_sections.append(
            {
                "key": key,
                "title": title,
                "description": str(raw_section.get("description", "") or "")[:MAX_TEXT],
                "visibility": _validate_visibility(
                    raw_section.get("visibility"),
                    f"{path}.visibility",
                    errors,
                    field_types=field_types,
                    available=keys_before_section,
                ),
                "fields": normalised_fields,
            }
        )

    if require_fields and value_field_count == 0:
        errors.add("sections", "Add at least one question before publishing.")

    if errors:
        raise FormValidationError("Please correct the form definition.", fields=dict(errors))

    return {"sections": normalised_sections}


def _validate_field(
    raw: Any,
    path: str,
    errors: SchemaErrors,
    *,
    seen_field_keys: set[str],
    field_types: dict[str, str],
    ordered_keys: list[str],
) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        errors.add(path, "Expected an object.")
        return None

    key = str(raw.get("key", "") or "").strip()
    if not KEY_RE.match(key):
        errors.add(f"{path}.key", "Use lowercase letters, numbers and underscores.")
        return None
    if key in seen_field_keys:
        errors.add(f"{path}.key", "Field keys must be unique across the whole form.")
        return None

    field_type = str(raw.get("type", "") or "").strip()
    if field_type not in REGISTRY:
        errors.add(f"{path}.type", f"Unknown field type '{field_type}'.")
        return None
    spec = get_spec(field_type)

    label = str(raw.get("label", "") or "").strip()
    if not label:
        errors.add(f"{path}.label", "A label is required.")
    if len(label) > MAX_LABEL:
        errors.add(f"{path}.label", f"Maximum {MAX_LABEL} characters.")

    options = _validate_options(raw.get("options"), path, errors, spec=spec)
    validation = _validate_validation(
        raw.get("validation"), path, errors, spec=spec, options=options
    )
    visibility = _validate_visibility(
        raw.get("visibility"),
        f"{path}.visibility",
        errors,
        field_types=field_types,
        available=set(ordered_keys),
    )

    seen_field_keys.add(key)
    field_types[key] = field_type
    ordered_keys.append(key)

    normalised: dict[str, Any] = {
        "key": key,
        "type": field_type,
        "label": label,
        "help_text": str(raw.get("help_text", "") or "")[:MAX_TEXT],
        "placeholder": str(raw.get("placeholder", "") or "")[:MAX_LABEL],
        "unit": str(raw.get("unit", "") or "")[:24],
        "required": bool(raw.get("required", False)) if spec.captures_value else False,
        "options": options,
        "validation": validation,
        "visibility": visibility,
    }

    if field_type in {FieldType.HEADING, FieldType.DESCRIPTION}:
        normalised["content"] = str(raw.get("content", "") or "")[:MAX_TEXT]
    if field_type == FieldType.TEXTAREA:
        rows = raw.get("rows", 4)
        normalised["rows"] = rows if isinstance(rows, int) and 2 <= rows <= 20 else 4

    default = raw.get("default", None)
    if spec.captures_value and default not in (None, "", []):
        try:
            normalised["default"] = spec.coerce(default) if spec.coerce else default
        except Exception:  # noqa: BLE001 - a bad default is a schema error, not a crash
            errors.add(f"{path}.default", "The default value is not valid for this field type.")
    else:
        normalised["default"] = None

    return normalised


def _validate_options(raw: Any, path: str, errors: SchemaErrors, *, spec) -> list[dict[str, str]]:
    if not spec.allows_options:
        return []
    if raw in (None, []):
        if spec.requires_options:
            errors.add(f"{path}.options", "Add at least one option.")
        return []
    if not isinstance(raw, list):
        errors.add(f"{path}.options", "Expected a list of options.")
        return []
    if len(raw) > MAX_OPTIONS:
        errors.add(f"{path}.options", f"Maximum {MAX_OPTIONS} options.")
        return []

    seen: set[str] = set()
    options: list[dict[str, str]] = []
    for index, item in enumerate(raw):
        if isinstance(item, str):
            item = {"value": item, "label": item}
        if not isinstance(item, dict):
            errors.add(f"{path}.options[{index}]", "Expected an option object.")
            continue
        value = str(item.get("value", "") or "").strip()
        label = str(item.get("label", "") or value).strip()
        if not value:
            errors.add(f"{path}.options[{index}].value", "An option value is required.")
            continue
        if value in seen:
            errors.add(f"{path}.options[{index}].value", "Option values must be unique.")
            continue
        seen.add(value)
        options.append({"value": value[:120], "label": (label or value)[:MAX_LABEL]})

    if spec.requires_options and not options:
        errors.add(f"{path}.options", "Add at least one option.")
    return options


NUMERIC_KEYS = {
    "min",
    "max",
    "min_length",
    "max_length",
    "max_files",
    "max_file_size_mb",
    "max_rating",
    "min_selected",
    "max_selected",
    "decimal_places",
}


def _validate_validation(
    raw: Any, path: str, errors: SchemaErrors, *, spec, options: list[dict[str, str]]
) -> dict[str, Any]:
    if raw in (None, {}):
        return _defaults_for(spec)
    if not isinstance(raw, dict):
        errors.add(f"{path}.validation", "Expected an object.")
        return _defaults_for(spec)

    cleaned: dict[str, Any] = {}
    for key, value in raw.items():
        if value in (None, ""):
            continue
        if key not in spec.allowed_validation_keys:
            errors.add(f"{path}.validation.{key}", f"Not supported for {spec.type} fields.")
            continue
        if key in NUMERIC_KEYS:
            try:
                number = float(value)
            except (TypeError, ValueError):
                errors.add(f"{path}.validation.{key}", "Expected a number.")
                continue
            if number < 0 and key not in {"min", "max"}:
                errors.add(f"{path}.validation.{key}", "Must not be negative.")
                continue
            cleaned[key] = int(number) if key != "min" and key != "max" else number
        elif key == "pattern":
            try:
                re.compile(str(value))
            except re.error:
                errors.add(f"{path}.validation.pattern", "Not a valid regular expression.")
                continue
            cleaned[key] = str(value)[:200]
        elif key == "allowed_file_types":
            if not isinstance(value, list):
                errors.add(f"{path}.validation.allowed_file_types", "Expected a list.")
                continue
            cleaned[key] = [str(item)[:80] for item in value][:20]
        elif key in {"min_date", "max_date"}:
            cleaned[key] = str(value)[:40]
        else:
            cleaned[key] = value

    if "min" in cleaned and "max" in cleaned and cleaned["min"] > cleaned["max"]:
        errors.add(f"{path}.validation.min", "Minimum cannot be greater than maximum.")
    if (
        "min_length" in cleaned
        and "max_length" in cleaned
        and cleaned["min_length"] > cleaned["max_length"]
    ):
        errors.add(f"{path}.validation.min_length", "Minimum cannot be greater than maximum.")
    if "max_selected" in cleaned and options and cleaned["max_selected"] > len(options):
        cleaned["max_selected"] = len(options)

    return {**_defaults_for(spec), **cleaned}


def _defaults_for(spec) -> dict[str, Any]:
    defaults: dict[str, Any] = {}
    if "max_files" in spec.allowed_validation_keys:
        defaults["max_files"] = 3
    if "max_file_size_mb" in spec.allowed_validation_keys:
        defaults["max_file_size_mb"] = 10
    if "max_rating" in spec.allowed_validation_keys:
        defaults["max_rating"] = 5
    return defaults


def _validate_visibility(
    raw: Any,
    path: str,
    errors: SchemaErrors,
    *,
    field_types: dict[str, str],
    available: set[str],
) -> dict[str, Any] | None:
    if raw in (None, {}):
        return None
    if not isinstance(raw, dict):
        errors.add(path, "Expected an object.")
        return None

    conditions = raw.get("conditions")
    if not isinstance(conditions, list) or not conditions:
        return None

    match = str(raw.get("match", MATCH_ALL)).lower()
    if match not in {MATCH_ALL, MATCH_ANY}:
        errors.add(f"{path}.match", "Use 'all' or 'any'.")
        match = MATCH_ALL

    cleaned: list[dict[str, Any]] = []
    for index, condition in enumerate(conditions):
        condition_path = f"{path}.conditions[{index}]"
        if not isinstance(condition, dict):
            errors.add(condition_path, "Expected an object.")
            continue
        source = str(condition.get("field", "") or "").strip()
        if source not in available:
            errors.add(
                f"{condition_path}.field",
                "Conditions may only reference a question that appears earlier in the form.",
            )
            continue
        operator = str(condition.get("operator", "") or "").strip()
        source_spec = get_spec(field_types[source])
        if operator not in source_spec.condition_operators:
            errors.add(
                f"{condition_path}.operator",
                f"'{operator}' cannot be used with a {source_spec.type} question.",
            )
            continue
        entry: dict[str, Any] = {"field": source, "operator": operator}
        if operator not in OPERATORS_WITHOUT_VALUE:
            if "value" not in condition:
                errors.add(f"{condition_path}.value", "A comparison value is required.")
                continue
            entry["value"] = condition["value"]
        cleaned.append(entry)

    if not cleaned:
        return None
    return {"match": match, "conditions": cleaned}


def iter_fields(schema: dict[str, Any]):
    for section in schema.get("sections", []):
        for field in section.get("fields", []):
            yield section, field


def field_map(schema: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {field["key"]: field for _, field in iter_fields(schema)}


def schema_summary(schema: dict[str, Any]) -> dict[str, int]:
    sections = schema.get("sections", [])
    fields = [field for _, field in iter_fields(schema)]
    return {
        "sections": len(sections),
        "fields": len(fields),
        "questions": len([f for f in fields if REGISTRY[f["type"]].captures_value]),
        "required": len([f for f in fields if f.get("required")]),
    }
