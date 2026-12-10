import unittest

from scripts.extract_tables import make_table_element, normalize_grid


class TableExtractionTests(unittest.TestCase):
    def test_normalize_grid_preserves_columns_and_joins_wrapped_rows(self) -> None:
        rows = normalize_grid(
            [
                ["Method", "Description", "Use"],
                ["Gradient", "A method with exam-", "Training"],
                ["", "ples split across lines", ""],
                ["Mixture model", "expectation–", "Training"],
                ["", "maximisation", ""],
            ]
        )

        self.assertEqual(
            rows,
            [
                ["Method", "Description", "Use"],
                ["Gradient", "A method with examples split across lines", "Training"],
                ["Mixture model", "expectation–maximisation", "Training"],
            ],
        )
        self.assertEqual({len(row) for row in rows}, {3})

    def test_table_element_retains_one_based_page_and_section_context(self) -> None:
        table = make_table_element(
            label="5.3.1",
            caption="Table 5.3.1. The binary confusion matrix.",
            page_number=25,
            context={
                "chapter": {"number": "5", "title": "Classification"},
                "section": {"number": "5.3", "title": "Evaluation"},
                "subsection": None,
            },
            bbox=[120.0, 550.0, 390.0, 610.0],
            grid_bbox=[202.0, 570.0, 380.0, 607.0],
            rows=[
                ["", "Predicted", ""],
                ["Actual", "Positive", "Negative"],
                ["Positive", "True positive (TP)", "False negative (FN)"],
                ["Negative", "False positive (FP)", "True negative (TN)"],
            ],
            headers=["Actual", "Predicted: Positive", "Predicted: Negative"],
            header_row_indices=[0, 1],
            header_review_basis="Reviewed grouped column heading and row-axis label.",
            preview_path="previews/table_5.3.1_page_25.png",
        )

        self.assertEqual(table["page_number"], 25)
        self.assertEqual(table["section"]["number"], "5.3")
        self.assertEqual(table["header_row_indices"], [0, 1])
        self.assertEqual(len(table["rows"]), 4)
        self.assertIn("True negative (TN)", table["markdown"])


if __name__ == "__main__":
    unittest.main()
