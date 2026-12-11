"""BM25 and Reciprocal Rank Fusion over canonical retrieval chunks."""

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rank_bm25 import BM25Okapi

from ai_engine.vector_index import (
    PersistentVectorIndex,
    chunk_metadata,
    query_vector_index,
)


TOKENIZER_VERSION = 2
CORPUS_SCHEMA_VERSION = 1
DEFAULT_RRF_K = 60
TOKEN_PATTERN = re.compile(r"[\w]+(?:[./-][\w]+)*", re.UNICODE)
SEARCH_HINTS = {
    "table": "tabular grid rows columns headers cells values entries comparisons method uses described",
    "figure": "visual illustration illustrate illustrates diagram chart plot graph shows shown depicts labels axes branches relationships outcomes",
    "formula": "mathematical equation variables definitions assumptions worked example calculate calculates calculation compute solve predict",
}


@dataclass(frozen=True)
class BM25Index:
    scorer: Any
    records: tuple[dict[str, Any], ...]


def tokenize(text: str) -> list[str]:
    """Keep identifier punctuation and numeric notation intact for exact search."""
    return [token.casefold() for token in TOKEN_PATTERN.findall(text)]


def _sha256_file(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"Required file does not exist: {path}")
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _chunk_tokens(chunk: dict[str, Any], metadata: dict[str, Any]) -> list[str]:
    source_linkage = chunk.get("source_linkage", {})
    source_ids = [
        *source_linkage.get("source_element_ids", []),
        *source_linkage.get("source_table_ids", []),
    ]
    searchable_fields = [
        chunk["element_id"],
        chunk["type"],
        SEARCH_HINTS.get(chunk["type"], ""),
        metadata["section"],
        chunk["label"],
        *source_ids,
        chunk["content"],
    ]
    return tokenize(" ".join(str(value) for value in searchable_fields))


