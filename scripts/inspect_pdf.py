"""Create a structural, read-only inspection report for a PDF."""

import argparse
import json
import os
import statistics
from pathlib import Path
from typing import Any

import pymupdf


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "storage" / "extracted"
HEADING_MIN_FONT_SIZE = 12.0
HEADING_FONT_RATIO = 1.35
DRAWING_SAMPLE_LIMIT = 12


def rounded_bbox(rect: Any) -> list[float]:
    return [round(float(value), 2) for value in rect]


def inspect_page(page: pymupdf.Page, page_number: int) -> dict[str, Any]:
    extracted_text = page.get_text()
    blocks = page.get_text("dict")["blocks"]
    text_blocks = []
    image_blocks = []
    lines_for_heading = []
    font_sizes = []
    replacement_character_count = extracted_text.count("\ufffd")

    for block_number, block in enumerate(blocks):
        if block.get("type") == 1:
            image_blocks.append(
                {
                    "bbox": rounded_bbox(block["bbox"]),
                    "width": block.get("width"),
                    "height": block.get("height"),
                    "extension": block.get("ext"),
                    "colorspace": block.get("colorspace"),
                    "bits_per_component": block.get("bpc"),
                }
            )
            continue

        block_text_lines = []
        block_font_styles = set()
        for line in block.get("lines", []):
            line_text_parts = []
            line_font_sizes = []
            for span in line.get("spans", []):
                span_text = span.get("text", "")
                line_text_parts.append(span_text)
                if not span_text.strip():
                    continue
                size = round(float(span.get("size", 0)), 2)
                flags = int(span.get("flags", 0))
                font_sizes.append(size)
                line_font_sizes.append(size)
                block_font_styles.add(
                    (
                        span.get("font", ""),
                        size,
                        flags,
                        bool(flags & 16),
                        bool(flags & 2),
                    )
                )

            line_text = "".join(line_text_parts).strip()
            if line_text:
                block_text_lines.append(line_text)
                if line_font_sizes:
                    lines_for_heading.append(
                        {
                            "text": line_text,
                            "bbox": rounded_bbox(line["bbox"]),
                            "font_size": max(line_font_sizes),
                        }
                    )

        if block_text_lines:
            text_blocks.append(
                {
                    "block_number": block_number,
                    "bbox": rounded_bbox(block["bbox"]),
                    "text": "\n".join(block_text_lines),
                    "fonts": [
                        {
                            "font": font,
                            "size": size,
                            "flags": flags,
                            "bold": bold,
                            "italic": italic,
                        }
                        for font, size, flags, bold, italic in sorted(
                            block_font_styles
                        )
                    ],
                }
            )

    typical_font_size = statistics.median(font_sizes) if font_sizes else 0
    heading_threshold = max(
        HEADING_MIN_FONT_SIZE, typical_font_size * HEADING_FONT_RATIO
    )
    heading_candidates = [
        {
            "text": line["text"],
            "bbox": line["bbox"],
            "font_size": line["font_size"],
        }
        for line in lines_for_heading
        if line["font_size"] >= heading_threshold
        and len(line["text"]) >= 3
        and not line["text"].strip().isdigit()
    ]

    drawings = page.get_drawings()
    drawing_samples = [
        {
            "bbox": rounded_bbox(drawing["rect"]),
            "item_count": len(drawing.get("items", [])),
            "type": drawing.get("type"),
            "has_fill": drawing.get("fill") is not None,
            "has_stroke": drawing.get("color") is not None,
        }
        for drawing in drawings[:DRAWING_SAMPLE_LIMIT]
    ]

    return {
        "page_number": page_number,
        "text_length": len(extracted_text),
        "text_block_count": len(text_blocks),
        "text_blocks": text_blocks,
        "font_size_median": round(typical_font_size, 2),
        "heading_threshold": round(heading_threshold, 2),
        "likely_heading_candidates": heading_candidates,
        "image_block_count": len(image_blocks),
        "image_blocks": image_blocks,
        "vector_drawing_count": len(drawings),
        "vector_drawing_samples": drawing_samples,
        "vector_drawing_samples_truncated": len(drawings) > DRAWING_SAMPLE_LIMIT,
        "replacement_character_count": replacement_character_count,
    }


def build_summary(report: dict[str, Any]) -> str:
    pages = report["pages"]
    text_lengths = [page["text_length"] for page in pages]
    total_drawings = sum(page["vector_drawing_count"] for page in pages)
    pages_with_drawings = sum(page["vector_drawing_count"] > 0 for page in pages)
    pages_with_images = sum(page["image_block_count"] > 0 for page in pages)
    heading_count = sum(len(page["likely_heading_candidates"]) for page in pages)
    replacements = sum(page["replacement_character_count"] for page in pages)

    lines = [
        "# PDF inspection summary",
        "",
        f"- **Source PDF:** `{report['source_pdf']}`",
        f"- **Pages:** {report['page_count']}",
        f"- **Extracted characters per page:** {min(text_lengths)} to {max(text_lengths)}",
        f"- **Likely heading candidates:** {heading_count}",
        f"- **Pages with image blocks:** {pages_with_images}",
        f"- **Vector drawing items:** {total_drawings} across {pages_with_drawings} pages",
        f"- **Unicode replacement characters:** {replacements}",
        "",
        "## Extraction notes",
        "",
        "- Heading candidates use a font-size heuristic: line font size must be at least "
        f"{HEADING_MIN_FONT_SIZE:g} pt and {HEADING_FONT_RATIO:g} times that page's "
        "median extracted font size. They are candidates, not verified headings.",
        "- Image blocks describe raster images exposed by PyMuPDF. Diagrams may instead "
        "be encoded as vector drawings; drawing counts and a bounded set of bounding "
        "boxes are reported but can also include rules, borders, and other page graphics.",
        "- Text, font, and bounding-box data come from the PDF's text layer. No OCR was "
        "run; replacement-character counts flag possible font-encoding loss.",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inspect PDF text layout and graphics without modifying the PDF."
    )
    parser.add_argument(
        "--pdf",
        default=os.environ.get("PDF_PATH"),
        help="PDF file path (defaults to the PDF_PATH environment variable).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Report directory (default: {DEFAULT_OUTPUT_DIR}).",
    )
    args = parser.parse_args()
    if not args.pdf:
        parser.error("provide --pdf or set the PDF_PATH environment variable")

    pdf_path = Path(args.pdf).expanduser().resolve()
    if not pdf_path.is_file():
        parser.error(f"PDF file does not exist: {pdf_path}")

    with pymupdf.open(pdf_path) as document:
        pages = [
            inspect_page(document[index], index + 1)
            for index in range(len(document))
        ]
        report = {
            "source_pdf": str(pdf_path),
            "file_size_bytes": pdf_path.stat().st_size,
            "pdf_metadata": document.metadata,
            "page_count": len(document),
            "pages": pages,
        }

    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "pdf_inspection.json"
    summary_path = output_dir / "pdf_inspection_summary.md"
    json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    summary_path.write_text(build_summary(report), encoding="utf-8")

    print(f"Inspected {report['page_count']} pages: {pdf_path}")
    print(f"JSON report: {json_path}")
    print(f"Summary: {summary_path}")


if __name__ == "__main__":
    main()
