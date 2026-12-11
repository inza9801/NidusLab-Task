"""Build and query the persistent local Chroma vector index."""

import hashlib
import json
import math
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import chromadb


MANIFEST_VERSION = 2
EMBEDDING_DOCUMENT_VERSION = 2
DEFAULT_EMBEDDING_BATCH_SIZE = 32
EMBEDDING_SEARCH_HINTS = {
    "table": (
        "Table grid; tabular data with rows, columns, headers, cells, and values. "
        "Questions may ask about entries, comparisons, or calculations from a table."
    ),
    "figure": (
        "Figure visual; illustration, diagram, chart, plot, or graph. "
        "Questions may ask what it shows, depicts, illustrates, labels, axes, "
        "branches, relationships, conditions, or outcomes."
    ),
    "formula": (
        "Mathematical formula or equation with variables, definitions, "
        "assumptions, and worked examples. Questions may ask to explain, "
        "calculate, compute, solve, or predict using it."
    ),
}


@dataclass(frozen=True)
class PersistentVectorIndex:
    client: Any
    collection: Any
    manifest: dict[str, Any]

    def close(self) -> None:
        self.client.close()


def _sha256_file(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"Required file does not exist: {path}")
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def request_embeddings(
    texts: list[str], base_url: str, model_name: str
) -> list[list[float]]:
    if not texts:
        return []
    payload = {"model": model_name, "input": texts}
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/api/embed",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace").strip()
        raise RuntimeError(
            f"Ollama returned HTTP {error.code} while embedding: {detail}"
        ) from error
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Ollama embedding request failed: {error}") from error

    raw_embeddings = result.get("embeddings")
    if not isinstance(raw_embeddings, list) or len(raw_embeddings) != len(texts):
        raise RuntimeError("Ollama returned an unexpected embeddings response.")

    embeddings: list[list[float]] = []
    dimension = None
    for raw_vector in raw_embeddings:
        if not isinstance(raw_vector, list) or not raw_vector:
            raise RuntimeError("Ollama returned an empty or malformed embedding.")
        if dimension is None:
            dimension = len(raw_vector)
        elif len(raw_vector) != dimension:
            raise RuntimeError("Ollama returned embeddings with mixed dimensions.")
        if any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            for value in raw_vector
        ):
            raise RuntimeError("Ollama returned a non-numeric embedding value.")
        embeddings.append([float(value) for value in raw_vector])
    return embeddings


def _embed_in_batches(
    documents: list[str],
    base_url: str,
    model_name: str,
    batch_size: int,
) -> list[list[float]]:
    if batch_size < 1:
        raise ValueError("Embedding batch size must be at least one.")
    embeddings = []
    dimension = None
    for start in range(0, len(documents), batch_size):
        batch = documents[start : start + batch_size]
        batch_embeddings = request_embeddings(batch, base_url, model_name)
        if len(batch_embeddings) != len(batch):
            raise RuntimeError("Embedding count does not match the document batch.")
        batch_dimension = len(batch_embeddings[0])
        if dimension is None:
            dimension = batch_dimension
        elif batch_dimension != dimension:
            raise RuntimeError("Embedding dimensions changed between batches.")
        embeddings.extend(batch_embeddings)
    return embeddings


def _section_metadata(section: Any) -> str:
    if isinstance(section, str):
        value = section.strip()
    elif isinstance(section, dict):
        number = str(section.get("number") or "").strip()
        title = str(section.get("title") or "").strip()
        value = " ".join(part for part in (number, title) if part)
    else:
        value = ""
    if not value:
        raise ValueError("Every chunk must have a scalar section value.")
    return value


def chunk_metadata(chunk: dict[str, Any], document_id: str) -> dict[str, Any]:
    element_id = chunk.get("element_id")
    chunk_type = chunk.get("type")
    label = chunk.get("label")
    page_number = chunk.get("page_number")
    if not isinstance(element_id, str) or not element_id.strip():
        raise ValueError("Every chunk must have a stable element_id.")
    if not isinstance(chunk_type, str) or not chunk_type.strip():
        raise ValueError(f"Chunk {element_id!r} has no type.")
    if not isinstance(label, str) or not label.strip():
        raise ValueError(f"Chunk {element_id!r} has no label.")
    if (
        isinstance(page_number, bool)
        or not isinstance(page_number, int)
        or page_number < 1
    ):
        raise ValueError(f"Chunk {element_id!r} has an invalid page number.")
    return {
        "type": chunk_type,
        "section": _section_metadata(chunk.get("section")),
        "page": page_number,
        "label": label,
        "element_id": element_id,
        "document_id": document_id,
    }


def _embedding_document(chunk: dict[str, Any]) -> str:
    chunk_type = chunk["type"]
    section = _section_metadata(chunk.get("section"))
    label = chunk["label"]
    lines = [
        f"Source type: {chunk_type}.",
        f"Source label: {label}.",
        f"Section: {section}.",
    ]
    search_hints = EMBEDDING_SEARCH_HINTS.get(chunk_type)
    if search_hints:
        lines.append(search_hints)
    lines.append(chunk["content"])
    return "\n\n".join(lines)


