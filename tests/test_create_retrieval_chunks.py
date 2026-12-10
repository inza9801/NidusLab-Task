import copy
import json
import unittest

from scripts.create_retrieval_chunks import (
    PROJECT_ROOT,
    build_chunks,
    validate_chunk_dataset,
    validate_sources,
)


EXTRACTED_DIR = PROJECT_ROOT / "storage" / "extracted"


def load_sources():
    return (
        json.loads(
            (EXTRACTED_DIR / "canonical_text.json").read_text(encoding="utf-8")
        ),
        json.loads(
            (EXTRACTED_DIR / "tables" / "table_elements.json").read_text(
                encoding="utf-8"
            )
        ),
        json.loads(
            (EXTRACTED_DIR / "figures" / "figure_elements.json").read_text(
                encoding="utf-8"
            )
        ),
        json.loads(
            (EXTRACTED_DIR / "formulas" / "formula_elements.json").read_text(
                encoding="utf-8"
            )
        ),
    )


class RetrievalChunkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.canonical, cls.tables, cls.figures, cls.formulas = load_sources()
        cls.source_report = validate_sources(
            cls.canonical,
            cls.tables,
            cls.figures,
            cls.formulas,
        )
        cls.chunks, cls.stats = build_chunks(
            cls.canonical,
            cls.tables,
            cls.figures,
            cls.formulas,
        )
        cls.by_type = {
            chunk_type: [chunk for chunk in cls.chunks if chunk["type"] == chunk_type]
            for chunk_type in ("text", "table", "figure", "formula")
        }

    def test_canonical_sources_and_chunks_pass_structural_validation(self) -> None:
        self.assertEqual(self.source_report["status"], "passed")
        self.assertEqual(self.source_report["errors"], [])
        self.assertEqual(
            validate_chunk_dataset(self.chunks, self.canonical["page_count"]), []
        )
        self.assertEqual(self.source_report["sectionless_text_record_count"], 44)
        self.assertEqual(self.source_report["asset_paths_checked"], 33)
        self.assertEqual(
            self.stats["canonical_source_coverage"]["accounted_element_count"],
            self.stats["canonical_source_coverage"]["source_element_count"],
        )
        self.assertEqual(
            self.stats["canonical_source_coverage"]["unaccounted_element_ids"], []
        )
        self.assertEqual(self.stats["chapter_level_fallback_count"], 19)
        text_chunks = self.by_type["text"]
        self.assertLessEqual(max(chunk["token_count_estimate"] for chunk in text_chunks), 600)
        text_source_ids = [
            source_id
            for chunk in text_chunks
            for source_id in chunk["source_linkage"]["source_element_ids"]
        ]
        self.assertEqual(len(text_source_ids), len(set(text_source_ids)))

    def test_table_chunks_preserve_complete_atomic_grid_and_asset_link(self) -> None:
        source_tables = {table["element_id"]: table for table in self.tables["tables"]}
        self.assertEqual(len(self.by_type["table"]), 15)
        for chunk in self.by_type["table"]:
            source = source_tables[chunk["element_id"]]
            self.assertEqual(chunk["table"]["caption"], source["caption"])
            self.assertEqual(chunk["table"]["headers"], source["headers"])
            self.assertEqual(chunk["table"]["rows"], source["rows"])
            self.assertTrue((PROJECT_ROOT / chunk["asset_path"]).is_file())

    def test_only_unflagged_complete_figure_descriptions_are_chunked(self) -> None:
        included_ids = {chunk["element_id"] for chunk in self.by_type["figure"]}
        flagged = {
            figure["element_id"]
            for figure in self.figures["figures"]
            if figure["manual_review"]
        }

        self.assertEqual(len(self.by_type["figure"]), 18)
        self.assertEqual(self.stats["excluded_figures"], [])
        self.assertTrue(flagged.isdisjoint(included_ids))
        for chunk in self.by_type["figure"]:
            self.assertFalse(
                next(
                    figure["manual_review"]
                    for figure in self.figures["figures"]
                    if figure["element_id"] == chunk["element_id"]
                )
            )
            self.assertTrue((PROJECT_ROOT / chunk["asset_path"]).is_file())

    def test_corrected_figure_chunks_preserve_relations_and_provenance(self) -> None:
        figures = {chunk["element_id"]: chunk for chunk in self.by_type["figure"]}

        self.assertIn(
            "Tune hyperparameters -> Train model (curved loop back)",
            figures["figure-1.5.1"]["description"]["branches_edges"],
        )
        self.assertIn(
            "Income above 40k? --yes--> Debt ratio above 0.45?",
            figures["figure-7.1.1"]["description"]["branches_edges"],
        )
        self.assertIn(
            "Debt ratio above 0.45? --yes--> Reject",
            figures["figure-7.1.1"]["description"]["branches_edges"],
        )
        self.assertIn(
            "k-NN (k=15) (AUC=0.95)",
            figures["figure-5.3.1"]["description"]["outcomes"][0],
        )
        self.assertIn(
            "not visible labels",
            figures["figure-8.1.1"]["description"]["outcomes"][0],
        )
        self.assertIn(
            "After 10 iterations",
            figures["figure-9.1.1"]["description"]["labels"],
        )

    def test_formula_chunks_keep_examples_and_referenced_pages_together(self) -> None:
        formulas_by_id = {chunk["element_id"]: chunk for chunk in self.by_type["formula"]}
        bayes = formulas_by_id["formula-2.2.1"]
        metrics = formulas_by_id["formula-set-5.3.2"]

        self.assertEqual(len(self.by_type["formula"]), 5)
        self.assertEqual(
            {example["page_number"] for example in bayes["worked_examples"]},
            {11, 31},
        )
        self.assertIn("A medical test", bayes["content"])
        self.assertIn("p0011-e0006", bayes["source_linkage"]["source_element_ids"])
        self.assertEqual(metrics["page_numbers"], [25, 26])
        self.assertIn("harmonic mean of precision and recall", metrics["content"])
        self.assertIn(
            "table-5.3.1", metrics["source_linkage"]["source_table_ids"]
        )

    def test_table_figure_and_formula_text_overlap_is_deduplicated(self) -> None:
        text_sources = {
            source_id
            for chunk in self.by_type["text"]
            for source_id in chunk["source_linkage"]["source_element_ids"]
        }
        dedup = self.stats["deduplication"]

        self.assertGreater(len(dedup["deduplicated_against_tables"]), 0)
        self.assertGreater(len(dedup["deduplicated_against_figures"]), 0)
        self.assertNotIn("p0007-e0004", text_sources)
        self.assertNotIn("p0008-e0003", text_sources)
        self.assertNotIn("p0011-e0006", text_sources)
        self.assertNotIn("p0011-e0009", text_sources)
        self.assertIn(
            "p0018-e0019",
            text_sources,
            "Non-table ruled content must remain available as text.",
        )

    def test_chapter_intro_uses_explicit_fallback_and_front_matter_is_excluded(self) -> None:
        chapter_chunk = next(
            chunk
            for chunk in self.by_type["text"]
            if "p0005-e0002" in chunk["source_linkage"]["source_element_ids"]
        )
        text_sources = {
            source_id
            for chunk in self.by_type["text"]
            for source_id in chunk["source_linkage"]["source_element_ids"]
        }

        self.assertEqual(chapter_chunk["section_level"], "chapter")
        self.assertEqual(chapter_chunk["section"]["number"], "1")
        self.assertNotIn("p0002-e0001", text_sources)
        self.assertIn("p0002-e0001", self.stats["deduplication"]["sectionless_text_excluded"])

    def test_chunk_validator_reports_duplicate_ids_missing_fields_and_pages(self) -> None:
        valid = {
            "element_id": "text-a",
            "type": "text",
            "label": "A section",
            "section": {"number": "1", "title": "A section"},
            "page_number": 1,
            "page_numbers": [1],
            "content": "Text",
            "source_linkage": {
                "source_element_ids": ["p0001-e0000"],
                "source_table_ids": [],
            },
        }
        invalid = {
            **valid,
            "section": None,
            "page_number": 0,
            "content": "",
            "label": "",
        }
        errors = validate_chunk_dataset([valid, invalid], 1)

        self.assertIn("duplicate_element_id", {error["code"] for error in errors})
        self.assertIn("missing_section", {error["code"] for error in errors})
        self.assertIn("invalid_page_number", {error["code"] for error in errors})
        self.assertIn("empty_content", {error["code"] for error in errors})
        self.assertIn("missing_label", {error["code"] for error in errors})

    def test_source_validator_reports_broken_preview_paths(self) -> None:
        canonical, tables, figures, formulas = load_sources()
        tables = copy.deepcopy(tables)
        tables["tables"][0]["preview_path"] = "previews/not-present.png"

        report = validate_sources(canonical, tables, figures, formulas)

        self.assertEqual(report["status"], "failed")
        self.assertIn("broken_asset_path", {error["code"] for error in report["errors"]})


if __name__ == "__main__":
    unittest.main()
