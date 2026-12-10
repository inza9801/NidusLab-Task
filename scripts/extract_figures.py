"""Extract caption-linked figure crops and grounded visual descriptions."""

import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pymupdf


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CANONICAL_PATH = PROJECT_ROOT / "storage" / "extracted" / "canonical_text.json"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "storage" / "extracted" / "figures"
VISION_MODEL = os.environ.get("VISION_MODEL", "qwen2.5vl:3b")
OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
VISION_TIMEOUT_SECONDS = 300
REGION_SEARCH_HEIGHT = 400.0
MAX_CAPTION_GAP = 100.0
CLUSTER_GAP = 10.0
FIGURE_MARGIN = 12.0
NEARBY_LABEL_GAP = 16.0
SIDE_LABEL_GAP = 40.0

DESCRIPTION_FIELDS = (
    "components",
    "labels",
    "branches_edges",
    "conditions",
    "axes_units_legend",
    "outcomes",
    "uncertainties",
)
WORD_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)


def rounded_bbox(bbox: Any) -> list[float]:
    return [round(float(value), 2) for value in bbox]


def boxes_intersect_with_gap(
    first: tuple[float, float, float, float],
    second: tuple[float, float, float, float],
    gap: float,
) -> bool:
    return (
        first[0] <= second[2] + gap
        and first[2] >= second[0] - gap
        and first[1] <= second[3] + gap
        and first[3] >= second[1] - gap
    )


def find_figure_region(
    page: pymupdf.Page, caption_bbox: list[float]
) -> tuple[list[float] | None, dict[str, int]]:
    caption_top = caption_bbox[1]
    search_top = max(0.0, caption_top - REGION_SEARCH_HEIGHT)
    boxes: list[tuple[float, float, float, float]] = []
    box_types: list[str] = []

    for drawing in page.get_drawings():
        rect = tuple(float(value) for value in drawing["rect"])
        width = rect[2] - rect[0]
        height = rect[3] - rect[1]
        if (
            rect[3] < search_top
            or rect[1] > caption_top + 2
            or rect[3] > caption_top + 2
            or width < 0.5
            or height < 0.5
        ):
            continue
        if width > page.rect.width * 0.7 and height < 1.5:
            continue
        if height > page.rect.height * 0.7 and width < 1.5:
            continue
        boxes.append(rect)
        box_types.append("vector")

    image_blocks = page.get_image_info()
    for image in image_blocks:
        rect = tuple(float(value) for value in image["bbox"])
        if (
            rect[3] >= search_top
            and rect[1] <= caption_top + 2
            and rect[3] <= caption_top + 2
        ):
            boxes.append(rect)
            box_types.append("image")

    evidence = {"vector_drawing_count": 0, "image_block_count": 0}
    if not boxes:
        return None, evidence

    parents = list(range(len(boxes)))

    def find_root(index: int) -> int:
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    for index, box in enumerate(boxes):
        for other_index in range(index):
            if boxes_intersect_with_gap(box, boxes[other_index], CLUSTER_GAP):
                root = find_root(index)
                other_root = find_root(other_index)
                if root != other_root:
                    parents[root] = other_root

    groups: dict[int, list[int]] = {}
    for index, box in enumerate(boxes):
        groups.setdefault(find_root(index), []).append(index)

    candidates = []
    for root, group in groups.items():
        group_boxes = [boxes[index] for index in group]
        x0 = min(box[0] for box in group_boxes)
        y0 = min(box[1] for box in group_boxes)
        x1 = max(box[2] for box in group_boxes)
        y1 = max(box[3] for box in group_boxes)
        width = x1 - x0
        height = y1 - y0
        caption_gap = caption_top - y1
        if (
            width >= page.rect.width * 0.22
            and height >= 20
            and 0 <= caption_gap <= MAX_CAPTION_GAP
        ):
            candidates.append(
                (caption_gap, -(width * height), root, (x0, y0, x1, y1))
            )

    if not candidates:
        return None, evidence

    _, _, selected_root, selected = min(candidates)
    evidence["vector_drawing_count"] = sum(
        box_types[index] == "vector" for index in groups[selected_root]
    )
    evidence["image_block_count"] = sum(
        box_types[index] == "image" for index in groups[selected_root]
    )
    region = pymupdf.Rect(*selected)
    caption_rect = pymupdf.Rect(*caption_bbox)
    nearby = pymupdf.Rect(
        region.x0 - NEARBY_LABEL_GAP,
        region.y0 - NEARBY_LABEL_GAP,
        region.x1 + NEARBY_LABEL_GAP,
        region.y1 + NEARBY_LABEL_GAP,
    )
    for block in page.get_text("dict")["blocks"]:
        if block.get("type") != 0:
            continue
        text_rect = pymupdf.Rect(*block["bbox"])
        if text_rect.intersects(caption_rect) or text_rect.height > 20:
            continue
        if not text_rect.intersects(nearby):
            continue
        center_x = (text_rect.x0 + text_rect.x1) / 2
        if not (
            region.x0 - SIDE_LABEL_GAP
            <= center_x
            <= region.x1 + SIDE_LABEL_GAP
        ):
            continue
        region.include_rect(text_rect)
    region.x0 = max(0.0, region.x0 - FIGURE_MARGIN)
    region.y0 = max(0.0, region.y0 - FIGURE_MARGIN)
    region.x1 = min(page.rect.width, region.x1 + FIGURE_MARGIN)
    region.y1 = min(
        page.rect.height,
        region.y1 + FIGURE_MARGIN,
        caption_top - 2,
    )
    return rounded_bbox(region), evidence


