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

After Milestone 7 passes validation, build the local ChromaDB index explicitly:

```powershell
python .\scripts\build_vector_index.py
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
python .\scripts\build_vector_index.py --rebuild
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

The virtual environment is local and is excluded from Git.
