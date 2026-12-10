"""Validate canonical PDF extractions and create retrieval-ready chunks."""

import argparse
import json
import re
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EXTRACTED_DIR = PROJECT_ROOT / "storage" / "extracted"
DEFAULT_OUTPUT_DIR = DEFAULT_EXTRACTED_DIR / "retrieval"
TARGET_TOKENS = 500
MAX_TOKENS = 600
ASSET_OVERLAP_THRESHOLD = 0.5
FIGURE_DESCRIPTION_FIELDS = (
    "components",
    "labels",
    "branches_edges",
    "conditions",
    "axes_units_legend",
    "outcomes",
    "uncertainties",
)
TOKEN_RE = re.compile(r"\w+|[^\w\s]", re.UNICODE)


def estimate_tokens(text: str) -> int:
    """Return a tokenizer-independent estimate for initial chunk sizing."""
    return len(TOKEN_RE.findall(text))


def bbox_union(boxes: list[list[float]]) -> list[float] | None:
    if not boxes:
        return None
    return [
        round(min(box[0] for box in boxes), 2),
        round(min(box[1] for box in boxes), 2),
        round(max(box[2] for box in boxes), 2),
        round(max(box[3] for box in boxes), 2),
    ]


def overlap_fraction(text_bbox: list[float], asset_bbox: list[float]) -> float:
    intersection_width = max(
        0.0, min(text_bbox[2], asset_bbox[2]) - max(text_bbox[0], asset_bbox[0])
    )
    intersection_height = max(
        0.0, min(text_bbox[3], asset_bbox[3]) - max(text_bbox[1], asset_bbox[1])
    )
    text_area = max(0.0, text_bbox[2] - text_bbox[0]) * max(
        0.0, text_bbox[3] - text_bbox[1]
    )
    if text_area == 0:
        return 0.0
    return intersection_width * intersection_height / text_area


def text_record_index(canonical: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        record["element_id"]: record
        for page in canonical["pages"]
        for record in page["elements"] + page.get("non_text_candidates", [])
    }


def _add_issue(
    issues: list[dict[str, str]], code: str, record_id: str, message: str
) -> None:
    issues.append({"code": code, "element_id": record_id, "message": message})


def _check_page_number(
    record: dict[str, Any], page_count: int, errors: list[dict[str, str]]
) -> None:
    page_number = record.get("page_number")
    if type(page_number) is not int or not 1 <= page_number <= page_count:
        _add_issue(
            errors,
            "invalid_page_number",
            str(record.get("element_id", "<missing-id>")),
            f"Expected a one-based page number from 1 to {page_count}; got {page_number!r}.",
        )


def _check_section(
    record: dict[str, Any],
    errors: list[dict[str, str]],
    allow_chapter_context: bool = False,
) -> None:
    section = record.get("section")
    if isinstance(section, dict) and section.get("title"):
        return
    if allow_chapter_context:
        chapter = record.get("chapter")
        if isinstance(chapter, dict) and chapter.get("title"):
            return
    _add_issue(
        errors,
        "missing_section",
        str(record.get("element_id", "<missing-id>")),
        "Record has no section title or permitted chapter-level context.",
    )


def _check_asset_path(
    relative_path: str | None,
    asset_root: Path,
    record_id: str,
    errors: list[dict[str, str]],
) -> bool:
    if not relative_path:
        _add_issue(errors, "missing_asset_path", record_id, "Asset path is empty.")
        return False
    path = Path(relative_path)
    if path.is_absolute():
        _add_issue(
            errors, "invalid_asset_path", record_id, "Asset path must be relative."
        )
        return False
    root = asset_root.resolve()
    resolved = (root / path).resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        _add_issue(
            errors,
            "invalid_asset_path",
            record_id,
            "Asset path resolves outside its extraction directory.",
        )
        return False
    if not resolved.is_file():
        _add_issue(
            errors,
            "broken_asset_path",
            record_id,
            f"Referenced asset does not exist: {relative_path}",
        )
        return False
    return True


def _caption_id(
    candidates: list[dict[str, Any]],
    candidate_type: str,
    label: str,
    page_number: int,
) -> str | None:
    prefix = "Table" if candidate_type == "table_caption" else "Figure"
    expected = f"{prefix} {label}."
    for candidate in candidates:
        if (
            candidate.get("candidate_type") == candidate_type
            and candidate.get("page_number") == page_number
            and " ".join(candidate.get("text", "").split()).startswith(expected)
        ):
            return candidate.get("element_id")
    return None


