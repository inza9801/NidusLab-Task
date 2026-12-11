import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_engine.vector_index import (
    build_or_reuse_index,
    load_vector_index,
    query_vector_index,
    resolve_query_results,
)


class VectorIndexTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.root = Path(self.temporary_directory.name)
        self.chunks_path = self.root / "chunks.json"
        self.source_pdf = self.root / "book.pdf"
        self.source_pdf.write_bytes(b"test PDF bytes")
        self.chunk = {
            "element_id": "text-p0001-e0001",
            "type": "text",
            "label": "1 Introduction",
            "section": {"number": "1", "title": "Introduction"},
            "page_number": 1,
            "content": "Machine learning finds patterns in data.",
            "source_linkage": {
                "source_element_ids": ["p0001-e0001"],
                "source_table_ids": [],
            },
        }
        self.chunks_document = {
            "schema_version": 1,
            "chunk_count": 1,
            "chunks": [self.chunk],
        }
        self.chunks_path.write_text(
            json.dumps(self.chunks_document),
            encoding="utf-8",
        )
        self.extraction_versions = {
            "canonical_text": 1,
            "tables": 1,
            "figures": 1,
            "formulas": 1,
        }
        self.persist_dir = self.root / "index"
        self.canonical_elements = {
            "p0001-e0001": {
                "element_id": "p0001-e0001",
                "page_number": 1,
                "text": "Machine learning finds patterns in data.",
            }
        }

    @staticmethod
    def fake_embeddings(texts, base_url, model_name):
        del base_url, model_name
        return [[1.0, 0.0, 0.0] for _ in texts]

    def build_index(self):
        return build_or_reuse_index(
            chunks_document=self.chunks_document,
            chunks_path=self.chunks_path,
            source_pdf=self.source_pdf,
            extraction_versions=self.extraction_versions,
            persist_dir=self.persist_dir,
            collection_name="test_collection",
            embedding_model="test-embedding-model",
            ollama_base_url="http://localhost:11434",
        )

    def test_build_uses_returned_dimension_and_resolves_query_to_canonical(self):
        with patch(
            "ai_engine.vector_index.request_embeddings",
            side_effect=self.fake_embeddings,
        ):
            index, status = self.build_index()
            self.addCleanup(index.close)
            self.assertEqual(status, "built")
            self.assertEqual(index.manifest["embedding_dimension"], 3)
            self.assertEqual(
                index.manifest["source_pdf_sha256"],
                hashlib.sha256(b"test PDF bytes").hexdigest(),
            )
            self.assertEqual(index.manifest["source_pdf"], "book.pdf")
            stored = index.collection.get(
                ids=["text-p0001-e0001"],
                include=["documents", "metadatas"],
            )
            self.assertEqual(stored["ids"], ["text-p0001-e0001"])
            self.assertIn("Source type: text.", stored["documents"][0])
            self.assertIn("Machine learning finds patterns", stored["documents"][0])
            self.assertEqual(
                stored["metadatas"][0],
                {
                    "type": "text",
                    "section": "1 Introduction",
                    "page": 1,
                    "label": "1 Introduction",
                    "element_id": "text-p0001-e0001",
                    "document_id": "book",
                },
            )

            result = query_vector_index(
                index,
                "What is machine learning?",
                "test-embedding-model",
                "http://localhost:11434",
                top_k=1,
            )
            resolved = resolve_query_results(
                result,
                self.chunks_document,
                self.canonical_elements,
                "book",
            )

        self.assertEqual(len(resolved), 1)
        self.assertEqual(resolved[0]["chunk_id"], "text-p0001-e0001")
        self.assertEqual(
            resolved[0]["canonical_sources"][0]["element_id"],
            "p0001-e0001",
        )

    def test_reopening_and_idempotent_build_do_not_reembed_documents(self):
        with patch(
            "ai_engine.vector_index.request_embeddings",
            side_effect=self.fake_embeddings,
        ):
            first_index, _ = self.build_index()
        first_index.close()
        self.assertTrue((self.persist_dir / "manifest.json").is_file())
        self.assertEqual(first_index.manifest["chunk_schema_version"], 1)
        self.assertEqual(first_index.manifest["embedding_document_version"], 2)
        self.assertEqual(
            first_index.manifest["extraction_schema_versions"],
            self.extraction_versions,
        )

        with patch(
            "ai_engine.vector_index.request_embeddings",
            side_effect=AssertionError("Document embeddings should not be regenerated."),
        ):
            reopened = load_vector_index(self.persist_dir, "test_collection")
            self.addCleanup(reopened.close)
            reused, status = self.build_index()
            self.addCleanup(reused.close)

        self.assertEqual(reopened.collection.count(), 1)
        self.assertEqual(status, "reused")
        self.assertEqual(reused.manifest["embedding_dimension"], 3)


if __name__ == "__main__":
    unittest.main()
