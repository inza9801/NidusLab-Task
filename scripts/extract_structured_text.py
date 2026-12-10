"""Extract canonical text elements and a heuristic heading hierarchy from a PDF."""

import argparse
import copy
import json
import re
import statistics
from pathlib import Path
from typing import Any

import pymupdf


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_AUDIT_PATH = PROJECT_ROOT / "storage" / "extracted" / "pdf_inspection.json"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "storage" / "extracted"
CHAPTER_FONT_SIZE = 20.0
SECTION_FONT_SIZE = 12.5
CAPTION_MAX_FONT_SIZE = 9.5
TABLE_LINE_MAX_DISTANCE = 140.0
TABLE_LINE_GROUP_GAP = 85.0

NUMBERED_HEADING_RE = re.compile(
    r"^\s*(?P<number>(?:\d+|[A-Z])\.\d+(?:\.\d+)?)\s+(?P<title>.+?)\s*$"
)
CHAPTER_HEADING_RE = re.compile(
    r"^\s*(?P<number>\d+|[A-Z])\s+(?P<title>\S.+?)\s*$"
)
STANDALONE_CHAPTER_RE = re.compile(r"^\s*(?P<number>\d+|[A-Z])\s*$")
CAPTION_RE = re.compile(
    r"^\s*(?P<kind>Table|Figure)\s+"
    r"(?P<label>(?:[A-Z]|\d+)(?:\.\d+)+)\.\s*(?P<caption>.*)$",
    re.IGNORECASE,
)


def rounded_bbox(rect: Any) -> list[float]:
    return [round(float(value), 2) for value in rect]


def block_text(block: dict[str, Any]) -> str:
    lines = []
    for line in block.get("lines", []):
        text = "".join(span.get("text", "") for span in line.get("spans", []))
        if text.strip():
            lines.append(text.strip())
    return "\n".join(lines)


def element_style(element: dict[str, Any]) -> tuple[float, bool]:
    spans = element["spans"]
    return (
        max((span["size"] for span in spans), default=0.0),
        any(span["bold"] for span in spans),
    )


def make_element(block: dict[str, Any], page_number: int, reading_order: int) -> dict[str, Any]:
    text_lines = []
    spans = []
    for line_number, line in enumerate(block.get("lines", [])):
        line_text = "".join(span.get("text", "") for span in line.get("spans", []))
        if line_text.strip():
            text_lines.append(line_text.strip())
        for span in line.get("spans", []):
            span_text = span.get("text", "")
            if not span_text.strip():
                continue
            flags = int(span.get("flags", 0))
            spans.append(
                {
                    "line_number": line_number,
                    "text": span_text,
                    "bbox": rounded_bbox(span["bbox"]),
                    "font": span.get("font", ""),
                    "size": round(float(span.get("size", 0)), 2),
                    "flags": flags,
                    "bold": bool(flags & 16),
                    "italic": bool(flags & 2),
                    "color": span.get("color"),
                }
            )
    return {
        "element_id": f"p{page_number:04d}-e{reading_order:04d}",
        "page_number": page_number,
        "reading_order": reading_order,
        "text": "\n".join(text_lines),
        "bbox": rounded_bbox(block["bbox"]),
        "spans": spans,
    }


def is_running_matter(element: dict[str, Any], page_height: float) -> bool:
    x0, y0, x1, y1 = element["bbox"]
    text = " ".join(element["text"].split())
    max_font_size = max((span["size"] for span in element["spans"]), default=0)
    if y0 < 40 or y1 > page_height - 18:
        return True
    if re.fullmatch(r"[ivxlcdm]+|\d+", text, re.IGNORECASE) and (
        x0 < 45 or x1 > 430
    ) and max_font_size <= 10.5:
        return True
    return False


def detect_page_chapters(elements: list[dict[str, Any]]) -> tuple[dict[str, Any], set[str]]:
    chapter_headings: dict[str, Any] = {}
    decorative_numbers: set[str] = set()

    for index, element in enumerate(elements):
        text = " ".join(element["text"].split())
        max_size, bold = element_style(element)
        y0 = element["bbox"][1]
        if max_size < CHAPTER_FONT_SIZE or not bold or y0 > 180:
            continue

        match = CHAPTER_HEADING_RE.match(text)
        if match:
            chapter_headings[element["element_id"]] = {
                "number": match.group("number"),
                "title": match.group("title").strip(),
            }
            continue

        standalone = STANDALONE_CHAPTER_RE.match(text)
        if not standalone or max_size < 30:
            continue

        following = [
            candidate
            for candidate in elements[index + 1 :]
            if candidate["bbox"][1] < 180
            and candidate["bbox"][1] > y0
            and element_style(candidate)[0] >= CHAPTER_FONT_SIZE
            and element_style(candidate)[1]
        ]
        if not following:
            continue
        title_element = min(following, key=lambda candidate: candidate["bbox"][1])
        title = " ".join(title_element["text"].split())
        if title:
            chapter_headings[title_element["element_id"]] = {
                "number": standalone.group("number"),
                "title": title,
            }
            decorative_numbers.add(element["element_id"])
    return chapter_headings, decorative_numbers


