# PassageFind

A local-first document research prototype: upload PDF/TXT documents, retrieve relevant passages with page citations, and manage document updates without searching obsolete revisions.

**Stack:** Python/FastAPI, React/TypeScript, SQLite, FastEmbed/ONNX (`BAAI/bge-small-en-v1.5`), NumPy and pytest. No paid API or key is required. This is a new personal portfolio prototype developed with substantial AI coding assistance, not software previously deployed at an employer.

![Workspace](screenshots/02-sourced-results.png)

## What actually works

- Text-based PDF and UTF-8 TXT ingestion, page-aware chunking (180 words, 40-word overlap).
- Local semantic passage search using real downloaded ONNX model weights. A lightweight TF-IDF keyword mode is also available.
- Source cards retain the original chunk, filename, version, page number and stable ID.
- Normalised SHA-256 deduplication: importing the same content twice does not add another active document.
- Updates create immutable revisions in a single SQLite transaction; only the current revision enters retrieval.
- Optimistic version checks stop a stale edit from replacing a newer update. Retrying an identical successful update is idempotent.
- Revision history, deletion of all revisions/chunks, document-scoped searches, Markdown research-note export, responsive UI.
- An optional local Ollama adapter can generate an answer from retrieved passages. The real LLM integration has **not** been run end to end here; citation validation was tested with stubbed responses.

## Run on macOS / Linux

Requires Python **3.11+**. The repository includes the prebuilt React interface, so Node is not required just to run it. Clone this repository, then run:

```bash
git clone https://github.com/giadh018/PassageFind.git
cd PassageFind
bash run.sh
```

This creates `.venv`, installs the semantic dependencies and starts the server at **http://127.0.0.1:8000**. First run needs internet to download packages and the public embedding model (roughly 130 MB including model assets). After caching the model, document processing and embeddings run locally. No document text is sent to Hugging Face.

If you prefer manual setup:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-semantic.txt
PF_RETRIEVAL=semantic python -m uvicorn backend.app:create_app --factory --host 127.0.0.1 --port 8000
```

On Windows, activate with `.venv\Scripts\activate`, set `$env:PF_RETRIEVAL="semantic"` in PowerShell, then run the same `python -m uvicorn ...` command without the leading environment assignment.

### Lightweight keyword mode

Install `requirements.txt` instead and start without `PF_RETRIEVAL`. The UI says **KEYWORD SEARCH**, never semantic search. This mode needs neither downloaded weights nor a model service.

```bash
python -m pip install -r requirements.txt
python -m uvicorn backend.app:create_app --factory --host 127.0.0.1 --port 8000
```

### Optional generation with Ollama

Install Ollama separately from its official distribution and run a model suitable for your computer. When its local service is running at `127.0.0.1:11434`, set `PF_OLLAMA_MODEL` to the exact model name already installed, then restart PassageFind. Select **Local LLM** under Response.

```bash
PF_RETRIEVAL=semantic PF_OLLAMA_MODEL=your-installed-model python -m uvicorn backend.app:create_app --factory --host 127.0.0.1 --port 8000
```

Without this setting the app displays **source excerpts**, not generated answers. If the model fails or returns invalid citation IDs, the request fails explicitly. There is no silent substitution of an unrelated generated answer. Citation checks validate reference IDs, **not factual entailment**.

## Five-minute demonstration

1. Add `samples/team-handbook-v1.txt`, title **Team handbook**.
2. Ask **How far ahead should I ask for time off?** Semantic retrieval finds annual leave despite the different wording. Inspect the source: **14 days**, **v1**, page 1.
3. Use **Update** on that document, select `samples/team-handbook-v2.txt`. Do not add it as a different document.
4. Ask again. The passage now says **7 days**, **v2**. History still records v1, but retrieval excludes it.
5. Add v2 once more as a new document. The application reports a duplicate and keeps one active document.
6. Ask **What is the expense reimbursement limit?** The current fictional policy says **120 euros**.
7. Export the note, inspect history, or delete the document. Deleting removes all its revisions and passages.

All sample policies are fictional, provided only for demonstrating the software.

## How it works

`POST /api/documents` → extract PDF pages / TXT → chunk → normalise content for hashing → SQLite transaction.

`POST /api/query` → select **current** chunks from SQLite → ONNX embeddings + cosine similarity (or TF-IDF) → ranked source cards → optionally pass retrieved context to local Ollama.

SQLite is the source of truth. Embedding cache keys include revision-specific chunk IDs. A stale cached vector cannot be searched unless its chunk is in the current DB result set. No separate vector service or ChromaDB is used.

### Key code

| File | Responsibility |
|---|---|
| `backend/app.py` | FastAPI routes, file parsing, request validation, answer modes |
| `backend/store.py` | Atomic ingestion, hashing, revision history, active-version queries, deletion |
| `backend/retrieval.py` | Embeddings, keyword retrieval, scores, local LLM adapter and citation checks |
| `frontend/src/main.tsx` | React interface, API requests, state, upload/update flows and export |
| `tests/test_app.py` | API/storage/concurrency/citation tests without model downloads |
| `tests/test_semantic_live.py` | Opt-in test with actual ONNX embeddings |
| `check_ui.py` | Local browser smoke check using a fresh temporary database |

## Develop / verify

The frontend lockfile records the actual resolved versions. To edit the interface, install Node **22.12+** and rebuild:

```bash
cd frontend
npm ci
npm run build
```

Or run the backend on port 8000 and `npm run dev` in `frontend`. Vite proxies `/api` to the backend.

From the project directory:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
PF_TEST_SEMANTIC=1 python -m pytest -q
```

Normal tests skip the real model test. The second command downloads/uses the actual model and includes it. `check_ui.py` additionally needs Playwright and a Chromium executable; its default path is `/usr/bin/chromium` and can be overridden with `PF_CHROMIUM`.

## Practical limits

- A single-user prototype. No login, tenant isolation or production deployment claim. Keep the server bound to localhost; do not expose private documents publicly.
- 5 MB per file, 100 PDF pages, 400 chunks per revision, 50 active documents. Scanned PDFs require OCR elsewhere.
- Retrieval currently loads the active corpus in memory. Embeddings are cached in memory and recomputed after a restart. SQLite persists the extracted text/revisions, not the original binary file or vectors.
- The English embedding model is not a guarantee of multilingual accuracy. Similarity thresholds are demo heuristics, not calibrated answer-confidence scores; unrelated passages can still rank, and relevant ones can be missed.
- Source excerpts are original passages, not generated summaries. They can contain source-document errors. Optional LLM answers can also hallucinate despite valid citations; verify them against the passages.
- Deletion removes records from the application database but is not forensic disk erasure. Old exported notes remain wherever the user saved them.

## AI assistance

The prototype, tests and documentation were built with substantial AI assistance. The implementation and local verification were completed during preparation of a portfolio demo. It should not be represented as an independently built production system or prior employer work. Read the code and run the demo before discussing personal implementation decisions in an interview.
