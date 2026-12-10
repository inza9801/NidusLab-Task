"""Extract caption-linked tables as complete canonical grid elements."""

import argparse
import json
import re
from pathlib import Path
from typing import Any

import pdfplumber
import pymupdf


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CANONICAL_PATH = PROJECT_ROOT / "storage" / "extracted" / "canonical_text.json"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "storage" / "extracted" / "tables"
PREVIEW_SCALE = 1.5
ROW_GAP_TOLERANCE = 18.0
REGION_PADDING = 3.0

TABLE_HEADER_ROWS = {
    "1.2.1": [0],
    "1.3.1": [0],
    "2.3.1": [0],
    "3.5.1": [0],
    "4.4.1": [0],
    "5.3.1": [0, 1],
    "5.3.2": [0],
    "5.5.1": [0],
    "6.1.1": [0],
    "6.2.1": [0],
    "7.2.1": [0],
    "7.3.1": [0],
    "8.2.1": [0],
    "9.3.1": [0],
    "A.1.1": [0],
}

MATRIX_LABEL = "5.3.1"
TABLE_SETTINGS = {
    "vertical_strategy": "text",
    "horizontal_strategy": "text",
    "text_x_tolerance": 3,
    "text_y_tolerance": 3,
}


def rounded_bbox(bbox: tuple[float, ...] | list[float]) -> list[float]:
    return [round(float(value), 2) for value in bbox]


def merge_cell_text(previous: str, continuation: str) -> str:
    previous = " ".join(previous.split())
    continuation = " ".join(continuation.split())
    if previous.endswith("-") and continuation[:1].islower():
        return previous[:-1] + continuation
    if previous[-1:] in ("–", "—") and continuation[:1].islower():
        return previous + continuation
    return f"{previous} {continuation}".strip()


