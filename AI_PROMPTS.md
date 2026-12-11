# NidusLab PDF Chatbot: Serialized Prompts (Prompt 1 to Prompt 17)

Use the prompts in order. Start the next prompt only when the previous milestone is complete and committed.

| Prompt | Milestone | Topic |
|---|---|---|
| Prompt 1 | Task brief | Technologies explained (local Ollama) |
| Prompt 2 | Milestone 0 | Repository and environment audit |
| Prompt 3 | Milestone 1 | Minimal project skeleton and Python environment |
| Prompt 4 | Milestone 2 | PDF inspection and extraction audit |
| Prompt 5 | Milestone 3 | Heading hierarchy and text extraction |
| Prompt 6 | Milestone 4 | Table extraction |
| Prompt 7 | Milestone 5 | Figure crop, OCR and vision description |
| Prompt 8 | Milestone 6 | Formula and worked-example extraction |
| Prompt 9 | Milestone 7 | Canonical validation and content-aware chunking |
| Prompt 10 | Milestone 8 | Embeddings and persistent ChromaDB |
| Prompt 11 | Milestone 9 | BM25 and hybrid retrieval |
| Prompt 12 | Milestone 10 | Evidence sufficiency and abstention |
| Prompt 13 | Milestone 11 | Answer generation and calculations |
| Prompt 14 | Milestone 12 | FastAPI /ask endpoint |
| Prompt 15 | Milestone 13 | SQLite conversation history |
| Prompt 16 | Milestone 14 | React chat and PDF source viewer |
| Prompt 17 | Milestone 15 | Optional streaming, evaluation, submission docs |

---

## Prompt 1

