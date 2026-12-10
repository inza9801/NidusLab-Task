"""Persist a tokenized BM25 corpus from validated retrieval chunks."""

import argparse
import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ai_engine.hybrid_retrieval import write_bm25_corpus


DEFAULT_CHUNKS = PROJECT_ROOT / "storage" / "extracted" / "retrieval" / "chunks.json"
DEFAULT_OUTPUT = (
    PROJECT_ROOT / "storage" / "bm25_index" / "tokenized_corpus.json"
)


def load_json(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(f"Required JSON file does not exist: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def rooted_path(path: Path) -> Path:
    return path if path.is_absolute() else PROJECT_ROOT / path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chunks", type=Path, default=DEFAULT_CHUNKS)
    parser.add_argument("--validation-report", type=Path)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(
            os.environ.get("BM25_CORPUS_PATH", str(DEFAULT_OUTPUT))
        ),
    )
    args = parser.parse_args()

    chunks_path = rooted_path(args.chunks)
    output_path = rooted_path(args.output)
    validation_report_path = args.validation_report or (
        chunks_path.parent / "validation_report.json"
    )
    validation_report = load_json(rooted_path(validation_report_path))
    if validation_report.get("status") != "passed":
        raise RuntimeError("Chunk validation must pass before building BM25.")

    chunks_document = load_json(chunks_path)
    source_pdf = chunks_document.get("source_pdf")
    if not source_pdf:
        raise ValueError("No source PDF path is recorded in chunks.json.")
    document_id = Path(source_pdf).stem
    corpus = write_bm25_corpus(
        chunks_document=chunks_document,
        chunks_path=chunks_path,
        output_path=output_path,
        document_id=document_id,
    )
    print(
        f"Persisted BM25 corpus: {corpus['chunk_count']} chunks, "
        f"tokenizer version {corpus['tokenizer_version']}."
    )
    print(f"Corpus: {output_path}")


if __name__ == "__main__":
    main()
