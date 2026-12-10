"""Provide safe access to the source PDF and canonical preview assets."""

import json
import math
import os
from pathlib import Path
from typing import Any

import pymupdf

from ai_engine.vector_index import load_canonical_element_index


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class DocumentViewerUnavailableError(RuntimeError):
    """The source PDF or canonical viewer metadata is unavailable."""


class SourceNotFoundError(LookupError):
    """A requested citation could not be resolved to a canonical element."""


class AmbiguousSourceError(LookupError):
    """A citation resolves to more than one canonical element."""


class SourcePreviewUnavailableError(LookupError):
    """A canonical table or figure has no available preview image."""


def _resolve_path(value: str | Path, default: Path) -> Path:
    path = Path(value) if value else default
    return path if path.is_absolute() else PROJECT_ROOT / path


def _source_type(element_id: str, record: dict[str, Any]) -> str:
    record_type = record.get("type")
    if isinstance(record_type, str) and record_type:
        return record_type
    if element_id.startswith("figure-"):
        return "figure"
    if element_id.startswith("table-"):
        return "table"
    if element_id.startswith(("formula-", "formula-set-")):
        return "formula"
    return "text"


def load_document_viewer_service() -> "DocumentViewerService":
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

    try:
        chunks_document = json.loads(chunks_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise DocumentViewerUnavailableError(
            f"Unable to read document source metadata {chunks_path}: {error}"
        ) from error
    if not isinstance(chunks_document, dict):
        raise DocumentViewerUnavailableError(
            f"Document source metadata must be a JSON object: {chunks_path}"
        )

    source_pdf = os.environ.get("PDF_PATH", "").strip()
    if not source_pdf:
        source_pdf = chunks_document.get("source_pdf", "")
    if not isinstance(source_pdf, str) or not source_pdf.strip():
        raise DocumentViewerUnavailableError(
            "The retrieval chunks do not identify the source PDF."
        )
    pdf_path = _resolve_path(source_pdf, PROJECT_ROOT).resolve()
    if not pdf_path.is_file():
        raise DocumentViewerUnavailableError(
            f"The configured source PDF does not exist: {pdf_path}"
        )

    try:
        canonical_elements = load_canonical_element_index(extracted_dir)
    except (OSError, RuntimeError, TypeError, ValueError) as error:
        raise DocumentViewerUnavailableError(
            f"Unable to load canonical viewer metadata: {error}"
        ) from error

    return DocumentViewerService(
        pdf_path=pdf_path,
        extracted_dir=extracted_dir.resolve(),
        canonical_elements=canonical_elements,
    )


class DocumentViewerService:
    def __init__(
        self,
        pdf_path: str | Path,
        extracted_dir: str | Path,
        canonical_elements: dict[str, dict[str, Any]],
    ) -> None:
        self.pdf_path = Path(pdf_path).resolve()
        self.extracted_dir = Path(extracted_dir).resolve()
        self.canonical_elements = canonical_elements

    def _find_record(
        self,
        page: int,
        source_type: str,
        label: str,
    ) -> tuple[str, dict[str, Any]]:
        matches = []
        normalized_label = label.strip()
        for element_id, record in self.canonical_elements.items():
            record_page = record.get("page_number")
            if (
                record_page != page
                or _source_type(element_id, record) != source_type
            ):
                continue
            record_labels = {
                element_id,
                *(
                    value.strip()
                    for key in ("label", "figure_label", "formula_label")
                    if isinstance((value := record.get(key)), str) and value.strip()
                ),
            }
            if normalized_label in record_labels:
                matches.append((element_id, record))

        if not matches:
            raise SourceNotFoundError(
                f"No {source_type} source labelled {label!r} exists on page {page}."
            )
        if len(matches) > 1:
            raise AmbiguousSourceError(
                f"More than one {source_type} source labelled {label!r} "
                f"exists on page {page}."
            )
        return matches[0]

    def _pdf_bbox(
        self,
        page_number: int,
        record: dict[str, Any],
    ) -> list[float] | None:
        raw_bbox = record.get("bbox")
        if not isinstance(raw_bbox, (list, tuple)) or len(raw_bbox) != 4:
            return None
        if any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            for value in raw_bbox
        ):
            return None

        mupdf_bbox = pymupdf.Rect(raw_bbox)
        if mupdf_bbox.is_empty or mupdf_bbox.is_infinite:
            return None
        try:
            with pymupdf.open(self.pdf_path) as document:
                if page_number > document.page_count:
                    raise SourceNotFoundError(
                        f"Source page {page_number} is outside the PDF."
                    )
                page = document[page_number - 1]
                pdf_bbox = mupdf_bbox * ~page.transformation_matrix
        except SourceNotFoundError:
            raise
        except (OSError, RuntimeError, ValueError) as error:
            raise DocumentViewerUnavailableError(
                f"Unable to transform the source bounding box: {error}"
            ) from error
        return [float(value) for value in pdf_bbox]

    def _preview_path(
        self,
        element_id: str,
        record: dict[str, Any],
    ) -> Path | None:
        source_type = _source_type(element_id, record)
        if source_type == "figure":
            asset_root = (self.extracted_dir / "figures").resolve()
            relative_path = record.get("image_path")
        elif source_type == "table":
            asset_root = (self.extracted_dir / "tables").resolve()
            relative_path = record.get("preview_path")
        else:
            return None

        if not isinstance(relative_path, str) or not relative_path.strip():
            return None
        asset_path = (asset_root / relative_path).resolve()
        try:
            asset_path.relative_to(asset_root)
        except ValueError as error:
            raise DocumentViewerUnavailableError(
                f"Canonical preview path escapes its asset directory: {relative_path}"
            ) from error
        return asset_path if asset_path.is_file() else None

    def source_details(
        self,
        page: int,
        source_type: str,
        label: str,
    ) -> dict[str, Any]:
        element_id, record = self._find_record(page, source_type, label)
        return {
            "page": page,
            "type": source_type,
            "label": label,
            "bbox": self._pdf_bbox(page, record),
            "preview_available": self._preview_path(element_id, record) is not None,
        }

    def source_preview(self, page: int, source_type: str, label: str) -> Path:
        element_id, record = self._find_record(page, source_type, label)
        path = self._preview_path(element_id, record)
        if path is None:
            raise SourcePreviewUnavailableError(
                f"No preview image is available for {source_type} {label!r}."
            )
        return path
