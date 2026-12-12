# The Jane Effect — Backend V3.0

**AI-Powered Criminal Investigation & Evidence Intelligence Platform**

> *"Every connection must have evidence. Every factual answer must have a source. Every uncertainty must be acknowledged."*

## Architecture Overview

Built as a feasibility-first modular monolith with **Python 3.12+** (verified on Python 3.14), **FastAPI**, **SQLAlchemy**, **Alembic**, **SQLite (WAL mode + FTS5)** with PostgreSQL compatibility, **PyMuPDF** (+ pure-Python `pypdf` fallback), **Tesseract OCR + Pillow + OpenCV**, **ChromaDB**, **NetworkX**, **HTTPX**, and **Pytest**.

- **AI Provider Engine (`app/services/ai_provider.py`):** Local-first `AIProvider` interface supporting **Ollama** (`qwen2.5:7b` primary with automatic `qwen2.5:3b` fallback), optional **Gemini** / **OpenAI** (disabled unless `ALLOW_CLOUD_PROCESSING=true`), and **Retrieval-Only** fallback.
- **JaneCore Orchestrator (`app/services/jane_core.py` / `orchestrator.py`):** Coordinates one AI model and five signature intelligence engines:
  1. **Jane Observation Engine** (`entity_extractor.py`, `evidence_extractor.py`, `document_classifier.py`)
  2. **Jane Connection Engine** (`connection_engine.py` — persistent NetworkX + SQL knowledge graph + `explain_connection` + path queries)
  3. **Jane Contradiction Engine** (`missing_info_service.py` — neutral inconsistency vs perspective classification)
  4. **Jane Blind Spot Engine** (`missing_info_service.py` — proactive gap detection & automatic resolution on new uploads)
  5. **Jane Truth Gate** (`intelligence/validation.py` — claim-level source/version/page verification + bounded retry)
- **Live Evidence Evolution (`app/services/evolution_engine.py`):** Incremental delta tracking, cache invalidation, and `GET /api/cases/{case_id}/evolution`.
- **Self-Diagnostics (`app/services/diagnostics_service.py`):** Pre-demonstration readiness CLI (`python -m app.diagnostics`) and `GET /api/ready`.

---

## Setup, Diagnostics & Startup

### Windows (PowerShell) — One-Command Startup
```powershell
cd backend
.\start_backend.ps1
```
Or step-by-step:
```powershell
cd backend
python -m venv --system-site-packages .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
alembic upgrade head
python -m app.diagnostics
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Linux / macOS
```bash
cd backend
chmod +x start_backend.sh
./start_backend.sh
```

### Optional Local AI (Ollama) & Tesseract OCR
- **Ollama (Local LLM, No Paid Key):**
  ```powershell
  # Install Ollama from https://ollama.com, then pull primary + fallback models:
  ollama pull qwen2.5:7b
  ollama pull qwen2.5:3b
  ollama serve
  ```
  Ensure `AI_PROVIDER=ollama`, `OLLAMA_BASE_URL=http://localhost:11434`, `OLLAMA_MODEL=qwen2.5:7b`, and `OLLAMA_FALLBACK_MODEL=qwen2.5:3b` in `.env`.
  If Ollama is unavailable, the backend automatically switches to **Retrieval-Only Mode** (`retrieval_only_response`) and reports status via `GET /api/system/ai-status`.
- **Tesseract OCR (Scanned PDFs & Images):**
  - Windows: Install Tesseract OCR and set `TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe`.
  - Linux: `sudo apt install tesseract-ocr tesseract-ocr-hin tesseract-ocr-ben`
  - Configure `OCR_LANGUAGES=eng` (or `eng+hin+ben`).
- **PostgreSQL & Alembic Migrations:**
  ```sql
  CREATE DATABASE jane_effect;
  ```
  Set `DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/jane_effect` in `.env`, then run `alembic upgrade head`.

---

## Running Automated Tests & Grounding Evaluation
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

---

## V2 API Endpoints Summary
Interactive OpenAPI docs are available at `http://127.0.0.1:8000/docs`.

- **System:** `GET /api/health`, `GET /api/ready`, `GET /api/system/ai-status`
- **Auth:** `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/refresh`, `POST /api/auth/logout`, `GET /api/auth/me`
- **Cases & Membership:** `POST /api/cases`, `GET /api/cases`, `GET /api/cases/{case_id}`, `POST /api/cases/{case_id}/members`, `PATCH /api/cases/{case_id}/status`
- **Documents & Jobs:** `POST /api/cases/{case_id}/documents`, `GET /api/cases/{case_id}/documents`, `GET /api/documents/{document_id}`, `PATCH /api/documents/{document_id}/classification`, `GET /api/documents/{document_id}/pages/{page_number}`, `GET /api/documents/{document_id}/download`, `DELETE /api/documents/{document_id}`, `GET /api/documents/{document_id}/status`, `GET /api/jobs/{job_id}`, `POST /api/jobs/{job_id}/retry`, `POST /api/jobs/{job_id}/cancel`
- **Search:** `POST /api/cases/{case_id}/search`, `POST /api/cases/{case_id}/search/semantic`
- **Chat & State:** `POST /api/cases/{case_id}/chat`, `POST /api/cases/{case_id}/chat/stream`, `GET /api/cases/{case_id}/conversations`, `GET /api/conversations/{conversation_id}/messages`, `GET /api/cases/{case_id}/chat/history`, `GET /api/cases/{case_id}/assistant-state`
- **Intelligence & Graph:** `GET /api/cases/{case_id}/evidence`, `GET /api/evidence/{evidence_id}`, `GET /api/cases/{case_id}/entities`, `GET /api/cases/{case_id}/timeline`, `GET /api/cases/{case_id}/connections`, `GET /api/cases/{case_id}/graph`, `POST /api/cases/{case_id}/graph/path`, `GET /api/cases/{case_id}/contradictions`, `GET /api/cases/{case_id}/missing-information`, `GET /api/cases/{case_id}/summary`, `POST /api/cases/{case_id}/analysis`
- **Human Review & Workspace:** `POST /api/evidence/{evidence_id}/review`, `POST /api/cases/{case_id}/connections/{connection_id}/verify`, `POST /api/relationships/{relationship_id}/review`, `POST /api/contradictions/{contradiction_id}/review`, `POST /api/cases/{case_id}/notes`, `GET /api/cases/{case_id}/notes`, `POST /api/cases/{case_id}/bookmarks`, `GET /api/cases/{case_id}/bookmarks`, `GET /api/cases/{case_id}/report`, `GET /api/cases/{case_id}/audit`

---

## Known Limitations
1. **No Frontend in Workspace:** The repository contains `backend/` only; CORS, structured JSON contracts, and SSE streaming are ready for React integration.
2. **Host Environment Tools:** On this Windows host, `PyMuPDF` (`_mupdf.pyd`) is blocked by Windows Application Control (automatically handled via `pypdf` fallback), and `tesseract.exe` is not installed locally (`OCR` tested via `monkeypatch`).
3. **Zero-Hallucination Caveat:** Deterministic claim verification checks citation existence, case ownership, and lexical overlap; it reduces unsupported claims but does not guarantee zero hallucinations when an external LLM paraphrases subtly.