def validate_sources(
    canonical: dict[str, Any],
    tables_document: dict[str, Any],
    figures_document: dict[str, Any],
    formulas_document: dict[str, Any],
    extracted_dir: Path = DEFAULT_EXTRACTED_DIR,
) -> dict[str, Any]:
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    page_count = canonical.get("page_count", 0)
    if type(page_count) is not int or page_count < 1:
        _add_issue(errors, "invalid_page_count", "canonical_text", "Page count is invalid.")
        page_count = 0

    documents = {
        "tables": tables_document,
        "figures": figures_document,
        "formulas": formulas_document,
    }
    for name, document in documents.items():
        if document.get("page_count") != page_count:
            _add_issue(
                errors,
                "page_count_mismatch",
                name,
                f"Source page count does not match canonical text ({page_count}).",
            )
        if document.get("source_pdf") != canonical.get("source_pdf"):
            _add_issue(
                errors,
                "source_pdf_mismatch",
                name,
                "Source PDF path does not match canonical text.",
            )

    pages = canonical.get("pages", [])
    records: list[dict[str, Any]] = []
    page_numbers = []
    for page in pages:
        page_number = page.get("page_number")
        page_numbers.append(page_number)
        if type(page_number) is not int or not 1 <= page_number <= page_count:
            _add_issue(
                errors,
                "invalid_page_number",
                "canonical_text_page",
                f"Invalid page record number: {page_number!r}.",
            )
        for record in page.get("elements", []) + page.get("non_text_candidates", []):
            records.append(record)
            _check_page_number(record, page_count, errors)
            if record.get("page_number") != page_number:
                _add_issue(
                    errors,
                    "page_mismatch",
                    str(record.get("element_id", "<missing-id>")),
                    "Text record page number differs from its containing page.",
                )
            if not isinstance(record.get("text"), str) or not record["text"].strip():
                _add_issue(
                    errors,
                    "empty_content",
                    str(record.get("element_id", "<missing-id>")),
                    "Canonical text record has empty content.",
                )
            if not record.get("bbox"):
                _add_issue(
                    errors,
                    "missing_bbox",
                    str(record.get("element_id", "<missing-id>")),
                    "Canonical text record has no bounding box.",
                )
            if not record.get("section"):
                if record.get("chapter"):
                    _check_section(record, errors, allow_chapter_context=True)
                elif record.get("candidate_type") != "decorative_chapter_number":
                    warnings.append(
                        {
                            "code": "excluded_without_section",
                            "element_id": str(record.get("element_id", "<missing-id>")),
                            "message": "No section or chapter context; excluded from retrieval chunks.",
                        }
                    )

    if len(page_numbers) != len(set(page_numbers)):
        _add_issue(errors, "duplicate_page_number", "canonical_text", "Page records repeat.")
    if len(pages) != page_count:
        _add_issue(
            errors,
            "page_count_mismatch",
            "canonical_text",
            f"Expected {page_count} page records; found {len(pages)}.",
        )

    seen_ids: set[str] = set()

    def register(record: dict[str, Any], kind: str) -> None:
        record_id = record.get("element_id")
        if not isinstance(record_id, str) or not record_id.strip():
            _add_issue(errors, "missing_element_id", kind, "Record has no element_id.")
            return
        if record_id in seen_ids:
            _add_issue(errors, "duplicate_element_id", record_id, "Canonical ID is duplicated.")
        seen_ids.add(record_id)

    for record in records:
        register(record, "text")

    table_records = tables_document.get("tables", [])
    table_ids: set[str] = set()
    asset_paths_checked = 0
    for table in table_records:
        register(table, "table")
        table_id = str(table.get("element_id", ""))
        table_ids.add(table_id)
        _check_page_number(table, page_count, errors)
        _check_section(table, errors)
        if not table.get("label") or not table.get("caption"):
            _add_issue(errors, "empty_content", table_id, "Table label or caption is empty.")
        if not table.get("headers") or not table.get("rows"):
            _add_issue(errors, "empty_content", table_id, "Table headers or rows are empty.")
        if not table.get("bbox"):
            _add_issue(errors, "missing_bbox", table_id, "Table has no bounding box.")
        caption_id = _caption_id(
            [r for p in pages for r in p.get("non_text_candidates", [])],
            "table_caption",
            str(table.get("label", "")),
            table.get("page_number"),
        )
        if not caption_id:
            _add_issue(errors, "broken_source_link", table_id, "Table caption source is missing.")
        _check_asset_path(
            table.get("preview_path"),
            extracted_dir / "tables",
            table_id,
            errors,
        )
        asset_paths_checked += 1

    figure_records = figures_document.get("figures", [])
    figure_ids: set[str] = set()
    for figure in figure_records:
        register(figure, "figure")
        figure_id = str(figure.get("element_id", ""))
        figure_ids.add(figure_id)
        _check_page_number(figure, page_count, errors)
        _check_section(figure, errors)
        if not figure.get("figure_label") or not figure.get("caption"):
            _add_issue(errors, "empty_content", figure_id, "Figure label or caption is empty.")
        if not figure.get("bbox"):
            _add_issue(errors, "missing_bbox", figure_id, "Figure has no bounding box.")
        description = figure.get("description")
        if not isinstance(description, dict) or any(
            not isinstance(description.get(field), list)
            for field in FIGURE_DESCRIPTION_FIELDS
        ):
            _add_issue(
                errors,
                "incomplete_figure_description",
                figure_id,
                "Figure description does not contain every structured description field.",
            )
        elif not any(description[field] for field in FIGURE_DESCRIPTION_FIELDS[:-1]):
            _add_issue(
                errors,
                "incomplete_figure_description",
                figure_id,
                "Figure description contains no substantive observations.",
            )
        caption_id = _caption_id(
            [r for p in pages for r in p.get("non_text_candidates", [])],
            "figure_caption",
            str(figure.get("figure_label", "")),
            figure.get("page_number"),
        )
        if not caption_id:
            _add_issue(errors, "broken_source_link", figure_id, "Figure caption source is missing.")
        _check_asset_path(
            figure.get("image_path"),
            extracted_dir / "figures",
            figure_id,
            errors,
        )
        asset_paths_checked += 1

    formula_records = formulas_document.get("formula_elements", [])
    formula_ids: set[str] = set()
    text_ids = {record.get("element_id") for record in records}
    for formula in formula_records:
        register(formula, "formula")
        formula_id = str(formula.get("element_id", ""))
        formula_ids.add(formula_id)
        _check_page_number(formula, page_count, errors)
        _check_section(formula, errors)
        if not formula.get("formula_label") or not formula.get("formula_text"):
            _add_issue(errors, "empty_content", formula_id, "Formula label or text is empty.")
        if not formula.get("variable_definitions") or not formula.get(
            "conditions_assumptions"
        ):
            _add_issue(
                errors,
                "incomplete_formula_context",
                formula_id,
                "Formula is missing variable definitions or conditions.",
            )
        if not formula.get("bbox"):
            _add_issue(errors, "missing_bbox", formula_id, "Formula has no bounding box.")
        for source_id in formula.get("source_element_ids", []) + formula.get(
            "supporting_source_element_ids", []
        ):
            if source_id not in text_ids:
                _add_issue(
                    errors,
                    "broken_source_link",
                    formula_id,
                    f"Formula references missing text element {source_id}.",
                )
        for table_id in formula.get("source_table_ids", []) + formula.get(
            "supporting_source_table_ids", []
        ):
            if table_id not in table_ids:
                _add_issue(
                    errors,
                    "broken_source_link",
                    formula_id,
                    f"Formula references missing table {table_id}.",
                )
        for example in formula.get("worked_examples", []):
            register(example, "worked_example")
            _check_page_number(example, page_count, errors)
            _check_section(example, errors)
            if not example.get("text"):
                _add_issue(
                    errors,
                    "empty_content",
                    str(example.get("element_id", formula_id)),
                    "Worked example has empty text.",
                )
            for source_id in example.get("source_element_ids", []):
                if source_id not in text_ids:
                    _add_issue(
                        errors,
                        "broken_source_link",
                        str(example.get("element_id", formula_id)),
                        f"Worked example references missing text element {source_id}.",
                    )

    standalone_examples = formulas_document.get("standalone_worked_examples", [])
    for example in standalone_examples:
        register(example, "worked_example")
        _check_page_number(example, page_count, errors)
        _check_section(example, errors)
        if not example.get("text"):
            _add_issue(
                errors,
                "empty_content",
                str(example.get("element_id", "<missing-id>")),
                "Worked example has empty text.",
            )
        for source_id in example.get("source_element_ids", []):
            if source_id not in text_ids:
                _add_issue(
                    errors,
                    "broken_source_link",
                    str(example.get("element_id", "<missing-id>")),
                    f"Worked example references missing text element {source_id}.",
                )

    if len(table_records) != tables_document.get("count"):
        _add_issue(errors, "record_count_mismatch", "tables", "Table count does not match records.")
    if len(figure_records) != figures_document.get("count"):
        _add_issue(errors, "record_count_mismatch", "figures", "Figure count does not match records.")
    if len(formula_records) != formulas_document.get("formula_count"):
        _add_issue(errors, "record_count_mismatch", "formulas", "Formula count does not match records.")
    worked_example_count = len(standalone_examples) + sum(
        len(formula.get("worked_examples", [])) for formula in formula_records
    )
    if worked_example_count != formulas_document.get("worked_example_count"):
        _add_issue(
            errors,
            "record_count_mismatch",
            "worked_examples",
            "Worked-example count does not match records.",
        )

    return {
        "status": "passed" if not errors else "failed",
        "page_count": page_count,
        "source_counts": {
            "text_elements_and_candidates": len(records),
            "tables": len(table_records),
            "figures": len(figure_records),
            "formulas": len(formula_records),
            "worked_examples": len(standalone_examples)
            + sum(len(formula.get("worked_examples", [])) for formula in formula_records),
        },
        "sectionless_text_record_count": sum(not record.get("section") for record in records),
        "asset_paths_checked": asset_paths_checked,
        "warnings": warnings,
        "errors": errors,
    }


