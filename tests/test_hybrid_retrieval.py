import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_engine.hybrid_retrieval import (
    DEFAULT_RRF_K,
    load_bm25_index,
    retrieve_hybrid,
    search_bm25,
    tokenize,
    write_bm25_corpus,
)


class HybridRetrievalTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.root = Path(self.temporary_directory.name)
        self.chunks_path = self.root / "chunks.json"
        self.corpus_path = self.root / "bm25" / "tokenized_corpus.json"
        self.chunks = [
            {
                "element_id": "figure-7.1.1",
                "type": "figure",
                "label": "7.1.1",
                "section": {"number": "7.1", "title": "Decision trees"},
                "page_number": 33,
                "content": (
                    "Figure 7.1.1. Income above 40k? Debt ratio above 0.45? "
                    "A yes branch from the debt-ratio test leads to Reject."
                ),
                "source_linkage": {
                    "source_element_ids": ["p0033-e0001"],
                    "source_table_ids": [],
                },
            },
            {
                "element_id": "table-5.3.1",
                "type": "table",
                "label": "5.3.1",
                "section": {"number": "5.3", "title": "Classification metrics"},
                "page_number": 25,
                "content": (
                    "Table 5.3.1. Confusion matrix. Positive prediction: "
                    "true positive TP; false positive FP."
                ),
                "source_linkage": {
                    "source_element_ids": ["p0025-e0001"],
                    "source_table_ids": [],
                },
            },
            {
                "element_id": "figure-5.3.1",
                "type": "figure",
                "label": "5.3.1",
                "section": {"number": "5.3", "title": "Classification metrics"},
                "page_number": 27,
                "content": (
                    "Figure 5.3.1. ROC curves: logistic regression AUC=0.86; "
                    "k-NN AUC=0.95."
                ),
                "source_linkage": {
                    "source_element_ids": ["p0027-e0001"],
                    "source_table_ids": [],
                },
            },
        ]
        self.chunks_document = {
            "schema_version": 1,
            "chunk_count": len(self.chunks),
            "source_pdf": r"C:\books\book.pdf",
            "chunks": self.chunks,
        }
        self.chunks_path.write_text(
            json.dumps(self.chunks_document),
            encoding="utf-8",
        )
        self.corpus = write_bm25_corpus(
            self.chunks_document,
            self.chunks_path,
            self.corpus_path,
            "book",
        )
        self.bm25_index = load_bm25_index(
            self.corpus_path,
            self.chunks_document,
            self.chunks_path,
            "book",
        )
        self.metadata_by_id = {
            record["chunk_id"]: record["metadata"]
            for record in self.corpus["records"]
        }

    def test_tokenizer_preserves_dotted_labels_and_numeric_terms(self):
        tokens = tokenize(
            "Figure 7.1.1; formula-set-5.3.2; AUC=0.86; income 40k; ratio 0.45."
        )

        self.assertIn("7.1.1", tokens)
        self.assertIn("formula-set-5.3.2", tokens)
        self.assertIn("0.86", tokens)
        self.assertIn("40k", tokens)
        self.assertIn("0.45", tokens)

    def test_modality_search_terms_are_included_in_bm25_documents(self):
        tokens_by_id = {
            record["chunk_id"]: record["tokens"]
            for record in self.corpus["records"]
        }

        self.assertIn("illustration", tokens_by_id["figure-7.1.1"])
        self.assertIn("graph", tokens_by_id["figure-7.1.1"])
        self.assertIn("tabular", tokens_by_id["table-5.3.1"])
        self.assertIn("columns", tokens_by_id["table-5.3.1"])

    def test_bm25_finds_exact_figure_table_labels_and_numeric_strings(self):
        figure_results = search_bm25(self.bm25_index, "Figure 7.1.1", top_k=3)
        table_results = search_bm25(self.bm25_index, "Table 5.3.1", top_k=3)
        threshold_results = search_bm25(self.bm25_index, "0.45", top_k=3)
        auc_results = search_bm25(self.bm25_index, "0.95", top_k=3)

        self.assertEqual(figure_results[0]["chunk_id"], "figure-7.1.1")
        self.assertEqual(table_results[0]["chunk_id"], "table-5.3.1")
        self.assertEqual(threshold_results[0]["chunk_id"], "figure-7.1.1")
        self.assertEqual(auc_results[0]["chunk_id"], "figure-5.3.1")
        self.assertEqual(
            table_results[0]["metadata"]["page"],
            25,
        )

    def test_hybrid_fuses_semantic_vector_candidate_with_bm25_match(self):
        vector_result = {
            "ids": [["figure-7.1.1", "table-5.3.1"]],
            "metadatas": [[
                self.metadata_by_id["figure-7.1.1"],
                self.metadata_by_id["table-5.3.1"],
            ]],
            "distances": [[0.08, 0.31]],
        }
        query = "Which applicants are turned down when their repayment burden is excessive?"

        with patch(
            "ai_engine.hybrid_retrieval.query_vector_index",
            return_value=vector_result,
        ):
            results = retrieve_hybrid(
                vector_index=None,
                bm25_index=self.bm25_index,
                query=query,
                embedding_model="test-model",
                ollama_base_url="http://localhost:11434",
                vector_top_k=2,
                bm25_top_k=2,
                top_k=3,
            )

        by_id = {result["chunk_id"]: result for result in results}
        figure = by_id["figure-7.1.1"]
        self.assertEqual(figure["vector_rank"], 1)
        self.assertIsNone(figure["bm25_rank"])
        self.assertEqual(figure["metadata"]["page"], 33)

    def test_reciprocal_rank_fusion_uses_k_60_and_returns_traceable_ranks(self):
        vector_result = {
            "ids": [["figure-7.1.1"]],
            "metadatas": [[self.metadata_by_id["figure-7.1.1"]]],
            "distances": [[0.1]],
        }
        with patch(
            "ai_engine.hybrid_retrieval.query_vector_index",
            return_value=vector_result,
        ):
            results = retrieve_hybrid(
                vector_index=None,
                bm25_index=self.bm25_index,
                query="0.45",
                embedding_model="test-model",
                ollama_base_url="http://localhost:11434",
                vector_top_k=1,
                bm25_top_k=1,
                top_k=1,
            )

        self.assertEqual(DEFAULT_RRF_K, 60)
        self.assertEqual(results[0]["chunk_id"], "figure-7.1.1")
        self.assertEqual(results[0]["vector_rank"], 1)
        self.assertEqual(results[0]["bm25_rank"], 1)
        self.assertAlmostEqual(results[0]["rrf_score"], 2 / 61)


if __name__ == "__main__":
    unittest.main()