def _manifest_identity(
    chunks_document: dict[str, Any],
    chunks_path: Path,
    source_pdf: Path,
    extraction_versions: dict[str, Any],
    collection_name: str,
    embedding_model: str,
) -> dict[str, Any]:
    if not chunks_document.get("schema_version"):
        raise ValueError("Retrieval chunks have no schema_version.")
    return {
        "manifest_version": MANIFEST_VERSION,
        "source_pdf": source_pdf.name,
        "source_pdf_sha256": _sha256_file(source_pdf),
        "chunks_sha256": _sha256_file(chunks_path),
        "chunk_schema_version": chunks_document["schema_version"],
        "extraction_schema_versions": extraction_versions,
        "chunk_count": len(chunks_document["chunks"]),
        "embedding_model": embedding_model,
        "embedding_document_version": EMBEDDING_DOCUMENT_VERSION,
        "collection_name": collection_name,
        "document_id": source_pdf.stem,
    }


def _collection_exists(client: Any, collection_name: str) -> bool:
    return any(
        item == collection_name
        if isinstance(item, str)
        else getattr(item, "name", None) == collection_name
        for item in client.list_collections()
    )


def _verify_collection(collection: Any, manifest: dict[str, Any]) -> None:
    if collection.count() != manifest["chunk_count"]:
        raise RuntimeError(
            "Chroma collection count does not match its manifest; rebuild the index."
        )
    if manifest["chunk_count"] == 0:
        raise RuntimeError("The manifest describes an empty vector collection.")
    sample = collection.get(limit=1, include=["embeddings"])
    vectors = sample.get("embeddings")
    if vectors is None or len(vectors) != 1:
        raise RuntimeError("Could not verify the stored embedding dimension.")
    if len(vectors[0]) != manifest["embedding_dimension"]:
        raise RuntimeError("Stored embedding dimension does not match the manifest.")


def load_vector_index(persist_dir: Path, collection_name: str) -> PersistentVectorIndex:
    manifest_path = persist_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Vector index manifest does not exist: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("collection_name") != collection_name:
        raise ValueError(
            f"Manifest collection {manifest.get('collection_name')!r} does not match "
            f"requested collection {collection_name!r}."
        )

    client = chromadb.PersistentClient(path=str(persist_dir))
    if not _collection_exists(client, collection_name):
        raise RuntimeError(f"Chroma collection {collection_name!r} does not exist.")
    collection = client.get_collection(
        name=collection_name,
        embedding_function=None,
    )
    _verify_collection(collection, manifest)
    return PersistentVectorIndex(
        client=client,
        collection=collection,
        manifest=manifest,
    )


def build_or_reuse_index(
    chunks_document: dict[str, Any],
    chunks_path: Path,
    source_pdf: Path,
    extraction_versions: dict[str, Any],
    persist_dir: Path,
    collection_name: str,
    embedding_model: str,
    ollama_base_url: str,
    rebuild: bool = False,
    batch_size: int = DEFAULT_EMBEDDING_BATCH_SIZE,
) -> tuple[PersistentVectorIndex, str]:
    chunks = chunks_document.get("chunks")
    if not isinstance(chunks, list) or not chunks:
        raise ValueError("Retrieval chunks must contain a non-empty chunks array.")
    if chunks_document.get("chunk_count") != len(chunks):
        raise ValueError("Retrieval chunk_count does not match the chunks array.")
    if not embedding_model.strip() or not collection_name.strip():
        raise ValueError("Embedding model and collection name must not be empty.")

    source_pdf = source_pdf.resolve()
    chunks_path = chunks_path.resolve()
    persist_dir.mkdir(parents=True, exist_ok=True)
    identity = _manifest_identity(
        chunks_document,
        chunks_path,
        source_pdf,
        extraction_versions,
        collection_name,
        embedding_model,
    )
    client = chromadb.PersistentClient(path=str(persist_dir))
    manifest_path = persist_dir / "manifest.json"
    exists = _collection_exists(client, collection_name)

    if exists and not rebuild:
        if not manifest_path.is_file():
            raise RuntimeError(
                "A Chroma collection exists without a manifest; use --rebuild."
            )
        current_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        changed_fields = [
            key
            for key, value in identity.items()
            if current_manifest.get(key) != value
        ]
        if changed_fields:
            raise RuntimeError(
                "The existing vector index is stale "
                f"({', '.join(changed_fields)}); use --rebuild."
            )
        collection = client.get_collection(
            name=collection_name,
            embedding_function=None,
        )
        _verify_collection(collection, current_manifest)
        return (
            PersistentVectorIndex(
                client=client,
                collection=collection,
                manifest=current_manifest,
            ),
            "reused",
        )

    if exists:
        client.delete_collection(name=collection_name)

    ids = []
    documents = []
    metadatas = []
    seen_ids = set()
    for chunk in chunks:
        chunk_id = chunk.get("element_id")
        content = chunk.get("content")
        if chunk_id in seen_ids:
            raise ValueError(f"Duplicate stable chunk ID: {chunk_id!r}")
        if not isinstance(content, str) or not content.strip():
            raise ValueError(f"Chunk {chunk_id!r} has empty content.")
        seen_ids.add(chunk_id)
        ids.append(chunk_id)
        documents.append(_embedding_document(chunk))
        metadatas.append(chunk_metadata(chunk, identity["document_id"]))

    embeddings = _embed_in_batches(
        documents,
        ollama_base_url,
        embedding_model,
        batch_size,
    )
    if len(embeddings) != len(chunks):
        raise RuntimeError("Embedding count does not match the chunks array.")
    embedding_dimension = len(embeddings[0])
    collection = client.create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
        embedding_function=None,
    )
    collection.upsert(
        ids=ids,
        embeddings=embeddings,
        documents=documents,
        metadatas=metadatas,
    )
    manifest = {
        **identity,
        "embedding_dimension": embedding_dimension,
        "build_timestamp_utc": datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z"),
    }
    temporary_path = manifest_path.with_suffix(".tmp")
    temporary_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary_path.replace(manifest_path)
    _verify_collection(collection, manifest)
    return (
        PersistentVectorIndex(
            client=client,
            collection=collection,
            manifest=manifest,
        ),
        "built",
    )