```text
NidusLab | AI Software Engineer Intern Task

AI Software Engineer Intern
Home Task:
Hello, and thank you for applying to NidusLab. This task helps us to see how you think and how you work. It is not a trick. You can use AI tools like ChatGPT, Claude or Copilot. We only ask two things: understand what you build, and tell us honestly how you used AI.

Deadline
11 December 2026

What to build
A PDF chatbot, built with Python and FastAPI

Reference book
Machine_Learning_Essentials.pdf (48 pages, sent with this task)

What to send
A GitHub link and a video link

The story: Mr. X and the PDF Disaster
Mr. X is an undergraduate student at a reputed university with skills in various AI development tools. Now seeking an internship as an AI Software Developer/Machine Learning Engineer.
To evaluate his skills, a software company's hiring team gives him a PDF titled "Machine Learning Essentials" and asks him to build an AI chatbot that can answer questions based on the document.
Mr. X confidently replies: "Just give me one day, Sir. I'll build something amazing!" One day later, the hiring team starts testing the chatbot:

| Problem | The hiring team asked | The chatbot said | The book says |
|---|---|---|---|
| Can't read tables | "Which algorithms are slow to scale to big data?" | "Sorry, that's not in the book." | k-NN and kernel SVM (Table A.1.1, PDF p. 47) |
| Can't see figures | "Loan tree: income above 40k, debt ratio 0.5. Approve?" | "What tree?" | No, reject (Figure 7.1.1, PDF p. 33) |
| Can't do maths | "House-price model: 70 m², 5 years old. Price?" | "Somewhere between cheap and expensive." | $179,500: 40 + 2.1 × 70 − 1.5 × 5 (PDF p. 16) |
| Makes things up | "Does ridge regression set weights to exactly zero?" | "Yes! Everyone knows that." | No, only lasso does (Table 3.5.1, PDF p. 18) |

The hiring team was not satisfied and told Mr. X: "We expected an intelligent solution, not just an implementation of AI tools."
Your challenge: Can you build a chatbot that actually understands the PDF and take Mr. X's dream job?

The reference book
Machine_Learning_Essentials.pdf is a 48-page textbook from the NidusLab Learning Series, with 9 chapters and an appendix. It is the only source your chatbot may use. It has four kinds of content, and your chatbot must handle all of them:
• Text. Definitions, explanations and worked examples.
• Tables. 15 tables that compare methods side by side. The meaning is in the rows and columns, so it is lost if a table is flattened into one line of text.
• Figures. 18 figures, including plots, a decision tree and a network diagram. They are drawn into the page, not saved as image files, and some facts appear only inside a figure.
• Formulas and numbers. Bayes' theorem, the sigmoid, gradient descent, linear models, and worked examples with real numbers. Some questions need a calculation.

What you need to build
1. Read the whole PDF. Extract the text, tables, figures and formulas. Keep each table's rows and columns together. Link every table and figure to its number, caption, section and page.
2. Make figures searchable. Turn each figure into searchable text, for example a vision-model description stored with its caption. Explain how in the README.
3. Split the content. Cut it into chunks. Pick a chunk size and be ready to explain why. Do not cut a table, a formula or a worked example in half.
4. Search. Turn the chunks into embeddings and save them in FAISS, ChromaDB or another vector store. When someone asks a question, find the best chunks.
5. Answer with an LLM. Use any LLM API or local model. Answer only from the chunks you found, and show the section, page and any table or figure used.
6. Get the maths right. For calculations, use the book's formula or model and show the working. We suggest doing the arithmetic in Python, not in the LLM.
7. Say "I don't know" when needed. If the answer is not in the book, say so clearly. Do not guess, and do not answer from the LLM's general knowledge. If a question is based on something false, say what the book really says.
8. Build the API. Use FastAPI. Check the input. Handle problems such as an empty question, an LLM error, or a file that cannot be read.
9. Test your work. Write at least 20 test questions with the right answers: at least 4 each about text, tables, figures, calculations, and things that are not in the book. Check how many your tool gets right. Write down at least 3 mistakes your tool made and why each one happened.

How we will call your API
We will send our own questions to your tool, so please use this exact format.
POST /ask
We send: {"question": "your question here"}
You return: {"answer": "text",
"sources": [{"section": "7.1 Decision Trees", "page": 33,
"type": "figure", "label": "Figure 7.1.1"}]}
page is the PDF page (1 to 48), type is text, table, figure or formula, and label is the table or figure number, or empty. If the book has no answer, say so and return an empty sources list.
Keep your LLM key in an environment variable, not on GitHub, and add a .env.example file. Free plans (such as Gemini or Groq) or local models are fine. You may commit saved figure descriptions, so we can run your tool without a vision model. Tell us what you used.

What to send us
File | What is inside
GitHub repository:
• Your code: Your implemented code. Make it private and share it with us. It must run.
• README.md: How to run it, your main choices (tables, figures, maths), and what does not work well yet.
• ARCHITECTURE.md: A simple drawing or short text showing how the PDF becomes chunks and a question becomes an answer.
• TEST_REPORT.md: Your test questions grouped by type, your results, and 3 mistakes with the reasons.
• AI_USAGE.md: How you used AI. See the next part.
Demo video: 3 to 5 minutes. Run the tool, explain your main choices, and show one table, one figure and one calculation question.

Using AI tools
AI is allowed. We do not care who typed the code. We care that you understand it. In AI_USAGE.md, please write honestly:
• Which AI tools you used, and what you used them for
• Which parts the AI mostly wrote, and which parts you wrote or changed yourself
• One AI idea you did not accept, and why
• One mistake the AI made, and how you found it
We will not mark you down for using AI a lot. We will mark you down for hiding it.

What we look at
• Does your tool give correct answers?
• Can it read tables and figures, and does it get calculations right?
• Does it say "I don't know" when the book has no answer, instead of making things up?
• Do you understand how extraction, chunks and search work?
• Did you test honestly, including the hard questions?
• Does your code run, and is it easy to read?
• Is your writing clear, and is your AI note honest?

Tips
• Keep it simple. A small tool that works is better than a big tool that breaks.
• Look at what your tool extracts from each page before you build the rest. Many problems start there.
• Open the PDF and look at the figures yourself. Some answers are only in a figure.
• Test with hard questions, not only easy ones. Mr. X's four questions are a good start.
• Write the README and the test report in your own words, and tell us what does not work. We like honesty.

Bonus (optional)
Docker setup, chat history, streaming answers, a simple web page, showing the matching table or figure next to the answer, or cost and speed tracking. A bonus only helps if the main part works.

Good luck. We are excited to see what you build.
NidusLab Team


explain me in details the technologies to use (llm will be from local ollama)
```

---

## Prompt 2

**3. Milestone 0 — repository and environment audit**


```text
We are doing Milestone 0 only: repository/environment audit.
Inspect the current workspace. Do not create or modify files yet.
Check:
- current folder structure and Git status
- Python version and whether a virtual environment exists
- whether Node.js/npm are available
- whether Ollama is installed and reachable
- whether the three required model tags are already pulled
- whether Machine_Learning_Essentials.pdf exists and its exact path
- whether Tesseract is installed and accessible
- whether any existing code should be preserved
Do not install anything or download models without asking.
Return a concise audit table with status, evidence/command, and action needed.
Then propose the smallest next milestone and stop.
Definition of done: a verified environment/repository report; no unapproved changes.
```

---

## Prompt 3

