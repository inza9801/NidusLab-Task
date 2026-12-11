import json
import unittest
from unittest.mock import patch

from ai_engine.answer_generation import (
    ABSTENTION_ANSWER,
    AnswerGenerationError,
    answer_question,
)


def canonical_elements():
    return {
        "formula-3.1.1": {
            "element_id": "formula-3.1.1",
            "formula_label": "3.1.1",
            "formula_text": "predicted value = intercept + weight × feature",
            "transcription_status": "visually_verified",
            "manual_review_required": False,
            "page_number": 15,
            "section": {"number": "3.1", "title": "The Linear Model"},
            "source_element_ids": ["p0015-e0007"],
            "variable_definitions": [
                {"symbol": "intercept", "definition": "The constant prediction."},
                {"symbol": "weight", "definition": "Change per feature unit."},
                {"symbol": "feature", "definition": "An input variable."},
            ],
            "conditions_assumptions": [
                {
                    "statement": (
                        "The displayed equation is the single-feature form; "
                        "multiple features extend it to a plane or hyperplane."
                    )
                }
            ],
            "worked_examples": [
                {
                    "element_id": "worked-example-reading-fitted-model",
                    "source_element_ids": ["p0016-e0011", "p0016-e0012"],
                    "values": [
                        {"label": "Intercept", "value": "40 thousand dollars"},
                        {"label": "Area weight", "value": "2.1 per square metre"},
                        {"label": "Age weight", "value": "−1.5 per year"},
                    ],
                }
            ],
        },
        "p0015-e0007": {
            "element_id": "p0015-e0007",
            "page_number": 15,
            "section": {"number": "3.1", "title": "The Linear Model"},
            "text": "The book's displayed linear-model formula.",
        },
        "p0016-e0011": {
            "element_id": "p0016-e0011",
            "page_number": 16,
            "section": {"number": "3.2", "title": "Fitting by Least Squares"},
            "text": "The fitted house-price example.",
        },
        "p0016-e0012": {
            "element_id": "p0016-e0012",
            "page_number": 16,
            "section": {"number": "3.2", "title": "Fitting by Least Squares"},
            "text": "The example's coefficients and units.",
        },
    }


def sufficient_assessment(records):
    selected_ids = list(records)
    type_by_id = {
        "formula-3.1.1": ("formula", "3.1.1"),
        "p0015-e0007": ("text", ""),
        "p0016-e0011": ("text", ""),
        "p0016-e0012": ("text", ""),
    }
    sources = []
    for element_id, record in records.items():
        section = record["section"]
        record_type, label = type_by_id[element_id]
        sources.append(
            {
                "element_id": element_id,
                "type": record_type,
                "section": section,
                "page_number": record["page_number"],
                "label": label,
            }
        )
    return {
        "sufficient": True,
        "supported_claims": [
            {
                "question_part": "What does the fitted model say?",
                "evidence_text": (
                    "The formula and worked example describe a fitted model "
                    "for house prices using area and age."
                ),
                "evidence_ids": selected_ids,
            }
        ],
        "missing_information": [],
        "selected_evidence_ids": selected_ids,
        "sources": sources,
    }


class FakeResponse:
    def __init__(self, value):
        self.value = value

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def read(self):
        return json.dumps(self.value).encode("utf-8")


