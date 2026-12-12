# THE JANE EFFECT — FINAL SYSTEM VERIFICATION AND RUNTIME FIX REPORT

**Overall System Classification:** `PARTIALLY FUNCTIONAL` *(Backend API, local Ollama LLM, `all-MiniLM-L6-v2` embeddings, ChromaDB, and SQLite FTS5 are live and passing `8/9` readiness checks and `32/32` tests; overall full-stack remains `PARTIALLY FUNCTIONAL` until a React frontend is added to the repository and Tesseract OCR is installed with Windows Administrator UAC elevation.)*

**Last Updated:** 2026-12-11  
**Workspace Audited:** `C:\Users\sripa\OneDrive\Desktop\Patrick Jane`

---

## 1. Root Causes Identified & Runtime Issues Resolved

1. **Ollama `403 Forbidden` Inside Proxy Environment (`app/services/ai_provider.py`):**
   - *Root Cause:* `http_proxy=http://127.0.0.1:52503` / `https_proxy=http://127.0.0.1:52503` caused `httpx` (`trust_env=True` default) to route `http://localhost:11434` through the proxy, returning `403 Forbidden`, and Ollama had zero pulled models (`{"models":[]}`).
   - *Resolution:* Updated `OllamaProvider` to use `httpx.Client(trust_env=False)`, pulled both **`qwen2.5:7b` (`4.7 GB`)** and **`qwen2.5:3b` (`1.9 GB`)** locally, reduced context window to `num_ctx=4096`, and increased default `ai_timeout_seconds` from `45.0s` to `120.0s` to prevent cold-load timeouts.
2. **`.env` Parsing Crash on `cors_origins` (`app/config.py`):**
   - *Root Cause:* Creating a real `backend/.env` triggered `pydantic_settings.exceptions.SettingsError` because `DotEnvSettingsSource` attempted `json.loads()` on comma-separated `CORS_ORIGINS=http://localhost:3000,...` before our field validator ran.
   - *Resolution:* Annotated `cors_origins` with `pydantic_settings.NoDecode` so comma-separated `.env` values and JSON arrays both parse cleanly; generated local `backend/.env` (excluded by `.gitignore`) and ran `alembic upgrade head`.
3. **Homepage & Favicon 404 (`app/api/system.py`):**
   - *Root Cause:* No `GET /` or `GET /favicon.ico` route existed.
   - *Resolution:* Added a clean backend HTML landing page at `GET /` (`200 OK`) linking to `/docs`, `/api/health`, `/api/ready`, and `/api/system/ai-status`, plus `GET /favicon.ico` (`204 No Content`).
4. **Local Embedding Model Cache & Singleton Reuse (`app/services/retrieval_service.py`, `diagnostics_service.py`):**
   - *Root Cause:* `sentence-transformers/all-MiniLM-L6-v2` was not cached locally, forcing fallback to `hash` embeddings and a 45s cold `torch` import.
   - *Resolution:* Downloaded and cached `sentence-transformers/all-MiniLM-L6-v2` (`384`-dim) locally and added `check_local_embedding_model()` singleton reuse so diagnostics and retrieval share one model instance.
5. **Startup Script Validation (`start_backend.ps1`, `start_backend.sh`, `app/diagnostics.py`):**
   - *Resolution:* Added explicit 4-step startup validation: config validation → `alembic upgrade head` → `python -m app.diagnostics` (stops on critical errors, warns on degraded optional services) → Uvicorn launch.
6. **OCR Availability (`UB-Mannheim.TesseractOCR`):**
   - *Exact Blocker:* `winget` downloaded and SHA-256 verified `tesseract-ocr-w64-setup-5.4.0.20240606.exe` into `C:\Users\sripa\AppData\Local\Temp\WinGet\UB-Mannheim.TesseractOCR.5.4.0.20240606\tesseract-ocr-w64-setup-5.4.0.20240606.exe`, but executing the installer failed with `Start-Process: The request is not supported` because the installer manifest requires Windows UAC elevation, which cannot be granted from a non-interactive agent session.
   - *Resolution & Manual Command:* Added `%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe` lookup to `ocr_service.py` and preserved meaningful `OCR unavailable` reporting in `diagnostics` and `failed_pages`. Run the command below in an **Administrator PowerShell** to complete OCR installation (`9/9` readiness).

---

## 2. Files Modified & Dependencies Installed

- **Modified:**
  - `backend/app/config.py` (`NoDecode` on `cors_origins`, `ai_timeout_seconds=120.0`, `app_version="3.0.0"`)
  - `backend/app/services/ai_provider.py` (`trust_env=False` for Ollama, `num_ctx=4096`)
  - `backend/app/api/system.py` (`GET /` HTML landing page, `GET /favicon.ico`, `passed_checks`/`total_checks` in `/api/ready`)
  - `backend/app/services/diagnostics_service.py` & `backend/app/diagnostics.py` (9-check readiness & `validate_startup()`)
  - `backend/app/services/retrieval_service.py` (`check_local_embedding_model()`, ChromaDB outage resilience, FTS5 sync)
  - `backend/app/services/ocr_service.py` (added `%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe` candidate)
  - `backend/start_backend.ps1` & `backend/start_backend.sh` (4-step verified startup)
  - `backend/app/tests/test_v3_runtime_fixes.py` & `backend/app/tests/test_v3_evaluation.py`
  - `backend/.env` (created locally from `.env.example` with random `JWT_SECRET`; ignored by git)