def query_vector_index(
    index: PersistentVectorIndex,
    query: str,
    embedding_model: str,
    ollama_base_url: str,
    top_k: int = 5,
) -> dict[str, Any]:
    if not query.strip():
        raise ValueError("Query text must not be empty.")
    if top_k < 1:
        raise ValueError("top_k must be at least one.")
    query_embeddings = request_embeddings(
        [query],
        ollama_base_url,
        embedding_model,
    )
    if len(query_embeddings[0]) != index.manifest["embedding_dimension"]:
        raise RuntimeError("Query embedding dimension does not match the index.")
    result_count = min(top_k, index.collection.count())
    return index.collection.query(
        query_embeddings=query_embeddings,
        n_results=result_count,
        include=["documents", "metadatas", "distances"],
    )


def load_canonical_element_index(extracted_dir: Path) -> dict[str, dict[str, Any]]:
    def load(name: str) -> dict[str, Any]:
        path = extracted_dir / name
        if not path.is_file():
            raise FileNotFoundError(f"Canonical source file does not exist: {path}")
        return json.loads(path.read_text(encoding="utf-8"))

    canonical = load("canonical_text.json")
    tables = load("tables/table_elements.json")
    figures = load("figures/figure_elements.json")
    formulas = load("formulas/formula_elements.json")
    records: dict[str, dict[str, Any]] = {}

    def add(record: dict[str, Any]) -> None:
        element_id = record.get("element_id")
        if isinstance(element_id, str):
            if element_id in records:
                raise ValueError(f"Duplicate canonical element ID: {element_id}")
            records[element_id] = record

    for page in canonical["pages"]:
        for record in page.get("elements", []) + page.get("non_text_candidates", []):
            add(record)
    for table in tables["tables"]:
        add(table)
    for figure in figures["figures"]:
        add(figure)
    for formula in formulas["formula_elements"]:
        add(formula)
        for example in formula.get("worked_examples", []):
            add(example)
    for example in formulas.get("standalone_worked_examples", []):
        add(example)
    return records


def resolve_query_results(
    result: dict[str, Any],
    chunks_document: dict[str, Any],
    canonical_elements: dict[str, dict[str, Any]],
    document_id: str,
) -> list[dict[str, Any]]:
    chunks_by_id = {chunk["element_id"]: chunk for chunk in chunks_document["chunks"]}
    ids_by_query = result.get("ids", [])
    if not ids_by_query:
        return []
    ids = ids_by_query[0]
    metadatas_by_query = result.get("metadatas") or [[]]
    metadatas = metadatas_by_query[0]
    if len(ids) != len(metadatas):
        raise RuntimeError("Chroma returned mismatched IDs and metadata.")

    resolved = []
    for chunk_id, metadata in zip(ids, metadatas):
        chunk = chunks_by_id.get(chunk_id)
        if chunk is None:
            raise KeyError(f"Retrieved chunk ID is absent from chunks.json: {chunk_id}")
        expected_metadata = chunk_metadata(chunk, document_id)
        if metadata != expected_metadata:
            raise ValueError(f"Chroma metadata does not match chunk {chunk_id}.")
        source_linkage = chunk.get("source_linkage", {})
        source_ids = list(source_linkage.get("source_element_ids", []))
        source_ids.extend(source_linkage.get("source_table_ids", []))
        if chunk_id in canonical_elements:
            source_ids.append(chunk_id)
        source_ids = list(dict.fromkeys(source_ids))
        if not source_ids:
            raise ValueError(f"Chunk {chunk_id} has no canonical source linkage.")
        missing_ids = [source_id for source_id in source_ids if source_id not in canonical_elements]
        if missing_ids:
            raise KeyError(
                f"Chunk {chunk_id} refers to missing canonical IDs: {missing_ids}"
            )
        resolved.append(
            {
                "chunk_id": chunk_id,
                "metadata": metadata,
                "chunk": chunk,
                "canonical_sources": [
                    canonical_elements[source_id] for source_id in source_ids
                ],
            }
        )
    return resolved
