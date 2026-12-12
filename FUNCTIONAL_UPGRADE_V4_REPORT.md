# THE JANE EFFECT — FUNCTIONAL UPGRADE V4.0 REPORT

**Date:** 2026-12-11  
**Workspace:** `C:\Users\sripa\OneDrive\Desktop\Patrick Jane`  
**Overall Readiness:** `8 / 9` checks passing (`degraded` solely due to host-level Windows UAC elevation required to install `UB-Mannheim.TesseractOCR`).

---

## 1. Upgrade Status Summary

| # | Requirement Area | Classification | Verification Evidence |
|---|---|---|---|
| 1 | Preserve Approved Landing Page | Implemented and verified | `frontend/tests/e2e/full_workflow.spec.ts` (1920x1080, 1440x900, 390x844 screenshots, 0 overflow) & `app.test.tsx` |
| 2 | Start Investigation -> Case Discovery & Auth Return | Implemented and verified | `/discover` (`CaseDiscoveryPage.tsx`), `GET /api/cases/discover`, `CaseContext.tsx` `?case=` sync, `test_v4_case_discovery_public_and_confidentiality` |
| 3 | Limited Investigators (`MAX_INVESTIGATORS=5`) & 4 Roles | Implemented and verified | `backend/app/api/admin.py`, `auth.py`, `visibility_service.py`, `test_v4_role_capacity_invitations_and_admin_confidentiality` |
| 4 | Explore Features: 5 Engines (No `JANE` Prefix) | Implemented and verified | `GET /api/system/architecture`, `LandingPage.tsx`, `test_v4_architecture_and_no_jane_in_engine_names`, E2E Test 1 |
| 5 | Document Intelligence & Extraction Pipeline | Implemented and verified | `documents.py`, `pdf_processor.py`, `document_classifier.py`, `entity_extractor.py`, `evidence_extractor.py`, `test_documents.py` |
| 6 | Automatic Information Distribution & Sync | Implemented and verified | `ingestion` pipeline + `situation_service.py` + `refetchInterval` across React Query workspace views |
| 7 | Evidence Connections & Verification States | Implemented and verified | `connections.py`, `connection_engine.py`, `ConnectionsPage.tsx` filters & investigator review |
| 8 | Contradiction Analysis & Interactive Situation Analysis | Implemented and verified | `situation_service.py`, `ContradictionsPage.tsx`, `test_v4_submissions_situation_analysis_and_auditable_revisions`, E2E Test 2 |
| 9 | Blind Spot Engine (Proactive Gap Identification) | Implemented and verified | `missing_info_service.py`, `BlindSpotsPage.tsx`, `test_live_evidence_evolution_and_blind_spot_gap_resolution` |
| 10 | Intelligence Assistant (No Internal Portrait) + Truth Gate | Implemented and verified | `AskJanePage.tsx` (portrait removed), `orchestrator.py` (includes investigator submissions), `validation.py`, E2E Test 2 |
| 11 | Evidence Graph & Timeline | Implemented and verified | `EvidenceGraphPage.tsx`, `TimelinePage.tsx`, `timeline_builder.py`, `test_v4_annotated_benchmark_precision_recall_and_citations` |
| 12 | Reports -> Original Uploaded PDFs + Redaction | Implemented and verified | `GET /api/cases/{id}/reports`, `GET /api/documents/{id}/download`, `GET /api/documents/{id}/pages/{page}`, `ReportsPage.tsx` |
| 13 | Role-Specific Workspaces & Confidentiality | Implemented and verified | `WorkspaceLayout.tsx`, `OverviewPage.tsx`, `visibility_service.py`, `test_v4_permission_matrix_and_document_visibility_redaction` |
| 14 | System Status `8/9` Diagnosis | Implemented and verified | `diagnostics_service.py`: 8/9 passing (Ollama `qwen2.5:7b` live, `all-MiniLM-L6-v2` cached, ChromaDB live); `ocr` blocked by missing `tesseract.exe` |

---

## 2. Root Causes Identified & Fixed in This Session

