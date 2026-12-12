"""Case-aware RAG chatbot service delegating to JaneIntelligenceOrchestrator."""

from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import Session

from app.database.models import Case, User
from app.database.schemas import ChatResponse
from app.services.orchestrator import (
    JaneIntelligenceOrchestrator,
    stream_orchestrator_events,
)

_orchestrator = JaneIntelligenceOrchestrator()


def answer_case_question(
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
) -> ChatResponse:
    response, _trace = _orchestrator.run_query(
        db,
        case=case,
        question=question,
        user=user,
        conversation_id=conversation_id,
        include_other_cases=include_other_cases,
        document_classification=document_classification,
        top_k=top_k,
        request_id=request_id,
    )
    return response


def answer_case_question_with_trace(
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
):
    return _orchestrator.run_query(
        db,
        case=case,
        question=question,
        user=user,
        conversation_id=conversation_id,
        include_other_cases=include_other_cases,
        document_classification=document_classification,
        top_k=top_k,
        request_id=request_id,
    )


stream_chat_response = stream_orchestrator_events