class AnswerGenerationTests(unittest.TestCase):
    def setUp(self):
        self.records = canonical_elements()
        self.assessment = sufficient_assessment(self.records)

    def test_grounded_answer_maps_only_cited_ids_to_canonical_sources(self):
        response = {
            "message": {
                "content": json.dumps(
                    {
                        "answer": "The fitted model uses area and age.",
                        "source_ids": ["p0016-e0011"],
                    }
                )
            }
        }
        with patch(
            "ai_engine.answer_generation.urllib.request.urlopen",
            return_value=FakeResponse(response),
        ) as mocked:
            result = answer_question(
                "What does the book say about the fitted model?",
                self.assessment,
                self.records,
            )

        self.assertEqual(result["answer"], "The fitted model uses area and age.")
        self.assertEqual(
            result["sources"],
            [
                {
                    "section": "3.2 Fitting by Least Squares",
                    "page": 16,
                    "type": "text",
                    "label": "p0016-e0011",
                }
            ],
        )
        request = mocked.call_args.args[0]
        self.assertEqual(request.full_url, "http://localhost:11434/api/chat")
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload["model"], "qwen2.5:3b")
        self.assertEqual(payload["stream"], False)
        self.assertEqual([item["role"] for item in payload["messages"]], ["system", "user"])
        self.assertIn("Question:", payload["messages"][1]["content"])
        self.assertIn("allowed_source_ids:", payload["messages"][1]["content"])
        self.assertNotIn("history", payload["messages"][1]["content"].casefold())

    def test_insufficient_evidence_returns_exact_abstention_without_model_call(self):
        insufficient = {
            "sufficient": False,
            "supported_claims": [],
            "missing_information": ["The evidence does not support the question."],
            "selected_evidence_ids": [],
            "sources": [],
        }
        with patch(
            "ai_engine.answer_generation.urllib.request.urlopen",
            side_effect=AssertionError("The model must not be called."),
        ):
            result = answer_question(
                "What is quantum tunneling?",
                insufficient,
                self.records,
            )

        self.assertEqual(
            result,
            {"answer": ABSTENTION_ANSWER, "sources": []},
        )

    def test_malformed_model_json_is_rejected(self):
        response = {"message": {"content": "{not-json"}}
        with patch(
            "ai_engine.answer_generation.urllib.request.urlopen",
            return_value=FakeResponse(response),
        ):
            with self.assertRaisesRegex(AnswerGenerationError, "not valid JSON"):
                answer_question(
                    "What does the book say about the fitted model?",
                    self.assessment,
                    self.records,
                )

    def test_model_cannot_cite_an_id_outside_the_packet(self):
        response = {
            "message": {
                "content": json.dumps(
                    {"answer": "Unsupported claim.", "source_ids": ["outside-id"]}
                )
            }
        }
        with patch(
            "ai_engine.answer_generation.urllib.request.urlopen",
            return_value=FakeResponse(response),
        ):
            with self.assertRaisesRegex(AnswerGenerationError, "outside the validated"):
                answer_question(
                    "What does the book say about the fitted model?",
                    self.assessment,
                    self.records,
                )

    def test_unique_supplied_label_resolves_to_its_canonical_source(self):
        response = {
            "message": {
                "content": json.dumps(
                    {
                        "answer": "The displayed linear model is on page 15.",
                        "source_ids": ["3.1.1"],
                    }
                )
            }
        }
        with patch(
            "ai_engine.answer_generation.urllib.request.urlopen",
            return_value=FakeResponse(response),
        ):
            result = answer_question(
                "What does the book say about the fitted model?",
                self.assessment,
                self.records,
            )

        self.assertEqual(
            result["sources"],
            [
                {
                    "section": "3.1 The Linear Model",
                    "page": 15,
                    "type": "formula",
                    "label": "3.1.1",
                }
            ],
        )

    def test_calculation_is_deterministic_and_cites_formula_and_worked_example(self):
        with patch(
            "ai_engine.answer_generation.urllib.request.urlopen",
            side_effect=AssertionError("The calculator must not call the model."),
        ):
            result = answer_question(
                "House-price model: 70 m2, 5 years old. Price?",
                self.assessment,
                self.records,
            )

        self.assertIn("$179,500", result["answer"])
        self.assertEqual(
            [source["page"] for source in result["sources"]],
            [15, 15, 16, 16],
        )
        self.assertEqual(
            [source["type"] for source in result["sources"]],
            ["formula", "text", "text", "text"],
        )

    def test_unsupported_formula_calculation_abstains_instead_of_using_model(self):
        with patch(
            "ai_engine.answer_generation.urllib.request.urlopen",
            side_effect=AssertionError("Unsupported calculations must not reach the model."),
        ):
            result = answer_question(
                "Calculate sigmoid for z=2.",
                self.assessment,
                self.records,
            )

        self.assertEqual(result, {"answer": ABSTENTION_ANSWER, "sources": []})

    def test_calculation_definition_is_answered_from_evidence(self):
        response = {
            "message": {
                "content": json.dumps(
                    {
                        "answer": "Precision divides true positives by all predicted positives.",
                        "source_ids": ["formula-3.1.1"],
                    }
                )
            }
        }
        with patch(
            "ai_engine.answer_generation.urllib.request.urlopen",
            return_value=FakeResponse(response),
        ) as mocked:
            result = answer_question(
                "In Table 5.3.2, what does precision calculate?",
                self.assessment,
                self.records,
            )

        self.assertIn("Precision divides", result["answer"])
        mocked.assert_called_once()

if __name__ == "__main__":
    unittest.main()
