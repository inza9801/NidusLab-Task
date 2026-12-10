import tempfile
import unittest
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient

from backend.document_service import (
    AmbiguousSourceError,
    DocumentViewerService,
    DocumentViewerUnavailableError,
    SourceNotFoundError,
    SourcePreviewUnavailableError,
)
from backend.main import create_app


class DocumentViewerServiceTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.extracted_dir = self.root / "extracted"
        self.pdf_path = self.root / "book.pdf"
        document = pymupdf.open()
        page = document.new_page(width=400, height=600)
        page.draw_rect(pymupdf.Rect(50, 100, 150, 180))
        document.save(self.pdf_path)
        document.close()
        self.preview_path = self.extracted_dir / "tables" / "previews" / "table.png"
        self.preview_path.parent.mkdir(parents=True)
        self.preview_path.write_bytes(b"preview image")
        self.record = {
            "element_id": "table-1.1.1",
            "type": "table",
            "label": "1.1.1",
            "page_number": 1,
            "bbox": [50, 100, 150, 180],
            "preview_path": "previews/table.png",
        }
        self.viewer = DocumentViewerService(
            self.pdf_path,
            self.extracted_dir,
            {self.record["element_id"]: self.record},
        )

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_details_transform_mupdf_bbox_to_pdf_coordinates(self):
        details = self.viewer.source_details(1, "table", "1.1.1")

        self.assertEqual(details["page"], 1)
        self.assertEqual(details["bbox"], [50.0, 420.0, 150.0, 500.0])
        self.assertTrue(details["preview_available"])

    def test_preview_paths_are_confined_to_expected_asset_directory(self):
        self.assertEqual(
            self.viewer.source_preview(1, "table", "1.1.1"),
            self.preview_path.resolve(),
        )

        self.record["preview_path"] = "..\\..\\outside.png"
        with self.assertRaises(DocumentViewerUnavailableError):
            self.viewer.source_preview(1, "table", "1.1.1")

    def test_missing_and_ambiguous_sources_are_reported(self):
        with self.assertRaises(SourceNotFoundError):
            self.viewer.source_details(2, "table", "1.1.1")

        second_record = dict(self.record)
        second_record["element_id"] = "table-1.1.2"
        second_record["preview_path"] = "previews/table.png"
        self.viewer.canonical_elements[second_record["element_id"]] = second_record
        with self.assertRaises(AmbiguousSourceError):
            self.viewer.source_details(1, "table", "1.1.1")

    def test_preview_may_be_absent_without_losing_page_navigation_details(self):
        self.record["preview_path"] = "previews/missing.png"

        details = self.viewer.source_details(1, "table", "1.1.1")

        self.assertFalse(details["preview_available"])
        with self.assertRaises(SourcePreviewUnavailableError):
            self.viewer.source_preview(1, "table", "1.1.1")


class DocumentViewerApiTests(unittest.TestCase):
    def test_document_details_and_preview_are_served_by_fastapi(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            pdf_path = root / "book.pdf"
            document = pymupdf.open()
            document.new_page(width=400, height=600)
            document.save(pdf_path)
            document.close()
            extracted_dir = root / "extracted"
            preview_path = extracted_dir / "figures" / "crops" / "figure.png"
            preview_path.parent.mkdir(parents=True)
            preview_path.write_bytes(b"figure preview")
            figure = {
                "element_id": "figure-1.1.1",
                "type": "figure",
                "figure_label": "1.1.1",
                "page_number": 1,
                "bbox": [50, 100, 150, 180],
                "image_path": "crops/figure.png",
            }
            viewer = DocumentViewerService(
                pdf_path,
                extracted_dir,
                {figure["element_id"]: figure},
            )
            app = create_app(
                document_viewer_service_loader=lambda: viewer,
            )

            with TestClient(app) as client:
                document_response = client.get("/document")
                details_response = client.get(
                    "/source-details",
                    params={"page": 1, "type": "figure", "label": "1.1.1"},
                )
                preview_response = client.get(
                    "/source-preview",
                    params={"page": 1, "type": "figure", "label": "1.1.1"},
                )
                missing_response = client.get(
                    "/source-details",
                    params={"page": 2, "type": "figure", "label": "1.1.1"},
                )

        self.assertEqual(document_response.status_code, 200)
        self.assertEqual(document_response.headers["content-type"], "application/pdf")
        self.assertEqual(details_response.status_code, 200)
        self.assertEqual(details_response.json()["bbox"], [50.0, 420.0, 150.0, 500.0])
        self.assertEqual(preview_response.content, b"figure preview")
        self.assertEqual(missing_response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