def get_caption_context(
    pages: list[dict[str, Any]], target_page: int, target_order: int
) -> dict[str, Any]:
    context = {"chapter": None, "section": None, "subsection": None}
    for page in pages:
        page_number = page["page_number"]
        if page_number > target_page:
            break
        elements_by_order = {
            element["reading_order"]: element for element in page["elements"]
        }
        records = sorted(
            page["elements"] + page["non_text_candidates"],
            key=lambda record: record["reading_order"],
        )
        for record in records:
            if page_number == target_page and record["reading_order"] >= target_order:
                break
            element = elements_by_order.get(record["reading_order"])
            if element is not None:
                context = {
                    "chapter": element.get("chapter"),
                    "section": element.get("section"),
                    "subsection": element.get("subsection"),
                }
    return context


def extract_region_text(page: pymupdf.Page, bbox: list[float]) -> str:
    return "\n".join(
        line.strip()
        for line in page.get_text("text", clip=pymupdf.Rect(*bbox)).splitlines()
        if line.strip()
    )


def needs_ocr(native_text: str, image_block_count: int) -> bool:
    meaningful_word_count = len(WORD_RE.findall(native_text))
    return meaningful_word_count < 3 or (
        image_block_count > 0 and meaningful_word_count < 8
    )


def run_tesseract(crop_path: Path, executable: str) -> str:
    result = subprocess.run(
        [executable, str(crop_path), "stdout", "--psm", "11"],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=45,
    )
    if result.returncode:
        raise RuntimeError(
            f"Tesseract exited with status {result.returncode}: "
            f"{result.stderr.strip()}"
        )
    return result.stdout.strip()


def check_ollama_model(base_url: str, model_name: str) -> str | None:
    request = urllib.request.Request(f"{base_url}/api/tags", method="GET")
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        return f"Ollama returned HTTP {error.code} while listing models."
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
        return f"Could not query Ollama at {base_url}: {error}"

    models = {
        item.get("name") or item.get("model")
        for item in payload.get("models", [])
    }
    if model_name not in models:
        return f"Model {model_name!r} is not present in the local Ollama model list."
    return None


def build_vision_prompt(caption: str) -> str:
    return (
        "Describe only what is visibly supported by this cropped figure. "
        "Treat the caption as context, not proof of details that cannot be seen. "
        "Transcribe legible labels and numbers. Do not infer missing labels, "
        "causal relationships, or connections. Put ambiguity and unreadable text "
        "in uncertainties. Return one JSON object with these keys, each a list "
        "of strings: components, labels, branches_edges, conditions, "
        "axes_units_legend, outcomes, uncertainties. For a category with no "
        "visible evidence, return an empty list. Caption: "
        f"{caption}"
    )


