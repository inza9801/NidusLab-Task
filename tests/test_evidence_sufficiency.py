import unittest

from ai_engine.evidence_sufficiency import EvidenceSufficiencyValidator
from ai_engine.vector_index import chunk_metadata


class EvidenceSufficiencyTests(unittest.TestCase):
    def setUp(self):
        self.figure_chunk = {
            "element_id": "figure-7.1.1",
            "type": "figure",
            "label": "7.1.1",
            "section": {"number": "7.1", "title": "Decision Trees"},
            "page_number": 33,
            "content": (
                "Figure 7.1.1. Applicants with income above 40k continue to the "
                "debt ratio test. A ratio above 0.45 leads to Reject; otherwise Approve."
            ),
            "source_linkage": {
                "source_element_ids": ["figure-7.1.1", "p0033-e0018"],
                "source_table_ids": [],
            },
        }
        self.table_chunk = {
            "element_id": "table-5.3.1",
            "type": "table",
            "label": "5.3.1",
            "section": {"number": "5.3", "title": "Classification Metrics"},
            "page_number": 25,
            "content": (
                "Table 5.3.1. Confusion matrix. Positive prediction: "
                "true positive TP; false positive FP."
            ),
            "source_linkage": {
                "source_element_ids": ["table-5.3.1", "p0025-e0008"],
                "source_table_ids": [],
            },
        }
        self.formula_chunk = {
            "element_id": "formula-3.1.1",
            "type": "formula",
            "label": "3.1.1",
            "section": {"number": "3.1", "title": "The Linear Model"},
            "page_number": 15,
            "content": (
                "The linear model predicts a house price from area and age. "
                "The intercept is added to each feature multiplied by its weight. "
                "Area is measured in square metres and age in years."
            ),
            "source_linkage": {
                "source_element_ids": [
                    "p0015-e0007",
                    "p0016-e0011",
                    "p0016-e0012",
                ],
                "source_table_ids": [],
            },
        }
        self.chunks_document = {
            "page_count": 48,
            "chunks": [self.figure_chunk, self.table_chunk, self.formula_chunk],
        }
        self.formula_record = {
            "element_id": "formula-3.1.1",
            "formula_label": "3.1.1",
            "formula_text": "predicted value = intercept + weight × feature",
            "transcription_status": "visually_verified",
            "manual_review_required": False,
            "page_number": 15,
            "section": {"number": "3.1", "title": "The Linear Model"},
            "variable_definitions": [
                {"symbol": "intercept", "definition": "Constant prediction."},
                {"symbol": "weight", "definition": "Change per feature unit."},
                {"symbol": "feature", "definition": "Input variable."},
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
            "source_element_ids": ["p0015-e0007"],
        }
        self.canonical_elements = {
            "figure-7.1.1": {
                "element_id": "figure-7.1.1",
                "figure_label": "7.1.1",
                "page_number": 33,
                "section": {"number": "7.1", "title": "Decision Trees"},
                "caption": "A two-level decision tree for loan approval.",
            },
            "p0033-e0018": {
                "element_id": "p0033-e0018",
                "page_number": 33,
                "section": {"number": "7.1", "title": "Decision Trees"},
                "text": "Figure 7.1.1.",
            },
            "table-5.3.1": {
                "element_id": "table-5.3.1",
                "label": "5.3.1",
                "page_number": 25,
                "section": {"number": "5.3", "title": "Classification Metrics"},
                "caption": "Confusion matrix.",
            },
            "p0025-e0008": {
                "element_id": "p0025-e0008",
                "page_number": 25,
                "section": {"number": "5.3", "title": "Classification Metrics"},
                "text": "Table 5.3.1.",
            },
            "formula-3.1.1": self.formula_record,
            "p0015-e0007": {
                "element_id": "p0015-e0007",
                "page_number": 15,
                "section": {"number": "3.1", "title": "The Linear Model"},
                "text": "The displayed formula.",
            },
            "p0016-e0011": {
                "element_id": "p0016-e0011",
                "page_number": 16,
                "section": {"number": "3.2", "title": "Fitting by Least Squares"},
                "text": "The fitted house-price model.",
            },
            "p0016-e0012": {
                "element_id": "p0016-e0012",
                "page_number": 16,
                "section": {"number": "3.2", "title": "Fitting by Least Squares"},
                "text": "The worked numerical example.",
            },
        }
        self.document_id = "book"
        self.candidates = [
            self.candidate(self.figure_chunk, rank=1),
            self.candidate(self.table_chunk, rank=2),
            self.candidate(self.formula_chunk, rank=3),
        ]
        self.validator = EvidenceSufficiencyValidator(
            self.chunks_document,
            self.canonical_elements,
        )

    def candidate(self, chunk, rank):
        return {
            "rank": rank,
            "chunk_id": chunk["element_id"],
            "metadata": chunk_metadata(chunk, self.document_id),
        }

    def test_relevant_evidence_is_sufficient_and_has_valid_canonical_sources(self):
        result = self.validator.assess(
            "What does Figure 7.1.1 say about income above 40k and a debt ratio of 0.45?",
            self.candidates,
        )

        self.assertTrue(result["sufficient"])
        self.assertEqual(len(result["supported_claims"]), 1)
        self.assertIn("figure-7.1.1", result["selected_evidence_ids"])
        self.assertTrue(result["sources"])
        self.assertTrue(all(source["page_number"] > 0 for source in result["sources"]))
        self.assertTrue(all(source["section"] for source in result["sources"]))

    def test_irrelevant_candidates_do_not_satisfy_question(self):
        result = self.validator.assess(
            "How many moons orbit the exoplanet Kepler-452b?",
            self.candidates,
        )

        self.assertFalse(result["sufficient"])
        self.assertEqual(result["supported_claims"], [])
        self.assertEqual(result["selected_evidence_ids"], [])
        self.assertEqual(result["sources"], [])

    def test_multi_part_question_supports_only_independent_supported_part(self):
        result = self.validator.assess(
            "What does Figure 7.1.1 say? What is quantum tunneling?",
            self.candidates,
        )

        self.assertFalse(result["sufficient"])
        self.assertEqual(len(result["supported_claims"]), 1)
        self.assertIn("Figure 7.1.1", result["supported_claims"][0]["question_part"])
        self.assertTrue(result["selected_evidence_ids"])
        self.assertTrue(result["sources"])
        self.assertTrue(
            any("quantum" in detail for detail in result["missing_information"])
        )

    def test_out_of_book_question_abstains_with_empty_sources(self):
        result = self.validator.assess(
            "What is quantum tunneling?",
            self.candidates,
        )

        self.assertFalse(result["sufficient"])
        self.assertEqual(result["supported_claims"], [])
        self.assertEqual(result["selected_evidence_ids"], [])
        self.assertEqual(result["sources"], [])

    def test_figure_question_wording_does_not_override_matching_figure_evidence(self):
        figure = {
            "element_id": "figure-3.3.1",
            "type": "figure",
            "label": "3.3.1",
            "section": {"number": "3.3", "title": "Overfitting"},
            "page_number": 18,
            "content": (
                "Figure 3.3.1. Polynomial regression of increasing degree. "
                "Degree 1 underfits, degree 3 fits well, and degree 12 overfits."
            ),
            "source_linkage": {
                "source_element_ids": ["figure-3.3.1"],
                "source_table_ids": [],
            },
        }
        canonical = {
            "figure-3.3.1": {
                "element_id": "figure-3.3.1",
                "figure_label": "3.3.1",
                "page_number": 18,
                "section": {"number": "3.3", "title": "Overfitting"},
            }
        }
        validator = EvidenceSufficiencyValidator(
            {"page_count": 48, "chunks": [figure]},
            canonical,
        )

        result = validator.assess(
            "What does Figure 3.3.1 illustrate?",
            [self.candidate(figure, rank=1)],
        )

        self.assertTrue(result["sufficient"], result["missing_information"])
        self.assertIn("figure-3.3.1", result["selected_evidence_ids"])

    def test_table_question_framing_words_do_not_block_matching_grid(self):
        self.table_chunk["content"] = (
            "Table 5.3.1. Optimisation methods compared. Mini-batch gradient "
            "descent uses a small random group of examples."
        )
        result = self.validator.assess(
            "Which optimisation method is described as using a small random group in Table 5.3.1?",
            [self.candidate(self.table_chunk, rank=1)],
        )

        self.assertTrue(result["sufficient"], result["missing_information"])
        self.assertIn("table-5.3.1", result["selected_evidence_ids"])

    def test_table_formula_question_uses_named_table_evidence(self):
        table = {
            **self.table_chunk,
            "element_id": "table-5.3.2",
            "label": "5.3.2",
            "content": (
                "Table 5.3.2. Classification measures. Measure | Calculation. "
                "Precision | TP / (TP + FP)."
            ),
            "source_linkage": {
                "source_element_ids": ["table-5.3.2"],
                "source_table_ids": [],
            },
        }
        validator = EvidenceSufficiencyValidator(
            {"page_count": 48, "chunks": [table]},
            {
                "table-5.3.2": {
                    "element_id": "table-5.3.2",
                    "label": "5.3.2",
                    "page_number": 26,
                    "section": {
                        "number": "5.3",
                        "title": "Classification Metrics",
                    },
                }
            },
        )

        result = validator.assess(
            "What formula does Table 5.3.2 give for precision?",
            [self.candidate(table, rank=1)],
        )

        self.assertTrue(result["sufficient"], result["missing_information"])
        self.assertIn("table-5.3.2", result["selected_evidence_ids"])

    def test_house_price_calculation_ignores_action_verb_as_evidence(self):
        result = self.validator.assess(
            "Calculate the house price for a 70 m2 house aged 5 years.",
            [self.candidate(self.formula_chunk, rank=1)],
        )

        self.assertTrue(result["sufficient"], result["missing_information"])
        self.assertIn("formula-3.1.1", result["selected_evidence_ids"])

    def test_selected_canonical_source_with_invalid_page_is_rejected(self):
        self.canonical_elements["figure-7.1.1"]["page_number"] = 0

        with self.assertRaisesRegex(ValueError, "invalid page metadata"):
            self.validator.assess(
                "What does Figure 7.1.1 say?",
                self.candidates,
            )

    def test_conditions_and_both_comparison_sides_are_checked(self):
        condition_result = self.validator.assess(
            "If the debt ratio is 0.45, what does Figure 7.1.1 say?",
            self.candidates,
        )
        comparison_result = self.validator.assess(
            "Compare true positive and false positive in Table 5.3.1.",
            self.candidates,
        )
        incomplete_comparison = self.validator.assess(
            "Compare true positive and quantum tunneling.",
            self.candidates,
        )

        self.assertTrue(condition_result["sufficient"])
        self.assertTrue(comparison_result["sufficient"])
        self.assertFalse(incomplete_comparison["sufficient"])
        self.assertTrue(
            any(
                "Comparison side" in detail
                for detail in incomplete_comparison["missing_information"]
            )
        )

    def test_house_price_inputs_select_formula_without_requiring_input_numbers_in_book(self):
        result = self.validator.assess(
            "House-price model: 71 m2, 6 years old. Price?",
            [self.candidate(self.formula_chunk, rank=1)],
        )

        self.assertTrue(result["sufficient"])
        self.assertIn("formula-3.1.1", result["selected_evidence_ids"])
        self.assertIn("p0016-e0011", result["selected_evidence_ids"])
        self.assertEqual(result["missing_information"], [])

    def test_house_price_question_without_retrieved_formula_is_insufficient(self):
        result = self.validator.assess(
            "House price for area 71 m2 and age 6 years?",
            self.candidates[:2],
        )

        self.assertFalse(result["sufficient"])
        self.assertFalse(result["selected_evidence_ids"])
        self.assertTrue(
            any(
                "house-price formula" in detail
                for detail in result["missing_information"]
            )
        )


if __name__ == "__main__":
    unittest.main()
