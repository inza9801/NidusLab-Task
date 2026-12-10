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
        self.chunks_document = {
            "page_count": 48,
            "chunks": [self.figure_chunk, self.table_chunk],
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
        }
        self.document_id = "book"
        self.candidates = [
            self.candidate(self.figure_chunk, rank=1),
            self.candidate(self.table_chunk, rank=2),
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


if __name__ == "__main__":
    unittest.main()
