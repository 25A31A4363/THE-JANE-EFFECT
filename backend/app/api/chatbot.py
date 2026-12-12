"""Case-aware RAG chatbot, SSE streaming, conversations, and operational visual state endpoints."""

from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_case_or_404
from app.database.connection import get_db
from app.database.models import ChatMessage, Conversation, User
from app.database.schemas import (
    AssistantState,
    AssistantStateResponse,
    ChatHistoryItem,
    ChatRequest,
    ChatResponse,
    ConversationResponse,
    UserRole,
)
from app.services.auth_service import get_current_user, require_roles
from app.services.chatbot_service import (
    answer_case_question,
    answer_case_question_with_trace,
    stream_chat_response,
)
from app.services.state_service import get_assistant_state

router = APIRouter(tags=["Investigation Chatbot"])


@router.post("/api/cases/{case_id}/chat", response_model=ChatResponse)
def chat_with_case(
    case_id: str,
    payload: ChatRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    case = get_case_or_404(
        db,
        case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value, UserRole.ANALYST.value, UserRole.ADMIN.value],
    )
    req_id = getattr(request.state, "request_id", None)
    if payload.stream:
        response, trace = answer_case_question_with_trace(
            db,
            case=case,
            question=payload.question,
            user=current_user,
            conversation_id=payload.conversation_id,
            include_other_cases=payload.include_other_cases,
            document_classification=payload.document_classification,
            top_k=payload.top_k,
            request_id=req_id,
        )
        return StreamingResponse(
            stream_chat_response(response, trace),
            media_type="text/event-stream",
        )

    return answer_case_question(
        db,
        case=case,
        question=payload.question,
        user=current_user,
        conversation_id=payload.conversation_id,
        include_other_cases=payload.include_other_cases,
        document_classification=payload.document_classification,
        top_k=payload.top_k,
        request_id=req_id,
    )


@router.post("/api/cases/{case_id}/chat/stream")
def chat_with_case_stream(
    case_id: str,
    payload: ChatRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    case = get_case_or_404(
        db,
        case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value, UserRole.ANALYST.value, UserRole.ADMIN.value],
    )
    req_id = getattr(request.state, "request_id", None)
    response, trace = answer_case_question_with_trace(
        db,
        case=case,
        question=payload.question,
        user=current_user,
        conversation_id=payload.conversation_id,
        include_other_cases=payload.include_other_cases,
        document_classification=payload.document_classification,
        top_k=payload.top_k,
        request_id=req_id,
    )
    return StreamingResponse(
        stream_chat_response(response, trace),
        media_type="text/event-stream",
    )


@router.get("/api/cases/{case_id}/conversations", response_model=List[ConversationResponse])
def list_case_conversations(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_case_or_404(
        db,
        case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value, UserRole.ANALYST.value, UserRole.ADMIN.value],
    )
    return (
        db.query(Conversation)
        .filter(Conversation.case_id == case_id, Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
        .all()
    )


@router.get("/api/conversations/{conversation_id}/messages", response_model=List[ChatHistoryItem])
def get_conversation_messages(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    get_case_or_404(
        db,
        conv.case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value, UserRole.ANALYST.value, UserRole.ADMIN.value],
    )
    if conv.user_id and conv.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Private investigation conversations are isolated per user.",
        )
    return (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conversation_id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )


@router.get("/api/cases/{case_id}/chat/history", response_model=List[ChatHistoryItem])
def get_chat_history(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_case_or_404(
        db,
        case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value, UserRole.ANALYST.value, UserRole.ADMIN.value],
    )
    return (
        db.query(ChatMessage)
        .filter(ChatMessage.case_id == case_id, ChatMessage.user_id == current_user.id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )


@router.get("/api/cases/{case_id}/assistant-state", response_model=AssistantStateResponse)
def get_case_assistant_state(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_case_or_404(db, case_id, user=current_user)
    record = get_assistant_state(db, case_id)
    return AssistantStateResponse(
        case_id=record.case_id,
        conversation_id=record.conversation_id,
        request_id=record.request_id,
        state=AssistantState(record.state),
        message=record.message,
        updated_at=record.updated_at,
    )
