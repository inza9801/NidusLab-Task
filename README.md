# NidusLab PDF Chatbot

A local PDF-grounded chatbot with hybrid retrieval, table/figure/formula
evidence, conversation history, and a React PDF source viewer.

## Ready-to-run setup (Windows PowerShell)

The repository includes the prepared extraction data, 91 retrieval chunks,
BM25 corpus, Chroma vector index, and the source PDF
`Machine_Learning_Essentials.pdf` in the project root. A normal setup does not
need to rerun PDF extraction or index-building scripts. The UI loads that
project-local PDF by default; set `PDF_PATH` only if you want to use another
copy.

### Prerequisites

- Git
- Python 3.10 or newer ([downloads](https://www.python.org/downloads/))
- Node.js 20.19+ or 22.12+ ([downloads](https://nodejs.org/en/download))
- Ollama installed locally ([Windows installer](https://ollama.com/download/windows))

### 1. Clone and install the backend

```powershell
git clone https://github.com/inza9801/NidusLab-Task.git
Set-Location .\NidusLab-Task

py -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install -e .
```

### 2. Install the local Ollama models

The application uses Ollama for chat and query embeddings:

```powershell
ollama pull qwen2.5:3b
ollama pull nomic-embed-text:v1.5
```

If Ollama is not already running as a service, start it in another terminal
with `ollama serve`.

### 3. Start the API

Run this from the repository root. The bundled project-root PDF is loaded by
default. Set `PDF_PATH` only to override it.

```powershell
$env:OLLAMA_BASE_URL = "http://localhost:11434"
$env:CHAT_MODEL = "qwen2.5:3b"
$env:EMBEDDING_MODEL = "nomic-embed-text:v1.5"
# Optional override:
# $env:PDF_PATH = "C:\path\to\another-copy.pdf"
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

The application reads configuration from process environment variables;
`.env.example` documents supported values but is not automatically loaded.
The default storage paths point to the prepared assets under `storage/`.

### 4. Start the frontend

Open a second terminal at the repository root:

```powershell
Set-Location .\frontend
npm ci
npm run dev
```

Open <http://127.0.0.1:5173>. Vite proxies API requests to the backend at
`http://127.0.0.1:8000`.

### Tests

Keep the tests in the repository; they are not needed to run the app but are
useful when changing it:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v

Set-Location .\frontend
npm ci
npm test
npm run build
```

### Storage and rebuilds

Keep `storage/extracted/`, `storage/bm25_index/`, and `storage/vector_index/`
in the repository: they are required for out-of-the-box retrieval. The local
SQLite chat-history database is ignored and is created automatically. The
`scripts/` directory and retrieval chunk database are also kept. Do not run
the extraction or index-building scripts for a normal clone; rerun them only
when intentionally replacing or regenerating the source corpus. See
[AI_PROMPTS.md](AI_PROMPTS.md) for the project prompts and
[TEST_REPORT.md](TEST_REPORT.md) for evaluation details.

## Data preparation and milestone history

Milestone 1 sets up the project folders and Python environment. Milestone 2
provides a read-only structural inspection of the source PDF. Milestone 3
extracts canonical text blocks and attaches a heuristic heading hierarchy.
These commands are only needed when rebuilding the prepared storage assets.

Run a structural inspection from the repository root:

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
are summarized in `storage/extracted/structured_text_summary.md`.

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
figure crops and model-assisted figure records:

```powershell
python .\scripts\extract_figures.py
```

The script uses page vector/image geometry and figure captions to select crop
regions; it sends one crop at a time, with its caption, to the configured local
Ollama vision model. Native PDF/OCR text is not part of the model prompt; it is
used afterward for phrase comparison. Set `OLLAMA_BASE_URL` and `VISION_MODEL`
in the process environment or override them with `--ollama-url` and
`--vision-model`. Tesseract is invoked only when native PDF text in a figure
crop is insufficient; set `TESSERACT_CMD` or pass `--tesseract` if the
executable is not on `PATH`.

Canonical figure records are written to
`storage/extracted/figures/figure_elements.json`, with processing status and
failures in `figure_processing_report.md` and image crops in `crops/`. OCR/text
evidence and the structured description remain together in each figure record;
new runs also retain the raw model response in `raw_vision_response`. Earlier
records have `raw_vision_response: null`: the prior script version discarded
the response after parsing, so those raw strings cannot be recovered. The
phrase comparison is heuristic and uses the caption as context; it is not proof
that a description is correct. Human-verified corrections to selected figure
records are documented in `AI_USAGE.md`. Figures with unresolved comparison,
text, or description issues remain flagged for manual review.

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

## Milestone 7 — canonical validation and retrieval chunks

After Milestones 3–6 have generated their canonical JSON, validate the records
and build retrieval chunks:

```powershell
python .\scripts\create_retrieval_chunks.py
```

The script writes `storage/extracted/retrieval/chunks.json` and
`storage/extracted/retrieval/validation_report.json`. Text is grouped within a
subsection at an approximate 500-token target; complete tables remain atomic,
and formula records keep their definitions, conditions, and linked examples
together. Only figures without review flags are included. Text overlapping
table or figure regions, and formula source text represented in formula chunks,
is not duplicated as separate text. Chapter-opening text without a numbered
section uses its existing chapter heading as explicitly marked chapter-level
context; front matter without chapter context is excluded and reported.

Token counts are estimates, not model-tokenizer counts. This milestone does
not create embeddings, ChromaDB, BM25 indexes, API routes, or a frontend.

## Milestone 8 — embeddings and persistent ChromaDB

The prepared ChromaDB index is included for a normal clone. Only rebuild it
after intentionally changing the retrieval chunks. Provide the local source
PDF path explicitly:

```powershell
$sourcePdf = "C:\path\to\Machine_Learning_Essentials.pdf"
python .\scripts\build_vector_index.py --source-pdf $sourcePdf
```

The command checks the retrieval validation report, embeds chunks with the
configured Ollama embedding model, stores scalar metadata and chunk text in
`storage/vector_index/`, writes a manifest, then runs a verification query and
checks that its results map back to canonical elements. The manifest records
the source PDF SHA-256, canonical extraction and chunk schema versions,
embedding model and dimension, and build timestamp. A matching existing index
is reopened without re-embedding documents. If its inputs changed, the command
stops and asks for an explicit rebuild:

```powershell
python .\scripts\build_vector_index.py --source-pdf $sourcePdf --rebuild
```

Configure `EMBEDDING_MODEL`, `OLLAMA_BASE_URL`, `CHROMA_PERSIST_DIR`, and
`CHROMA_COLLECTION` in the process environment, or override them with the
corresponding command-line options. The required local Ollama model is
`nomic-embed-text:v1.5`. The full canonical records remain in
`storage/extracted/`; Chroma stores only retrieval chunk text, embeddings, and
scalar metadata. This milestone does not add BM25, answer generation, an API,
or a frontend.

## Milestone 9 — BM25 and hybrid retrieval

After Milestone 8 has built the ChromaDB vector index, build the persisted
tokenized BM25 corpus from the validated retrieval chunks:

```powershell
python .\scripts\build_bm25_index.py
```

The corpus is written to `storage/bm25_index/tokenized_corpus.json`. Its
manifest data includes the chunk hash, schema/tokenizer versions, and stable
chunk IDs; the index can be reproducibly rebuilt from `chunks.json`. Set
`BM25_CORPUS_PATH` to choose another location. Tokenization retains dotted
labels, identifiers, formula terms, and numeric strings rather than dropping
them as punctuation or noise.

The retrieval module runs BM25 and Chroma vector top-k searches over the same
chunk IDs, then fuses their one-based ranks with Reciprocal Rank Fusion
(`k=60`). Results include the fused score, each retriever's rank and score
where applicable, and the chunk metadata needed to trace sources. This
milestone does not generate natural-language answers, expose an API, or
calibrate retrieval thresholds.

## Milestone 10 — evidence sufficiency and abstention

The deterministic evidence assessor accepts the question and hybrid candidates,
checks requested labels, numeric values, both comparison sides, condition
terms, and all remaining question-specific terms, then resolves selected chunks
to canonical element IDs.
Every selected canonical record must exist and have a valid page and section or
chapter context. It returns sufficiency, verbatim evidence excerpts, missing
information, selected canonical IDs, and source metadata. Independent supported
parts can be reported separately; unsupported parts are marked missing, and a
question with no supported part returns an empty `sources` list.

Initialize `EvidenceSufficiencyValidator` with the retrieval chunk document and
the canonical element map, then call `assess(question, hybrid_candidates)`.

This is a conservative deterministic safeguard, not a natural-language answer
generator or a calibrated relevance threshold. It does not use conversation
history or model knowledge. Answer generation and the frontend remain out of
scope.

## Milestone 11 — grounded answers and deterministic calculation

`ai_engine.answer_generation.answer_question` accepts the question, an M10
evidence assessment, and the canonical element map. It abstains before any
model request when M10 reports insufficient evidence. The exact response is
`I don't know. The provided book does not contain sufficient information to answer this.`
with an empty `sources` array. Partially supported multi-part assessments are
also treated as insufficient for answer generation.

For supported prose answers, the service sends only the question and validated
evidence claims/source metadata to the local Ollama `/api/chat` endpoint using
`CHAT_MODEL` (default `qwen2.5:3b`) and `OLLAMA_BASE_URL`. It requires strict
JSON with an answer and citations tied to canonical evidence IDs. It resolves
an exact source label only when that label uniquely identifies one selected
canonical record; unknown or ambiguous citations are rejected. The returned
`section`, one-based `page`, `type`, and `label` are derived from canonical
records. Conversation history is not accepted or sent.

The deterministic calculation registry currently supports only the visually
verified fitted house-price example linked to Formula 3.1.1. It reads the
intercept and area/age weights from that canonical worked example, requires
area in square metres and age in years, and calculates with `Decimal`. The
result includes the substitution and cites both the formula and worked-example
pages. Other calculations are not delegated to the language model and abstain
until separately reviewed and implemented. Missing user inputs produce a
clarifying response; unsupported units are not silently converted.

The M10 assessor ensures this supported calculation retains its formula and
worked-example evidence, and treats the question's explicitly unit-mapped
house area and age as user inputs rather than requiring those values to appear
in the book. Milestone 11 did not add the `/ask` endpoint, chat history, or
frontend; the endpoint is implemented in Milestone 12 below.

## Milestone 12 — FastAPI `/ask` endpoint

After building the vector and BM25 indexes, start the API from the repository
root:

```powershell
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

The API lazily opens the existing retrieval files and persistent Chroma
collection on its first request; it does not build or embed indexes at
startup. The ordinary JSON endpoint
accepts `POST /ask` with `{"question":"..."}` and returns an answer plus
validated sources containing `section`, one-based `page`, `type`, and `label`.
`GET /health` reports whether the persisted search index can be opened.

Example request:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/ask `
  -ContentType "application/json" -Body '{"question":"What is the intercept?"}'
```

Blank or malformed requests receive HTTP 422. Missing or unavailable indexes,
retrieval, or local Ollama services receive HTTP 503; invalid answer-model
output or source metadata receives HTTP 502. Set `STORAGE_DIR`,
`CHROMA_PERSIST_DIR`, `CHROMA_COLLECTION`, `BM25_CORPUS_PATH`,
`EMBEDDING_MODEL`, `CHAT_MODEL`, `OLLAMA_BASE_URL`, and
`CHAT_HISTORY_DB_PATH` in the process environment to override defaults.

## Milestone 13 — SQLite conversation history

Conversation history is stored in SQLite at
`CHAT_HISTORY_DB_PATH` (default `./storage/chat_history.sqlite3`). The database
is created on first use; it does not rebuild or embed the search indexes.

- `POST /conversations` creates a fresh conversation ID with the title
  `New Chat`.
- `GET /conversations` lists conversation summaries.
- `GET /conversations/{id}` loads a conversation and its messages.
- `DELETE /conversations/{id}` deletes a conversation and its messages.
- `POST /conversations/{id}/ask` accepts the same `{"question":"..."}` body as
  `/ask`, saves the user/assistant exchange and sources, and returns both
  messages. The first successfully answered question becomes the title
  (truncated to 80 characters).

The original `POST /ask` request and response contract is unchanged. History
is stored for continuity and display only: the retrieval and answer pipeline
receives only the current question and validated PDF evidence, never prior
conversation messages. A successful answer exchange is saved atomically;
failed requests do not create partial message pairs.

## Milestone 14 — React chat and PDF source viewer

Start the FastAPI backend in one terminal:

```powershell
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

In another terminal, install the locked frontend dependencies and start Vite:

```powershell
Set-Location .\frontend
npm ci
npm run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api` requests to FastAPI at
`http://127.0.0.1:8000`; the browser never connects directly to Ollama,
ChromaDB, or BM25. The three-panel UI includes conversation history, a
non-streaming chat composer, and a PDF viewer with page, zoom, and rotation
controls. Selecting a citation navigates to its one-based page, requests
canonical source details, highlights a supported bounding box, and shows a
table or figure preview when one exists.

The viewer uses `GET /document` for the source PDF, `GET /source-details` for
canonical source metadata, and `GET /source-preview` for validated preview
images. Preview paths are resolved only from the canonical extraction data and
confined to the extracted table/figure asset folders. Bounding boxes are
transformed from PyMuPDF page coordinates to PDF coordinates on the backend;
PDF.js then maps the box through the displayed viewport, including scale and
rotation.

Run frontend checks from `frontend` with `npm run build` and `npm test`.

The virtual environment is local and is excluded from Git.

## Milestone 15 — submission, evaluation, and processing feedback

The public `POST /ask` contract remains unchanged and uses the normal JSON
response. Conversation requests remain non-streaming: retrieval and evidence
validation finish before an answer is returned, and the completed answer plus
sources are persisted in SQLite. This repository does not add a separate
streaming endpoint.

While a request is pending, the React chat shows a clear animated processing
indicator and stage text: retrieval, evidence validation, then grounded response
generation. The status remains visible for the entire request and also reports
errors or success.

Run the 20-case local evaluation with both Ollama and the persisted indexes
available:

```powershell
python .\scripts\evaluate_application.py
```

Retrieval documents now include source type, labels, section, and modality
context; BM25 also expands table/figure/formula terminology. If rebuilding
these tuned indexes from canonical chunks, run:

```powershell
$sourcePdf = "C:\path\to\Machine_Learning_Essentials.pdf"
python .\scripts\build_vector_index.py --source-pdf $sourcePdf --rebuild
python .\scripts\build_bm25_index.py
```

The runner writes `storage/evaluation_results.json`. It records the question,
category, expected and actual answers/sources, source and answer correctness,
abstention correctness, pass/fail, recall-at-5 hits, and latency. It calculates
measures only for completed cases; no benchmark result should be copied without
the JSON report produced by this command. The report defines each metric:
answer correctness is deterministic expected-fragment/expression matching,
and `citation_accuracy` is expected-source coverage, not a semantic citation
precision measure. The 20 curated cases do not establish coverage of all
possible questions.

Submission documentation:

- [ARCHITECTURE.md](ARCHITECTURE.md) — system and data-flow decisions
- [TEST_REPORT.md](TEST_REPORT.md) — reproducible test/evaluation procedure
- [AI_USAGE.md](AI_USAGE.md) — model and AI assistance disclosure
- [AI_PROMPTS.md](AI_PROMPTS.md) — user prompts used during the project