**4. Milestone 1 — minimal project skeleton and Python environment**


```text
Implement Milestone 1 only: create the minimal repository skeleton and Python environment.
First inspect the current structure and propose exact files/directories. Wait for approval before editing.
Scope after approval:
- create only the necessary top-level folders for frontend, backend, ai_engine, scripts, tests, and storage
- add a root pyproject.toml for package discovery/editable install
- add a minimal requirements.txt with only dependencies needed for the next PDF-inspection milestone
- add .gitignore and .env.example
- add a short README with setup instructions for this milestone only
Do not implement extraction, RAG, API routes, React UI, or database models yet.
Do not add speculative empty modules.
Use a virtual environment; never commit it.
After changes, provide exact setup commands and verify imports/installation.
Definition of done: clean, installable project skeleton; no AI pipeline yet.
```

---

## Prompt 4

**5. Milestone 2 — inspect the PDF and produce an extraction audit**


```text
Implement Milestone 2 only: a read-only PDF inspection script.
Before coding, confirm the exact PDF path and inspect the existing repository.
Use PyMuPDF to inspect every page of Machine_Learning_Essentials.pdf.
The script should report:
- total page count
- per-page extracted text length
- text blocks and bounding boxes
- font sizes/styles where practical
- likely heading candidates
- image blocks and vector-drawing indicators where practical
- page numbers using one-based numbering in output
Do not implement chunking, embeddings, ChromaDB, BM25, Ollama vision, FastAPI, or frontend.
Save a concise machine-readable JSON report and a human-readable summary under storage/extracted or a clearly documented audit folder.
Do not modify the original PDF.
Run the script and show representative output plus any extraction limitations.
Definition of done: reproducible 48-page inspection report and page-number mapping verified.
```

---

## Prompt 5

**6. Milestone 3 — heading hierarchy and text extraction**


```text
Implement Milestone 3 only: structured text extraction and heading hierarchy.
Use the PDF audit from the previous milestone. Inspect current extraction results before changing code.
Requirements:
- extract text blocks/spans with coordinates and font properties using PyMuPDF
- detect chapter/section/subsection headings using numbering patterns plus typography/layout cues
- maintain heading context across page breaks
- attach chapter, section, subsection, one-based page number, and bounding box to each text element
- preserve reading order as accurately as practical
- avoid duplicating text that belongs to separately extracted tables/figures where detectable
- write canonical page/element JSON; do not create embeddings yet
Do not implement table extraction, figure vision, OCR, RAG, API, or UI in this milestone.
Include tests for page numbering and heading-context inheritance.
Explain uncertain heading decisions rather than pretending detection is perfect.
Definition of done: structured text elements with reviewed section/page metadata.
```

---

## Prompt 6

**7. Milestone 4 — table extraction**


```text
Implement Milestone 4 only: table extraction with pdfplumber.
Requirements:
- run table detection across all pages
- extract complete cell grids, preserving row/column relationships
- identify table captions/labels and associate them with section and one-based page
- record bounding boxes where available
- store each table as a canonical atomic element with caption, headers, and every row
- provide Markdown for display/search but preserve structured rows/cells as the canonical representation
- do not assume the first row is always a header without inspection
- do not split tables using ordinary text chunking
- create a report listing every detected table and its page/label
- make it easy to compare extracted tables with rendered PDF pages
There are 15 tables expected in the supplied document; report the detected count, but do not fabricate missing tables. Do not implement embeddings or answer generation yet.
Add tests for row/column preservation and page metadata.
Definition of done: table inventory and all extracted tables visually validated against source pages.
```

---

## Prompt 7

**8. Milestone 5 — figure crop, OCR, and vision description**


```text
Implement Milestone 5 only: figure extraction and verified descriptions.
Requirements:
- detect figure regions and captions using the PDF layout, image/vector blocks, and page inspection
- crop figure regions from original PDF pages with PyMuPDF
- preserve original page number, section, figure label/caption, bbox, and image path
- use Tesseract selectively for figure text/labels/numbers where needed
- call Ollama qwen2.5vl:3b on one cropped figure at a time
- ask for structured descriptions: components, labels, branches/edges, conditions, axes/units/legend, outcomes, and uncertainties
- compare OCR text with the vision description; flag disagreement or unreadable text for manual review
- save canonical figure JSON and image crops
- do not create duplicate independent chunks for raw OCR and the same vision description
Do not run the vision model on every page or every image blindly. Do not implement retrieval, FastAPI, or React yet.
Report the figure inventory and processing failures. Never invent a label or relationship.
Definition of done: figure crops and reviewed descriptions, with uncertainties recorded.
```

