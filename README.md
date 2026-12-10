# NidusLab PDF Chatbot — Milestones 1–3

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

The virtual environment is local and is excluded from Git.