- **Local Models & Caches Installed:**
  - Ollama `qwen2.5:7b` (`4.7 GB`) & `qwen2.5:3b` (`1.9 GB`)
  - HuggingFace `sentence-transformers/all-MiniLM-L6-v2` (`384`-dim)

---

## 3. Actual Runtime Verification Results

### Self-Diagnostics (`python -m app.diagnostics`)
- **Database:** `PASS` (`sqlite`, WAL + FTS5)
- **Database schema:** `PASS` (`missing_tables: []`)
- **Upload directory:** `PASS`
- **Vector index:** `PASS` (`ChromaDB available`)
- **Embeddings:** `PASS` (`sentence_transformers`, `sentence-transformers/all-MiniLM-L6-v2`)
- **Ollama AI provider:** `PASS` (`qwen2.5:7b` active, `qwen2.5:3b` fallback configured, `cloud_processing_allowed: false`)
- **OCR engine:** `FAIL (Degraded)` (`executable: null`, `languages: eng` — UAC blocker noted above)
- **Background worker:** `PASS` (`local_fastapi_worker`)
- **Frontend API configuration:** `PASS` (`4` CORS origins configured)
- **Score:** **`8 / 9` checks passed** (`status: "degraded"` solely due to missing `tesseract.exe`).

### Actual Live Ollama + Uvicorn + SentenceTransformers Workflow (`verify_live_ollama.py`)
- `GET /` → `200 OK` (`The Jane Effect` HTML landing page)
- `GET /favicon.ico` → `204 No Content`
- `GET /docs` → `200 OK`
- `GET /api/health` → `200 OK` (`version: 3.0.0`, `llm_provider: ollama`)
- `GET /api/system/ai-status` → `200 OK` (`active_provider: ollama`, `model_name: qwen2.5:7b`, `available: true`)
- `qwen2.5:7b` structured JSON test: `{'summary': 'Physical evidence (swab) collected from Seminar Hall.', 'evidence_type': 'Physical swab'}` (`115,800.54 ms` cold model load into RAM/CPU)
- `qwen2.5:7b` grounded RAG chat response (warm): **`9,162.69 ms` (`9.16 s`)**, `status: supported_by_available_records`, `grounding_score: 1.0` (`3/3` supported claims), verified citations `[Document: forensic.pdf | Page: 1]` & `[Document: seizure.pdf | Page: 1]`, `3` indexed ChromaDB chunks, `2` evolution reports, `4` connections.
- `qwen2.5:7b` unanswerable question: `"The available case documents do not contain sufficient information to answer this question."` (`state: uncertain`).
- `qwen2.5:3b` direct benchmark: **`8,599.32 ms` (`8.60 s`) cold**, **`6,169.17 ms` (`6.17 s`) warm**.

### Actual OCR Results
- Native `pypdf` PDF extraction: **PASS** (`39.40 ms` for 5-page PDF).
- Live `tesseract.exe` execution: **BLOCKED** by missing Windows binary (UAC elevation required); `pytesseract` OCR pipeline and `COMPLETED_WITH_WARNINGS` / `failed_pages` error handling verified via `monkeypatch` in `test_documents.py` and `test_v2_features.py`.

---

## 4. Automated Test Results

- **Command:** `.\.venv\Scripts\python.exe -m pytest -v -s`
- **Executed:** `32` | **Passed:** `32` | **Failed:** `0` | **Skipped:** `0` (`27.60s`)
- **Benchmarks (Retrieval-Only In-Process):** `cold_search_ms=15.08`, `warm_search_ms=14.02`, `uncached_chat_ms=60.09`, `cached_chat_ms=11.60`

---

## 5. Remaining Limitations

1. **Tesseract OCR Binary:** Requires manual elevated install on Windows (see command below) to move diagnostics from `8/9` (`degraded`) to `9/9` (`ready`).
2. **No Frontend in Workspace:** `C:\Users\sripa\OneDrive\Desktop\Patrick Jane` contains `backend/` only.
3. **PyMuPDF Host Policy:** `_mupdf.pyd` is blocked by Windows Application Control on this machine; `pypdf` fallback handles all text/mixed PDFs cleanly.
4. **Ollama Cold-Load Time for 7B on CPU:** `qwen2.5:7b` took ~`115.8s` to cold-load on CPU (`9.16s` warm), whereas `qwen2.5:3b` cold-loaded in `8.60s` (`6.17s` warm). For rapid local demos on CPU, setting `OLLAMA_MODEL=qwen2.5:3b` in `.env` keeps even cold starts under 10 seconds.

---

## 6. Exact Manual Commands (Tesseract Install & App Launch)

```powershell
# 1. Run once in an Administrator PowerShell to install Tesseract OCR (achieves 9/9 Ready):
winget install -e --id UB-Mannheim.TesseractOCR --accept-source-agreements --accept-package-agreements

# 2. Launch The Jane Effect backend:
cd "C:\Users\sripa\OneDrive\Desktop\Patrick Jane\backend"
.\start_backend.ps1
```