def normalize_grid(raw_rows: list[list[str | None]]) -> list[list[str]]:
    """Pad uneven rows and join wrapped lines without losing cell positions."""
    column_count = max((len(row) for row in raw_rows), default=0)
    normalized = [
        [" ".join((cell or "").split()) for cell in row]
        + [""] * (column_count - len(row))
        for row in raw_rows
    ]

    complete_rows: list[list[str]] = []
    for row in normalized:
        if not any(row):
            continue
        nonempty_cells = [cell for cell in row if cell]
        continuation = (
            bool(complete_rows)
            and (
                not row[0]
                or (
                    row[0][:1].islower()
                    and len(nonempty_cells) <= max(1, column_count // 2)
                )
            )
        )
        if continuation:
            previous = complete_rows[-1]
            complete_rows[-1] = [
                merge_cell_text(old, new) if new else old
                for old, new in zip(previous, row)
            ]
        else:
            complete_rows.append(row)
    return complete_rows


def extract_grid_from_words(
    page: pdfplumber.page.Page,
    table: pdfplumber.table.Table,
    region: list[float],
) -> list[list[str]]:
    words = page.extract_words(x_tolerance=1, y_tolerance=3)
    column_count = max((len(row.cells) for row in table.rows), default=0)
    column_bounds = []
    for column_index in range(column_count):
        cells = [
            row.cells[column_index]
            for row in table.rows
            if column_index < len(row.cells) and row.cells[column_index]
        ]
        if not cells:
            column_bounds.append(None)
        else:
            column_bounds.append(
                (
                    min(cell[0] for cell in cells),
                    max(cell[2] for cell in cells),
                )
            )

    extracted = []
    for row in table.rows:
        cells = [cell for cell in row.cells if cell]
        if not cells:
            extracted.append([""] * column_count)
            continue
        row_top = min(cell[1] for cell in cells)
        row_bottom = max(cell[3] for cell in cells)
        extracted_row = []
        for column_index, bounds in enumerate(column_bounds):
            if bounds is None:
                extracted_row.append("")
                continue
            left, right = bounds
            if column_index == column_count - 1:
                right = max(right, region[2])
            cell_words = [
                word
                for word in words
                if word["upright"]
                and left <= (word["x0"] + word["x1"]) / 2 < right
                and row_top <= (word["top"] + word["bottom"]) / 2 < row_bottom
            ]
            cell_words.sort(key=lambda word: (word["top"], word["x0"]))
            extracted_row.append(" ".join(word["text"] for word in cell_words))
        extracted.append(extracted_row)
    return extracted


def markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    escaped_headers = [value.replace("|", r"\|") for value in headers]
    lines = [
        "| " + " | ".join(escaped_headers) + " |",
        "| " + " | ".join("---" for _ in escaped_headers) + " |",
    ]
    for row in rows:
        cells = [value.replace("|", r"\|") for value in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def make_table_element(
    *,
    label: str,
    caption: str,
    page_number: int,
    context: dict[str, Any],
    bbox: list[float],
    grid_bbox: list[float],
    rows: list[list[str]],
    headers: list[str],
    header_row_indices: list[int],
    header_review_basis: str,
    preview_path: str,
) -> dict[str, Any]:
    body_rows = [
        row for index, row in enumerate(rows) if index not in header_row_indices
    ]
    return {
        "element_id": f"table-{label}",
        "label": label,
        "caption": caption,
        "page_number": page_number,
        "chapter": context.get("chapter"),
        "section": context.get("section"),
        "subsection": context.get("subsection"),
        "bbox": bbox,
        "grid_bbox": grid_bbox,
        "column_count": len(headers),
        "headers": headers,
        "header_row_indices": header_row_indices,
        "header_review": {
            "status": "visually_reviewed",
            "basis": header_review_basis,
        },
        "rows": rows,
        "markdown": markdown_table(headers, body_rows),
        "preview_path": preview_path,
    }


def get_caption_context(
    pages: list[dict[str, Any]], target_page: int, target_order: int
) -> dict[str, Any]:
    context = {"chapter": None, "section": None, "subsection": None}
    for page in pages:
        page_number = page["page_number"]
        if page_number > target_page:
            break
        records = sorted(
            page["elements"] + page["non_text_candidates"],
            key=lambda record: record["reading_order"],
        )
        for record in records:
            if page_number == target_page and record["reading_order"] >= target_order:
                break
            if record in page["elements"]:
                context = {
                    "chapter": record.get("chapter"),
                    "section": record.get("section"),
                    "subsection": record.get("subsection"),
                }
    return context


def infer_table_region(
    page_data: dict[str, Any], caption: dict[str, Any], page_width: float, page_height: float
) -> list[float] | None:
    caption_bottom = caption["bbox"][3]
    blocks = [
        record
        for record in page_data["elements"] + page_data["non_text_candidates"]
        if record.get("candidate_type") in (None, "ruled_table_content")
        and record.get("text", "").strip()
        and record["bbox"][1] >= caption_bottom - 1
    ]
    blocks.sort(key=lambda record: (record["bbox"][1], record["bbox"][0]))
    if not blocks:
        return None

    group = [blocks[0]]
    group_bottom = blocks[0]["bbox"][3]
    for block in blocks[1:]:
        if block["bbox"][1] - group_bottom > ROW_GAP_TOLERANCE:
            break
        group.append(block)
        group_bottom = max(group_bottom, block["bbox"][3])

    x0 = min(record["bbox"][0] for record in group) - REGION_PADDING
    y0 = min(record["bbox"][1] for record in group) - REGION_PADDING
    x1 = max(record["bbox"][2] for record in group) + REGION_PADDING
    y1 = max(record["bbox"][3] for record in group) + REGION_PADDING
    region = [
        max(0.0, x0),
        max(0.0, y0),
        min(page_width, x1),
        min(page_height, y1),
    ]
    return region if region[2] > region[0] and region[3] > region[1] else None


def reconstruct_confusion_matrix(
    page: pdfplumber.page.Page,
    region: list[float],
    table: pdfplumber.table.Table,
    rows: list[list[str]],
) -> tuple[list[list[str]], list[str], list[int], str] | None:
    words = page.extract_words(x_tolerance=2, y_tolerance=2)
    x0, y0, x1, y1 = region
    region_words = [
        word
        for word in words
        if word["x0"] >= x0
        and word["x1"] <= x1
        and word["top"] >= y0
        and word["bottom"] <= y1
    ]
    rotated_labels = [word for word in region_words if not word["upright"]]
    if len(rotated_labels) != 1 or len(rows) < 3 or len(table.rows) < 3:
        return None

    row_header = rotated_labels[0]["text"][::-1]
    grid_x0 = table.bbox[0]
    data_rows = []
    for row_index in range(1, len(rows)):
        cell_boxes = [cell for cell in table.rows[row_index].cells if cell]
        if not cell_boxes:
            return None
        row_top = min(cell[1] for cell in cell_boxes)
        row_bottom = max(cell[3] for cell in cell_boxes)
        row_label = next(
            (
                word["text"]
                for word in region_words
                if word["upright"]
                and word["x1"] <= grid_x0
                and word["top"] < row_bottom
                and word["bottom"] > row_top
            ),
            None,
        )
        if not row_label:
            return None
        data_rows.append([row_label] + rows[row_index])

    group_heading = next(
        (word["text"] for word in region_words if word["text"] == "Predicted"),
        None,
    )
    if not group_heading:
        return None
    column_headers = rows[0]
    canonical_rows = [
        ["", group_heading, ""],
        [row_header] + column_headers,
        *data_rows,
    ]
    headers = [
        row_header,
        f"{group_heading}: {column_headers[0]}",
        f"{group_heading}: {column_headers[1]}",
    ]
    return (
        canonical_rows,
        headers,
        [0, 1],
        "The rendered page has a grouped Predicted heading and a vertical Actual row-axis label.",
    )


def extract_tables(
    pdf_path: Path,
    canonical_path: Path,
    canonical: dict[str, Any],
    output_dir: Path,
) -> tuple[dict[str, Any], dict[str, Any]]:
    page_data_by_number = {
        page["page_number"]: page for page in canonical["pages"]
    }
    captions = [
        candidate
        for page in canonical["pages"]
        for candidate in page["non_text_candidates"]
        if candidate["candidate_type"] == "table_caption"
    ]
    detected_tables = []
    extraction_results = []
    preview_dir = output_dir / "previews"
    preview_dir.mkdir(parents=True, exist_ok=True)

    with pymupdf.open(pdf_path) as document, pdfplumber.open(pdf_path) as plumber:
        if len(document) != canonical["page_count"] or len(plumber.pages) != canonical["page_count"]:
            raise ValueError("PDF page count does not match canonical text JSON.")

        layout_candidate_count = 0
        for page in plumber.pages:
            layout_candidate_count += len(page.find_tables())

        for caption in captions:
            page_number = caption["page_number"]
            page_data = page_data_by_number[page_number]
            page = plumber.pages[page_number - 1]
            preview_page = document[page_number - 1]
            region = infer_table_region(
                page_data, caption, float(page.width), float(page.height)
            )
            if region is None:
                extraction_results.append(
                    {
                        "label": caption["label"],
                        "page_number": page_number,
                        "status": "missing",
                        "reason": "No contiguous text region was found below the caption.",
                    }
                )
                continue

            cropped_page = page.crop(tuple(region))
            candidates = cropped_page.find_tables(table_settings=TABLE_SETTINGS)
            if not candidates:
                extraction_results.append(
                    {
                        "label": caption["label"],
                        "page_number": page_number,
                        "status": "missing",
                        "reason": "No cell grid was detected in the caption-linked crop.",
                    }
                )
                continue
            table = max(
                candidates,
                key=lambda candidate: (
                    len(candidate.rows),
                    max((len(row.cells) for row in candidate.rows), default=0),
                ),
            )
            rows = normalize_grid(extract_grid_from_words(page, table, region))
            if not rows:
                extraction_results.append(
                    {
                        "label": caption["label"],
                        "page_number": page_number,
                        "status": "missing",
                        "reason": "The detected grid contained no nonempty cells.",
                    }
                )
                continue

            if caption["label"] == MATRIX_LABEL:
                reconstructed = reconstruct_confusion_matrix(
                    page, region, table, rows
                )
            else:
                reconstructed = None

            if reconstructed:
                rows, headers, header_row_indices, review_basis = reconstructed
            else:
                header_row_indices = TABLE_HEADER_ROWS.get(caption["label"])
                if header_row_indices is None or max(header_row_indices) >= len(rows):
                    raise ValueError(
                        f"No reviewed header decision is available for table "
                        f"{caption['label']} on page {page_number}."
                    )
                headers = rows[header_row_indices[-1]]
                review_basis = (
                    "Rendered page crop was inspected; the marked row contains "
                    "the table's column headings."
                )

            if any(len(row) != len(headers) for row in rows):
                raise ValueError(
                    f"Table {caption['label']} on page {page_number} has inconsistent "
                    "row widths after extraction."
                )

            label = caption["label"]
            safe_label = re.sub(r"[^A-Za-z0-9._-]", "_", label)
            preview_name = f"table_{safe_label}_page_{page_number}.png"
            preview_path = preview_dir / preview_name
            preview_bbox = [
                region[0],
                max(0.0, caption["bbox"][1] - REGION_PADDING),
                region[2],
                region[3],
            ]
            preview_page.get_pixmap(
                matrix=pymupdf.Matrix(PREVIEW_SCALE, PREVIEW_SCALE),
                clip=pymupdf.Rect(*preview_bbox),
                alpha=False,
            ).save(preview_path)

            context = get_caption_context(
                canonical["pages"], page_number, caption["reading_order"]
            )
            table_element = make_table_element(
                label=label,
                caption=caption["text"],
                page_number=page_number,
                context=context,
                bbox=rounded_bbox(region),
                grid_bbox=rounded_bbox(table.bbox),
                rows=rows,
                headers=headers,
                header_row_indices=header_row_indices,
                header_review_basis=review_basis,
                preview_path=(Path("previews") / preview_name).as_posix(),
            )
            detected_tables.append(table_element)
            extraction_results.append(
                {
                    "label": label,
                    "page_number": page_number,
                    "status": "extracted",
                    "column_count": table_element["column_count"],
                    "row_count": len(rows),
                    "preview_path": table_element["preview_path"],
                }
            )

    table_document = {
        "schema_version": 1,
        "source_pdf": str(pdf_path.resolve()),
        "source_canonical_json": str(canonical_path.resolve()),
        "page_count": canonical["page_count"],
        "count": len(detected_tables),
        "tables": detected_tables,
    }
    report = {
        "source_pdf": str(pdf_path.resolve()),
        "page_count_scanned": canonical["page_count"],
        "caption_candidate_count": len(captions),
        "layout_grid_candidate_count": layout_candidate_count,
        "detected_table_count": len(detected_tables),
        "tables": extraction_results,
        "limitations": [
            "Full-page grid detection includes false positives such as callout boxes and diagrams; only grids linked to numbered table captions are accepted.",
            "Cell boundaries are inferred from text alignment where the PDF does not provide ruled table lines.",
            "Header rows were assessed against rendered page crops; ambiguous or unreviewed headers are not guessed.",
            "Some source glyphs are not decoded consistently as text; use the rendered previews to verify those cells.",
        ],
    }
    return table_document, report


def build_report_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Table extraction report",
        "",
        f"- PDF pages scanned: {report['page_count_scanned']}",
        f"- Numbered table captions: {report['caption_candidate_count']}",
        f"- Full-page layout grid candidates (includes false positives): "
        f"{report['layout_grid_candidate_count']}",
        f"- Caption-linked tables extracted: {report['detected_table_count']}",
        "",
        "| Label | Page | Status | Columns | Rows | Preview |",
        "| --- | ---: | --- | ---: | ---: | --- |",
    ]
    for table in report["tables"]:
        preview = table.get("preview_path", "")
        lines.append(
            f"| {table['label']} | {table['page_number']} | {table['status']} | "
            f"{table.get('column_count', '')} | {table.get('row_count', '')} | "
            f"[open]({preview}) |"
        )
        if table.get("reason"):
            lines.append(f"\n{table['label']} extraction note: {table['reason']}\n")
    lines.extend(["", "## Limitations", ""])
    lines.extend(f"- {limitation}" for limitation in report["limitations"])
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract caption-linked PDF tables into canonical cell grids."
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
    table_document, report = extract_tables(
        pdf_path, canonical_path, canonical, output_dir
    )
    table_path = output_dir / "table_elements.json"
    report_path = output_dir / "table_extraction_report.md"
    table_path.write_text(
        json.dumps(table_document, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    report_path.write_text(build_report_markdown(report), encoding="utf-8")
    print(f"Extracted {table_document['count']} caption-linked tables.")
    print(f"Canonical tables: {table_path}")
    print(f"Report: {report_path}")
    print(f"Full-page layout candidates (including false positives): "
          f"{report['layout_grid_candidate_count']}")
    missing = [table for table in report["tables"] if table["status"] != "extracted"]
    if missing:
        raise SystemExit(
            f"Table extraction incomplete: {len(missing)} caption(s) were not extracted."
        )


if __name__ == "__main__":
    main()