def classify_heading(
    element: dict[str, Any], chapter_headings: dict[str, Any]
) -> dict[str, str] | None:
    chapter = chapter_headings.get(element["element_id"])
    if chapter:
        return {"level": "chapter", **chapter}

    text = " ".join(element["text"].split())
    max_size, bold = element_style(element)
    if max_size < SECTION_FONT_SIZE or not bold:
        return None

    match = NUMBERED_HEADING_RE.match(text)
    if not match:
        return None
    number = match.group("number")
    depth = number.count(".")
    return {
        "level": "section" if depth == 1 else "subsection",
        "number": number,
        "title": match.group("title").strip(),
    }


def add_heading_context(
    pages: list[dict[str, Any]], initial_context: dict[str, Any] | None = None
) -> None:
    context = copy.deepcopy(
        initial_context
        or {"chapter": None, "section": None, "subsection": None}
    )
    for page in pages:
        ordered_records = sorted(
            page["elements"] + page["non_text_candidates"],
            key=lambda record: record["reading_order"],
        )
        for record in ordered_records:
            heading = record.pop("_heading", None)
            if heading:
                context_entry = {
                    "number": heading["number"],
                    "title": heading["title"],
                    "page_number": record["page_number"],
                    "bbox": record["bbox"],
                }
                if heading["level"] == "chapter":
                    context["chapter"] = context_entry
                    context["section"] = None
                    context["subsection"] = None
                elif heading["level"] == "section":
                    context["section"] = context_entry
                    context["subsection"] = None
                else:
                    context["subsection"] = context_entry
                record["heading"] = heading
            else:
                record["heading"] = None
            record["chapter"] = copy.deepcopy(context["chapter"])
            record["section"] = copy.deepcopy(context["section"])
            record["subsection"] = copy.deepcopy(context["subsection"])


def horizontal_rules(page: pymupdf.Page) -> list[tuple[float, float, float]]:
    rules = []
    for drawing in page.get_drawings():
        for item in drawing.get("items", []):
            if item[0] != "l":
                continue
            start, end = item[1], item[2]
            if abs(start.y - end.y) <= 1.0 and abs(start.x - end.x) >= 100:
                rules.append(
                    (min(float(start.x), float(end.x)), float(start.y), max(float(start.x), float(end.x)))
                )
    return rules


def table_region_for_caption(
    caption_bbox: list[float], rules: list[tuple[float, float, float]]
) -> list[float] | None:
    caption_x0, caption_y0, caption_x1, caption_y1 = caption_bbox
    groups: list[list[tuple[float, float, float]]] = []
    for rule in sorted(rules, key=lambda item: item[1]):
        matching_group = None
        for group in groups:
            last = group[-1]
            overlap = max(0.0, min(rule[2], last[2]) - max(rule[0], last[0]))
            width = max(1.0, min(rule[2] - rule[0], last[2] - last[0]))
            if overlap / width >= 0.7 and rule[1] - last[1] <= TABLE_LINE_GROUP_GAP:
                matching_group = group
                break
        if matching_group is None:
            groups.append([rule])
        else:
            matching_group.append(rule)

    nearby = []
    for group in groups:
        if len(group) < 2:
            continue
        x0 = min(rule[0] for rule in group)
        x1 = max(rule[2] for rule in group)
        y0 = min(rule[1] for rule in group)
        y1 = max(rule[1] for rule in group)
        x_overlap = max(0.0, min(x1, caption_x1) - max(x0, caption_x0))
        if x_overlap < min(x1 - x0, caption_x1 - caption_x0) * 0.25:
            continue
        if y0 >= caption_y1:
            distance = y0 - caption_y1
        elif y1 <= caption_y0:
            distance = caption_y0 - y1
        else:
            distance = 0.0
        if distance <= TABLE_LINE_MAX_DISTANCE and y1 - y0 >= 12:
            nearby.append((distance, [x0, y0, x1, y1]))
    return min(nearby, key=lambda item: item[0])[1] if nearby else None


