# Structured text extraction summary

- **Source PDF:** `C:\Users\USER\Downloads\Machine_Learning_Essentials.pdf`
- **Pages:** 48 (one-based in the JSON)
- **Canonical text elements:** 653
- **Heading counts:** `{"chapter": 10, "section": 41}`
- **Separately classified candidates:** 83 (`{"decorative_chapter_number": 5, "figure_caption": 18, "ruled_table_content": 45, "table_caption": 15}`)

## Heading decisions and uncertainty

- Numbered sections require a numbered prefix, bold font, and at least 12.5 pt text. Subsection depth follows the number of numeric components.
- Chapter headings require large bold text near the top of a page. A large standalone chapter number is paired with the next large bold title on that page.
- Heading context is carried forward across page breaks and reset when a new chapter or section is encountered. Unnumbered headings (for example, `Exercises`) are retained as text but do not change the hierarchy.
- Captions matching numbered `Table`/`Figure` labels are kept in `non_text_candidates`. Text blocks overlapping nearby ruled-table lines are also separated when detected. Unruled tables and figure annotations may still remain among text elements; no table/figure extraction or OCR was performed.
- Reading order follows PyMuPDF's top-to-bottom, left-to-right sorted text blocks. Multi-column or unusual layouts may not be ordered perfectly.
