import unittest
from decimal import Decimal

from ai_engine.calculations import (
    CalculationInputError,
    UnsupportedCalculationError,
    calculate_house_price,
    format_house_price_answer,
    is_calculation_request,
)


def formula_record():
    return {
        "element_id": "formula-3.1.1",
        "formula_label": "3.1.1",
        "formula_text": "predicted value = intercept + weight × feature",
        "transcription_status": "visually_verified",
        "manual_review_required": False,
        "source_element_ids": ["p0015-e0007"],
        "variable_definitions": [
            {"symbol": "predicted value", "definition": "The continuous target."},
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
    }


class CalculationTests(unittest.TestCase):
    def test_formula_explanation_is_not_confused_with_arithmetic(self):
        self.assertFalse(
            is_calculation_request(
                "What formula does Table 5.3.2 give for precision?"
            )
        )
        self.assertFalse(is_calculation_request("What does precision calculate?"))
        self.assertTrue(is_calculation_request("Calculate sigmoid for z=2."))

    def test_house_price_uses_book_coefficients_and_explicit_units(self):
        result = calculate_house_price(
            "House-price model: 70 m2, 5 years old. Price?",
            formula_record(),
        )

        self.assertEqual(result.value_in_thousands, Decimal("179.5"))
        self.assertEqual(result.value_in_dollars, Decimal("179500"))
        self.assertEqual(
            result.source_ids,
            (
                "formula-3.1.1",
                "p0015-e0007",
                "p0016-e0011",
                "p0016-e0012",
            ),
        )
        answer = format_house_price_answer(result)
        self.assertIn("Formula:", answer)
        self.assertIn("Substitution: 40 + (2.1 × 70) − (1.5 × 5) = 179.5", answer)
        self.assertIn("Result: $179,500", answer)

    def test_missing_age_is_reported_instead_of_guessing(self):
        with self.assertRaisesRegex(CalculationInputError, "house age in years"):
            calculate_house_price(
                "Calculate house price for 70 m2.",
                formula_record(),
            )

    def test_non_metric_area_is_not_silently_converted(self):
        with self.assertRaisesRegex(CalculationInputError, "area in square metres"):
            calculate_house_price(
                "Calculate house price for 2300 square feet and age 5 years.",
                formula_record(),
            )

    def test_unreviewed_formula_record_is_rejected(self):
        record = formula_record()
        record["manual_review_required"] = True

        with self.assertRaises(UnsupportedCalculationError):
            calculate_house_price(
                "House-price model: 70 m2, 5 years old. Price?",
                record,
            )


if __name__ == "__main__":
    unittest.main()