---

## Prompt 8

**9. Milestone 6 — formula and worked-example extraction**


```text
Implement Milestone 6 only: formula and worked-example records.
Inspect the extracted text and source pages to identify formulas, variable definitions, conditions, and worked numerical examples.
Keep each formula with the context required to interpret it.
Preserve symbols and notation as faithfully as possible.
If a formula is image-based, use OCR/visual inspection as an aid and mark uncertain transcriptions for manual review.
Create canonical formula elements with:
- element_id
- formula text/notation
- variable definitions
- conditions/assumptions
- worked example text and values, if present
- section
- one-based page
- bbox if available
Do not create an arbitrary formula interpreter or execute model-generated code.
Do not build RAG/API/UI in this milestone.
Definition of done: verified formula/example inventory with source metadata.
```

---

## Prompt 9

**10. Milestone 7 — canonical document validation and content-aware chunking**

```text
Implement Milestone 7 only: validate the canonical extraction and create retrieval chunks.
Before editing, inspect the existing canonical JSON for text, tables, figures, and formulas.
Rules:
- text: group coherent paragraphs by subsection; begin around 400–600 tokens and tune later
- table: complete table is atomic; include caption, headers, every row; never ordinary-split
- figure: one complete verified description per figure
- formula: formula + variable definitions + relevant conditions/example together
- every chunk must retain element_id, type, section, one-based page, label, and source linkage
- keep canonical full elements separate from retrieval chunks
- deduplicate overlap between text extraction and table/figure content
Add validation checks for missing page numbers, missing sections, duplicate IDs, empty content, and broken asset paths.
Do not embed chunks or build ChromaDB/BM25 yet.
Definition of done: canonical store and chunk dataset pass structural validation.
```

---

## Prompt 10

**11. Milestone 8 — embeddings and persistent ChromaDB**

```text
Implement Milestone 8 only: dense embeddings and persistent vector storage.
Use Ollama nomic-embed-text:v1.5 for both document and query embeddings.
Use the Ollama Python client or direct supported API. Confirm the actual embedding dimension from the model response rather than hardcoding an assumed value.
Create a persistent ChromaDB collection with stable chunk IDs and scalar metadata:
type, section, page, label, element_id, and any useful document ID.
Keep the full canonical element outside ChromaDB.
Requirements:
- explicit ingestion/index command; never embed on FastAPI startup
- manifest with source PDF SHA-256, extraction/chunk version, embedding model, and build timestamp
- idempotent behavior or a clear rebuild option
- load existing collection without re-embedding
- test one query and verify returned IDs/metadata map back to canonical elements
Do not implement BM25, generation, API, or frontend yet.
Definition of done: persistent index can be built once, reopened, queried, and checked against manifest.
```

---

## Prompt 11

**12. Milestone 9 — BM25 and hybrid retrieval**


```text
Implement Milestone 9 only: BM25 keyword search and hybrid fusion.
Use the same canonical chunk IDs as ChromaDB.
Build BM25 from the retrieval chunk corpus and preserve exact labels, identifiers, formula names, and numeric strings during tokenization.
Persist the corpus/index or provide a reproducible rebuild from canonical chunks.
Implement vector top-k and BM25 top-k retrieval, then combine ranks using Reciprocal Rank Fusion (start with k=60).
Return a ranked list of chunk IDs and scores/ranks with metadata.
Do not yet generate final natural-language answers.
Add retrieval tests for exact figure/table labels, numeric terms, and semantic paraphrases.
Do not claim thresholds are calibrated until measured on the evaluation set.
Definition of done: hybrid retrieval returns relevant, traceable chunk IDs for test queries.
```

---

## Prompt 12

**13. Milestone 10 — evidence sufficiency and abstention**

```text
Implement Milestone 10 only: evidence relevance and sufficiency validation.
Inputs: user question and hybrid retrieval candidates.
Outputs should be structured, for example:
- sufficient: boolean
- supported_claims: [...]
- missing_information: [...]
- selected_evidence_ids: [...]
Use deterministic checks where possible for requested entities, comparison sides, conditions, and numeric inputs.
An LLM sufficiency assessment may assist but must not be the sole safeguard.
Verify every selected ID exists in the canonical store and has valid section/page metadata.
Support partial answers only for independently supported parts.
If the core answer is unsupported, abstain and return empty sources.
Never use chat history or pretrained model knowledge as evidence.
Add tests for relevant evidence, irrelevant evidence, incomplete multi-part questions, and out-of-book questions.
Do not implement the final answer generator or frontend in this milestone.
Definition of done: insufficient evidence reliably blocks unsupported generation in the test cases.
```