def call_vision_model(
    crop_path: Path, caption: str, base_url: str, model_name: str
) -> str:
    image_data = base64.b64encode(crop_path.read_bytes()).decode("ascii")
    payload = {
        "model": model_name,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0},
        "messages": [
            {
                "role": "user",
                "content": build_vision_prompt(caption),
                "images": [image_data],
            }
        ],
    }
    request = urllib.request.Request(
        f"{base_url}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(
            request, timeout=VISION_TIMEOUT_SECONDS
        ) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"Ollama returned HTTP {error.code}: {detail}") from error
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Ollama vision request failed: {error}") from error

    content = result.get("message", {}).get("content")
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("Ollama returned no description content.")
    return content


def parse_description(raw_response: str) -> dict[str, list[str]]:
    description = json.loads(raw_response)
    if not isinstance(description, dict):
        raise ValueError("Vision response must be a JSON object.")
    normalized = {}
    for field in DESCRIPTION_FIELDS:
        values = description.get(field)
        if not isinstance(values, list) or not all(
            isinstance(value, str) for value in values
        ):
            raise ValueError(
                f"Vision response field {field!r} must be a list of strings."
            )
        normalized[field] = values
    return normalized


def omit_numeric_only_edges(description: dict[str, list[str]]) -> list[str]:
    invalid_edges = [
        edge for edge in description["branches_edges"] if edge.strip().isdigit()
    ]
    if invalid_edges:
        description["branches_edges"] = [
            edge
            for edge in description["branches_edges"]
            if not edge.strip().isdigit()
        ]
        description["uncertainties"].append(
            "Numeric-only branch/edge entries were omitted; review the original crop."
        )
    return invalid_edges


def _comparison_phrase(value: str) -> str:
    normalized = value.replace("²", "2").casefold()
    normalized = re.sub(
        r"(?<=[a-z])[-\u2010-\u2015\u2212]\s*(?=[a-z])",
        "",
        normalized,
    )
    tokens = WORD_RE.findall(normalized)
    if not any(len(token) > 1 and not token.isdigit() for token in tokens):
        return ""
    return " ".join(token for token in tokens if len(token) > 1 or token.isdigit())


def _contains_comparison_phrase(phrase: str, corpus: str) -> bool:
    return f" {phrase} " in f" {corpus} "