def caption_candidate(
    element: dict[str, Any], max_font_size: float
) -> dict[str, str] | None:
    if max_font_size > CAPTION_MAX_FONT_SIZE:
        return None
    match = CAPTION_RE.match(" ".join(element["text"].split()))
    if not match:
        return None
    kind = match.group("kind").lower()
    return {
        "candidate_type": f"{kind}_caption",
        "label": match.group("label"),
    }


def overlaps_region(bbox: list[float], region: list[float]) -> bool:
    x0 = max(bbox[0], region[0])
    y0 = max(bbox[1], region[1])
    x1 = min(bbox[2], region[2])
    y1 = min(bbox[3], region[3])
    intersection = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    element_area = max(1.0, (bbox[2] - bbox[0]) * (bbox[3] - bbox[1]))
    return intersection / element_area >= 0.5


def extract_document(
    document: pymupdf.Document,
    source_pdf: Path,
    audit_path: Path | None = None,
) -> dict[str, Any]:
    pages = []
    for page_index in range(len(document)):
        page = document[page_index]
        page_number = page_index + 1
        raw_blocks = [
            block
            for block in page.get_text("dict", sort=True)["blocks"]
            if block.get("type") == 0 and block_text(block).strip()
        ]
        elements = [
            make_element(block, page_number, index)
            for index, block in enumerate(raw_blocks)
        ]
        running_elements = [
            element for element in elements if is_running_matter(element, page.rect.height)
        ]
        elements = [
            element
            for element in elements
            if not is_running_matter(element, page.rect.height)
        ]

        chapter_headings, decorative_numbers = detect_page_chapters(elements)
        heading_by_id = {
            element["element_id"]: classify_heading(element, chapter_headings)
            for element in elements
        }
        rules = horizontal_rules(page)
        caption_entries = []
        table_regions = []
        for element in elements:
            max_size = max((span["size"] for span in element["spans"]), default=0)
            caption = caption_candidate(element, max_size)
            if not caption:
                continue
            region = (
                table_region_for_caption(element["bbox"], rules)
                if caption["candidate_type"] == "table_caption"
                else None
            )
            caption_entries.append((element, caption, region))
            if region:
                table_regions.append(region)

        excluded = []
        excluded_ids = set(decorative_numbers)
        caption_ids = set()
        for element, caption, region in caption_entries:
            caption_ids.add(element["element_id"])
            excluded_ids.add(element["element_id"])
            item = {
                "element_id": element["element_id"],
                "page_number": page_number,
                "reading_order": element["reading_order"],
                "text": element["text"],
                "bbox": element["bbox"],
                "spans": element["spans"],
                "candidate_type": caption["candidate_type"],
                "label": caption["label"],
                "related_table_region_bbox": region,
            }
            excluded.append(item)

        for element in elements:
            if element["element_id"] in excluded_ids:
                continue
            matching_region = next(
                (region for region in table_regions if overlaps_region(element["bbox"], region)),
                None,
            )
            if matching_region:
                excluded_ids.add(element["element_id"])
                excluded.append(
                    {
                        "element_id": element["element_id"],
                        "page_number": page_number,
                        "reading_order": element["reading_order"],
                        "text": element["text"],
                        "bbox": element["bbox"],
                        "spans": element["spans"],
                        "candidate_type": "ruled_table_content",
                        "related_table_region_bbox": matching_region,
                    }
                )
        for element in elements:
            if element["element_id"] in decorative_numbers:
                excluded.append(
                    {
                        "element_id": element["element_id"],
                        "page_number": page_number,
                        "reading_order": element["reading_order"],
                        "text": element["text"],
                        "bbox": element["bbox"],
                        "spans": element["spans"],
                        "candidate_type": "decorative_chapter_number",
                    }
                )

        kept_elements = []
        for element in elements:
            if element["element_id"] in excluded_ids:
                continue
            heading = heading_by_id[element["element_id"]]
            if heading:
                element["_heading"] = heading
            kept_elements.append(element)

        pages.append(
            {
                "page_number": page_number,
                "elements": kept_elements,
                "non_text_candidates": excluded,
                "running_matter_excluded_count": len(running_elements),
            }
        )

    add_heading_context(pages)
    heading_counts: dict[str, int] = {}
    candidate_counts: dict[str, int] = {}
    for page in pages:
        for element in page["elements"]:
            if element["heading"]:
                level = element["heading"]["level"]
                heading_counts[level] = heading_counts.get(level, 0) + 1
        for candidate in page["non_text_candidates"]:
            kind = candidate["candidate_type"]
            candidate_counts[kind] = candidate_counts.get(kind, 0) + 1

    return {
        "schema_version": 1,
        "source_pdf": str(source_pdf.resolve()),
        "source_audit_json": str(audit_path.resolve()) if audit_path else None,
        "page_count": len(pages),
        "heading_detection": {
            "chapter_min_font_size": CHAPTER_FONT_SIZE,
            "section_min_font_size": SECTION_FONT_SIZE,
            "requires_bold_for_numbered_sections": True,
            "numbering_patterns": [
                "chapter: integer or appendix letter plus title",
                "section: chapter.number",
                "subsection: chapter.section.number",
            ],
            "uncertainty": (
                "Heading hierarchy is heuristic. Numbered headings require bold "
                "typography and a minimum font size; chapter headings also use "
                "large type and top-of-page placement. Unnumbered headings such as "
                "Exercises remain ordinary text. Ruled table cells and labeled "
                "table/figure captions are retained separately as candidates, not "
                "extracted as tables or figures."
            ),
            "counts": heading_counts,
        },
        "non_text_candidate_counts": candidate_counts,
        "pages": pages,
    }


