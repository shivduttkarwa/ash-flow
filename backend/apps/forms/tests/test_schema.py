"""Schema validation, conditional logic and answer validation."""

from __future__ import annotations

from django.test import SimpleTestCase

from apps.common.exceptions import FormValidationError
from apps.forms.conditions import evaluate_rule, visible_field_keys
from apps.forms.fields import REGISTRY, FieldType
from apps.forms.schema import blank_schema, schema_summary, validate_schema
from apps.forms.validation import clean_draft, validate_answers


def field(key: str, field_type: str = FieldType.TEXT, **extra) -> dict:
    return {"key": key, "type": field_type, "label": key.replace("_", " ").title(), **extra}


def schema(*fields, section_key: str = "main") -> dict:
    return {
        "sections": [
            {"key": section_key, "title": "Main", "description": "", "fields": list(fields)}
        ]
    }


class SchemaValidationTests(SimpleTestCase):
    def test_blank_schema_is_valid(self):
        self.assertEqual(validate_schema(blank_schema())["sections"][0]["key"], "section_1")

    def test_every_registered_field_type_can_be_defined(self):
        fields = []
        for index, field_type in enumerate(REGISTRY):
            spec = REGISTRY[field_type]
            definition = field(f"f_{index}", field_type)
            if spec.requires_options:
                definition["options"] = [{"value": "a", "label": "A"}]
            fields.append(definition)
        result = validate_schema(schema(*fields))
        self.assertEqual(len(result["sections"][0]["fields"]), len(REGISTRY))

    def test_a_form_needs_at_least_one_section(self):
        with self.assertRaises(FormValidationError):
            validate_schema({"sections": []})

    def test_duplicate_field_keys_are_rejected(self):
        with self.assertRaises(FormValidationError) as ctx:
            validate_schema(schema(field("weight"), field("weight")))
        self.assertIn("sections[0].fields[1].key", ctx.exception.fields)

    def test_invalid_field_key_is_rejected(self):
        with self.assertRaises(FormValidationError):
            validate_schema(schema(field("Weight In KG")))

    def test_unknown_field_type_is_rejected(self):
        with self.assertRaises(FormValidationError) as ctx:
            validate_schema(schema(field("x", "hologram")))
        self.assertIn("sections[0].fields[0].type", ctx.exception.fields)

    def test_choice_fields_require_options(self):
        with self.assertRaises(FormValidationError) as ctx:
            validate_schema(schema(field("choice", FieldType.RADIO)))
        self.assertIn("sections[0].fields[0].options", ctx.exception.fields)

    def test_duplicate_option_values_are_rejected(self):
        with self.assertRaises(FormValidationError):
            validate_schema(
                schema(
                    field(
                        "choice",
                        FieldType.SELECT,
                        options=[
                            {"value": "a", "label": "A"},
                            {"value": "a", "label": "Also A"},
                        ],
                    )
                )
            )

    def test_validation_keys_must_suit_the_field_type(self):
        with self.assertRaises(FormValidationError) as ctx:
            validate_schema(schema(field("note", FieldType.TEXTAREA, validation={"min": 3})))
        self.assertIn("sections[0].fields[0].validation.min", ctx.exception.fields)

    def test_invalid_regex_is_rejected(self):
        with self.assertRaises(FormValidationError):
            validate_schema(schema(field("code", validation={"pattern": "([unclosed"})))

    def test_condition_must_reference_an_earlier_field(self):
        definition = schema(
            field(
                "medication_name",
                visibility={
                    "match": "all",
                    "conditions": [
                        {"field": "taking_medication", "operator": "equals", "value": True}
                    ],
                },
            ),
            field("taking_medication", FieldType.YES_NO),
        )
        with self.assertRaises(FormValidationError) as ctx:
            validate_schema(definition)
        self.assertIn("sections[0].fields[0].visibility.conditions[0].field", ctx.exception.fields)

    def test_condition_operator_must_suit_the_source_field(self):
        definition = schema(
            field("taking_medication", FieldType.YES_NO),
            field(
                "medication_name",
                visibility={
                    "match": "all",
                    "conditions": [
                        {"field": "taking_medication", "operator": "contains", "value": "x"}
                    ],
                },
            ),
        )
        with self.assertRaises(FormValidationError) as ctx:
            validate_schema(definition)
        self.assertIn(
            "sections[0].fields[1].visibility.conditions[0].operator", ctx.exception.fields
        )

    def test_valid_condition_is_normalised(self):
        definition = validate_schema(
            schema(
                field("taking_medication", FieldType.YES_NO),
                field(
                    "medication_name",
                    visibility={
                        "conditions": [
                            {"field": "taking_medication", "operator": "equals", "value": True}
                        ]
                    },
                ),
            )
        )
        rule = definition["sections"][0]["fields"][1]["visibility"]
        self.assertEqual(rule["match"], "all")
        self.assertEqual(rule["conditions"][0]["field"], "taking_medication")

    def test_publishing_requires_at_least_one_question(self):
        definition = schema(field("heading", FieldType.HEADING, content="Hello"))
        validate_schema(definition)  # fine as a draft
        with self.assertRaises(FormValidationError):
            validate_schema(definition, require_fields=True)

    def test_summary_counts_questions_and_required(self):
        definition = validate_schema(
            schema(
                field("weight", FieldType.DECIMAL, required=True),
                field("note", FieldType.TEXTAREA),
                field("heading", FieldType.HEADING, content="Hi"),
            )
        )
        summary = schema_summary(definition)
        self.assertEqual(summary["fields"], 3)
        self.assertEqual(summary["questions"], 2)
        self.assertEqual(summary["required"], 1)