1. **Investigator Submissions Missing from Intelligence Assistant Retrieval (`backend/app/services/orchestrator.py`, `backend/app/intelligence/validation.py`):**
   - *Root Cause:* `JaneCore.run_query` fetched `visible_subs` only to check emptiness and compute cache keys, never injecting investigator submissions into `chunks` for RAG/extractive synthesis, and `_verify_stored_sources` only checked `Document`/`DocumentPage`. Furthermore, `CitationRecord.document_id` has a foreign key to `documents.id`, so non-document submission citations (`sub:<id>`) caused a SQL `IntegrityError` if inserted into `citations`.
   - *Fix:* Injected authorized `InvestigatorSubmission` records as `investigator_submission` retrieval chunks in `orchestrator.py`, skipped `CitationRecord` FK insert for `sub:*` citations while preserving them in `ChatMessage.citations` JSON, verified `InvestigatorSubmission` records in `validation.py`, and handled `investigator_submission` citations cleanly in `AskJanePage.tsx`.
2. **Redacted Page Text Leak Risk (`backend/app/api/documents.py`):**
   - *Root Cause:* `/api/documents/{id}/download` served `redacted_file_path` for restricted roles, whereas `/api/documents/{id}/pages/{page}` returned raw `DocumentPage.extracted_text`.
   - *Fix:* Updated `get_document_page` to check `should_serve_redacted(current_user, membership, doc)` and extract text from `doc.redacted_file_path` (with safe fallback notice) when redacted delivery applies.
3. **Role-Specific Workspace Controls & Real-Time Sync (`frontend/src/pages/workspace/OverviewPage.tsx`, `CasesPage.tsx`, `EvidenceGraphPage.tsx`, `ConnectionsPage.tsx`, `ObservationsPage.tsx`, `ReportsPage.tsx`):**
   - *Root Cause:* `OverviewPage.tsx` rendered investigator action buttons (`Run Analysis Pass`, `Upload Documents`, `Save Note`) and called `api.listNotes` for `analyst` and `viewer` users; `EvidenceGraphPage.tsx` `Reset View & Filters` did not reset `<ReactFlow>` pan/zoom; `CasesPage.tsx` lacked status filtering and sorting; several pages lacked background polling intervals.
   - *Fix:* Enforced role-gated UI in `OverviewPage.tsx`, added `key` reset on `<ReactFlow>`, added status filter + sort controls in `CasesPage.tsx`, and added 10s React Query synchronization intervals across case workspace views.
4. **Reports Endpoint Filtering (`backend/app/api/investigation.py`):**
   - *Fix:* Restricted `GET /api/cases/{case_id}/reports` to `.pdf` files matching `available_reports_count` and Requirement 20.

---

## 3. Role Permission Matrix & Investigator Capacity

- **Configuration:** `MAX_INVESTIGATORS=5`, `REQUIRE_INVESTIGATOR_APPROVAL=true` (`backend/.env`, `backend/app/config.py`), adjustable at runtime via `PATCH /api/admin/settings/investigator-limit`.
- **Roles Enforced at Backend (`backend/app/api/deps.py`, `admin.py`, `visibility_service.py`):**
  - **Administrator:** Approves/rejects/revokes users, issues invitations, updates `MAX_INVESTIGATORS`, inspects audit logs; does **not** bypass case confidentiality unless assigned as a case member.
  - **Investigator:** Creates cases, uploads documents, submits observations/situations, edits via auditable `RecordRevision`, verifies links/contradictions, shares visibility (`investigator_only` default, `shared_with_analysts`, `shared_with_viewers`, `public`).
  - **Analyst:** Read-only access to assigned cases, authorized observations, connections, graph, timeline, contradictions, blind spots, read-only Intelligence Assistant, and authorized/redacted PDFs.
  - **Viewer:** Simplified read-only workspace showing approved case summaries, status, approved timeline, and explicitly shared (or redacted) PDF reports only. Blocked (`403`) from Intelligence Assistant, Graph, Contradictions, Blind Spots, and private notes.

---

## 4. Measured Test & Evaluation Results