def build_summary(report: dict[str, Any]) -> str:
    pages = report["pages"]
    element_count = sum(len(page["elements"]) for page in pages)
    excluded_count = sum(len(page["non_text_candidates"]) for page in pages)
    lines = [
        "# Structured text extraction summary",
        "",
        f"- **Source PDF:** `{report['source_pdf']}`",
        f"- **Pages:** {report['page_count']} (one-based in the JSON)",
        f"- **Canonical text elements:** {element_count}",
        f"- **Heading counts:** `{json.dumps(report['heading_detection']['counts'], sort_keys=True)}`",
        f"- **Separately classified candidates:** {excluded_count} "
        f"(`{json.dumps(report['non_text_candidate_counts'], sort_keys=True)}`)",
        "",
        "## Heading decisions and uncertainty",
        "",
        "- Numbered sections require a numbered prefix, bold font, and at least "
        f"{SECTION_FONT_SIZE:g} pt text. Subsection depth follows the number of "
        "numeric components.",
        "- Chapter headings require large bold text near the top of a page. A large "
        "standalone chapter number is paired with the next large bold title on that page.",
        "- Heading context is carried forward across page breaks and reset when a new "
        "chapter or section is encountered. Unnumbered headings (for example, "
        "`Exercises`) are retained as text but do not change the hierarchy.",
        "- Captions matching numbered `Table`/`Figure` labels are kept in "
        "`non_text_candidates`. Text blocks overlapping nearby ruled-table lines are "
        "also separated when detected. Unruled tables and figure annotations may still "
        "remain among text elements; no table/figure extraction or OCR was performed.",
        "- Reading order follows PyMuPDF's top-to-bottom, left-to-right sorted text "
        "blocks. Multi-column or unusual layouts may not be ordered perfectly.",
    ]
    return "\n".join(lines) + "\n"


def load_audit(audit_path: Path) -> dict[str, Any]:
    if not audit_path.is_file():
        raise FileNotFoundError(f"PDF audit report not found: {audit_path}")
    return json.loads(audit_path.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract canonical PDF text blocks and infer heading context."
    )
    parser.add_argument(
        "--audit-json",
        type=Path,
        default=DEFAULT_AUDIT_PATH,
        help=f"Milestone 2 audit JSON (default: {DEFAULT_AUDIT_PATH}).",
    )
    parser.add_argument(
        "--pdf",
        type=Path,
        help="PDF override; must refer to the same file recorded in the audit.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Output directory (default: {DEFAULT_OUTPUT_DIR}).",
    )
    args = parser.parse_args()

    audit_path = args.audit_json.resolve()
    audit = load_audit(audit_path)
    audited_pdf = Path(audit["source_pdf"]).resolve()
    pdf_path = args.pdf.resolve() if args.pdf else audited_pdf
    if pdf_path != audited_pdf:
        parser.error(f"--pdf must match the audit source: {audited_pdf}")
    if not pdf_path.is_file():
        parser.error(f"PDF file does not exist: {pdf_path}")

    with pymupdf.open(pdf_path) as document:
        if len(document) != audit["page_count"]:
            parser.error(
                f"PDF page count {len(document)} does not match audit "
                f"page count {audit['page_count']}"
            )
        report = extract_document(document, pdf_path, audit_path)

    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "canonical_text.json"
    summary_path = output_dir / "structured_text_summary.md"
    json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    summary_path.write_text(build_summary(report), encoding="utf-8")
    print(f"Extracted {report['page_count']} pages from {pdf_path}")
    print(f"Canonical text JSON: {json_path}")
    print(f"Summary: {summary_path}")


if __name__ == "__main__":
    main()
