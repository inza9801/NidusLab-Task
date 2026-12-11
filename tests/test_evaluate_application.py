import unittest

from scripts.evaluate_application import normalized_answer_pass, source_matches


class EvaluationTests(unittest.TestCase):
    def test_source_reference_matches_label_or_section(self):
        self.assertTrue(
            source_matches(
                "1.3",
                {"label": "p0006-e0006", "section": "1.3 Types of Learning"},
            )
        )
        self.assertTrue(
            source_matches(
                "5.3.2",
                {"label": "5.3.2", "section": "5.3 Classification Measures"},
            )
        )
        self.assertFalse(
            source_matches(
                "5.3.2",
                {"label": "5.3.1", "section": "5.3 Classification Measures"},
            )
        )

    def test_formula_answer_check_ignores_whitespace_in_expression(self):
        self.assertTrue(
            normalized_answer_pass(
                "Precision is TP / (TP + FP).",
                "TP/(TP+FP)",
            )
        )
        self.assertFalse(
            normalized_answer_pass(
                "Precision is TP / (TP + FN).",
                "TP/(TP+FP)",
            )
        )


if __name__ == "__main__":
    unittest.main()
