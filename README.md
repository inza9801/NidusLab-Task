# NidusLab PDF Chatbot — Milestones 1–5

Milestone 1 sets up the project folders and Python environment. Milestone 2
provides a read-only structural inspection of the source PDF. Milestone 3
extracts canonical text blocks and attaches a heuristic heading hierarchy.
No chatbot functionality is included yet.

## Windows PowerShell setup

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -e .
python -c "import pymupdf, pdfplumber; print('PDF inspection dependencies imported successfully')"
```

Copy `.env.example` to `.env` and set `PDF_PATH`, or pass the PDF path directly.
Run the inspection from the repository root:

```powershell
python .\scripts\inspect_pdf.py --pdf "C:\path\to\Machine_Learning_Essentials.pdf"
```

The JSON report and human-readable summary are written to `storage/extracted/`.
The script does not modify the source PDF. Heading detection is heuristic,
graphics may be vector-based, and no OCR is performed.

Run structured extraction from the Milestone 2 audit (which supplies the exact
source PDF path and is checked against the PDF page count):

```powershell
python .\scripts\extract_structured_text.py
```

The canonical page/element data is written to
`storage/extracted/canonical_text.json`; the heading decisions and limitations
are summarized in `storage/extracted/structured_text_summary.md`. Run the
focused standard-library tests with:

```powershell
python -m unittest discover -s tests -v
```

## Milestone 4 — table extraction

After Milestone 3 has generated `canonical_text.json`, extract the numbered
table captions and their complete cell grids:

```powershell
python .\scripts\extract_tables.py
```

The script scans every PDF page for layout-grid candidates, then accepts only
grids matched to a numbered table caption. It writes canonical tables to
`storage/extracted/tables/table_elements.json`, a per-caption status report to
`storage/extracted/tables/table_extraction_report.md`, and page crops containing
each table and caption to `storage/extracted/tables/previews/`. The JSON keeps
all rows and cells, records reviewed header rows, and includes Markdown for
display. Full-page layout detection can identify callouts and diagrams as
candidate grids; these are not counted as extracted tables unless linked to a
table caption.

## Milestone 5 — figure extraction

After Milestone 3 has generated `canonical_text.json`, extract caption-linked
figure crops and local visual descriptions:

```powershell
python .\scripts\extract_figures.py
```

The script uses page vector/image geometry and figure captions to select crop
regions; it sends one crop at a time to the configured Ollama vision model.
Set `OLLAMA_BASE_URL` and `VISION_MODEL` in the process environment or override
them with `--ollama-url` and `--vision-model`. Tesseract is invoked only when
native PDF text in a figure crop is insufficient; set `TESSERACT_CMD` or pass
`--tesseract` if the executable is not on `PATH`.

Canonical figure records are written to
`storage/extracted/figures/figure_elements.json`, with processing status and
failures in `figure_processing_report.md` and image crops in `crops/`. OCR/text
evidence and the single structured vision description remain together in each
figure record; no duplicate OCR or description chunks are created. Figures
with missing text, model disagreement, or stated uncertainty are flagged for
manual review.

## Milestone 6 — formulas and worked examples

After Milestones 3 and 4 have generated the canonical text and table records,
extract the reviewed equations, classification calculations, and worked
examples:

```powershell
python .\scripts\extract_formulas.py
```

The script writes canonical records to
`storage/extracted/formulas/formula_elements.json` and a page/label inventory
to `storage/extracted/formulas/formula_extraction_report.md`. Formula records
retain source section, one-based page number, bounding box, variable definitions,
conditions, and linked worked examples. Examples without a printed formula are
kept as examples without deriving one. The page 26 example is read from the
canonical non-text candidates as it was classified as ruled-table content.
Equation transcriptions were visually reviewed; this milestone does not execute
formulas or build retrieval, an API, or a frontend.

The virtual environment is local and is excluded from Git.
