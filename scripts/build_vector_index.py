"""Build or verify the local ChromaDB index for validated retrieval chunks."""

import argparse
import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ai_engine.vector_index import (
    build_or_reuse_index,
    load_canonical_element_index,
    query_vector_index,
    resolve_query_results,
)


DEFAULT_CHUNKS = PROJECT_ROOT / "storage" / "extracted" / "retrieval" / "chunks.json"
DEFAULT_EXTRACTED_DIR = PROJECT_ROOT / "storage" / "extracted"
DEFAULT_PERSIST_DIR = PROJECT_ROOT / "storage" / "vector_index"
DEFAULT_COLLECTION = "niduslab_ml_essentials"
DEFAULT_MODEL = "nomic-embed-text:v1.5"
DEFAULT_OLLAMA_URL = "http://localhost:11434"
DEFAULT_VERIFY_QUERY = "What does the average of the five cross-validation scores represent?"


def _load_json(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(f"Required JSON file does not exist: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _path_from_setting(value: str | Path, root: Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def _extraction_versions(extracted_dir: Path) -> dict:
    files = {
        "canonical_text": "canonical_text.json",
        "tables": "tables/table_elements.json",
        "figures": "figures/figure_elements.json",
        "formulas": "formulas/formula_elements.json",
    }
    return {
        name: _load_json(extracted_dir / relative_path).get("schema_version")
        for name, relative_path in files.items()
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chunks", type=Path, default=DEFAULT_CHUNKS)
    parser.add_argument("--source-pdf", type=Path)
    parser.add_argument(
        "--extracted-dir",
        type=Path,
        default=DEFAULT_EXTRACTED_DIR,
    )
    parser.add_argument("--validation-report", type=Path)
    parser.add_argument(
        "--persist-dir",
        type=Path,
        default=Path(os.environ.get("CHROMA_PERSIST_DIR", str(DEFAULT_PERSIST_DIR))),
    )
    parser.add_argument(
        "--collection",
        default=os.environ.get("CHROMA_COLLECTION", DEFAULT_COLLECTION),
    )
    parser.add_argument(
        "--embedding-model",
        default=os.environ.get("EMBEDDING_MODEL", DEFAULT_MODEL),
    )
    parser.add_argument(
        "--ollama-url",
        default=os.environ.get("OLLAMA_BASE_URL", DEFAULT_OLLAMA_URL),
    )
    parser.add_argument(
        "--verify-query",
        default=DEFAULT_VERIFY_QUERY,
        help="Run this query after building and verify its canonical source mappings.",
    )
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Delete and rebuild the selected collection, embedding all chunks again.",
    )
    args = parser.parse_args()

    chunks_path = _path_from_setting(args.chunks, PROJECT_ROOT)
    extracted_dir = _path_from_setting(args.extracted_dir, PROJECT_ROOT)
    persist_dir = _path_from_setting(args.persist_dir, PROJECT_ROOT)
    validation_report_path = args.validation_report or (
        chunks_path.parent / "validation_report.json"
    )
    validation_report_path = _path_from_setting(
        validation_report_path,
        PROJECT_ROOT,
    )
    validation_report = _load_json(validation_report_path)
    if validation_report.get("status") != "passed":
        raise RuntimeError(
            f"Chunk validation must pass before indexing: {validation_report_path}"
        )

    chunks_document = _load_json(chunks_path)
    source_pdf_setting = args.source_pdf or chunks_document.get("source_pdf")
    if not source_pdf_setting:
        raise ValueError("No source PDF path is recorded in chunks.json.")
    source_pdf = _path_from_setting(source_pdf_setting, PROJECT_ROOT)
    versions = _extraction_versions(extracted_dir)
    index, status = build_or_reuse_index(
        chunks_document=chunks_document,
        chunks_path=chunks_path,
        source_pdf=source_pdf,
        extraction_versions=versions,
        persist_dir=persist_dir,
        collection_name=args.collection,
        embedding_model=args.embedding_model,
        ollama_base_url=args.ollama_url,
        rebuild=args.rebuild,
    )

    print(
        f"Vector index {status}: {index.collection.count()} chunks, "
        f"{index.manifest['embedding_dimension']} dimensions, "
        f"model {index.manifest['embedding_model']}."
    )
    print(f"Manifest: {persist_dir / 'manifest.json'}")

    try:
        query_result = query_vector_index(
            index=index,
            query=args.verify_query,
            embedding_model=args.embedding_model,
            ollama_base_url=args.ollama_url,
            top_k=args.top_k,
        )
        canonical_elements = load_canonical_element_index(extracted_dir)
        resolved = resolve_query_results(
            result=query_result,
            chunks_document=chunks_document,
            canonical_elements=canonical_elements,
            document_id=index.manifest["document_id"],
        )
        if not resolved:
            raise RuntimeError(
                "Verification query returned no canonical source mappings."
            )
        print(f"Verified query: {args.verify_query}")
        for item in resolved:
            source_ids = [
                source["element_id"] for source in item["canonical_sources"]
            ]
            print(
                f"- {item['chunk_id']} | page {item['metadata']['page']} | "
                f"{item['metadata']['type']} | canonical sources: "
                f"{', '.join(source_ids)}"
            )
    finally:
        index.close()


if __name__ == "__main__":
    main()
