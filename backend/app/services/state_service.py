"""Patrick Jane Visual State Engine — operational UI state tracking.

This module tracks operational assistant states independently from case status
and evidence analysis. It never infers emotions from case information.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, Optional

from sqlalchemy.orm import Session

from app.database.models import AssistantStateRecord
from app.database.schemas import AssistantState

DEFAULT_STATE_MESSAGES: Dict[AssistantState, str] = {
    AssistantState.IDLE: "Awaiting investigator instructions.",
    AssistantState.LISTENING: "Receiving investigator query...",
    AssistantState.THINKING: "Evaluating the question against case records...",
    AssistantState.READING: "Reading the uploaded investigation documents...",
    AssistantState.OBSERVING: "Inspecting document pages and OCR output...",
    AssistantState.ANALYZING: "Extracting documented evidence...",
    AssistantState.SEARCHING: "Searching indexed case documents...",
    AssistantState.CONNECTING_CLUES: "Checking documented evidence relationships...",
    AssistantState.QUESTIONING: "Checking for missing information or open questions...",
    AssistantState.UNCERTAIN: "Available case documents are insufficient or ambiguous.",
    AssistantState.RESPONDING: "Here is what the available records establish.",
    AssistantState.ERROR: "An operational error occurred while processing the request.",
    AssistantState.CASE_SOLVED: "The investigator has marked this case as solved.",
    AssistantState.CASE_CLOSED: "The investigator has marked this case as closed.",
}


def set_assistant_state(
    db: Session,
    case_id: str,
    state: AssistantState,
    message: Optional[str] = None,
    conversation_id: Optional[str] = None,
    request_id: Optional[str] = None,
) -> AssistantStateRecord:
    resolved_message = message or DEFAULT_STATE_MESSAGES[state]
    record = db.query(AssistantStateRecord).filter(AssistantStateRecord.case_id == case_id).first()
    now = datetime.now(timezone.utc)
    if record is None:
        record = AssistantStateRecord(
            case_id=case_id,
            conversation_id=conversation_id,
            request_id=request_id,
            state=state.value,
            message=resolved_message,
            updated_at=now,
        )
        db.add(record)
    else:
        record.state = state.value
        record.message = resolved_message
        if conversation_id is not None:
            record.conversation_id = conversation_id
        if request_id is not None:
            record.request_id = request_id
        record.updated_at = now
    db.commit()
    db.refresh(record)
    return record


def get_assistant_state(db: Session, case_id: str) -> AssistantStateRecord:
    record = db.query(AssistantStateRecord).filter(AssistantStateRecord.case_id == case_id).first()
    if record is None:
        return set_assistant_state(db, case_id, AssistantState.IDLE)
    return record