def compare_text_to_description(
    text: str,
    description: dict[str, list[str]],
    caption: str = "",
) -> dict[str, Any]:
    unwrapped_text = re.sub(
        r"(?<=[a-z])[-\u2010-\u2015\u2212]\s*\n\s*(?=[a-z])",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text_lines = []
    for line in unwrapped_text.splitlines():
        normalized = _comparison_phrase(line)
        if normalized:
            text_lines.append((line.strip(), normalized))

    description_values = [
        value for field in DESCRIPTION_FIELDS for value in description[field]
    ]
    description_phrases = [
        phrase
        for phrase in (_comparison_phrase(value) for value in description_values)
        if phrase
    ]
    caption_phrase = _comparison_phrase(caption)
    description_corpus = " ".join(description_phrases + [caption_phrase])
    text_corpus = " ".join(
        phrase for _, phrase in text_lines
    ) + " " + caption_phrase

    missing_lines = [
        original
        for original, phrase in text_lines
        if not _contains_comparison_phrase(phrase, description_corpus)
    ]
    extra_labels = []
    for label in description["labels"] + description["axes_units_legend"]:
        phrase = _comparison_phrase(label)
        if phrase and not _contains_comparison_phrase(phrase, text_corpus):
            extra_labels.append(label)

    description_text = " ".join(description_values)
    has_replacement_character = "\ufffd" in text or "\ufffd" in description_text
    if not text.strip() or has_replacement_character:
        status = "unreadable"
    elif missing_lines or extra_labels:
        status = "disagreement"
    else:
        status = "consistent"
    return {
        "status": status,
        "text_lines_not_supported_by_description_or_caption": missing_lines,
        "description_labels_not_supported_by_text_or_caption": extra_labels,
    }


def make_figure_element(
    *,
    caption: dict[str, Any],
    context: dict[str, Any],
    bbox: list[float] | None,
    crop_path: str | None,
    layout_evidence: dict[str, int],
    native_text: str,
    text_evidence: dict[str, Any],
    description: dict[str, list[str]] | None,
    raw_vision_response: str | None,
    comparison: dict[str, Any],
    processing_status: str,
    manual_review: bool,
) -> dict[str, Any]:
    return {
        "element_id": f"figure-{caption['label']}",
        "figure_label": caption["label"],
        "caption": caption["text"],
        "page_number": caption["page_number"],
        "chapter": context.get("chapter"),
        "section": context.get("section"),
        "subsection": context.get("subsection"),
        "bbox": bbox,
        "image_path": crop_path,
        "layout_evidence": layout_evidence,
        "text_evidence": {
            "source": text_evidence["source"],
            "status": text_evidence["status"],
            "ocr_status": text_evidence.get("ocr_status", "not_needed"),
            "text": text_evidence["text"],
            "native_pdf_text": native_text,
        },
        "description": description,
        "raw_vision_response": raw_vision_response,
        "comparison": comparison,
        "processing_status": processing_status,
        "manual_review": manual_review,
    }


def _report_figure(item: dict[str, Any]) -> dict[str, Any]:
    comparison = item.get("comparison", {})
    description = item.get("description") or {}
    text_evidence = item.get("text_evidence", {})
    return {
        "figure_label": item["figure_label"],
        "page_number": item["page_number"],
        "processing_status": item["processing_status"],
        "comparison_status": comparison.get("status", "unavailable"),
        "manual_review": item["manual_review"],
        "image_path": item.get("image_path"),
        "text_source": comparison.get(
            "text_source", text_evidence.get("source", "unknown")
        ),
        "text_evidence_status": text_evidence.get("status", "unknown"),
        "text_lines_not_supported_by_description_or_caption": comparison.get(
            "text_lines_not_supported_by_description_or_caption", []
        ),
        "description_labels_not_supported_by_text_or_caption": comparison.get(
            "description_labels_not_supported_by_text_or_caption", []
        ),
        "uncertainties": description.get("uncertainties", []),
    }


def build_report_from_figure_document(
    figure_document: dict[str, Any],
    failures: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    figures = [_report_figure(item) for item in figure_document["figures"]]
    ocr_statuses = [
        item.get("text_evidence", {}).get("ocr_status", "not_needed")
        for item in figure_document["figures"]
    ]
    if failures is None:
        failures = []
        for figure in figures:
            if figure["comparison_status"] in ("disagreement", "unreadable"):
                failures.append(
                    {
                        "figure_label": figure["figure_label"],
                        "page_number": figure["page_number"],
                        "stage": "text_comparison",
                        "error": figure["comparison_status"],
                    }
                )
            if any(
                "Numeric-only branch/edge entries were omitted" in note
                for note in figure["uncertainties"]
            ):
                failures.append(
                    {
                        "figure_label": figure["figure_label"],
                        "page_number": figure["page_number"],
                        "stage": "description_validation",
                        "error": (
                            "Numeric-only branch/edge entries were omitted; "
                            "review the original crop."
                        ),
                    }
                )

    return {
        "source_pdf": figure_document["source_pdf"],
        "pages_scanned": figure_document["page_count"],
        "figure_caption_count": figure_document["count"],
        "figure_count": len(figures),
        "vision_model": figure_document["vision_model"],
        "vision_success_count": sum(
            item["processing_status"] == "described"
            for item in figure_document["figures"]
        ),
        "ocr_attempt_count": sum(
            status in ("attempted", "completed", "failed", "unreadable")
            for status in ocr_statuses
        ),
        "ocr_failure_count": sum(
            status in ("unavailable", "failed", "unreadable")
            for status in ocr_statuses
        ),
        "manual_review_count": sum(item["manual_review"] for item in figures),
        "raw_response_missing_count": sum(
            item.get("raw_vision_response") is None
            for item in figure_document["figures"]
        ),
        "figures": figures,
        "failures": failures,
        "limitations": [
            "Vector clusters are associated with captions by page geometry; verify each stored crop before relying on its description.",
            "PDF text-layer extraction is preferred over OCR when figure labels are selectable; Tesseract is attempted only when native text is insufficient.",
            "Vision descriptions are grounded to the crop and should be manually reviewed when text disagreement, unreadable content, or uncertainty is flagged.",
        ],
    }


def process_figures(
    pdf_path: Path,
    canonical_path: Path,
    canonical: dict[str, Any],
    output_dir: Path,
    base_url: str,
    model_name: str,
    tesseract_command: str | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    figures = [
        candidate
        for page in canonical["pages"]
        for candidate in page["non_text_candidates"]
        if candidate["candidate_type"] == "figure_caption"
    ]
    crop_dir = output_dir / "crops"
    crop_dir.mkdir(parents=True, exist_ok=True)
    model_error = check_ollama_model(base_url, model_name)
    inventory = []
    failures = []
    vision_success_count = 0
    ocr_attempt_count = 0
    ocr_failure_count = 0

    with pymupdf.open(pdf_path) as document:
        if len(document) != canonical["page_count"]:
            raise ValueError("PDF page count does not match canonical text JSON.")

        for caption in figures:
            page_number = caption["page_number"]
            page = document[page_number - 1]
            bbox, layout_evidence = find_figure_region(page, caption["bbox"])
            context = get_caption_context(
                canonical["pages"], page_number, caption["reading_order"]
            )
            if bbox is None:
                message = (
                    "No caption-adjacent image/vector cluster met the figure "
                    "region criteria."
                )
                failures.append(
                    {
                        "figure_label": caption["label"],
                        "page_number": page_number,
                        "stage": "region_detection",
                        "error": message,
                    }
                )
                inventory.append(
                    make_figure_element(
                        caption=caption,
                        context=context,
                        bbox=None,
                        crop_path=None,
                        layout_evidence=layout_evidence,
                        native_text="",
                        text_evidence={
                            "source": "none",
                            "status": "unavailable",
                            "ocr_status": "not_needed",
                            "text": "",
                        },
                        description=None,
                        raw_vision_response=None,
                        comparison={"status": "unavailable"},
                        processing_status="region_detection_failed",
                        manual_review=True,
                    )
                )
                continue

            safe_label = re.sub(r"[^A-Za-z0-9._-]", "_", caption["label"])
            crop_name = f"figure_{safe_label}_page_{page_number}.png"
            crop_file = crop_dir / crop_name
            page.get_pixmap(
                matrix=pymupdf.Matrix(2, 2),
                clip=pymupdf.Rect(*bbox),
                alpha=False,
            ).save(crop_file)

            native_text = extract_region_text(page, bbox)
            text = native_text
            text_source = "native_pdf_text"
            text_status = "available" if native_text else "unavailable"
            ocr_status = "not_needed"
            ocr_needed = needs_ocr(native_text, layout_evidence["image_block_count"])
            if ocr_needed:
                if tesseract_command is None:
                    text_status = "ocr_unavailable"
                    ocr_status = "unavailable"
                    ocr_failure_count += 1
                    failures.append(
                        {
                            "figure_label": caption["label"],
                            "page_number": page_number,
                            "stage": "ocr",
                            "error": "Figure text needs OCR, but Tesseract is unavailable.",
                        }
                    )
                else:
                    ocr_attempt_count += 1
                    ocr_status = "attempted"
                    try:
                        text = run_tesseract(crop_file, tesseract_command)
                        text_source = "tesseract"
                        text_status = "available" if text else "unreadable"
                        ocr_status = "completed" if text else "unreadable"
                    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
                        text_status = "failed"
                        ocr_status = "failed"
                        ocr_failure_count += 1
                        failures.append(
                            {
                                "figure_label": caption["label"],
                                "page_number": page_number,
                                "stage": "ocr",
                                "error": str(error),
                            }
                        )

            description = None
            raw_response = None
            comparison = {
                "status": "vision_unavailable",
                "text_source": text_source,
            }
            processing_status = "vision_unavailable"
            if model_error:
                failures.append(
                    {
                        "figure_label": caption["label"],
                        "page_number": page_number,
                        "stage": "vision",
                        "error": model_error,
                    }
                )
            else:
                try:
                    raw_response = call_vision_model(
                        crop_file, caption["text"], base_url, model_name
                    )
                    description = parse_description(raw_response)
                    numeric_only_edges = omit_numeric_only_edges(description)
                    if numeric_only_edges:
                        failures.append(
                            {
                                "figure_label": caption["label"],
                                "page_number": page_number,
                                "stage": "description_validation",
                                "error": (
                                    "Omitted numeric-only branch/edge entries: "
                                    + ", ".join(numeric_only_edges)
                                ),
                            }
                        )
                    comparison = compare_text_to_description(
                        text, description, caption["text"]
                    )
                    comparison["text_source"] = text_source
                    processing_status = "described"
                    vision_success_count += 1
                    if comparison["status"] in ("disagreement", "unreadable"):
                        failures.append(
                            {
                                "figure_label": caption["label"],
                                "page_number": page_number,
                                "stage": "text_comparison",
                                "error": comparison["status"],
                            }
                        )
                except (RuntimeError, ValueError, KeyError) as error:
                    processing_status = "vision_failed"
                    failures.append(
                        {
                            "figure_label": caption["label"],
                            "page_number": page_number,
                            "stage": "vision",
                            "error": str(error),
                        }
                    )

            manual_review = (
                processing_status != "described"
                or text_status in ("unavailable", "ocr_unavailable", "failed", "unreadable")
                or comparison["status"] in ("disagreement", "unreadable")
                or bool(description and description["uncertainties"])
            )
            inventory.append(
                make_figure_element(
                    caption=caption,
                    context=context,
                    bbox=bbox,
                    crop_path=(Path("crops") / crop_name).as_posix(),
                    layout_evidence=layout_evidence,
                    native_text=native_text,
                    text_evidence={
                        "source": text_source,
                        "status": text_status,
                        "ocr_status": ocr_status,
                        "text": text,
                    },
                    description=description,
                    raw_vision_response=raw_response,
                    comparison=comparison,
                    processing_status=processing_status,
                    manual_review=manual_review,
                )
            )

    figure_document = {
        "schema_version": 1,
        "source_pdf": str(pdf_path.resolve()),
        "source_canonical_json": str(canonical_path.resolve()),
        "page_count": canonical["page_count"],
        "count": len(inventory),
        "vision_model": model_name,
        "figures": inventory,
    }
    report = build_report_from_figure_document(figure_document, failures)
    report["ocr_attempt_count"] = ocr_attempt_count
    report["ocr_failure_count"] = ocr_failure_count
    return figure_document, report


def build_report_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Figure extraction report",
        "",
        f"- PDF pages scanned: {report['pages_scanned']}",
        f"- Captioned figures inventoried: {report['figure_caption_count']}",
        f"- Vision model: `{report['vision_model']}`",
        f"- Records marked described: {report['vision_success_count']}",
        f"- Records with raw model response stored: "
        f"{report['figure_count'] - report['raw_response_missing_count']} "
        f"of {report['figure_count']}",
        f"- Tesseract OCR attempts: {report['ocr_attempt_count']}",
        f"- OCR failures: {report['ocr_failure_count']}",
        f"- Figures flagged for manual review: {report['manual_review_count']}",
        "",
        "| Figure | Page | Processing | Phrase comparison | Manual review | Crop |",
        "| --- | ---: | --- | --- | --- | --- |",
    ]
    for figure in report["figures"]:
        crop = figure.get("image_path") or ""
        crop_link = f"[open]({crop})" if crop else ""
        lines.append(
            f"| {figure['figure_label']} | {figure['page_number']} | "
            f"{figure['processing_status']} | {figure['comparison_status']} | "
            f"{'yes' if figure['manual_review'] else 'no'} | {crop_link} |"
        )
    if report["failures"]:
        lines.extend(["", "## Processing failures", ""])
        for failure in report["failures"]:
            lines.append(
                f"- Figure {failure['figure_label']} (page {failure['page_number']}), "
                f"{failure['stage']}: {failure['error']}"
            )
    reviewed_figures = [
        figure for figure in report["figures"] if figure["manual_review"]
    ]
    if reviewed_figures:
        lines.extend(
            [
                "",
                "## Manual-review details",
                "",
                "Phrase-comparison differences are review signals, not proof that "
                "the description is visually wrong. Differences can come from "
                "math notation, PDF/OCR extraction, normalization, or paraphrasing.",
            ]
        )
        for figure in reviewed_figures:
            crop = figure.get("image_path") or ""
            crop_link = f" ([open crop]({crop}))" if crop else ""
            lines.extend(
                [
                    "",
                    f"### Figure {figure['figure_label']} "
                    f"(page {figure['page_number']}){crop_link}",
                ]
            )
            if figure["comparison_status"] in ("disagreement", "unreadable"):
                lines.extend(
                    [
                        f"- Text source: `{figure['text_source']}` "
                        f"({figure['text_evidence_status']}).",
                        "- PDF-text lines not supported by the description or caption: "
                        + _format_report_tokens(
                            figure["text_lines_not_supported_by_description_or_caption"]
                        )
                        + ".",
                        "- Description labels/axes not supported by PDF text or caption: "
                        + _format_report_tokens(
                            figure["description_labels_not_supported_by_text_or_caption"]
                        )
                        + ".",
                    ]
                )
            for uncertainty in figure["uncertainties"]:
                lines.append(f"- Vision uncertainty / validation note: {uncertainty}")
            if (
                figure["comparison_status"] not in ("disagreement", "unreadable")
                and not figure["uncertainties"]
            ):
                lines.append(
                    f"- Review reason: processing status "
                    f"`{figure['processing_status']}`; text evidence status "
                    f"`{figure['text_evidence_status']}`."
                )
    lines.extend(["", "## Limitations", ""])
    lines.extend(f"- {item}" for item in report["limitations"])
    return "\n".join(lines) + "\n"


def _format_report_tokens(tokens: list[str]) -> str:
    return ", ".join(f"`{token}`" for token in tokens) if tokens else "none"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract caption-linked figures and generate local vision descriptions."
    )
    parser.add_argument(
        "--canonical-json",
        type=Path,
        default=DEFAULT_CANONICAL_PATH,
        help=f"Milestone 3 canonical JSON (default: {DEFAULT_CANONICAL_PATH}).",
    )
    parser.add_argument(
        "--pdf",
        type=Path,
        help="PDF override; must match the source PDF recorded in canonical JSON.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Output directory (default: {DEFAULT_OUTPUT_DIR}).",
    )
    parser.add_argument(
        "--ollama-url",
        default=OLLAMA_BASE_URL,
        help="Local Ollama base URL (default: OLLAMA_BASE_URL or localhost).",
    )
    parser.add_argument(
        "--vision-model",
        default=VISION_MODEL,
        help="Vision model tag (default: VISION_MODEL or qwen2.5vl:3b).",
    )
    parser.add_argument(
        "--tesseract",
        default=os.environ.get("TESSERACT_CMD") or shutil.which("tesseract"),
        help="Tesseract executable override; OCR is invoked only when needed.",
    )
    args = parser.parse_args()

    canonical_path = args.canonical_json.resolve()
    if not canonical_path.is_file():
        parser.error(f"Canonical text JSON does not exist: {canonical_path}")
    canonical = json.loads(canonical_path.read_text(encoding="utf-8"))
    audited_pdf = Path(canonical["source_pdf"]).resolve()
    pdf_path = args.pdf.resolve() if args.pdf else audited_pdf
    if pdf_path != audited_pdf:
        parser.error(f"--pdf must match the canonical source: {audited_pdf}")
    if not pdf_path.is_file():
        parser.error(f"PDF file does not exist: {pdf_path}")

    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    figure_document, report = process_figures(
        pdf_path,
        canonical_path,
        canonical,
        output_dir,
        args.ollama_url.rstrip("/"),
        args.vision_model,
        args.tesseract,
    )
    figure_path = output_dir / "figure_elements.json"
    report_path = output_dir / "figure_processing_report.md"
    figure_path.write_text(
        json.dumps(figure_document, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    report_path.write_text(build_report_markdown(report), encoding="utf-8")
    print(
        f"Inventoried {figure_document['count']} captioned figures; "
        f"{report['vision_success_count']} descriptions completed."
    )
    print(f"Canonical figures: {figure_path}")
    print(f"Report: {report_path}")
    if report["failures"]:
        print(f"Processing failures: {len(report['failures'])}")


if __name__ == "__main__":
    main()
