"""Connect the API request to local retrieval, evidence checks, and answers."""

import json
import os
from pathlib import Path
from typing import Any

from ai_engine.answer_generation import (
    AnswerGenerationError,
    DEFAULT_CHAT_MODEL,
    DEFAULT_OLLAMA_URL,
    answer_question,
)
from ai_engine.evidence_sufficiency import EvidenceSufficiencyValidator
from ai_engine.hybrid_retrieval import (
    BM25Index,
    load_bm25_index,
    retrieve_hybrid,
)
from ai_engine.vector_index import (
    PersistentVectorIndex,
    load_canonical_element_index,
    load_vector_index,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_COLLECTION = "niduslab_ml_essentials"
DEFAULT_EMBEDDING_MODEL = "nomic-embed-text:v1.5"


class IndexUnavailableError(RuntimeError):
    """The persisted retrieval artifacts cannot be opened or validated."""


class RetrievalUnavailableError(RuntimeError):
    """Hybrid retrieval could not complete using the index and embedding service."""


class OllamaUnavailableError(RuntimeError):
    """The local answer model could not complete an answer request."""


class QuestionAnswerService:
    def __init__(
        self,
        vector_index: PersistentVectorIndex,
        bm25_index: BM25Index,
        validator: EvidenceSufficiencyValidator,
        canonical_elements: dict[str, dict[str, Any]],
        embedding_model: str,
        ollama_base_url: str,
        chat_model: str,
    ) -> None:
        self.vector_index = vector_index
        self.bm25_index = bm25_index
        self.validator = validator
        self.canonical_elements = canonical_elements
        self.embedding_model = embedding_model
        self.ollama_base_url = ollama_base_url
        self.chat_model = chat_model

    def ask(self, question: str) -> dict[str, Any]:
        try:
            candidates = retrieve_hybrid(
                vector_index=self.vector_index,
                bm25_index=self.bm25_index,
                query=question,
                embedding_model=self.embedding_model,
                ollama_base_url=self.ollama_base_url,
            )
        except (RuntimeError, ValueError) as error:
            raise RetrievalUnavailableError(
                "Hybrid retrieval failed; check the Chroma index and local "
                f"Ollama embedding service: {error}"
            ) from error

        try:
            assessment = self.validator.assess(question, candidates)
        except (KeyError, ValueError) as error:
            raise RetrievalUnavailableError(
                f"Retrieved evidence could not be validated: {error}"
            ) from error

        try:
            return answer_question(
                question=question,
                evidence_assessment=assessment,
                canonical_elements=self.canonical_elements,
                base_url=self.ollama_base_url,
                model_name=self.chat_model,
            )
        except AnswerGenerationError:
            raise
        except RuntimeError as error:
            raise OllamaUnavailableError(
                f"Local Ollama answer service failed: {error}"
            ) from error

    def close(self) -> None:
        self.vector_index.close()


def _resolve_path(value: str | Path, default: Path) -> Path:
    path = Path(value) if value else default
    return path if path.is_absolute() else PROJECT_ROOT / path


def _load_json(path: Path) -> dict[str, Any]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise IndexUnavailableError(
            f"Unable to read required retrieval data {path}: {error}"
        ) from error
    if not isinstance(document, dict):
        raise IndexUnavailableError(f"Retrieval data must be a JSON object: {path}")
    return document


def load_question_answer_service() -> QuestionAnswerService:
    storage_dir = _resolve_path(
        os.environ.get("STORAGE_DIR", ""),
        PROJECT_ROOT / "storage",
    )
    extracted_dir = _resolve_path(
        os.environ.get("EXTRACTED_DIR", ""),
        storage_dir / "extracted",
    )
    chunks_path = _resolve_path(
        os.environ.get("RETRIEVAL_CHUNKS_PATH", ""),
        extracted_dir / "retrieval" / "chunks.json",
    )
    vector_path = _resolve_path(
        os.environ.get("CHROMA_PERSIST_DIR", ""),
        storage_dir / "vector_index",
    )
    bm25_path = _resolve_path(
        os.environ.get("BM25_CORPUS_PATH", ""),
        storage_dir / "bm25_index" / "tokenized_corpus.json",
    )
    collection_name = os.environ.get("CHROMA_COLLECTION", DEFAULT_COLLECTION)
    embedding_model = os.environ.get(
        "EMBEDDING_MODEL",
        DEFAULT_EMBEDDING_MODEL,
    )
    ollama_base_url = os.environ.get("OLLAMA_BASE_URL", DEFAULT_OLLAMA_URL)
    chat_model = os.environ.get("CHAT_MODEL", DEFAULT_CHAT_MODEL)

    try:
        chunks_document = _load_json(chunks_path)
        source_pdf = chunks_document.get("source_pdf")
        if not isinstance(source_pdf, str) or not source_pdf.strip():
            raise IndexUnavailableError(
                "Retrieval chunks do not identify their source PDF."
            )
        document_id = Path(source_pdf).stem
        canonical_elements = load_canonical_element_index(extracted_dir)
        bm25_index = load_bm25_index(
            corpus_path=bm25_path,
            chunks_document=chunks_document,
            chunks_path=chunks_path,
            document_id=document_id,
        )
        validator = EvidenceSufficiencyValidator(
            chunks_document,
            canonical_elements,
        )
        vector_index = load_vector_index(vector_path, collection_name)
    except IndexUnavailableError:
        raise
    except (KeyError, OSError, RuntimeError, TypeError, ValueError) as error:
        raise IndexUnavailableError(
            f"Unable to load the persisted search index: {error}"
        ) from error

    if vector_index.manifest.get("document_id") != document_id:
        vector_index.close()
        raise IndexUnavailableError(
            "The Chroma index document ID does not match retrieval chunks."
        )
    return QuestionAnswerService(
        vector_index=vector_index,
        bm25_index=bm25_index,
        validator=validator,
        canonical_elements=canonical_elements,
        embedding_model=embedding_model,
        ollama_base_url=ollama_base_url,
        chat_model=chat_model,
    )