---

## Prompt 13

**14. Milestone 11 — answer generation and calculations**

```text
Implement Milestone 11 only: grounded answer generation and deterministic calculation support.
Use Ollama qwen2.5:3b.
Pass only the validated evidence packet, the user's question, and required response instructions.
The prompt must prohibit outside knowledge, invented numbers/formulas/examples, and unsupported figure relationships.
Require citations to use only supplied metadata.
If evidence is insufficient, return the assignment's exact abstention sentence and sources=[].
For calculation questions:
- retrieve the book's formula and variable definitions first
- map values explicitly
- validate missing inputs and units
- calculate with Python Decimal or another deterministic reviewed function
- do not execute arbitrary LLM-generated code
- show formula, substitution, and result only when supported by the book
Validate the model's JSON and source references before returning them.
Add tests for grounded answers, abstention, malformed JSON, and calculation correctness.
Definition of done: answer output obeys strict evidence rules and required response schema.
```

---

## Prompt 14

**15. Milestone 12 — FastAPI /ask endpoint**

```text
Implement Milestone 12 only: the required FastAPI endpoint.
Required contract:
POST /ask
Request: {"question": "..."}
Response: {"answer": "...", "sources": [{"section": "...", "page": 1, "type": "text|table|figure|formula", "label": "..."}]}
Keep /ask as ordinary JSON, not streaming.
Use Pydantic request/response schemas.
Keep route handlers thin and call the existing AI pipeline/service.
Validate empty questions and source page/type/label metadata.
Return clear errors if Ollama or the index is unavailable; never fabricate an answer.
Add /health if useful.
Write httpx/TestClient tests for the exact request/response contract and failure cases.
Do not implement conversation history or React in this milestone.
Definition of done: required endpoint passes automated API contract tests.
```

---

## Prompt 15

**16. Milestone 13 — SQLite conversation history**


```text
Implement Milestone 13 only: persistent chat history.
Use SQLite with SQLAlchemy and aiosqlite (or another simple, consistent SQLite approach).
Create conversations and messages tables:
- conversation id, title, created_at, updated_at
- message id, conversation_id, role, content, sources JSON, created_at
Add endpoints to create/list/load/delete conversations and ask within a conversation.
Persist user and assistant messages and source metadata.
New Chat must create a fresh conversation ID.
Conversation history is for continuity/display only; it must never be included as factual PDF evidence.
Add database and API tests. Do not build the frontend yet.
Definition of done: conversation CRUD and message persistence work across API restarts.
```

---

## Prompt 16

**17. Milestone 14 — React chat and PDF source viewer**


```text
Implement Milestone 14 only: the core React frontend.
Use React + Vite and react-pdf + pdfjs-dist.
Build a simple three-panel layout:
- left: New Chat and conversation history
- center: chat messages and question input
- right: original PDF viewer and source preview
Connect only to FastAPI; do not call Ollama, ChromaDB, or BM25 from the browser.
When a source is clicked:
- navigate to the original one-based PDF page
- show the matching table/figure preview where applicable
- draw a bbox highlight if coordinates are available and transformed correctly for scale/rotation
Keep UI simple, responsive, and usable.
Do not implement streaming unless the core non-streaming flow is already working.
Test new chat, reload history, ask, source click, page navigation, and error states.
Definition of done: end-to-end local question-to-citation-to-PDF navigation works.
```

---

## Prompt 17

**18. Milestone 15 — optional streaming, evaluation, and submission docs**


```text
Implement Milestone 15 only after the non-streaming application works.

Optional streaming:
- keep POST /ask unchanged
- add a separate conversation streaming endpoint if needed
- finish retrieval and evidence validation before streaming generated tokens
- include final sources in a completion event
- persist the completed assistant answer and sources

Evaluation:
- create at least 20 questions: minimum 4 each for text, tables, figures, calculations, and out-of-book
- record expected answer, expected source, actual answer, source correctness, and pass/fail
- document at least 3 failures/abstentions and their actual causes
- measure retrieval recall@k, citation accuracy, answer correctness, abstention correctness, and latency where practical

Submission:
- README.md setup and run instructions
- ARCHITECTURE.md system/data-flow decisions
- TEST_REPORT.md reproducible evaluation and failures
- AI_USAGE.md honest disclosure of AI assistance

Do not claim unrun tests passed. Do not fabricate benchmark numbers. Finish only these deliverables and provide a final checklist.
Definition of done: evaluation is reproducible and submission documents match actual implementation.
```
