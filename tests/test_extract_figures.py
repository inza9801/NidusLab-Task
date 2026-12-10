import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pymupdf

from scripts.extract_figures import (
    build_report_from_figure_document,
    build_report_markdown,
    compare_text_to_description,
    find_figure_region,
    get_caption_context,
    make_figure_element,
    needs_ocr,
    omit_numeric_only_edges,
    parse_description,
    process_figures,
)


class FigureExtractionTests(unittest.TestCase):
    def test_caption_linked_region_selects_nearby_vector_cluster(self) -> None:
        document = pymupdf.open()
        page = document.new_page(width=400, height=500)
        page.draw_rect(pymupdf.Rect(100, 100, 300, 200))
        page.draw_rect(pymupdf.Rect(150, 205, 170, 215))
        page.draw_rect(pymupdf.Rect(100, 20, 300, 40))
        page.insert_text((150, 90), "Legend", fontsize=10)

        bbox, evidence = find_figure_region(page, [90, 230, 310, 245])
        document.close()

        self.assertIsNotNone(bbox)
        self.assertGreaterEqual(bbox[0], 0)
        self.assertLess(bbox[1], 80)
        self.assertLess(bbox[3], 230)
        self.assertEqual(evidence["image_block_count"], 0)

    def test_caption_linked_region_includes_side_labels(self) -> None:
        document = pymupdf.open()
        page = document.new_page(width=400, height=300)
        page.draw_rect(pymupdf.Rect(100, 50, 300, 150))
        page.insert_text((45, 105), "Round 1", fontsize=10)
        page.insert_text((305, 105), "Score 1", fontsize=10)

        bbox, _ = find_figure_region(page, [100, 175, 300, 190])
        document.close()

        self.assertIsNotNone(bbox)
        self.assertLess(bbox[0], 70)
        self.assertGreater(bbox[2], 330)

    def test_caption_inherits_prior_section_context(self) -> None:
        pages = [
            {
                "page_number": 1,
                "elements": [
                    {
                        "reading_order": 0,
                        "chapter": {"number": "1", "title": "Learning"},
                        "section": {"number": "1.2", "title": "Data"},
                        "subsection": None,
                    }
                ],
                "non_text_candidates": [],
            }
        ]

        context = get_caption_context(pages, 1, 2)

        self.assertEqual(context["section"]["number"], "1.2")

    def test_description_schema_and_text_comparison_flag_disagreement(self) -> None:
        raw = (
            '{"components":["two curves"],"labels":["Epoch","Loss"],'
            '"branches_edges":[],"conditions":[],"axes_units_legend":["Epoch","Loss"],'
            '"outcomes":["training loss falls"],"uncertainties":[]}'
        )
        description = parse_description(raw)
        comparison = compare_text_to_description(
            "Epoch\nLoss\nValidation early stop", description
        )

        self.assertEqual(comparison["status"], "disagreement")
        self.assertEqual(
            comparison["text_lines_not_supported_by_description_or_caption"],
            ["Validation early stop"],
        )

    def test_text_comparison_normalizes_hyphens_and_checks_all_fields(self) -> None:
        description = parse_description(
            '{"components":["Observations"],"labels":["Tune hyperparameters"],'
            '"branches_edges":[],"conditions":[],"axes_units_legend":[],'
            '"outcomes":["Final test set check"],"uncertainties":[]}'
        )

        comparison = compare_text_to_description(
            "Tune hyper- parameters\nFinal test set check\nObservations\n1\n2",
            description,
        )

        self.assertEqual(comparison["status"], "consistent")

    def test_text_comparison_uses_phrases_and_caption_context(self) -> None:
        description = parse_description(
            '{"components":[],"labels":["early stop","After 10 iterations",'
            '"Cross-validation score = average of the five scores",'
            '"three clusters"],"branches_edges":[],"conditions":[],'
            '"axes_units_legend":[],"outcomes":[],"uncertainties":[]}'
        )

        comparison = compare_text_to_description(
            "early stop\nAfter 10 iterations\n"
            "Cross-validation score = average of the five scores\np\ng",
            description,
            "Figure 9.1.1. k-means with three clusters.",
        )

        self.assertEqual(comparison["status"], "consistent")
        self.assertEqual(
            comparison["text_lines_not_supported_by_description_or_caption"], []
        )
        self.assertEqual(
            comparison["description_labels_not_supported_by_text_or_caption"], []
        )

    def test_text_comparison_preserves_meaningful_numbers(self) -> None:
        description = parse_description(
            '{"components":[],"labels":["After 2 iterations"],'
            '"branches_edges":[],"conditions":[],"axes_units_legend":[],'
            '"outcomes":[],"uncertainties":[]}'
        )

        comparison = compare_text_to_description("After 10 iterations", description)

        self.assertEqual(comparison["status"], "disagreement")
        self.assertEqual(
            comparison["text_lines_not_supported_by_description_or_caption"],
            ["After 10 iterations"],
        )

    def test_text_comparison_handles_short_labels_and_superscripts(self) -> None:
        description = parse_description(
            '{"components":[],"labels":["k = 1","Bias²"],'
            '"branches_edges":[],"conditions":[],"axes_units_legend":[],'
            '"outcomes":[],"uncertainties":[]}'
        )

        comparison = compare_text_to_description("k = 1\nBias2", description)

        self.assertEqual(comparison["status"], "consistent")

    def test_text_comparison_flags_unreadable_replacement_characters(self) -> None:
        description = parse_description(
            '{"components":[],"labels":["Gini \\ufffd 2"],'
            '"branches_edges":[],"conditions":[],"axes_units_legend":[],'
            '"outcomes":[],"uncertainties":[]}'
        )

        comparison = compare_text_to_description("Gini \ufffd 2", description)

        self.assertEqual(comparison["status"], "unreadable")

    def test_numeric_only_edges_are_omitted_and_flagged(self) -> None:
        description = parse_description(
            '{"components":[],"labels":[],"branches_edges":["46","A -> B"],'
            '"conditions":[],"axes_units_legend":[],"outcomes":[],'
            '"uncertainties":[]}'
        )

        omitted = omit_numeric_only_edges(description)

        self.assertEqual(omitted, ["46"])
        self.assertEqual(description["branches_edges"], ["A -> B"])
        self.assertTrue(description["uncertainties"])

    def test_ocr_is_skipped_when_native_figure_text_is_sufficient(self) -> None:
        self.assertFalse(needs_ocr("Input Hidden Output", 0))
        self.assertTrue(needs_ocr("", 0))
        self.assertTrue(needs_ocr("Input Hidden Output", 1))

    def test_figure_metadata_preserves_page_and_image_path(self) -> None:
        figure = make_figure_element(
            caption={
                "label": "8.1.1",
                "text": "Figure 8.1.1. A fully connected network.",
                "page_number": 39,
            },
            context={
                "chapter": {"number": "8", "title": "Neural Networks"},
                "section": {"number": "8.1", "title": "Network Structure"},
                "subsection": None,
            },
            bbox=[100.0, 80.0, 370.0, 180.0],
            crop_path="crops/figure_8.1.1_page_39.png",
            layout_evidence={"vector_drawing_count": 24, "image_block_count": 0},
            native_text="Input Hidden Output",
            text_evidence={
                "source": "native_pdf_text",
                "status": "available",
                "text": "Input Hidden Output",
            },
            description=None,
            raw_vision_response=None,
            comparison={"status": "vision_unavailable"},
            processing_status="vision_unavailable",
            manual_review=True,
        )

        self.assertEqual(figure["page_number"], 39)
        self.assertEqual(figure["section"]["number"], "8.1")
        self.assertEqual(figure["image_path"], "crops/figure_8.1.1_page_39.png")
        self.assertTrue(figure["manual_review"])

    def test_process_figures_retains_raw_vision_response(self) -> None:
        raw_response = json.dumps(
            {
                "components": [],
                "labels": ["Visible label"],
                "branches_edges": [],
                "conditions": [],
                "axes_units_legend": [],
                "outcomes": [],
                "uncertainties": [],
            }
        )
        caption = {
            "candidate_type": "figure_caption",
            "element_id": "p0001-n0000",
            "label": "1.1.1",
            "text": "Figure 1.1.1. Visible label.",
            "page_number": 1,
            "bbox": [20.0, 150.0, 180.0, 170.0],
            "reading_order": 0,
        }
        canonical = {
            "page_count": 1,
            "pages": [{"elements": [], "non_text_candidates": [caption]}],
        }

        with TemporaryDirectory() as directory:
            root = Path(directory)
            pdf_path = root / "source.pdf"
            pdf = pymupdf.open()
            pdf.new_page(width=200, height=200)
            pdf.save(pdf_path)
            pdf.close()

            with (
                patch("scripts.extract_figures.check_ollama_model", return_value=None),
                patch(
                    "scripts.extract_figures.find_figure_region",
                    return_value=(
                        [20.0, 20.0, 180.0, 120.0],
                        {"vector_drawing_count": 1, "image_block_count": 0},
                    ),
                ),
                patch(
                    "scripts.extract_figures.get_caption_context",
                    return_value={
                        "chapter": None,
                        "section": None,
                        "subsection": None,
                    },
                ),
                patch(
                    "scripts.extract_figures.extract_region_text",
                    return_value="Visible label",
                ),
                patch(
                    "scripts.extract_figures.call_vision_model",
                    return_value=raw_response,
                ),
            ):
                figure_document, _ = process_figures(
                    pdf_path,
                    root / "canonical.json",
                    canonical,
                    root / "figures",
                    "http://localhost:11434",
                    "qwen2.5vl:3b",
                    None,
                )

        self.assertEqual(
            figure_document["figures"][0]["raw_vision_response"], raw_response
        )

    def test_report_lists_exact_mismatches_and_review_uncertainties(self) -> None:
        figure_document = {
            "source_pdf": "Machine_Learning_Essentials.pdf",
            "page_count": 2,
            "count": 2,
            "vision_model": "qwen2.5vl:3b",
            "figures": [
                {
                    "figure_label": "3.4.1",
                    "page_number": 1,
                    "processing_status": "described",
                    "manual_review": True,
                    "image_path": "crops/figure_3.4.1_page_1.png",
                    "text_evidence": {
                        "source": "native_pdf_text",
                        "status": "available",
                        "ocr_status": "not_needed",
                    },
                    "comparison": {
                        "status": "disagreement",
                        "text_source": "native_pdf_text",
                        "text_lines_not_supported_by_description_or_caption": [
                            "sweet spot"
                        ],
                        "description_labels_not_supported_by_text_or_caption": [],
                    },
                    "description": {"uncertainties": []},
                },
                {
                    "figure_label": "8.1.1",
                    "page_number": 2,
                    "processing_status": "described",
                    "manual_review": True,
                    "image_path": "crops/figure_8.1.1_page_2.png",
                    "text_evidence": {
                        "source": "native_pdf_text",
                        "status": "available",
                        "ocr_status": "not_needed",
                    },
                    "comparison": {
                        "status": "consistent",
                        "text_source": "native_pdf_text",
                        "text_lines_not_supported_by_description_or_caption": [],
                        "description_labels_not_supported_by_text_or_caption": [],
                    },
                    "description": {
                        "uncertainties": [
                            "Numeric-only branch/edge entries were omitted; "
                            "review the original crop."
                        ]
                    },
                },
            ],
        }

        report = build_report_from_figure_document(figure_document)
        markdown = build_report_markdown(report)

        self.assertIn(
            "PDF-text lines not supported by the description or caption: "
            "`sweet spot`.",
            markdown,
        )
        self.assertIn(
            "Vision uncertainty / validation note: Numeric-only branch/edge "
            "entries were omitted",
            markdown,
        )
        self.assertIn(
            "not proof that the description is visually wrong", markdown
        )
        self.assertEqual(report["manual_review_count"], 2)


if __name__ == "__main__":
    unittest.main()