def write_bm25_corpus(
    chunks_document: dict[str, Any],
    chunks_path: Path,
    output_path: Path,
    document_id: str,
) -> dict[str, Any]:
    chunks = chunks_document.get("chunks")
    if not isinstance(chunks, list) or not chunks:
        raise ValueError("Retrieval chunks must contain a non-empty chunks array.")
    if chunks_document.get("chunk_count") != len(chunks):
        raise ValueError("Retrieval chunk_count does not match the chunks array.")
    if not chunks_document.get("schema_version"):
        raise ValueError("Retrieval chunks have no schema_version.")

    records = []
    seen_ids = set()
    for chunk in chunks:
        chunk_id = chunk.get("element_id")
        if not isinstance(chunk_id, str) or not chunk_id.strip():
            raise ValueError("Every retrieval chunk must have a stable element_id.")
        if chunk_id in seen_ids:
            raise ValueError(f"Duplicate stable chunk ID: {chunk_id}")
        content = chunk.get("content")
        if not isinstance(content, str) or not content.strip():
            raise ValueError(f"Chunk {chunk_id} has empty content.")
        seen_ids.add(chunk_id)
        metadata = chunk_metadata(chunk, document_id)
        tokens = _chunk_tokens(chunk, metadata)
        if not tokens:
            raise ValueError(f"Chunk {chunk_id} has no searchable terms.")
        records.append(
            {
                "chunk_id": chunk_id,
                "tokens": tokens,
                "metadata": metadata,
            }
        )

    corpus = {
        "schema_version": CORPUS_SCHEMA_VERSION,
        "tokenizer_version": TOKENIZER_VERSION,
        "chunk_schema_version": chunks_document["schema_version"],
        "chunks_sha256": _sha256_file(chunks_path),
        "document_id": document_id,
        "chunk_count": len(records),
        "built_at_utc": datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z"),
        "records": records,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_suffix(output_path.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps(corpus, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary_path.replace(output_path)
    return corpus


def load_bm25_index(
    corpus_path: Path,
    chunks_document: dict[str, Any],
    chunks_path: Path,
    document_id: str,
) -> BM25Index:
    if not corpus_path.is_file():
        raise FileNotFoundError(f"BM25 corpus does not exist: {corpus_path}")
    corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
    if corpus.get("schema_version") != CORPUS_SCHEMA_VERSION:
        raise ValueError("BM25 corpus schema version is unsupported.")
    if corpus.get("tokenizer_version") != TOKENIZER_VERSION:
        raise ValueError("BM25 corpus tokenizer version is unsupported; rebuild it.")
    if corpus.get("chunk_schema_version") != chunks_document.get("schema_version"):
        raise ValueError("BM25 corpus chunk schema does not match chunks.json.")
    if corpus.get("chunks_sha256") != _sha256_file(chunks_path):
        raise ValueError("BM25 corpus is stale; rebuild it from chunks.json.")
    if corpus.get("document_id") != document_id:
        raise ValueError("BM25 corpus document ID does not match the vector index.")

    chunks = chunks_document.get("chunks", [])
    records = corpus.get("records")
    if (
        not isinstance(records, list)
        or corpus.get("chunk_count") != len(chunks)
        or len(records) != len(chunks)
    ):
        raise ValueError("BM25 corpus count does not match retrieval chunks.")
    expected_ids = [chunk.get("element_id") for chunk in chunks]
    actual_ids = [record.get("chunk_id") for record in records]
    if actual_ids != expected_ids:
        raise ValueError("BM25 corpus IDs or ordering do not match retrieval chunks.")

    for chunk, record in zip(chunks, records):
        expected_metadata = chunk_metadata(chunk, document_id)
        if record.get("metadata") != expected_metadata:
            raise ValueError(
                f"BM25 metadata does not match retrieval chunk {record['chunk_id']}."
            )
        tokens = record.get("tokens")
        if not isinstance(tokens, list) or not tokens or any(
            not isinstance(token, str) for token in tokens
        ):
            raise ValueError(
                f"BM25 record {record['chunk_id']} has invalid token data."
            )

    tokenized_documents = [record["tokens"] for record in records]
    return BM25Index(
        scorer=BM25Okapi(tokenized_documents),
        records=tuple(records),
    )


def search_bm25(
    index: BM25Index,
    query: str,
    top_k: int = 10,
) -> list[dict[str, Any]]:
    if not query.strip():
        raise ValueError("Query text must not be empty.")
    if top_k < 1:
        raise ValueError("top_k must be at least one.")
    query_tokens = tokenize(query)
    if not query_tokens:
        return []

    scores = index.scorer.get_scores(query_tokens)
    query_terms = set(query_tokens)
    ranked_indices = sorted(
        range(len(index.records)),
        key=lambda position: (-float(scores[position]), position),
    )
    results = []
    for position in ranked_indices:
        record = index.records[position]
        if query_terms.isdisjoint(record["tokens"]):
            continue
        results.append(
            {
                "chunk_id": record["chunk_id"],
                "bm25_score": float(scores[position]),
                "bm25_rank": len(results) + 1,
                "metadata": record["metadata"],
            }
        )
        if len(results) == top_k:
            break
    return results


def retrieve_hybrid(
    vector_index: PersistentVectorIndex,
    bm25_index: BM25Index,
    query: str,
    embedding_model: str,
    ollama_base_url: str,
    vector_top_k: int = 10,
    bm25_top_k: int = 10,
    top_k: int = 10,
    rrf_k: int = DEFAULT_RRF_K,
) -> list[dict[str, Any]]:
    if min(vector_top_k, bm25_top_k, top_k) < 1:
        raise ValueError("Retriever top-k values must be at least one.")
    if rrf_k < 1:
        raise ValueError("RRF k must be at least one.")

    vector_result = query_vector_index(
        vector_index,
        query,
        embedding_model,
        ollama_base_url,
        top_k=vector_top_k,
    )
    vector_ids = (vector_result.get("ids") or [[]])[0]
    vector_metadata = (vector_result.get("metadatas") or [[]])[0]
    vector_distances = (vector_result.get("distances") or [[]])[0]
    if not (
        len(vector_ids) == len(vector_metadata) == len(vector_distances)
    ):
        raise RuntimeError("Chroma returned mismatched IDs, metadata, and distances.")

    candidates: dict[str, dict[str, Any]] = {}
    for rank, (chunk_id, metadata, distance) in enumerate(
        zip(vector_ids, vector_metadata, vector_distances),
        start=1,
    ):
        candidate = candidates.setdefault(
            chunk_id,
            {
                "chunk_id": chunk_id,
                "rrf_score": 0.0,
                "vector_rank": None,
                "bm25_rank": None,
                "vector_distance": None,
                "bm25_score": None,
                "metadata": metadata,
            },
        )
        if candidate["metadata"] != metadata:
            raise ValueError(f"Retriever metadata mismatch for chunk {chunk_id}.")
        candidate["vector_rank"] = rank
        candidate["vector_distance"] = float(distance)
        candidate["rrf_score"] += 1.0 / (rrf_k + rank)

    for result in search_bm25(bm25_index, query, top_k=bm25_top_k):
        chunk_id = result["chunk_id"]
        candidate = candidates.setdefault(
            chunk_id,
            {
                "chunk_id": chunk_id,
                "rrf_score": 0.0,
                "vector_rank": None,
                "bm25_rank": None,
                "vector_distance": None,
                "bm25_score": None,
                "metadata": result["metadata"],
            },
        )
        if candidate["metadata"] != result["metadata"]:
            raise ValueError(f"Retriever metadata mismatch for chunk {chunk_id}.")
        candidate["bm25_rank"] = result["bm25_rank"]
        candidate["bm25_score"] = result["bm25_score"]
        candidate["rrf_score"] += 1.0 / (rrf_k + result["bm25_rank"])

    ranked = sorted(
        candidates.values(),
        key=lambda candidate: (-candidate["rrf_score"], candidate["chunk_id"]),
    )
    return [
        {"rank": rank, **candidate}
        for rank, candidate in enumerate(ranked[:top_k], start=1)
    ]
