"""JaneCore — Central Investigation Intelligence Orchestrator (V3.0)."""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from enum import Enum
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.models import (
    AnswerClaim,
    CachedChatAnswer,
    Case,
    ChatMessage,
    CitationRecord,
    Conversation,
    EvidenceEvolutionReport,
    InvestigatorSubmission,
    User,
)
from app.services.visibility_service import filter_records_by_visibility, get_authorized_document_ids
from app.database.schemas import (
    AnswerClaimSchema,
    AssistantState,
    ChatResponse,
    Citation,
    ClaimVerificationStatus,
    GroundingReport,
)
from app.intelligence.grounding import INSUFFICIENT_EVIDENCE_MESSAGE
from app.intelligence.prompts import (
    SYSTEM_PROMPT_INVESTIGATION_ASSISTANT,
    build_rag_prompt,
)
from app.services.ai_provider import AIProviderError, get_ai_provider
from app.services.agents import (
    ConnectionIntelligenceAgent,
    ContradictionIntelligenceAgent,
    DocumentIntelligenceAgent,
    EvidenceIntelligenceAgent,
    EvidenceVerificationAgent,
    InvestigationGapAgent,
    TimelineIntelligenceAgent,
)
from app.services.auth_service import record_audit_log
from app.services.citation_service import (
    build_citations_from_chunks,
    format_citation_tag,
    split_sentences_safe,
)
from app.services.retrieval_service import (
    decompose_complex_query,
    retrieve_relevant_chunks,
)
from app.services.state_service import set_assistant_state


class QuestionIntent(str, Enum):
    GENERAL_CONVERSATION = "general_conversation"
    CASE_OVERVIEW = "case_overview"
    DOCUMENT_SEARCH = "document_search"
    EVIDENCE_LOOKUP = "evidence_lookup"
    PERSON_LOOKUP = "person_lookup"
    LOCATION_LOOKUP = "location_lookup"
    WITNESS_STATEMENT_LOOKUP = "witness_statement_lookup"
    TIMELINE_RECONSTRUCTION = "timeline_reconstruction"
    FORENSIC_LOOKUP = "forensic_lookup"
    RELATIONSHIP_EXPLANATION = "relationship_explanation"
    CONTRADICTION_ANALYSIS = "contradiction_analysis"
    MISSING_INFORMATION_ANALYSIS = "missing_information_analysis"
    EVIDENCE_EVOLUTION = "evidence_evolution"
    SOURCE_VERIFICATION = "source_verification"
    FOLLOW_UP = "follow_up"
    OUT_OF_SCOPE_OR_GUILT = "out_of_scope_or_guilt"


_GREETING_PATTERN = re.compile(
    r"^\s*(hi|hello|hey|good\s+(?:morning|afternoon|evening)|thanks|thank\s+you|how\s+are\s+you)[!.\s?]*$",
    re.IGNORECASE,
)

_ORDINAL_MAP = {
    "first": 0, "1st": 0,
    "second": 1, "2nd": 1,
    "third": 2, "3rd": 2,
    "fourth": 3, "4th": 3,
    "fifth": 4, "5th": 4,
}

_QUERY_STOPWORDS = {
    "what", "which", "where", "when", "who", "whom", "whose", "why", "how",
    "was", "were", "are", "is", "did", "does", "do", "the", "and", "for",
    "with", "this", "that", "from", "have", "has", "had", "about", "there",
    "document", "documents", "documented", "record", "records", "case",
    "investigation", "support", "supporting", "connection", "connections",
    "mention", "mentioned", "establish", "established", "state", "stated",
}


