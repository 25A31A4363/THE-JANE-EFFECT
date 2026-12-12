"""System landing page, favicon, health, readiness diagnostics, and AI provider status endpoints."""

from __future__ import annotations

import html

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.connection import get_db
from app.database.schemas import AIStatusResponse
from app.services.ai_provider import get_ai_status
from app.services.diagnostics_service import run_system_diagnostics

router = APIRouter(tags=["System"])


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def landing_page():
    settings = get_settings()
    ai = get_ai_status()
    app_name = html.escape(settings.app_name)
    app_version = html.escape(settings.app_version)
    provider = html.escape(ai.active_provider)
    model = html.escape(ai.model_name)
    ai_badge = "Available" if ai.available else "Degraded (Retrieval-Only Fallback)"
    return HTMLResponse(
        content=f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{app_name} — Backend API</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 2rem; }}
    .card {{ max-width: 720px; margin: 2rem auto; background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 2rem; }}
    h1 {{ margin-top: 0; color: #f8fafc; }}
    .meta {{ color: #94a3b8; margin-bottom: 1.5rem; }}
    ul {{ line-height: 1.9; }}
    a {{ color: #38bdf8; text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    code {{ background: #0f172a; padding: 0.15rem 0.4rem; border-radius: 4px; }}
  </style>
</head>
<body>
  <div class="card">
    <h1>{app_name} (v{app_version})</h1>
    <p class="meta">Server Status: <strong>ok</strong> &middot; AI Provider: <code>{provider}</code> (<code>{model}</code> — {ai_badge})</p>
    <p>Document-grounded criminal investigation &amp; evidence intelligence backend.</p>
    <ul>
      <li><a href="/docs">Interactive API Documentation (OpenAPI / Swagger UI)</a></li>
      <li><a href="/api/health">Health Check (<code>/api/health</code>)</a></li>
      <li><a href="/api/ready">System Readiness Diagnostics (<code>/api/ready</code>)</a></li>
      <li><a href="/api/system/ai-status">AI Provider Status (<code>/api/system/ai-status</code>)</a></li>
    </ul>
  </div>
</body>
</html>""",
        status_code=200,
    )


@router.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)


@router.get("/health")
@router.get("/api/health")
def health_check():
    settings = get_settings()
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.app_version,
        "llm_provider": settings.llm_provider,
        "database_backend": "postgresql" if "postgresql" in settings.database_url else "sqlite",
    }


@router.get("/api/ready")
def readiness_check(db: Session = Depends(get_db)):
    report = run_system_diagnostics(db)
    if report["status"] == "unavailable":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=report,
        )
    return {
        "status": report["status"],
        "passed_checks": report["passed_checks"],
        "total_checks": report["total_checks"],
        "database": "connected" if report["checks"].get("database", {}).get("ok") else "unavailable",
        "vector_store": report["checks"].get("vector_index", {}),
        "checks": report["checks"],
        "warnings": report["warnings"],
        "errors": report["errors"],
    }


@router.get("/api/system/ai-status", response_model=AIStatusResponse)
def ai_status():
    return get_ai_status()


@router.get("/api/system/architecture")
def get_intelligence_architecture():
    """Return accurate backend data-flow architecture and the five named intelligence engines."""
    return {
        "application": "THE JANE EFFECT",
        "flow": [
            {"id": "input", "label": "Uploaded Documents + Investigator Information", "stage": 1},
            {"id": "extraction", "label": "Document Extraction and OCR", "stage": 2},
            {"id": "classification", "label": "Information Classification", "stage": 3},
            {"id": "observation", "label": "Observation Engine", "stage": 4},
            {
                "id": "analysis_parallel",
                "label": "Connection Engine + Contradiction Engine + Blind Spot Engine",
                "stage": 5,
            },
            {"id": "truth_gate", "label": "Truth Gate", "stage": 6},
            {
                "id": "workspaces",
                "label": "Intelligence Assistant + Evidence Graph + Timeline + Investigation Workspace",
                "stage": 7,
            },
        ],
        "engines": [
            {
                "id": "observation_engine",
                "name": "Observation Engine",
                "purpose": "Extracts structured entities, evidence descriptions, statements, locations, organizations, dates, times, and judicial findings from uploaded documents and investigator submissions.",
                "inputs": ["Page-level extracted native/OCR text", "Investigator submissions", "Document classification metadata"],
                "processing_methodology": "Sentence-boundary segmentation, rule-based pattern extraction for people/roles/organizations/locations/exhibits/dates/times, epistemic attribution classification (directly documented fact vs allegation vs witness statement vs expert opinion vs judicial finding), and surname-collision ambiguity preservation.",
                "outputs": ["Entities", "Evidence Items", "Statements", "Extracted Timeline Events", "Page-level supporting passages"],
                "connections": "Feeds extracted entities, statements, events, and evidence records into the Connection Engine, Contradiction Engine, Blind Spot Engine, Evidence Graph, and Timeline.",
                "verification_mechanism": "Requires explicit page number, document ID, and verbatim passage; human investigators can submit auditable corrections via RecordRevision without overwriting originals.",
                "practical_example": "Distinguishes 'Dr. X reported post-mortem findings' (expert_opinion) from 'Witness Y stated...' (witness_statement) on page 4 without merging similarly named individuals.",
                "limitations": "Rule-based entity patterns may miss unformatted vernacular names or ambiguous pronouns unless reviewed by an investigator; unreadable pages depend on OCR availability.",
            },
            {
                "id": "connection_engine",
                "name": "Connection Engine",
                "purpose": "Identifies explicitly documented relationships across evidence items, documents, statements, and events and builds a persistent NetworkX knowledge graph.",
                "inputs": ["Extracted Evidence Items", "Entities & Timeline Events", "Investigator submissions"],
                "processing_methodology": "Deterministic source-anchored rule evaluation (location recovery to forensic exam, statement explicit citation, polarity opposition). Explicitly prohibits linking individuals or items solely because they co-occur in the same file.",
                "outputs": ["Persisted relationships with classification and verification status", "NetworkX directed graph", "Shortest evidence paths"],
                "connections": "Receives observations from the Observation Engine and surfaces explainable paths to Evidence Connections, Evidence Graph, and the Intelligence Assistant.",
                "verification_mechanism": "Every edge stores supporting_document_id, supporting_page_number, and supporting_passage. Candidate links remain labeled PENDING_REVIEW until verified by an authorized investigator with a recorded reason.",
                "practical_example": "Links 'Physical Swab Exhibit S-10' (recovered in Seminar Hall) -> 'DNA Examination Report' referencing Seminar Hall with exact supporting passage and page citation.",
                "limitations": "Semantic similarity alone cannot create edges; complex implicit cross-paragraph links require investigator review or explicit submission.",
            },
            {
                "id": "contradiction_engine",
                "name": "Contradiction Engine",
                "purpose": "Compares statements, dates, and investigator-submitted situation details across case records to surface potential inconsistencies neutrally.",
                "inputs": ["Extracted timeline dates", "Witness/documentary statements", "Investigator Situation Analysis submissions"],
                "processing_methodology": "Groups statements and events sharing anchor terms/topics and checks for conflicting dates, time mismatches, negation polarity differences, or opposing claims while separating different perspectives from contradictions.",
                "outputs": ["Conflicting dates", "Potential statement inconsistencies", "Different perspectives", "Contextual follow-up clarification questions"],
                "connections": "Consumes records from the Observation Engine and Situation Analysis input; updates Contradiction Analysis, Timeline discrepancy flags, and Live Evidence Evolution.",
                "verification_mechanism": "Always preserves both Statement A and Statement B with full source attribution and lets human investigators review and resolve with written notes.",
                "practical_example": "Flags when Document A records witness departure at '03:15 AM' and Supplemental Statement B states '04:00 AM', presenting both passages neutrally.",
                "limitations": "Does not determine truthfulness or intent; nuanced paraphrased contradictions require human judgment.",
            },
            {
                "id": "blind_spot_engine",
                "name": "Blind Spot Engine",
                "purpose": "Proactively identifies referenced unavailable documents, unreadable pages, incomplete evidence descriptions, incomplete chronology, and missing attributions.",
                "inputs": ["Document pages", "Extracted evidence/events", "Unverified relationships", "Investigator questions & submissions"],
                "processing_methodology": "Scans extracted text for awaited/unattached annexures, reports, CCTV logs, failed/empty OCR pages, undocumented dates/times, and incomplete evidence records; separates documented gaps from potential verification gaps.",
                "outputs": ["Documented workspace gaps", "Potential information gaps", "Neutral clarification questions", "Gap resolution history on new uploads"],
                "connections": "Monitors ingestion outputs from Observation and Connection engines and reevaluates open gaps whenever new documents or submissions arrive.",
                "verification_mechanism": "Only marks an open gap resolved when newly ingested records explicitly satisfy the referenced filename/tokens without negation keywords.",
                "practical_example": "Flags 'CCTV Footage Log Report REF-77 has not been supplied yet' on page 1 and resolves it only if a non-negated CCTV log report is later uploaded.",
                "limitations": "Distinguishes workspace absence from official absence in the real-world investigation; rule coverage is bounded by explicit textual cues.",
            },
            {
                "id": "truth_gate",
                "name": "Truth Gate",
                "purpose": "Final verification filter enforcing strict citation validity, case isolation, role visibility, and claim support before returning Intelligence Assistant answers.",
                "inputs": ["Draft response", "Retrieved authorized document chunks", "Case & user visibility permissions"],
                "processing_methodology": "Checks every sentence/claim against retrieved passages using deterministic overlap/substring validation and semantic alignment, checks document ownership and role visibility, strips unsupported claims, and falls back cleanly when evidence is insufficient.",
                "outputs": ["Verified answer", "Claim-level statuses (Supported by record, Attributed statement, Conflicting records, Unsupported)", "Verified citations", "Limitations"],
                "connections": "Receives retrieved evidence and structured records from all upstream engines prior to delivering output to the Intelligence Assistant.",
                "verification_mechanism": "Never relies solely on LLM self-confidence; refuses ungrounded facts and returns 'The available case records do not contain sufficient information to answer this question.' when support is absent.",
                "practical_example": "Rejects invented witness details (e.g., train ticket serial numbers) and removes any claim not directly traceable to a permitted source page.",
                "limitations": "When Ollama is unavailable, returns retrieval-only excerpts rather than synthesized answers; cannot verify facts not present in uploaded records.",
            },
        ],
    }