### Backend Automated Suite (`pytest`)
- **Command:** `.\.venv\Scripts\python.exe -m pytest app/tests -q --tb=short` (run inside `backend/`)
- **Result:** **38 passed, 0 failed** in `21.66s` (covers `test_auth_and_security.py`, `test_cases.py`, `test_documents.py`, `test_evidence.py`, `test_chatbot.py`, `test_adversarial_audit.py`, `test_v2_features.py`, `test_v3_runtime_fixes.py`, `test_v3_evaluation.py`, `test_v4_upgrade.py`, `test_workflow_rg_kar.py`).

### Frontend Unit Tests & Production Build
- **Command:** `npm test -- --run; npm run build` (run inside `frontend/`)
- **Unit Tests:** **7 passed, 0 failed** (`src/tests/app.test.tsx`).
- **Build:** `tsc -b && vite build` exited `0` in `6.20s`.

### Live Full-Stack Browser End-to-End Tests (Playwright)
- **Command:** `npx playwright test` against live FastAPI (`127.0.0.1:8000`, Ollama `qwen2.5:7b`) + Vite (`127.0.0.1:5173`) using an isolated E2E SQLite database and admin-issued invitation token.
- **Result:** **2 passed, 0 failed** in `38.5s`, **0 console errors**, **0 HTTP 500 responses**:
  1. Landing page visual & responsive check (`1920x1080`, `1440x900`, `390x844`, 0 horizontal overflow), Explore Features 5 engines without `JANE`, Start Investigation -> `/discover`.
  2. Invite-token investigator registration -> case creation -> PDF upload & ingestion -> Intelligence (no portrait, citation modal, `Add Investigation Information` submission & retrieval) -> Situation Analysis -> Evidence Graph -> Timeline -> Blind Spots -> Original PDF Reports -> Diagnostics -> Viewer role isolation.

### Annotated 6-Document Benchmark (`eval_v4.py`)
- **Entity Extraction Recall:** `4 / 5` target benchmark entities matched (`80.0%`); noisy extra spans (`21` total entity records) remain a known heuristic limitation.
- **Evidence Graph:** `32` nodes, `10` source-anchored edges (`DOCUMENTED_BY`, `STATEMENT_REFERENCES_EVIDENCE`, `RECOVERY_TO_FORENSIC_EXAMINATION`, `POTENTIAL_CONTRADICTION`).
- **Timeline:** `7` chronological events extracted (`4` with normalized dates, `3` with raw times).
- **Contradiction Analysis:** `1` potential statement inconsistency detected across witness times (`03:15 AM` vs `04:10 AM`).
- **Blind Spot Engine:** `3` open `incomplete_chronology` gaps identified for events lacking documented timestamps.
- **Citation Validity & Trap Refusal:** `100.0%` valid document IDs and page numbers (`2/2`); unanswerable trap query refused (`insufficient_evidence: True`).

---

## 5. System Readiness Status (`8 / 9`) & Remaining Limitations

Live diagnostics (`run_system_diagnostics`) verified **8 / 9** subsystems passing:
- Passing: `database` (sqlite), `database_schema`, `upload_directory`, `vector_index` (ChromaDB), `embeddings` (`sentence-transformers/all-MiniLM-L6-v2`), `ai_provider` (Ollama `qwen2.5:7b` local), `background_worker`, `frontend_api`.
- Failing (`degraded`): `ocr` (`executable: null`) — `tesseract.exe` is not installed on this Windows host because `UB-Mannheim.TesseractOCR` requires Administrator UAC elevation (`winget install --id UB-Mannheim.TesseractOCR -e`). Native PDFs and `.txt` files process normally; scanned image PDFs require Tesseract OCR.

---

## 6. Exact Startup Commands

```powershell
# Unified launch (starts FastAPI :8000 and Vite :5173):
cd "C:\Users\sripa\OneDrive\Desktop\Patrick Jane"
.\start_project.ps1

# Optional once-only elevated command for 9/9 OCR readiness:
winget install -e --id UB-Mannheim.TesseractOCR --accept-source-agreements --accept-package-agreements
```