def _effective_section(record: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    if record.get("section"):
        return record["section"], "section"
    chapter = record.get("chapter")
    if chapter and chapter.get("title"):
        return {
            "number": chapter.get("number"),
            "title": chapter["title"],
            "page_number": chapter.get("page_number"),
            "bbox": chapter.get("bbox"),
        }, "chapter"
    return None, "missing"


def _section_key(
    section: dict[str, Any], section_level: str, subsection: dict[str, Any] | None
) -> tuple[str, str, str, str, str]:
    subsection = subsection or {}
    return (
        section_level,
        str(section.get("number", "")),
        str(section.get("title", "")),
        str(subsection.get("number", "")),
        str(subsection.get("title", "")),
    )


def _section_label(
    section: dict[str, Any], subsection: dict[str, Any] | None
) -> str:
    selected = subsection or section
    number = selected.get("number")
    title = selected.get("title", "")
    return f"{number} {title}".strip() if number else title


def _record_bbox(record: dict[str, Any]) -> list[float] | None:
    bbox = record.get("bbox")
    return bbox if isinstance(bbox, list) and len(bbox) == 4 else None


def _make_text_chunk(units: list[dict[str, Any]]) -> dict[str, Any]:
    first = units[0]
    source_records = [source for unit in units for source in unit["sources"]]
    page_numbers = sorted({source["page_number"] for source in source_records})
    boxes_by_page: dict[int, list[list[float]]] = {}
    for source in source_records:
        if source.get("bbox"):
            boxes_by_page.setdefault(source["page_number"], []).append(source["bbox"])
    bbox_by_page = {
        page: bbox_union(boxes) for page, boxes in boxes_by_page.items()
    }
    return {
        "element_id": f"text-{source_records[0]['element_id']}",
        "type": "text",
        "label": _section_label(first["section"], first.get("subsection")),
        "section": first["section"],
        "subsection": first.get("subsection"),
        "chapter": first.get("chapter"),
        "section_level": first["section_level"],
        "page_number": page_numbers[0],
        "page_numbers": page_numbers,
        "bbox_by_page": bbox_by_page,
        "content": "\n\n".join(unit["content"] for unit in units),
        "token_count_estimate": estimate_tokens(
            "\n\n".join(unit["content"] for unit in units)
        ),
        "source_linkage": {
            "source_file": "storage/extracted/canonical_text.json",
            "source_element_ids": [source["element_id"] for source in source_records],
            "sources": source_records,
        },
    }


def _find_asset_overlap(
    record: dict[str, Any], assets: list[dict[str, Any]]
) -> str | None:
    text_bbox = _record_bbox(record)
    if text_bbox is None:
        return None
    for asset in assets:
        if asset["page_number"] != record["page_number"] or not asset.get("bbox"):
            continue
        if overlap_fraction(text_bbox, asset["bbox"]) >= ASSET_OVERLAP_THRESHOLD:
            return asset["element_id"]
    return None


def build_text_chunks(
    canonical: dict[str, Any],
    tables: list[dict[str, Any]],
    figures: list[dict[str, Any]],
    formulas_document: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    all_text_records = text_record_index(canonical)
    formula_source_ids: set[str] = set()
    for formula in formulas_document.get("formula_elements", []):
        formula_source_ids.update(formula.get("source_element_ids", []))
        formula_source_ids.update(formula.get("supporting_source_element_ids", []))
        for example in formula.get("worked_examples", []):
            formula_source_ids.update(example.get("source_element_ids", []))

    standalone_by_title_id: dict[str, dict[str, Any]] = {}
    standalone_source_ids: set[str] = set()
    for example in formulas_document.get("standalone_worked_examples", []):
        source_ids = example.get("source_element_ids", [])
        if source_ids:
            standalone_by_title_id[source_ids[0]] = example
            standalone_source_ids.update(source_ids)

    table_deduplicated: list[str] = []
    figure_deduplicated: list[str] = []
    formula_deduplicated: list[str] = []
    sectionless_excluded: list[str] = []
    chapter_context_ids: list[str] = []
    units_by_key: dict[tuple[str, str, str, str, str], list[dict[str, Any]]] = {}
    unit_order: list[tuple[str, str, str, str, str]] = []

    def add_unit(record: dict[str, Any], content: str, source_ids: list[str]) -> None:
        section, section_level = _effective_section(record)
        if section is None:
            sectionless_excluded.extend(source_ids)
            return
        if section_level == "chapter":
            chapter_context_ids.extend(source_ids)
        subsection = record.get("subsection")
        key = _section_key(section, section_level, subsection)
        if key not in units_by_key:
            units_by_key[key] = []
            unit_order.append(key)
        sources = []
        for source_id in source_ids:
            source = all_text_records[source_id]
            sources.append(
                {
                    "element_id": source_id,
                    "page_number": source["page_number"],
                    "bbox": source.get("bbox"),
                }
            )
        units_by_key[key].append(
            {
                "section": section,
                "subsection": subsection,
                "chapter": record.get("chapter"),
                "section_level": section_level,
                "page_number": record["page_number"],
                "reading_order": record.get("reading_order", 0),
                "content": content,
                "sources": sources,
            }
        )

    for page in canonical["pages"]:
        elements = page.get("elements", []) + [
            record
            for record in page.get("non_text_candidates", [])
            if record.get("candidate_type") == "ruled_table_content"
        ]
        elements = sorted(
            elements, key=lambda record: record.get("reading_order", 0)
        )
        handled_standalone: set[str] = set()
        for record in elements:
            record_id = record["element_id"]
            if record_id in formula_source_ids:
                formula_deduplicated.append(record_id)
                continue
            overlap_table = _find_asset_overlap(record, tables)
            if overlap_table:
                table_deduplicated.append(record_id)
                continue
            overlap_figure = _find_asset_overlap(record, figures)
            if overlap_figure:
                figure_deduplicated.append(record_id)
                continue
            if record_id in handled_standalone:
                continue
            example = standalone_by_title_id.get(record_id)
            if example:
                source_ids = example["source_element_ids"]
                handled_standalone.update(source_ids)
                add_unit(
                    record,
                    f"Worked Example: {example['title']}\n\n{example['text']}",
                    source_ids,
                )
                continue
            if record_id in standalone_source_ids:
                continue
            add_unit(record, " ".join(record["text"].split()), [record_id])

    chunks: list[dict[str, Any]] = []
    for key in unit_order:
        current: list[dict[str, Any]] = []
        current_tokens = 0
        for unit in units_by_key[key]:
            unit_tokens = estimate_tokens(unit["content"])
            if current and current_tokens + unit_tokens > MAX_TOKENS:
                chunks.append(_make_text_chunk(current))
                current = []
                current_tokens = 0
            current.append(unit)
            current_tokens += unit_tokens
            if current_tokens >= TARGET_TOKENS:
                chunks.append(_make_text_chunk(current))
                current = []
                current_tokens = 0
        if current:
            chunks.append(_make_text_chunk(current))

    return chunks, {
        "deduplicated_against_tables": sorted(set(table_deduplicated)),
        "deduplicated_against_figures": sorted(set(figure_deduplicated)),
        "deduplicated_into_formula_chunks": sorted(set(formula_deduplicated)),
        "sectionless_text_excluded": sorted(set(sectionless_excluded)),
        "chapter_level_fallback_count": len(set(chapter_context_ids)),
        "ignored_decorative_candidate_count": sum(
            candidate.get("candidate_type") == "decorative_chapter_number"
            for page in canonical["pages"]
            for candidate in page.get("non_text_candidates", [])
        ),
    }


def _caption_candidate_map(
    canonical: dict[str, Any], candidate_type: str
) -> dict[tuple[int, str], dict[str, Any]]:
    captions = {}
    for page in canonical["pages"]:
        for candidate in page.get("non_text_candidates", []):
            if candidate.get("candidate_type") != candidate_type:
                continue
            label = candidate.get("label")
            text = " ".join(candidate.get("text", "").split())
            if not label:
                match = re.match(r"^(?:Table|Figure)\s+([A-Z0-9.]+)\.", text)
                label = match.group(1) if match else None
            if label:
                captions[(candidate["page_number"], str(label))] = candidate
    return captions


def _make_table_chunk(
    table: dict[str, Any],
    caption_candidate: dict[str, Any],
    extracted_dir: Path,
    project_root: Path,
) -> dict[str, Any]:
    headers = table["headers"]
    rows = table["rows"]
    body_rows = [
        row
        for index, row in enumerate(rows)
        if index not in table.get("header_row_indices", [])
    ]
    content = "\n\n".join(
        [
            table["caption"],
            "Headers: " + " | ".join(headers),
            table.get("markdown", ""),
        ]
    )
    asset_path = (
        extracted_dir / "tables" / table["preview_path"]
    ).resolve().relative_to(project_root.resolve()).as_posix()
    return {
        "element_id": table["element_id"],
        "type": "table",
        "label": table["label"],
        "section": table["section"],
        "chapter": table.get("chapter"),
        "subsection": table.get("subsection"),
        "page_number": table["page_number"],
        "page_numbers": [table["page_number"]],
        "bbox": table.get("bbox"),
        "content": content,
        "token_count_estimate": estimate_tokens(content),
        "table": {
            "caption": table["caption"],
            "headers": headers,
            "rows": rows,
            "header_row_indices": table.get("header_row_indices", []),
            "body_row_count": len(body_rows),
        },
        "asset_path": asset_path,
        "source_linkage": {
            "source_file": "storage/extracted/tables/table_elements.json",
            "source_element_ids": [table["element_id"], caption_candidate["element_id"]],
            "source_pages": [table["page_number"]],
        },
    }


def _make_figure_chunk(
    figure: dict[str, Any],
    caption_candidate: dict[str, Any],
    extracted_dir: Path,
    project_root: Path,
) -> dict[str, Any]:
    description = figure["description"]
    content_lines = [figure["caption"], ""]
    for field in FIGURE_DESCRIPTION_FIELDS:
        values = description[field]
        rendered = "; ".join(str(value) for value in values) if values else "None reported"
        content_lines.append(f"{field.replace('_', ' ').title()}: {rendered}")
    content = "\n".join(content_lines)
    asset_path = (
        extracted_dir / "figures" / figure["image_path"]
    ).resolve().relative_to(project_root.resolve()).as_posix()
    return {
        "element_id": figure["element_id"],
        "type": "figure",
        "label": figure["figure_label"],
        "section": figure["section"],
        "chapter": figure.get("chapter"),
        "subsection": figure.get("subsection"),
        "page_number": figure["page_number"],
        "page_numbers": [figure["page_number"]],
        "bbox": figure["bbox"],
        "content": content,
        "token_count_estimate": estimate_tokens(content),
        "description": description,
        "asset_path": asset_path,
        "source_linkage": {
            "source_file": "storage/extracted/figures/figure_elements.json",
            "source_element_ids": [figure["element_id"], caption_candidate["element_id"]],
            "source_pages": [figure["page_number"]],
        },
    }


def _format_formula_content(
    formula: dict[str, Any], text_records: dict[str, dict[str, Any]]
) -> tuple[str, list[dict[str, Any]]]:
    lines = [formula["formula_text"], "", "Variable definitions:"]
    for item in formula.get("variable_definitions", []):
        lines.append(f"- {item['symbol']}: {item['definition']}")
    lines.extend(["", "Conditions and assumptions:"])
    for item in formula.get("conditions_assumptions", []):
        lines.append(f"- {item['statement']}")
    source_context = []
    for source_id in formula.get("supporting_source_element_ids", []):
        record = text_records.get(source_id)
        if record:
            source_context.append(
                {
                    "element_id": source_id,
                    "page_number": record["page_number"],
                    "text": " ".join(record["text"].split()),
                }
            )
    if source_context:
        lines.extend(["", "Source text context:"])
        lines.extend(f"- {item['text']}" for item in source_context)
    for example in formula.get("worked_examples", []):
        lines.extend(
            [
                "",
                f"Worked example: {example['title']}",
                example["text"],
            ]
        )
        if example.get("values"):
            lines.append(
                "Values: "
                + "; ".join(
                    f"{value['label']}: {value['value']}"
                    for value in example["values"]
                )
            )
    return "\n".join(lines), source_context


def _make_formula_chunk(
    formula: dict[str, Any],
    text_records: dict[str, dict[str, Any]],
    tables_by_id: dict[str, dict[str, Any]],
    page_count: int,
) -> dict[str, Any]:
    content, source_context = _format_formula_content(formula, text_records)
    source_element_ids = list(
        dict.fromkeys(
            formula.get("source_element_ids", [])
            + formula.get("supporting_source_element_ids", [])
            + [
                source_id
                for example in formula.get("worked_examples", [])
                for source_id in example.get("source_element_ids", [])
            ]
        )
    )
    source_table_ids = formula.get("source_table_ids", []) + formula.get(
        "supporting_source_table_ids", []
    )
    example_pages = [
        example["page_number"] for example in formula.get("worked_examples", [])
    ]
    linked_text_pages = [
        text_records[source_id]["page_number"]
        for source_id in formula.get("source_element_ids", [])
        + formula.get("supporting_source_element_ids", [])
        if source_id in text_records
    ]
    linked_table_pages = [
        tables_by_id[table_id]["page_number"]
        for table_id in source_table_ids
        if table_id in tables_by_id
    ]
    page_numbers = sorted(
        {formula["page_number"], *example_pages, *linked_text_pages, *linked_table_pages}
    )
    if any(not 1 <= page_number <= page_count for page_number in page_numbers):
        raise ValueError(f"Formula chunk contains an invalid page: {formula['element_id']}")
    return {
        "element_id": formula["element_id"],
        "type": "formula",
        "label": formula["formula_label"],
        "section": formula["section"],
        "chapter": formula.get("chapter"),
        "subsection": formula.get("subsection"),
        "page_number": formula["page_number"],
        "page_numbers": page_numbers,
        "bbox": formula.get("bbox"),
        "content": content,
        "token_count_estimate": estimate_tokens(content),
        "formula": formula["formula_text"],
        "variable_definitions": formula.get("variable_definitions", []),
        "conditions_assumptions": formula.get("conditions_assumptions", []),
        "worked_examples": formula.get("worked_examples", []),
        "source_context": source_context,
        "source_linkage": {
            "source_file": "storage/extracted/formulas/formula_elements.json",
            "source_element_ids": source_element_ids,
            "source_table_ids": source_table_ids,
            "source_pages": page_numbers,
        },
    }


def build_chunks(
    canonical: dict[str, Any],
    tables_document: dict[str, Any],
    figures_document: dict[str, Any],
    formulas_document: dict[str, Any],
    project_root: Path = PROJECT_ROOT,
    extracted_dir: Path = DEFAULT_EXTRACTED_DIR,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    tables = tables_document["tables"]
    figures = figures_document["figures"]
    text_records = text_record_index(canonical)
    text_chunks, deduplication = build_text_chunks(
        canonical, tables, figures, formulas_document
    )
    tables_by_id = {table["element_id"]: table for table in tables}
    table_captions = _caption_candidate_map(canonical, "table_caption")
    figure_captions = _caption_candidate_map(canonical, "figure_caption")
    table_chunks = []
    for table in tables:
        caption = table_captions[(table["page_number"], table["label"])]
        table_chunks.append(
            _make_table_chunk(table, caption, extracted_dir, project_root)
        )

    figure_chunks = []
    excluded_figures = []
    excluded_figure_caption_ids = []
    for figure in figures:
        caption = figure_captions[(figure["page_number"], figure["figure_label"])]
        eligible = (
            figure.get("processing_status") == "described"
            and figure.get("comparison", {}).get("status") == "consistent"
            and figure.get("manual_review") is False
            and not figure.get("description", {}).get("uncertainties")
        )
        if not eligible:
            excluded_figure_caption_ids.append(caption["element_id"])
            excluded_figures.append(
                {
                    "element_id": figure["element_id"],
                    "label": figure["figure_label"],
                    "page_number": figure["page_number"],
                    "caption_element_id": caption["element_id"],
                    "manual_review": figure.get("manual_review"),
                    "comparison_status": figure.get("comparison", {}).get("status"),
                    "reason": (
                        "Description is flagged for manual review or is not a "
                        "consistent, complete description."
                    ),
                }
            )
            continue
        figure_chunks.append(
            _make_figure_chunk(figure, caption, extracted_dir, project_root)
        )

    formula_chunks = [
        _make_formula_chunk(
            formula, text_records, tables_by_id, canonical["page_count"]
        )
        for formula in formulas_document["formula_elements"]
    ]
    chunks = text_chunks + table_chunks + figure_chunks + formula_chunks
    deduplication["excluded_figure_caption_ids"] = sorted(
        excluded_figure_caption_ids
    )
    decorative_ids = {
        candidate["element_id"]
        for page in canonical["pages"]
        for candidate in page.get("non_text_candidates", [])
        if candidate.get("candidate_type") == "decorative_chapter_number"
    }
    chunk_source_ids = {
        source_id
        for chunk in chunks
        for source_id in chunk["source_linkage"]["source_element_ids"]
    }
    canonical_record_ids = {
        record["element_id"]
        for page in canonical["pages"]
        for record in page["elements"] + page.get("non_text_candidates", [])
    }
    accounted_text_ids = (
        (chunk_source_ids & canonical_record_ids)
        | set(deduplication["deduplicated_against_tables"])
        | set(deduplication["deduplicated_against_figures"])
        | set(deduplication["deduplicated_into_formula_chunks"])
        | set(deduplication["sectionless_text_excluded"])
        | set(deduplication["excluded_figure_caption_ids"])
        | decorative_ids
    )
    unaccounted_text_ids = sorted(canonical_record_ids - accounted_text_ids)
    return chunks, {
        "deduplication": deduplication,
        "excluded_figures": excluded_figures,
        "chapter_level_fallback_count": deduplication[
            "chapter_level_fallback_count"
        ],
        "ignored_decorative_candidate_count": len(decorative_ids),
        "canonical_source_coverage": {
            "source_element_count": len(canonical_record_ids),
            "accounted_element_count": len(
                canonical_record_ids & accounted_text_ids
            ),
            "unaccounted_element_ids": unaccounted_text_ids,
        },
        "chunk_counts": {
            "text": len(text_chunks),
            "table": len(table_chunks),
            "figure": len(figure_chunks),
            "formula": len(formula_chunks),
            "total": len(chunks),
        },
        "text_token_estimates": {
            "minimum": min(
                (chunk["token_count_estimate"] for chunk in text_chunks), default=0
            ),
            "maximum": max(
                (chunk["token_count_estimate"] for chunk in text_chunks), default=0
            ),
            "below_target_count": sum(
                chunk["token_count_estimate"] < TARGET_TOKENS
                for chunk in text_chunks
            ),
        },
    }


def validate_chunk_dataset(
    chunks: list[dict[str, Any]],
    page_count: int,
    valid_source_ids: set[str] | None = None,
    valid_table_ids: set[str] | None = None,
) -> list[dict[str, str]]:
    errors: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for chunk in chunks:
        element_id = chunk.get("element_id")
        if not isinstance(element_id, str) or not element_id.strip():
            _add_issue(errors, "missing_element_id", "<missing-id>", "Chunk has no element_id.")
        elif element_id in seen_ids:
            _add_issue(errors, "duplicate_element_id", element_id, "Chunk ID is duplicated.")
        else:
            seen_ids.add(element_id)
        if chunk.get("type") not in {"text", "table", "figure", "formula"}:
            _add_issue(errors, "invalid_type", str(element_id), "Chunk type is invalid.")
        _check_page_number(chunk, page_count, errors)
        if not chunk.get("section"):
            _add_issue(errors, "missing_section", str(element_id), "Chunk has no section.")
        if not isinstance(chunk.get("label"), str) or not chunk["label"].strip():
            _add_issue(errors, "missing_label", str(element_id), "Chunk label is empty.")
        if not isinstance(chunk.get("content"), str) or not chunk["content"].strip():
            _add_issue(errors, "empty_content", str(element_id), "Chunk content is empty.")
        linkage = chunk.get("source_linkage", {})
        if not linkage.get("source_element_ids") and not linkage.get("source_table_ids"):
            _add_issue(
                errors, "broken_source_link", str(element_id), "Chunk has no source linkage."
            )
        if valid_source_ids is not None:
            for source_id in linkage.get("source_element_ids", []):
                if source_id not in valid_source_ids:
                    _add_issue(
                        errors,
                        "broken_source_link",
                        str(element_id),
                        f"Chunk references missing source ID {source_id}.",
                    )
        if valid_table_ids is not None:
            for table_id in linkage.get("source_table_ids", []):
                if table_id not in valid_table_ids:
                    _add_issue(
                        errors,
                        "broken_source_link",
                        str(element_id),
                        f"Chunk references missing table ID {table_id}.",
                    )
        for page_number in chunk.get("page_numbers", []):
            if type(page_number) is not int or not 1 <= page_number <= page_count:
                _add_issue(
                    errors,
                    "invalid_page_number",
                    str(element_id),
                    f"Invalid linked page number: {page_number!r}.",
                )
        if chunk.get("type") == "table":
            table = chunk.get("table", {})
            if not table.get("caption") or not table.get("headers") or not table.get("rows"):
                _add_issue(
                    errors,
                    "incomplete_table",
                    str(element_id),
                    "Atomic table chunk is missing its caption, headers, or rows.",
                )
        if chunk.get("type") == "figure" and not isinstance(chunk.get("description"), dict):
            _add_issue(
                errors,
                "incomplete_figure",
                str(element_id),
                "Figure chunk has no structured description.",
            )
        if chunk.get("type") == "formula" and not chunk.get("formula"):
            _add_issue(
                errors,
                "incomplete_formula",
                str(element_id),
                "Formula chunk has no formula notation.",
            )
    return errors


def build_validation_report(
    source_report: dict[str, Any],
    build_stats: dict[str, Any],
    chunk_errors: list[dict[str, str]],
) -> dict[str, Any]:
    errors = source_report["errors"] + chunk_errors
    dedup = build_stats["deduplication"]
    if build_stats["canonical_source_coverage"]["unaccounted_element_ids"]:
        errors.append(
            {
                "code": "unaccounted_canonical_source",
                "element_id": "canonical_text",
                "message": (
                    "Some canonical text elements or candidates are neither chunked, "
                    "deduplicated, nor explicitly excluded."
                ),
            }
        )
    return {
        "schema_version": 1,
        "status": "passed" if not errors else "failed",
        "page_count": source_report["page_count"],
        "source_counts": source_report["source_counts"],
        "chunk_counts": build_stats["chunk_counts"],
        "text_token_estimates": build_stats["text_token_estimates"],
        "sectionless_text_record_count": source_report[
            "sectionless_text_record_count"
        ],
        "asset_paths_checked": source_report["asset_paths_checked"],
        "sectionless_exclusions": dedup["sectionless_text_excluded"],
        "chapter_level_fallback_count": build_stats["chapter_level_fallback_count"],
        "ignored_decorative_candidate_count": build_stats[
            "ignored_decorative_candidate_count"
        ],
        "canonical_source_coverage": build_stats["canonical_source_coverage"],
        "deduplication_counts": {
            "against_tables": len(dedup["deduplicated_against_tables"]),
            "against_figures": len(dedup["deduplicated_against_figures"]),
            "into_formula_chunks": len(dedup["deduplicated_into_formula_chunks"]),
        },
        "deduplicated_source_element_ids": dedup,
        "excluded_figures": build_stats["excluded_figures"],
        "warnings": source_report["warnings"],
        "errors": errors,
        "token_count_method": (
            "Approximate regex token count; target 500, maximum 600 where paragraph boundaries allow."
        ),
    }


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Validate canonical PDF extractions and create retrieval chunks."
    )
    parser.add_argument(
        "--extracted-dir",
        type=Path,
        default=DEFAULT_EXTRACTED_DIR,
        help=f"Extraction root (default: {DEFAULT_EXTRACTED_DIR}).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Retrieval output directory (default: {DEFAULT_OUTPUT_DIR}).",
    )
    args = parser.parse_args()
    extracted_dir = args.extracted_dir.resolve()
    inputs = {
        "canonical": extracted_dir / "canonical_text.json",
        "tables": extracted_dir / "tables" / "table_elements.json",
        "figures": extracted_dir / "figures" / "figure_elements.json",
        "formulas": extracted_dir / "formulas" / "formula_elements.json",
    }
    for path in inputs.values():
        if not path.is_file():
            parser.error(f"Required canonical extraction does not exist: {path}")

    canonical = load_json(inputs["canonical"])
    tables_document = load_json(inputs["tables"])
    figures_document = load_json(inputs["figures"])
    formulas_document = load_json(inputs["formulas"])
    source_report = validate_sources(
        canonical,
        tables_document,
        figures_document,
        formulas_document,
        extracted_dir,
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    report_path = args.output_dir / "validation_report.json"
    if source_report["errors"]:
        report_path.write_text(
            json.dumps(source_report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"Canonical validation failed; report: {report_path}")
        raise SystemExit(1)

    chunks, build_stats = build_chunks(
        canonical,
        tables_document,
        figures_document,
        formulas_document,
        extracted_dir.resolve().parents[1],
        extracted_dir,
    )
    valid_source_ids = {
        record["element_id"]
        for page in canonical["pages"]
        for record in page["elements"] + page.get("non_text_candidates", [])
    }
    valid_source_ids.update(
        record["element_id"]
        for record in tables_document["tables"] + figures_document["figures"]
    )
    valid_source_ids.update(
        formula["element_id"] for formula in formulas_document["formula_elements"]
    )
    valid_source_ids.update(
        example["element_id"]
        for formula in formulas_document["formula_elements"]
        for example in formula.get("worked_examples", [])
    )
    valid_source_ids.update(
        example["element_id"]
        for example in formulas_document.get("standalone_worked_examples", [])
    )
    valid_table_ids = {table["element_id"] for table in tables_document["tables"]}
    chunk_errors = validate_chunk_dataset(
        chunks,
        canonical["page_count"],
        valid_source_ids,
        valid_table_ids,
    )
    report = build_validation_report(source_report, build_stats, chunk_errors)
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    if chunk_errors:
        print(f"Chunk validation failed; report: {report_path}")
        raise SystemExit(1)

    dataset = {
        "schema_version": 1,
        "source_pdf": canonical["source_pdf"],
        "page_count": canonical["page_count"],
        "chunk_count": len(chunks),
        "token_count_method": report["token_count_method"],
        "chunks": chunks,
    }
    chunks_path = args.output_dir / "chunks.json"
    chunks_path.write_text(
        json.dumps(dataset, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Validation: {report['status']}")
    print(f"Chunks: {len(chunks)}")
    print(f"JSON: {chunks_path}")
    print(f"Report: {report_path}")


if __name__ == "__main__":
    main()
