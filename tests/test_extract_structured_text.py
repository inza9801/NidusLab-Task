import unittest
from pathlib import Path

import pymupdf

from scripts.extract_structured_text import extract_document


class StructuredTextExtractionTests(unittest.TestCase):
    def test_page_numbers_are_one_based(self) -> None:
        document = pymupdf.open()
        document.new_page()
        document.new_page()
        result = extract_document(document, Path("sample.pdf"))
        document.close()

        self.assertEqual([page["page_number"] for page in result["pages"]], [1, 2])

    def test_heading_context_is_inherited_across_page_break(self) -> None:
        document = pymupdf.open()
        first_page = document.new_page()
        first_page.insert_text((50, 90), "1", fontname="hebo", fontsize=40)
        first_page.insert_text((50, 140), "Foundations", fontname="hebo", fontsize=24)
        first_page.insert_text((50, 190), "1.1 Data", fontname="hebo", fontsize=14)
        second_page = document.new_page()
        second_page.insert_text((50, 70), "Body text continues here.", fontsize=10)

        result = extract_document(document, Path("sample.pdf"))
        document.close()

        continuation = result["pages"][1]["elements"][0]
        self.assertEqual(continuation["page_number"], 2)
        self.assertEqual(continuation["chapter"]["number"], "1")
        self.assertEqual(continuation["chapter"]["title"], "Foundations")
        self.assertEqual(continuation["section"]["number"], "1.1")
        self.assertEqual(continuation["section"]["title"], "Data")


if __name__ == "__main__":
    unittest.main()
