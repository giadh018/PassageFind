# Verification record — 7 December 2026

- `npm run build`: TypeScript checks and Vite production build passed.
- `PF_TEST_SEMANTIC=1 python3 -m pytest -q`: **26 passed**. Includes a real FastEmbed ONNX model, not just stubbed vectors.
- `check_ui.py`: passed ten browser workflows: upload, semantic paraphrase retrieval, source display, Markdown export, active-version replacement, history, deduplication, mobile width, deletion and HTML escaping. No JavaScript page errors.
- Screenshots from a local server with fictional documents are included in `screenshots/`.
- UI inspected at desktop 1440 × 1000 and mobile 390 × 844; no horizontal overflow in the mobile check.
- PDF parsing/page citations, invalid uploads, restart persistence, concurrent duplicate ingestion and stale-writer protection are covered by API/storage tests.
- Local LLM generation through Ollama is **not live-verified**. Its request/response and citation rules are covered with stubbed responses. This record makes no production-readiness or security-certification claim.

Test environment: Python 3.12, FastAPI 0.141.1, FastEmbed 0.9.1, ONNX Runtime 1.32.0, Node 24.22.3, Vite 7.3.8, React 19.x. Exact frontend resolutions are in `frontend/package-lock.json`.

This verifies the supplied prototype, not authorship or independent implementation experience.