class ConditionTests(SimpleTestCase):
    def test_equals_handles_string_and_boolean_forms(self):
        rule = {"conditions": [{"field": "flag", "operator": "equals", "value": True}]}
        self.assertTrue(evaluate_rule(rule, {"flag": True}))
        self.assertTrue(evaluate_rule(rule, {"flag": "true"}))
        self.assertFalse(evaluate_rule(rule, {"flag": False}))

    def test_numeric_operators(self):
        rule = {"conditions": [{"field": "weight", "operator": "gt", "value": 80}]}
        self.assertTrue(evaluate_rule(rule, {"weight": 90}))
        self.assertFalse(evaluate_rule(rule, {"weight": 70}))

    def test_any_match(self):
        rule = {
            "match": "any",
            "conditions": [
                {"field": "a", "operator": "equals", "value": "x"},
                {"field": "b", "operator": "equals", "value": "y"},
            ],
        }
        self.assertTrue(evaluate_rule(rule, {"a": "x", "b": "z"}))
        self.assertFalse(evaluate_rule(rule, {"a": "z", "b": "z"}))

    def test_contains_on_a_multiselect(self):
        rule = {"conditions": [{"field": "symptoms", "operator": "contains", "value": "fatigue"}]}
        self.assertTrue(evaluate_rule(rule, {"symptoms": ["fatigue", "dizziness"]}))
        self.assertFalse(evaluate_rule(rule, {"symptoms": ["dizziness"]}))

    def test_chained_conditions_hide_grandchildren(self):
        definition = validate_schema(
            schema(
                field("a", FieldType.YES_NO),
                field(
                    "b",
                    FieldType.YES_NO,
                    visibility={
                        "conditions": [{"field": "a", "operator": "equals", "value": True}]
                    },
                ),
                field(
                    "c",
                    visibility={
                        "conditions": [{"field": "b", "operator": "equals", "value": True}]
                    },
                ),
            )
        )
        visible = visible_field_keys(definition, {"a": False, "b": True})
        self.assertIn("a", visible)
        self.assertNotIn("b", visible)
        self.assertNotIn("c", visible)