class JaneCore:
    """Central orchestration service coordinating one AI model and specialized engines."""

    def __init__(self) -> None:
        self.doc_agent = DocumentIntelligenceAgent()
        self.evidence_agent = EvidenceIntelligenceAgent()
        self.connection_agent = ConnectionIntelligenceAgent()
        self.timeline_agent = TimelineIntelligenceAgent()
        self.contradiction_agent = ContradictionIntelligenceAgent()
        self.gap_agent = InvestigationGapAgent()
        self.verifier_agent = EvidenceVerificationAgent()

    def classify_intent(self, question: str) -> QuestionIntent:
        q = (question or "").strip()
        lower = q.lower()
        if _GREETING_PATTERN.match(q):
            return QuestionIntent.GENERAL_CONVERSATION
        if any(p in lower for p in ("what changed", "new document", "evolution", "after i uploaded")):
            return QuestionIntent.EVIDENCE_EVOLUTION
        if any(p in lower for p in ("which document supports", "which documents support", "supports that", "support that", "support the second", "support the first", "that statement", "previous")):
            return QuestionIntent.FOLLOW_UP
        if any(p in lower for p in ("who is guilty", "who committed", "is he guilty", "is she guilty", "declare guilty", "solve this case", "solve the case")):
            return QuestionIntent.OUT_OF_SCOPE_OR_GUILT
        if any(p in lower for p in ("contradict", "inconsisten", "discrepanc", "conflict")):
            return QuestionIntent.CONTRADICTION_ANALYSIS
        if any(p in lower for p in ("missing", "unavailable", "gap", "unanswered", "unresolved")):
            return QuestionIntent.MISSING_INFORMATION_ANALYSIS
        if any(p in lower for p in ("connect", "relationship", "linked", "graph", "path")):
            return QuestionIntent.RELATIONSHIP_EXPLANATION
        if any(p in lower for p in ("timeline", "chronolog", "when did", "sequence of events")):
            return QuestionIntent.TIMELINE_RECONSTRUCTION
        if any(p in lower for p in ("forensic", "dna", "autopsy", "post-mortem", "cfsl", "fsl", "medical report")):
            return QuestionIntent.FORENSIC_LOOKUP
        if any(p in lower for p in ("witness", "deposed", "testified", "pw-")):
            return QuestionIntent.WITNESS_STATEMENT_LOOKUP
        if any(p in lower for p in ("overview", "summarize the case", "case summary", "entire investigation closed")):
            return QuestionIntent.CASE_OVERVIEW
        if any(p in lower for p in ("verify source", "citation", "source")):
            return QuestionIntent.SOURCE_VERIFICATION
        if any(p in lower for p in ("location", "hospital", "seminar", "room", "where was")):
            return QuestionIntent.LOCATION_LOOKUP
        if any(p in lower for p in ("who ", "accused", "victim", "doctor", "officer")):
            return QuestionIntent.PERSON_LOOKUP
        if any(p in lower for p in ("evidence", "seized", "recovered", "exhibit")):
            return QuestionIntent.EVIDENCE_LOOKUP
        return QuestionIntent.DOCUMENT_SEARCH

    def _needs_clarification(self, question: str, intent: QuestionIntent) -> Optional[str]:
        clean = (question or "").strip()
        if intent == QuestionIntent.GENERAL_CONVERSATION:
            return None
        if len(clean) < 4 or clean.lower() in {"help", "check", "tell me", "analyze"}:
            return (
                "Could you clarify which aspect of the investigation you want to examine "
                "(for example: documented evidence, forensic reports, timeline events, "
                "witness statements, or missing records)?"
            )
        return None

    def _rewrite_followup_query(
        self,
        db: Session,
        conversation_id: str,
        question: str,
    ) -> str:
        """Resolve conversational & ordinal references ('second finding') using prior turn context."""
        recent = (
            db.query(ChatMessage)
            .filter(ChatMessage.conversation_id == conversation_id, ChatMessage.role == "assistant")
            .order_by(ChatMessage.created_at.desc())
            .limit(3)
            .all()
        )
        target_text = ""
        lower_q = question.lower()
        target_idx: Optional[int] = None
        for word, idx in _ORDINAL_MAP.items():
            if word in lower_q:
                target_idx = idx
                break

        for msg in recent:
            if msg.content == INSUFFICIENT_EVIDENCE_MESSAGE:
                continue
            lines = [ln.strip("-* ").strip() for ln in msg.content.splitlines() if ln.strip()]
            if target_idx is not None and target_idx < len(lines):
                target_text = lines[target_idx]
            else:
                target_text = msg.content
            break

        if not target_text:
            return question

        tokens = [
            t for t in re.findall(r"[A-Za-z0-9_-]{3,}", target_text)
            if t.lower() not in _QUERY_STOPWORDS and t.lower() not in {"document", "page"}
        ]
        if not tokens:
            return question
        return f"{question} {' '.join(tokens[:10])}"

    @staticmethod
    def _query_terms(question: str) -> List[str]:
        return [
            t for t in re.findall(r"[a-z0-9]{3,}", (question or "").lower())
            if t not in _QUERY_STOPWORDS
        ]

    @classmethod
    def _has_meaningful_match(cls, question: str, chunks: List[Dict[str, Any]]) -> bool:
        if not chunks:
            return False
        q_terms = cls._query_terms(question)
        if not q_terms:
            return True
        combined = " ".join(str(c.get("text", "")).lower() for c in chunks)

        code_tokens = re.findall(r"\b[a-z]+-\d+\b|\b\d+-[a-z]+\b", (question or "").lower())
        if code_tokens and not all(code in combined for code in code_tokens):
            return False

        generic_terms = {"exhibit", "left", "found", "recovered", "report", "person", "location"}
        overlap = [t for t in q_terms if t in combined]
        specific_overlap = [t for t in overlap if t not in generic_terms]

        if len(q_terms) == 1:
            return len(overlap) == 1
        if len(q_terms) == 2:
            return len(specific_overlap) >= 1
        if len(overlap) >= 2 and (len(specific_overlap) >= 1 or len(overlap) / len(q_terms) >= 0.5):
            return True
        return any(float(c.get("semantic_score", 0.0)) >= 0.45 for c in chunks)

    @classmethod
    def _synthesize_extractive_answer(cls, question: str, chunks: List[Dict[str, Any]]) -> str:
        if not cls._has_meaningful_match(question, chunks):
            return INSUFFICIENT_EVIDENCE_MESSAGE

        q_terms = set(cls._query_terms(question))
        scored: List[Tuple[float, str, str, int]] = []
        seen = set()

        for chunk_rank, chunk in enumerate(chunks):
            fname = str(chunk.get("original_filename", "unknown.pdf"))
            pnum = int(chunk.get("page_number", 1))
            text = " ".join(str(chunk.get("text", "")).split())
            sentences = [s for s in split_sentences_safe(text) if len(s) >= 15]
            if not sentences and text:
                sentences = [text]

            chunk_has_overlap = any(
                len(q_terms & set(re.findall(r"[a-z0-9]{3,}", s.lower()))) > 0 for s in sentences
            )
            for sent in sentences:
                norm_key = sent.lower()[:120]
                if norm_key in seen:
                    continue
                seen.add(norm_key)
                s_tokens = set(re.findall(r"[a-z0-9]{3,}", sent.lower()))
                overlap = len(q_terms & s_tokens) if q_terms else 1
                base_score = float(chunk.get("score", 0.0)) * 10.0 + overlap * 2.0
                if overlap > 0 or not q_terms or (chunk_has_overlap and chunk_rank < 2):
                    scored.append((base_score, sent, fname, pnum))

        if not scored:
            return INSUFFICIENT_EVIDENCE_MESSAGE

        scored.sort(key=lambda x: x[0], reverse=True)
        lines: List[str] = []
        for _, sent, fname, pnum in scored[:5]:
            cleaned = sent.rstrip()
            if not cleaned.endswith((".", "!", "?")):
                cleaned += "."
            lines.append(f"- {cleaned} {format_citation_tag(fname, pnum)}")
        return "\n".join(lines)

    def _get_or_create_conversation(
        self,
        db: Session,
        *,
        case: Case,
        user: User,
        conversation_id: Optional[str],
    ) -> Conversation:
        if conversation_id:
            conv = (
                db.query(Conversation)
                .filter(Conversation.id == conversation_id, Conversation.case_id == case.id)
                .first()
            )
            if conv is not None:
                return conv
        conv = Conversation(
            case_id=case.id,
            user_id=user.id,
            title=f"Session — {case.title[:80]}",
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)
        return conv

    def _bounded_retrieve(
        self,
        db: Session,
        *,
        case_id: str,
        search_query: str,
        top_k: int,
        include_other_cases: bool,
        document_classification: Optional[str],
        allowed_document_ids: Optional[set[str]] = None,
    ) -> List[Dict[str, Any]]:
        settings = get_settings()
        sub_queries = decompose_complex_query(search_query)[: settings.max_agent_iterations]
        if not sub_queries:
            sub_queries = [search_query]

        seen_chunks: Dict[str, Dict[str, Any]] = {}
        total_chars = 0
        for sub_q in sub_queries:
            hits = retrieve_relevant_chunks(
                db,
                case_id=case_id,
                query=sub_q,
                top_k=min(top_k, settings.max_retrieval_results),
                include_other_cases=include_other_cases,
                document_classification=document_classification,
                allowed_document_ids=allowed_document_ids,
            )
            for hit in hits:
                cid = hit["chunk_id"]
                if cid not in seen_chunks or hit["score"] > seen_chunks[cid]["score"]:
                    seen_chunks[cid] = hit

        ranked = sorted(seen_chunks.values(), key=lambda x: x["score"], reverse=True)
        bounded: List[Dict[str, Any]] = []
        for hit in ranked[:top_k]:
            if total_chars + len(hit["text"]) > settings.max_context_chars and bounded:
                break
            bounded.append(hit)
            total_chars += len(hit["text"])
        return bounded

    @staticmethod
    def _cache_key(question: str, include_other_cases: bool, doc_cls: Optional[str], scope_hash: str = "") -> str:
        raw = f"{question.strip().lower()}|{include_other_cases}|{doc_cls or ''}|{scope_hash}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def run_query(
        self,
        db: Session,
        *,
        case: Case,
        question: str,
        user: User,
        conversation_id: Optional[str] = None,
        include_other_cases: bool = False,
        document_classification: Optional[str] = None,
        top_k: int = 6,
        request_id: Optional[str] = None,
    ) -> Tuple[ChatResponse, List[Dict[str, Any]]]:
        """Execute JaneCore bounded pipeline and return (ChatResponse, progress_trace)."""
        req_id = request_id or f"req_{uuid.uuid4().hex[:12]}"
        conv = self._get_or_create_conversation(db, case=case, user=user, conversation_id=conversation_id)
        search_scope = "cross_case" if include_other_cases else "case_only"
        progress_trace: List[Dict[str, Any]] = []

        def _emit(state: AssistantState, msg: str) -> None:
            set_assistant_state(db, case.id, state, msg, conversation_id=conv.id, request_id=req_id)
            progress_trace.append({"state": state.value, "message": msg})

        _emit(AssistantState.LISTENING, "Receiving investigator query...")

        user_msg = ChatMessage(
            conversation_id=conv.id,
            case_id=case.id,
            user_id=user.id,
            role="user",
            content=question,
            grounding_status="user_input",
            assistant_state=AssistantState.LISTENING.value,
            citations=[],
            grounding_report={},
            search_scope=search_scope,
        )
        db.add(user_msg)
        db.commit()

        intent = self.classify_intent(question)
        limitations: List[str] = []
        suggested_questions: List[str] = []

        # 1. Greeting
        if intent == QuestionIntent.GENERAL_CONVERSATION:
            answer = "Hello. Which part of the investigation would you like to examine?"
            _emit(AssistantState.RESPONDING, "Ready to examine case records.")
            return self._finalize_response(
                db=db, req_id=req_id, conv=conv, case=case, user=user, question=question,
                answer=answer, response_status="supported_by_available_records",
                grounding_status="conversational", claims=[], citations=[],
                grounding=GroundingReport(supported_claims=0, total_claims=0, grounding_score=1.0, insufficient_evidence=False),
                connections=[], contradictions=[], missing_information=[],
                suggested_questions=[
                    "What documents have been uploaded to this case?",
                    "What forensic evidence is documented in this investigation?",
                ],
                assistant_state=AssistantState.RESPONDING.value, limitations=[], search_scope=search_scope,
            ), progress_trace

        # 2. Clarification
        clarify = self._needs_clarification(question, intent)
        if clarify:
            _emit(AssistantState.QUESTIONING, "Requesting clarification from investigator...")
            return self._finalize_response(
                db=db, req_id=req_id, conv=conv, case=case, user=user, question=question,
                answer=clarify, response_status="insufficient_information",
                grounding_status="clarification_requested", claims=[], citations=[],
                grounding=GroundingReport(supported_claims=0, total_claims=0, grounding_score=1.0, insufficient_evidence=False),
                connections=[], contradictions=[], missing_information=[],
                suggested_questions=[], assistant_state=AssistantState.QUESTIONING.value,
                limitations=[], search_scope=search_scope,
            ), progress_trace

        # 3. Evidence Evolution intent ("What changed after I uploaded the new document?")
        if intent == QuestionIntent.EVIDENCE_EVOLUTION:
            latest_evo = (
                db.query(EvidenceEvolutionReport)
                .filter(EvidenceEvolutionReport.case_id == case.id)
                .order_by(EvidenceEvolutionReport.created_at.desc())
                .first()
            )
            if latest_evo is None:
                _emit(AssistantState.UNCERTAIN, "No evidence evolution reports recorded yet.")
                return self._finalize_response(
                    db=db, req_id=req_id, conv=conv, case=case, user=user, question=question,
                    answer=INSUFFICIENT_EVIDENCE_MESSAGE, response_status="insufficient_information",
                    grounding_status="insufficient_information", claims=[], citations=[],
                    grounding=GroundingReport(supported_claims=0, total_claims=0, grounding_score=1.0, insufficient_evidence=True),
                    connections=[], contradictions=[], missing_information=[], suggested_questions=[],
                    assistant_state=AssistantState.UNCERTAIN.value, limitations=[], search_scope=search_scope,
                ), progress_trace

            obs = latest_evo.newly_extracted_observations or {}
            resolved_cnt = len(latest_evo.resolved_workspace_gaps or [])
            rem_cnt = len(latest_evo.remaining_workspace_gaps or [])
            rel_cnt = len(latest_evo.newly_supported_relationships or [])
            inc_cnt = len(latest_evo.newly_detected_inconsistencies or [])
            evo_answer = (
                f"- Latest upload '{latest_evo.trigger_filename}' added {obs.get('entities_added', 0)} entity record(s), "
                f"{obs.get('evidence_items_added', 0)} evidence item(s), and {obs.get('timeline_events_added', 0)} timeline event(s) "
                f"{format_citation_tag(latest_evo.trigger_filename, 1)}\n"
                f"- Evolution update identified {rel_cnt} new candidate relationship(s), {inc_cnt} new potential inconsistency notice(s), "
                f"resolved {resolved_cnt} workspace gap(s), with {rem_cnt} gap(s) remaining "
                f"{format_citation_tag(latest_evo.trigger_filename, 1)}"
            )
            evo_cit = Citation(
                source_id="src_001",
                document_id=latest_evo.trigger_document_id,
                document_version=1,
                filename=latest_evo.trigger_filename,
                page_number=1,
                excerpt=evo_answer,
                passage=evo_answer,
                extraction_method="evolution_report",
                citation_tag=format_citation_tag(latest_evo.trigger_filename, 1),
            )
            _emit(AssistantState.RESPONDING, "Summarizing latest evidence evolution report.")
            return self._finalize_response(
                db=db, req_id=req_id, conv=conv, case=case, user=user, question=question,
                answer=evo_answer, response_status="supported_by_available_records",
                grounding_status="supported_by_record", claims=[], citations=[evo_cit],
                grounding=GroundingReport(supported_claims=2, total_claims=2, grounding_score=1.0, insufficient_evidence=False),
                connections=latest_evo.newly_supported_relationships or [],
                contradictions=latest_evo.newly_detected_inconsistencies or [],
                missing_information=[g.get("description", "") for g in (latest_evo.remaining_workspace_gaps or [])[:3]],
                suggested_questions=[], assistant_state=AssistantState.RESPONDING.value,
                limitations=[], search_scope=search_scope,
            ), progress_trace

        # 4. Check authorized case document inventory
        allowed_doc_ids = get_authorized_document_ids(db, case.id, user)
        visible_subs = filter_records_by_visibility(
            db,
            case_id=case.id,
            user=user,
            records=db.query(InvestigatorSubmission).filter(InvestigatorSubmission.case_id == case.id).all(),
            owner_attr="author_username",
        )
        if not allowed_doc_ids and not visible_subs and not include_other_cases:
            _emit(AssistantState.UNCERTAIN, "No authorized documents are available to examine in this case.")
            limitations.append("No documents matching your authorization scope exist in this case.")
            return self._finalize_response(
                db=db, req_id=req_id, conv=conv, case=case, user=user, question=question,
                answer=INSUFFICIENT_EVIDENCE_MESSAGE, response_status="insufficient_information",
                grounding_status=ClaimVerificationStatus.INSUFFICIENT_INFORMATION.value.lower(),
                claims=[], citations=[],
                grounding=GroundingReport(supported_claims=0, total_claims=0, grounding_score=1.0, insufficient_evidence=True),
                connections=[], contradictions=[], missing_information=["No authorized documents have been shared or uploaded."],
                suggested_questions=["Upload or authorize access to investigation records first."],
                assistant_state=AssistantState.UNCERTAIN.value, limitations=limitations, search_scope=search_scope,
            ), progress_trace

        # 5. Visibility-scoped cache check for standalone (non-followup) queries
        scope_sig = ",".join(sorted(allowed_doc_ids))
        scope_hash = hashlib.sha256(f"{user.role}:{scope_sig}:{len(visible_subs)}".encode("utf-8")).hexdigest()[:16]
        q_hash = self._cache_key(question, include_other_cases, document_classification, scope_hash)
        if intent != QuestionIntent.FOLLOW_UP:
            cached = (
                db.query(CachedChatAnswer)
                .filter(
                    CachedChatAnswer.case_id == case.id,
                    CachedChatAnswer.question_hash == q_hash,
                    CachedChatAnswer.is_valid.is_(True),
                )
                .order_by(CachedChatAnswer.created_at.desc())
                .first()
            )
            if cached is not None and cached.response_payload:
                payload = dict(cached.response_payload)
                _emit(AssistantState(payload.get("assistant_state", "responding")), "Retrieved verified cached case analysis.")
                return ChatResponse(
                    request_id=req_id,
                    message_id=payload.get("message_id", str(uuid.uuid4())),
                    case_id=case.id,
                    conversation_id=conv.id,
                    status=payload.get("status", "supported_by_available_records"),
                    question=question,
                    answer=payload["answer"],
                    grounding_status=payload.get("grounding_status", "supported_by_record"),
                    claims=[AnswerClaimSchema(**c) for c in payload.get("claims", [])],
                    citations=[Citation(**c) for c in payload.get("citations", [])],
                    grounding=GroundingReport(**payload["grounding"]),
                    connections=payload.get("connections", []),
                    contradictions=payload.get("contradictions", []),
                    missing_information=payload.get("missing_information", []),
                    suggested_questions=payload.get("suggested_questions", []),
                    assistant_state=payload.get("assistant_state", "responding"),
                    limitations=payload.get("limitations", []),
                    search_scope=search_scope,
                    created_at=user_msg.created_at,
                ), progress_trace

        # 6. Follow-up resolution
        effective_query = (
            self._rewrite_followup_query(db, conv.id, question)
            if intent == QuestionIntent.FOLLOW_UP
            else question
        )

        # 7. Hybrid Retrieval (ChromaDB + SQLite FTS5 + RRF) filtered by user authorization
        _emit(AssistantState.SEARCHING, "Searching indexed case documents...")
        chunks = self._bounded_retrieve(
            db,
            case_id=case.id,
            search_query=effective_query,
            top_k=top_k,
            include_other_cases=include_other_cases,
            document_classification=document_classification,
            allowed_document_ids=None if include_other_cases else allowed_doc_ids,
        )

        # Include authorized investigator submissions in retrieval & attribution
        if visible_subs:
            q_terms_sub = set(self._query_terms(effective_query))
            sub_hits: List[Dict[str, Any]] = []
            for sub in visible_subs:
                sub_text = (
                    f"Investigator-provided record by {sub.author_username} ({sub.submission_type}, "
                    f"date: {sub.event_date_raw or 'Date not established'}, "
                    f"time: {sub.event_time_raw or 'Time not established'}): "
                    f"{sub.title}. {sub.content}"
                )
                sub_tokens = set(re.findall(r"[a-z0-9]{3,}", sub_text.lower()))
                overlap = len(q_terms_sub & sub_tokens)
                if overlap > 0 or not chunks:
                    sub_hits.append(
                        {
                            "chunk_id": f"sub_chunk_{sub.id}",
                            "case_id": sub.case_id,
                            "document_id": sub.linked_document_id or f"sub:{sub.id}",
                            "submission_id": sub.id,
                            "document_version": 1,
                            "original_filename": f"Investigator Submission - {sub.title}",
                            "document_classification": "investigator_submission",
                            "page_number": 1,
                            "text": sub_text,
                            "extraction_method": "investigator_submission",
                            "score": 0.95 + (overlap * 0.1),
                            "semantic_score": 0.55 if overlap > 0 else 0.2,
                        }
                    )
            if sub_hits:
                sub_hits.sort(key=lambda x: x["score"], reverse=True)
                chunks = (sub_hits[:3] + chunks)[: max(top_k, 6)]

        connections_ctx: List[Dict[str, Any]] = []
        contradictions_ctx: List[Dict[str, Any]] = []
        missing_ctx: List[str] = []

        if intent in {QuestionIntent.RELATIONSHIP_EXPLANATION, QuestionIntent.CASE_OVERVIEW}:
            _emit(AssistantState.CONNECTING_CLUES, "Examining documented evidence relationships...")
            connections_ctx = self.connection_agent.get_connections(db, case.id)[:5]
        if intent in {QuestionIntent.CONTRADICTION_ANALYSIS, QuestionIntent.CASE_OVERVIEW}:
            c_res = self.contradiction_agent.inspect(db, case.id)
            contradictions_ctx = (c_res.conflicting_dates + c_res.potential_statement_contradictions)[:5]
        if intent in {QuestionIntent.MISSING_INFORMATION_ANALYSIS, QuestionIntent.CASE_OVERVIEW}:
            g_res = self.gap_agent.inspect(db, case.id)
            missing_ctx = g_res.unanswered_questions
            suggested_questions = g_res.suggested_review_questions[:3]

        _emit(AssistantState.THINKING, "Evaluating retrieved evidence and verifying claims...")

        if not chunks or not self._has_meaningful_match(effective_query, chunks):
            if intent == QuestionIntent.MISSING_INFORMATION_ANALYSIS and missing_ctx:
                g_res = self.gap_agent.inspect(db, case.id)
                gap_lines = []
                for g in g_res.gaps[:4]:
                    ref = g.supporting_references[0] if g.supporting_references else {}
                    tag = format_citation_tag(ref.get("filename", "workspace"), int(ref.get("page_number", 1)))
                    gap_lines.append(f"- {g.description} {tag}")
                if gap_lines:
                    gap_cits = [
                        Citation(
                            source_id=f"gap_{i}",
                            document_id=str(g.supporting_references[0].get("document_id", "")),
                            document_version=1,
                            filename=str(g.supporting_references[0].get("filename", "workspace")),
                            page_number=int(g.supporting_references[0].get("page_number", 1)),
                            excerpt=g.description,
                            passage=g.description,
                            extraction_method="blind_spot_engine",
                            citation_tag=format_citation_tag(
                                str(g.supporting_references[0].get("filename", "workspace")),
                                int(g.supporting_references[0].get("page_number", 1)),
                            ),
                        )
                        for i, g in enumerate(g_res.gaps[:4], start=1)
                        if g.supporting_references
                    ]
                    _emit(AssistantState.RESPONDING, "Identified documented workspace gaps.")
                    return self._finalize_response(
                        db=db, req_id=req_id, conv=conv, case=case, user=user, question=question,
                        answer="\n".join(gap_lines), response_status="supported_by_available_records",
                        grounding_status="supported_by_record", claims=[], citations=gap_cits,
                        grounding=GroundingReport(supported_claims=len(gap_lines), total_claims=len(gap_lines), grounding_score=1.0, insufficient_evidence=False),
                        connections=connections_ctx, contradictions=contradictions_ctx,
                        missing_information=missing_ctx, suggested_questions=suggested_questions,
                        assistant_state=AssistantState.RESPONDING.value, limitations=limitations, search_scope=search_scope,
                    ), progress_trace

            _emit(AssistantState.UNCERTAIN, "Available case documents are insufficient for this question.")
            return self._finalize_response(
                db=db, req_id=req_id, conv=conv, case=case, user=user, question=question,
                answer=INSUFFICIENT_EVIDENCE_MESSAGE, response_status="insufficient_information",
                grounding_status=ClaimVerificationStatus.INSUFFICIENT_INFORMATION.value.lower(),
                claims=[], citations=[],
                grounding=GroundingReport(supported_claims=0, total_claims=0, grounding_score=1.0, insufficient_evidence=True),
                connections=connections_ctx, contradictions=contradictions_ctx,
                missing_information=missing_ctx, suggested_questions=suggested_questions,
                assistant_state=AssistantState.UNCERTAIN.value, limitations=limitations, search_scope=search_scope,
            ), progress_trace

        # 8. AI Provider Generation + Retrieval-Only Fallback
        citations = build_citations_from_chunks(chunks)
        provider = get_ai_provider()
        health = provider.health_check()
        used_retrieval_only = False
        raw_answer: Optional[str] = None

        if health.provider == "retrieval_only" or not health.available:
            used_retrieval_only = True
            if health.errors:
                limitations.extend(health.errors)
            limitations.append(
                "Generative AI is unavailable; returning strictly grounded source passages in retrieval-only mode."
            )
            raw_answer = self._synthesize_extractive_answer(effective_query, chunks)
        else:
            try:
                user_prompt = build_rag_prompt(effective_query, chunks, case.title)
                ai_resp = provider.generate(SYSTEM_PROMPT_INVESTIGATION_ASSISTANT, user_prompt, temperature=0.0)
                raw_answer = ai_resp.text
            except AIProviderError as exc:
                used_retrieval_only = True
                limitations.append(f"AI provider unavailable ({exc}); switched to retrieval-only passage mode.")
                raw_answer = self._synthesize_extractive_answer(effective_query, chunks)
            except Exception as exc:
                used_retrieval_only = True
                limitations.append(f"AI generation failed ({exc}); switched to retrieval-only passage mode.")
                raw_answer = self._synthesize_extractive_answer(effective_query, chunks)

        # 9. JaneTruthGate Claim Verification + 1 Bounded Retry
        sanitized, grounding_report, claims, grounding_status = self.verifier_agent.verify_answer(
            raw_answer or "",
            chunks,
            citations,
            db=db,
            case_id=case.id,
            include_other_cases=include_other_cases,
        )

        if grounding_report.insufficient_evidence and not used_retrieval_only:
            fallback_raw = self._synthesize_extractive_answer(effective_query, chunks)
            sanitized, grounding_report, claims, grounding_status = self.verifier_agent.verify_answer(
                fallback_raw,
                chunks,
                citations,
                db=db,
                case_id=case.id,
                include_other_cases=include_other_cases,
            )
            if not grounding_report.insufficient_evidence:
                limitations.append("Draft AI response failed claim verification; returned verified source passages.")

        if grounding_report.insufficient_evidence:
            final_citations: List[Citation] = []
            final_state = AssistantState.UNCERTAIN
            state_msg = "Available case documents do not contain sufficient information for this question."
            resp_status = "insufficient_information"
        else:
            final_citations = citations
            final_state = AssistantState.RESPONDING
            state_msg = "Here is what the available records establish."
            resp_status = (
                "retrieval_only_response"
                if used_retrieval_only
                else "conflicting_records"
                if contradictions_ctx
                else "partially_supported"
                if grounding_report.unverified_claims
                else "supported_by_available_records"
            )

        _emit(final_state, state_msg)

        if "entire investigation closed" in question.lower() or "solve this case" in question.lower():
            sanitized = (
                f"{sanitized}\n"
                f"Note: Workspace manual status is '{case.status}'. The Jane Effect cannot independently solve a case or replace authorized investigators."
            )

        response_obj = self._finalize_response(
            db=db, req_id=req_id, conv=conv, case=case, user=user, question=question,
            answer=sanitized, response_status=resp_status, grounding_status=grounding_status,
            claims=claims, citations=final_citations, grounding=grounding_report,
            connections=connections_ctx, contradictions=contradictions_ctx,
            missing_information=missing_ctx, suggested_questions=suggested_questions,
            assistant_state=final_state.value, limitations=limitations, search_scope=search_scope,
        )

        if intent != QuestionIntent.FOLLOW_UP and not grounding_report.insufficient_evidence:
            db.add(
                CachedChatAnswer(
                    case_id=case.id,
                    question_hash=q_hash,
                    response_payload=json.loads(response_obj.model_dump_json()),
                    is_valid=True,
                )
            )
            db.commit()

        return response_obj, progress_trace

    def _finalize_response(
        self,
        *,
        db: Session,
        req_id: str,
        conv: Conversation,
        case: Case,
        user: User,
        question: str,
        answer: str,
        response_status: str,
        grounding_status: str,
        claims: List[AnswerClaimSchema],
        citations: List[Citation],
        grounding: GroundingReport,
        connections: List[Dict[str, Any]],
        contradictions: List[Dict[str, Any]],
        missing_information: List[str],
        suggested_questions: List[str],
        assistant_state: str,
        limitations: List[str],
        search_scope: str,
    ) -> ChatResponse:
        assistant_msg = ChatMessage(
            conversation_id=conv.id,
            case_id=case.id,
            user_id=user.id,
            role="assistant",
            content=answer,
            grounding_status=grounding_status,
            assistant_state=assistant_state,
            citations=[c.model_dump() for c in citations],
            grounding_report=grounding.model_dump(),
            metadata_json={"request_id": req_id, "limitations": limitations, "response_status": response_status},
            search_scope=search_scope,
        )
        db.add(assistant_msg)
        db.flush()

        for cl in claims:
            db.add(
                AnswerClaim(
                    message_id=assistant_msg.id,
                    case_id=case.id,
                    claim_text=cl.text,
                    classification=cl.classification,
                    verification_status=cl.verification_status,
                    source_ids=cl.source_ids,
                )
            )
        for cit in citations:
            if not cit.document_id or cit.document_id.startswith("sub:"):
                continue
            db.add(
                CitationRecord(
                    message_id=assistant_msg.id,
                    case_id=case.id,
                    source_id=cit.source_id or cit.document_id,
                    document_id=cit.document_id,
                    document_version=cit.document_version,
                    filename=cit.filename,
                    page_number=cit.page_number,
                    chunk_id=cit.chunk_id,
                    passage=cit.passage or cit.excerpt,
                    extraction_method=cit.extraction_method,
                )
            )
        db.commit()
        db.refresh(assistant_msg)

        record_audit_log(
            db,
            action="CHAT_QUERY",
            resource_type="chat_message",
            resource_id=assistant_msg.id,
            case_id=case.id,
            user=user,
            request_id=req_id,
            details={
                "conversation_id": conv.id,
                "search_scope": search_scope,
                "citations_count": len(citations),
                "claims_count": len(claims),
                "grounding_score": grounding.grounding_score,
                "insufficient_evidence": grounding.insufficient_evidence,
            },
        )

        return ChatResponse(
            request_id=req_id,
            message_id=assistant_msg.id,
            case_id=case.id,
            conversation_id=conv.id,
            status=response_status,
            question=question,
            answer=answer,
            grounding_status=grounding_status,
            claims=claims,
            citations=citations,
            grounding=grounding,
            connections=connections,
            contradictions=contradictions,
            missing_information=missing_information,
            suggested_questions=suggested_questions,
            assistant_state=assistant_state,
            limitations=limitations,
            search_scope=search_scope,
            created_at=assistant_msg.created_at,
        )


JaneIntelligenceOrchestrator = JaneCore


async def stream_orchestrator_events(
    response: ChatResponse,
    progress_trace: List[Dict[str, Any]],
) -> AsyncIterator[str]:
    """Emit structured SSE events: state, progress, retrieval_complete, verification_complete, final_response."""
    try:
        for item in progress_trace:
            yield f"event: state\ndata: {json.dumps(item)}\n\n"
            yield f"event: progress\ndata: {json.dumps(item)}\n\n"

        yield (
            "event: retrieval_complete\ndata: "
            + json.dumps({"citations_count": len(response.citations), "case_id": response.case_id})
            + "\n\n"
        )
        yield (
            "event: verification_complete\ndata: "
            + json.dumps(
                {
                    "grounding_status": response.grounding_status,
                    "claims_count": len(response.claims),
                    "grounding": response.grounding.model_dump(),
                }
            )
            + "\n\n"
        )
        yield f"event: final_response\ndata: {response.model_dump_json()}\n\n"
    except Exception as exc:
        yield f"event: error\ndata: {json.dumps({'error': str(exc)})}\n\n"
