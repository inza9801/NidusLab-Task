import json
import unittest
from pathlib import Path

from scripts.extract_formulas import (
    bbox_union,
    build_records,
    build_report_markdown,
    index_text_elements,
    make_worked_example,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class FormulaExtractionTests(unittest.TestCase):
    def test_index_includes_non_text_candidates_for_page_26_example(self) -> None:
        canonical = {
            "pages": [
                {
                    "elements": [],
                    "non_text_candidates": [
                        {
                            "element_id": "p0026-e0008",
                            "page_number": 26,
                            "text": "Worked Example: Why accuracy can mislead",
                            "bbox": [10, 20, 30, 40],
                        }
                    ],
                }
            ]
        }

        self.assertEqual(index_text_elements(canonical)["p0026-e0008"]["page_number"], 26)

    def test_worked_example_preserves_one_based_page_context_and_bbox(self) -> None:
        records = {
            "title": {
                "element_id": "title",
                "page_number": 26,
                "text": "Worked Example: Why accuracy can mislead",
                "bbox": [10, 20, 30, 25],
            },
            "body": {
                "element_id": "body",
                "page_number": 26,
                "text": "A source-backed example.",
                "bbox": [10, 30, 50, 40],
                "chapter": {"number": "5", "title": "Evaluation"},
                "section": {"number": "5.3", "title": "Performance"},
                "subsection": None,
            },
        }
        example = make_worked_example(
            {
                "element_id": "worked-example-test",
                "title_id": "title",
                "body_id": "body",
                "title": "Why accuracy can mislead",
                "values": [],
                "formula_ids": [],
            },
            records,
        )

        self.assertEqual(example["page_number"], 26)
        self.assertEqual(example["section"]["number"], "5.3")
        self.assertEqual(example["bbox"], [10, 20, 50, 40])
        self.assertEqual(example["formula_status"], "no_formula_printed_in_example")

    def test_bbox_union_preserves_full_split_formula_region(self) -> None:
        self.assertEqual(
            bbox_union(
                [
                    {"bbox": [10.123, 20.0, 40.0, 30.0]},
                    {"bbox": [35.0, 24.0, 60.456, 40.0]},
                ]
            ),
            [10.12, 20.0, 60.46, 40.0],
        )

    def test_report_lists_one_based_pages_for_all_examples(self) -> None:
        report = build_report_markdown(
            {
                "page_count": 48,
                "formula_count": 1,
                "worked_example_count": 1,
                "formula_elements": [
                    {
                        "formula_label": "2.2.1",
                        "formula_text": "P(hypothesis | evidence)",
                        "page_number": 11,
                        "section": {"number": "2.2", "title": "Probability"},
                        "worked_examples": [
                            {"title": "A medical test", "page_number": 11}
                        ],
                        "transcription_status": "visually_verified",
                    }
                ],
                "standalone_worked_examples": [],
                "limitations": [],
            }
        )

        self.assertIn("| 2.2.1 | 11 | 2.2 Probability |", report)
        self.assertIn("| A medical test | 11 | 2.2.1 |", report)

    def test_source_inventory_preserves_equations_metrics_and_page_26_example(self) -> None:
        canonical = json.loads(
            (PROJECT_ROOT / "storage" / "extracted" / "canonical_text.json").read_text(
                encoding="utf-8"
            )
        )
        tables = json.loads(
            (
                PROJECT_ROOT
                / "storage"
                / "extracted"
                / "tables"
                / "table_elements.json"
            ).read_text(encoding="utf-8")
        )

        data = build_records(canonical, tables)
        formulas = {item["formula_label"]: item for item in data["formula_elements"]}
        metrics = formulas["5.3.2"]
        page_26_example = metrics["worked_examples"][0]

        self.assertEqual(data["formula_count"], 5)
        self.assertEqual(data["worked_example_count"], 10)
        self.assertIn("[P(evidence | hypothesis) × P(hypothesis)]", formulas["2.2.1"]["formula_text"])
        self.assertEqual(formulas["2.2.1"]["page_number"], 11)
        self.assertEqual(formulas["2.2.1"]["transcription_status"], "visually_verified")
        self.assertEqual(
            [row[0] for row in metrics["source_table"]["rows"][1:]],
            ["Accuracy", "Precision", "Recall", "Specificity", "F1 score"],
        )
        self.assertIn(
            "harmonic mean of precision and recall",
            metrics["formula_text"],
        )
        self.assertEqual(page_26_example["page_number"], 26)
        self.assertEqual(page_26_example["section"]["number"], "5.3")
        self.assertIn("never flags anything", page_26_example["text"])


if __name__ == "__main__":
    unittest.main()
