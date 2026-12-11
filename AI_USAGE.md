# AI Usage Disclosure

## 1. AI Tools Used

### ChatGPT
I used ChatGPT throughout the development process as a technical assistant. I mainly used it for:

- Understanding the assignment requirements and breaking them into manageable implementation stages.
- Designing the overall architecture of the PDF question-answering system.
- Comparing different approaches for PDF text extraction, table extraction, figure processing, OCR, and semantic search.
- Planning the RAG pipeline, including document chunking, embeddings, hybrid retrieval, and source attribution.
- Understanding how to use local Ollama models for embeddings, text generation, and figure interpretation.
- Planning the FastAPI backend, React frontend, database structure, and PDF source viewer.
- Reviewing implementation decisions and troubleshooting technical problems.


### GitHub Copilot
I prepared a milestone-based prompting workflow for GitHub Copilot to assist with implementation. The intention was to use it as a coding assistant for individual components rather than asking it to generate the entire application in one step.

## 2. AI-Written vs. Personally Written or Modified Work

AI assistance was primarily used for architecture planning, technical explanations, implementation guidance, and breaking complex tasks into smaller development milestones.

I made the main project decisions myself, including:

- Choosing a local RAG-based approach rather than relying on an external knowledge source.
- Selecting a local model-based setup using Ollama.
- Deciding to separate the frontend, backend, and AI processing components.
- Planning content-aware handling for text, tables, figures, and formulas.
- Deciding that the application must provide source references with page numbers and element types.
- Choosing to implement the required `/ask` endpoint while keeping additional functionality, such as chat history and streaming, separate.
- Deciding to develop and test the system incrementally instead of accepting a complete AI-generated implementation without understanding it.

For implementation, I intend to review, understand, test, and modify AI-generated code rather than treating it as a finished solution. I take responsibility for the final code and its behavior.

## 3. One AI Idea I Did Not Accept

One suggestion I decided not to follow was relying entirely on vector similarity search for retrieving information from the PDF.

Although vector search is useful for understanding the meaning of a question, it may fail to retrieve exact identifiers, figure numbers, section numbers, or specific numerical values accurately.

Instead, I chose a hybrid retrieval approach that combines semantic vector search with keyword-based BM25 search. The results can then be combined using Reciprocal Rank Fusion (RRF).

I chose this approach because the system needs to handle both natural-language questions and precise references to content in the document. It provides a more balanced retrieval strategy for the different types of questions in the assignment.

## 4. One Mistake AI Made and How I Found It

During the architecture-planning process, AI suggestions sometimes presented extraction and retrieval techniques as if they would reliably handle every PDF element.

However, PDF extraction is not always reliable. Tables can lose their row and column relationships, figure labels can be difficult to read, and OCR can misinterpret numbers or text.

I identified this limitation by considering the different layouts and content types in the assignment document. This led me to plan visual verification of extracted tables and figures, selective OCR, and manual checks for uncertain content rather than trusting extracted results blindly.