class AnswerValidationTests(SimpleTestCase):
    def setUp(self):
        self.definition = validate_schema(
            schema(
                field(
                    "weight", FieldType.DECIMAL, required=True, validation={"min": 20, "max": 300}
                ),
                field(
                    "blood_pressure",
                    validation={"pattern": r"^\d{2,3}/\d{2,3}$"},
                    required=True,
                ),
                field(
                    "feeling",
                    FieldType.RADIO,
                    required=True,
                    options=[
                        {"value": "good", "label": "Good"},
                        {"value": "poor", "label": "Poor"},
                    ],
                ),
                field("taking_medication", FieldType.YES_NO, required=True),
                field(
                    "medication_name",
                    required=True,
                    visibility={
                        "conditions": [
                            {"field": "taking_medication", "operator": "equals", "value": True}
                        ]
                    },
                ),
            )
        )

    def valid(self) -> dict:
        return {
            "weight": 72.5,
            "blood_pressure": "130/85",
            "feeling": "good",
            "taking_medication": True,
            "medication_name": "Perindopril",
        }

    def test_valid_answers_pass(self):
        result = validate_answers(self.definition, self.valid())
        self.assertTrue(result.is_valid, result.errors)
        self.assertEqual(result.cleaned["weight"], 72.5)

    def test_missing_required_field_is_reported(self):
        answers = self.valid()
        del answers["weight"]
        result = validate_answers(self.definition, answers)
        self.assertFalse(result.is_valid)
        self.assertIn("weight", result.errors)

    def test_hidden_conditional_field_is_not_required(self):
        answers = self.valid()
        answers["taking_medication"] = False
        answers.pop("medication_name")
        result = validate_answers(self.definition, answers)
        self.assertTrue(result.is_valid, result.errors)
        self.assertNotIn("medication_name", result.cleaned)

    def test_hidden_field_answers_are_discarded(self):
        answers = self.valid()
        answers["taking_medication"] = False
        answers["medication_name"] = "Smuggled value"
        result = validate_answers(self.definition, answers)
        self.assertTrue(result.is_valid, result.errors)
        self.assertNotIn("medication_name", result.cleaned)

    def test_visible_conditional_field_is_required(self):
        answers = self.valid()
        answers.pop("medication_name")
        result = validate_answers(self.definition, answers)
        self.assertFalse(result.is_valid)
        self.assertIn("medication_name", result.errors)

    def test_numeric_bounds_are_enforced(self):
        answers = self.valid()
        answers["weight"] = 900
        result = validate_answers(self.definition, answers)
        self.assertIn("weight", result.errors)

    def test_pattern_is_enforced(self):
        answers = self.valid()
        answers["blood_pressure"] = "high"
        result = validate_answers(self.definition, answers)
        self.assertIn("blood_pressure", result.errors)

    def test_choice_must_be_one_of_the_options(self):
        answers = self.valid()
        answers["feeling"] = "amazing"
        result = validate_answers(self.definition, answers)
        self.assertIn("feeling", result.errors)

    def test_unknown_keys_are_rejected(self):
        answers = self.valid()
        answers["injected"] = "value"
        result = validate_answers(self.definition, answers)
        self.assertIn("injected", result.errors)

    def test_non_numeric_value_for_a_number_is_rejected(self):
        answers = self.valid()
        answers["weight"] = "heavy"
        result = validate_answers(self.definition, answers)
        self.assertIn("weight", result.errors)

    def test_multiselect_bounds(self):
        definition = validate_schema(
            schema(
                field(
                    "symptoms",
                    FieldType.MULTISELECT,
                    options=[
                        {"value": "a", "label": "A"},
                        {"value": "b", "label": "B"},
                        {"value": "c", "label": "C"},
                    ],
                    validation={"min_selected": 2, "max_selected": 2},
                )
            )
        )
        self.assertIn("symptoms", validate_answers(definition, {"symptoms": ["a"]}).errors)
        self.assertIn(
            "symptoms", validate_answers(definition, {"symptoms": ["a", "b", "c"]}).errors
        )
        self.assertTrue(validate_answers(definition, {"symptoms": ["a", "b"]}).is_valid)

    def test_rating_bounds(self):
        definition = validate_schema(
            schema(field("score", FieldType.RATING, validation={"max_rating": 5}))
        )
        self.assertTrue(validate_answers(definition, {"score": 5}).is_valid)
        self.assertIn("score", validate_answers(definition, {"score": 9}).errors)

    def test_draft_cleaning_keeps_partial_values_and_drops_unknown_keys(self):
        draft = clean_draft(self.definition, {"weight": "7", "unknown": "x"})
        self.assertEqual(draft, {"weight": "7"})

    def test_draft_cleaning_caps_very_long_text(self):
        draft = clean_draft(self.definition, {"blood_pressure": "x" * 50000})
        self.assertLessEqual(len(draft["blood_pressure"]), 10000)
