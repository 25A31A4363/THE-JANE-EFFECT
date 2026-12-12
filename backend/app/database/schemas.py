"""Pydantic v2 schemas and canonical domain enums for The Jane Effect V2.0."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class UserRole(str, Enum):
    ADMIN = "admin"
    INVESTIGATOR = "investigator"
    ANALYST = "analyst"
    VIEWER = "viewer"


class CaseStatus(str, Enum):
    CREATED = "CREATED"
    DOCUMENTS_UPLOADED = "DOCUMENTS_UPLOADED"
    PROCESSING = "PROCESSING"
    UNDER_REVIEW = "UNDER_REVIEW"
    INVESTIGATION_ONGOING = "INVESTIGATION_ONGOING"
    SOLVED_CONFIRMED_BY_INVESTIGATOR = "SOLVED_CONFIRMED_BY_INVESTIGATOR"
    CLOSED_BY_INVESTIGATOR = "CLOSED_BY_INVESTIGATOR"


class DocumentClassification(str, Enum):
    COURT_JUDGMENT = "court_judgment"
    COURT_ORDER = "court_order"
    FIR = "fir"
    CHARGESHEET = "chargesheet"
    WITNESS_STATEMENT = "witness_statement"
    MEDICAL_REPORT = "medical_report"
    FORENSIC_REPORT = "forensic_report"
    INVESTIGATION_REPORT = "investigation_report"
    NEWS_ARTICLE = "news_article"
    SUPPORTING_DOCUMENT = "supporting_document"
    UNKNOWN_DOCUMENT = "unknown_document"


class JobStatus(str, Enum):
    QUEUED = "QUEUED"
    VALIDATING = "VALIDATING"
    EXTRACTING = "EXTRACTING"
    OCR_PROCESSING = "OCR_PROCESSING"
    CHUNKING = "CHUNKING"
    EMBEDDING = "EMBEDDING"
    INDEXING = "INDEXING"
    ANALYZING = "ANALYZING"
    COMPLETED = "COMPLETED"
    COMPLETED_WITH_WARNINGS = "COMPLETED_WITH_WARNINGS"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class EpistemicStatus(str, Enum):
    DIRECTLY_DOCUMENTED_FACT = "directly_documented_fact"
    ALLEGATION = "allegation"
    WITNESS_STATEMENT = "witness_statement"
    INVESTIGATIVE_FINDING = "investigative_finding"
    EXPERT_OPINION = "expert_opinion"
    JUDICIAL_FINDING = "judicial_finding"
    UNVERIFIED_INFORMATION = "unverified_information"


class ClaimVerificationStatus(str, Enum):
    SUPPORTED_BY_RECORD = "SUPPORTED_BY_RECORD"
    ATTRIBUTED_STATEMENT = "ATTRIBUTED_STATEMENT"
    PARTIALLY_SUPPORTED = "PARTIALLY_SUPPORTED"
    CONFLICTING_RECORDS = "CONFLICTING_RECORDS"
    INSUFFICIENT_INFORMATION = "INSUFFICIENT_INFORMATION"
    UNSUPPORTED = "UNSUPPORTED"


class ConnectionClassification(str, Enum):
    EXPLICITLY_DOCUMENTED = "EXPLICITLY_DOCUMENTED"
    COURT_ESTABLISHED = "COURT_ESTABLISHED"
    WITNESS_REPORTED = "WITNESS_REPORTED"
    INVESTIGATOR_REPORTED = "INVESTIGATOR_REPORTED"
    POTENTIAL_CONTRADICTION = "POTENTIAL_CONTRADICTION"
    UNVERIFIED = "UNVERIFIED"


class VerificationStatus(str, Enum):
    PENDING_REVIEW = "PENDING_REVIEW"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"


class VisibilityClassification(str, Enum):
    PUBLIC = "public"
    SHARED_WITH_VIEWERS = "shared_with_viewers"
    SHARED_WITH_ANALYSTS = "shared_with_analysts"
    INVESTIGATOR_ONLY = "investigator_only"
    RESTRICTED = "restricted"


class ApprovalStatus(str, Enum):
    APPROVED = "approved"
    PENDING = "pending"
    REJECTED = "rejected"


class AssistantState(str, Enum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    READING = "reading"
    OBSERVING = "observing"
    ANALYZING = "analyzing"
    SEARCHING = "searching"
    CONNECTING_CLUES = "connecting_clues"
    QUESTIONING = "questioning"
    UNCERTAIN = "uncertain"
    RESPONDING = "responding"
    ERROR = "error"
    CASE_SOLVED = "case_solved"
    CASE_CLOSED = "case_closed"


class GraphNodeType(str, Enum):
    PERSON = "Person"
    ORGANIZATION = "Organization"
    LOCATION = "Location"
    DOCUMENT = "Document"
    EVIDENCE_ITEM = "EvidenceItem"
    EVENT = "Event"
    STATEMENT = "Statement"
    JUDICIAL_FINDING = "JudicialFinding"
    EXPERT_OPINION = "ExpertOpinion"
    DOCUMENT_REFERENCE = "DocumentReference"


class GraphRelationshipType(str, Enum):
    MENTIONED_IN = "MENTIONED_IN"
    DOCUMENTED_BY = "DOCUMENTED_BY"
    REPORTED_BY = "REPORTED_BY"
    EXAMINED_BY = "EXAMINED_BY"
    REFERENCES = "REFERENCES"
    SUPPORTS = "SUPPORTS"
    ASSOCIATED_WITH_EVENT = "ASSOCIATED_WITH_EVENT"
    SUBJECT_OF_STATEMENT = "SUBJECT_OF_STATEMENT"
    POTENTIALLY_CONTRADICTS = "POTENTIALLY_CONTRADICTS"
    VERIFIED_RELATIONSHIP = "VERIFIED_RELATIONSHIP"


# --- Auth ---

class UserRegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=80)
    full_name: str = Field(..., min_length=1, max_length=160)
    email: Optional[str] = Field(default=None, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    role: UserRole = UserRole.INVESTIGATOR
    invitation_token: Optional[str] = Field(default=None, max_length=256)


class UserLoginRequest(BaseModel):
    username: str
    password: str


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    username: str
    email: Optional[str] = None
    full_name: str
    role: UserRole
    requested_role: Optional[str] = None
    approval_status: str = "approved"
    approved_by: Optional[str] = None
    approved_at: Optional[datetime] = None
    is_active: bool
    created_at: datetime


class AdminInvestigatorLimitRequest(BaseModel):
    max_investigators: int = Field(..., ge=1, le=500)


class AdminInvitationCreateRequest(BaseModel):
    email: Optional[str] = Field(default=None, max_length=255)
    full_name: Optional[str] = Field(default=None, max_length=160)
    role: UserRole = UserRole.INVESTIGATOR
    case_id: Optional[str] = None
    expires_in_days: int = Field(default=7, ge=1, le=90)


class AdminInvitationResponse(BaseModel):
    id: str
    invitation_token: Optional[str] = None
    email: Optional[str] = None
    full_name: Optional[str] = None
    role: UserRole
    case_id: Optional[str] = None
    created_by: str
    expires_at: datetime
    used_at: Optional[datetime] = None
    used_by: Optional[str] = None
    created_at: datetime


class AdminRoleUpdateRequest(BaseModel):
    role: UserRole
    is_active: Optional[bool] = None


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: Optional[str] = None
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserResponse


# --- System & AI Status ---

class AIStatusResponse(BaseModel):
    active_provider: str
    model_name: str
    available: bool
    execution_mode: str  # local | cloud | retrieval_only
    cloud_processing_allowed: bool
    capabilities: Dict[str, Any] = Field(default_factory=dict)
    configuration_errors: List[str] = Field(default_factory=list)


# --- Cases & Memberships ---

class CaseCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    description: str = Field(default="", max_length=5000)
    country: str = Field(default="India", max_length=120)
    state: str = Field(default="", max_length=120)
    district: str = Field(default="", max_length=120)
    incident_date: Optional[str] = Field(default=None, max_length=64)
    is_public: bool = False
    public_summary: str = Field(default="", max_length=3000)
    max_investigators: Optional[int] = Field(default=None, ge=1, le=100)


class CaseStatusUpdateRequest(BaseModel):
    status: CaseStatus
    reason: Optional[str] = Field(default=None, max_length=1000)


class CaseMemberAddRequest(BaseModel):
    username: str
    case_role: UserRole = UserRole.ANALYST
    can_view_restricted: bool = False


class PublicCaseSummaryResponse(BaseModel):
    id: str
    case_number: str
    title: str
    approved_description: str
    country: str
    state: str
    district: str
    status: CaseStatus
    created_at: datetime
    updated_at: datetime
    authorized_document_count: int = 0
    available_reports_count: int = 0
    requires_authentication: bool = True
    is_member: bool = False


class CaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    description: str
    country: str
    state: str
    district: str
    incident_date: Optional[str] = None
    status: CaseStatus
    is_public: bool = False
    public_summary: str = ""
    max_investigators: Optional[int] = None
    created_by: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    status_updated_by: Optional[str] = None
    status_updated_at: Optional[datetime] = None
    status_reason: Optional[str] = None
    document_count: int = 0
    evidence_count: int = 0
    entity_count: int = 0
    timeline_event_count: int = 0
    connection_count: int = 0
    assigned_investigators: List[str] = Field(default_factory=list)
    available_reports_count: int = 0


# --- Documents & Jobs ---

class DocumentClassificationUpdateRequest(BaseModel):
    classification: DocumentClassification
    verified: bool = True


class DocumentPageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    document_id: str
    case_id: str
    page_number: int
    printed_page_label: Optional[str] = None
    extracted_text: str
    extraction_method: str
    ocr_confidence: Optional[float] = None
    char_count: int
    ocr_applied: bool
    extraction_status: str
    error_message: Optional[str] = None


class IngestionJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    case_id: str
    document_id: str
    status: str
    progress_pct: int
    current_stage: str
    error_message: Optional[str] = None
    retry_count: int
    cancel_requested: bool
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None


class DocumentStatusResponse(BaseModel):
    document_id: str
    case_id: str
    original_filename: str
    classification: str = "unknown_document"
    processing_status: str
    page_count: int
    ocr_pages: List[int] = Field(default_factory=list)
    failed_pages: List[Dict[str, Any]] = Field(default_factory=list)
    processing_error: Optional[str] = None
    processed_at: Optional[datetime] = None
    job_id: Optional[str] = None


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    case_id: str
    original_filename: str
    content_type: str
    file_size_bytes: int
    sha256_hash: str
    page_count: int
    classification: str = "unknown_document"
    classification_verified: bool = False
    source_url: Optional[str] = None
    provenance: str = "investigator_upload"
    visibility: str = "investigator_only"
    has_redacted_version: bool = False
    current_version: int = 1
    processing_status: str
    processing_error: Optional[str] = None
    failed_pages: List[Dict[str, Any]] = Field(default_factory=list)
    ocr_pages: List[int] = Field(default_factory=list)
    doc_metadata: Dict[str, Any] = Field(default_factory=dict)
    uploaded_by: Optional[str] = None
    uploaded_at: datetime
    processed_at: Optional[datetime] = None
    job_id: Optional[str] = None
    duplicate_of_document_id: Optional[str] = None


# --- Entities, Evidence, Timeline, Notes, Review ---

class EntityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    case_id: str
    document_id: str
    page_number: int
    category: str
    subcategory: str
    name: str
    epistemic_status: str
    is_ambiguous: bool
    ambiguity_note: Optional[str] = None
    source_passage: str
    review_status: str = "PENDING"
    visibility: str = "investigator_only"
    attributes: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class DocumentVisibilityUpdateRequest(BaseModel):
    visibility: VisibilityClassification
    reason: str = Field(..., min_length=2, max_length=500)


class RecordCorrectionRequest(BaseModel):
    category: Optional[str] = None
    subcategory: Optional[str] = None
    epistemic_status: Optional[str] = None
    visibility: Optional[VisibilityClassification] = None
    description: Optional[str] = None
    reason: str = Field(..., min_length=2, max_length=1000)


class EvidenceItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    case_id: str
    document_id: str
    page_number: int
    category: str
    title: str
    description: str
    recovery_location: Optional[str] = None
    handling_info: Optional[str] = None
    is_reference_only: bool = False
    epistemic_status: str
    source_passage: str
    is_complete: bool
    completeness_note: Optional[str] = None
    review_status: str = "PENDING"
    visibility: str = "investigator_only"
    created_at: datetime


class TimelineEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    case_id: str
    document_id: str
    page_number: int
    event_type: str
    event_category: str = "investigation_date"
    description: str
    event_date_raw: Optional[str] = None
    event_time_raw: Optional[str] = None
    event_date_normalized: Optional[str] = None
    date_precision: str
    related_people: List[str] = Field(default_factory=list)
    related_evidence: List[str] = Field(default_factory=list)
    epistemic_status: str
    visibility: str = "investigator_only"
    has_date_discrepancy: bool
    discrepancy_note: Optional[str] = None
    created_at: datetime


class ReviewDecisionRequest(BaseModel):
    decision: VerificationStatus
    note: Optional[str] = Field(default=None, max_length=1000)


class InvestigatorNoteCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    content: str = Field(..., min_length=1, max_length=10000)
    linked_document_id: Optional[str] = None
    linked_evidence_id: Optional[str] = None


class InvestigatorNoteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    case_id: str
    author_username: str
    title: str
    content: str
    note_origin: str
    linked_document_id: Optional[str] = None
    linked_evidence_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class BookmarkCreateRequest(BaseModel):
    target_type: str = Field(..., min_length=2, max_length=48)
    target_id: str = Field(..., min_length=1, max_length=64)
    label: str = Field(..., min_length=1, max_length=255)
    note: Optional[str] = Field(default=None, max_length=1000)


class BookmarkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    case_id: str
    user_id: str
    target_type: str
    target_id: str
    label: str
    note: Optional[str] = None
    created_at: datetime


# --- Connections & Knowledge Graph ---

class EvidenceConnectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    case_id: str
    source_evidence_id: Optional[str] = None
    target_evidence_id: Optional[str] = None
    source_node_id: Optional[str] = None
    source_node_type: str = "EvidenceItem"
    target_node_id: Optional[str] = None
    target_node_type: str = "EvidenceItem"
    relationship_type: str
    description: str
    supporting_document_id: str
    supporting_page_number: int
    supporting_passage: str
    classification: ConnectionClassification
    verification_status: VerificationStatus
    visibility: str = "investigator_only"
    suggested_by_ai: bool
    verified_by: Optional[str] = None
    verified_at: Optional[datetime] = None
    verification_note: Optional[str] = None
    created_at: datetime


class ConnectionVerifyRequest(BaseModel):
    decision: VerificationStatus = Field(..., description="VERIFIED or REJECTED")
    classification: Optional[ConnectionClassification] = None
    note: Optional[str] = Field(default=None, max_length=1000)


class GraphNode(BaseModel):
    id: str
    label: str
    node_type: str = "EvidenceItem"
    category: str
    document_id: Optional[str] = None
    page_number: Optional[int] = None
    epistemic_status: Optional[str] = None
    recovery_location: Optional[str] = None


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    relationship_type: str
    description: str
    classification: str
    verification_status: str
    suggested_by_ai: bool
    supporting_document_id: str
    supporting_page_number: int
    supporting_passage: str


class EvidenceGraphResponse(BaseModel):
    case_id: str
    node_count: int
    edge_count: int
    nodes: List[GraphNode]
    edges: List[GraphEdge]


class GraphPathRequest(BaseModel):
    source_node_id: str
    target_node_id: str
    max_depth: int = Field(default=5, ge=1, le=10)


class GraphPathResponse(BaseModel):
    case_id: str
    found: bool
    contains_unverified_edge: bool
    node_path: List[GraphNode] = Field(default_factory=list)
    edges: List[GraphEdge] = Field(default_factory=list)
    message: str = ""


# --- Search ---

class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    top_k: int = Field(default=8, ge=1, le=30)
    document_classification: Optional[str] = None
    document_id: Optional[str] = None
    include_other_cases: bool = False


class SearchHit(BaseModel):
    chunk_id: str
    document_id: str
    original_filename: str
    document_classification: str = "unknown_document"
    page_number: int
    extraction_method: str
    text: str
    score: float
    semantic_score: float
    keyword_score: float


class SearchResponse(BaseModel):
    case_id: str
    query: str
    total_hits: int
    hits: List[SearchHit]


# --- Structured Chatbot Contract (V2 + V1 backward compatibility) ---

class AnswerClaimSchema(BaseModel):
    claim_id: str
    text: str
    classification: str
    verification_status: str
    source_ids: List[str] = Field(default_factory=list)


class Citation(BaseModel):
    source_id: str = ""
    document_id: str
    document_version: int = 1
    filename: str
    page_number: int
    chunk_id: Optional[str] = None
    excerpt: str
    passage: str = ""
    extraction_method: str = "native_text"
    citation_tag: str


class GroundingReport(BaseModel):
    supported_claims: int
    total_claims: int
    grounding_score: float
    unverified_claims: List[str] = Field(default_factory=list)
    insufficient_evidence: bool = False


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[str] = None
    include_other_cases: bool = False
    document_classification: Optional[str] = None
    top_k: int = Field(default=6, ge=1, le=20)
    stream: bool = False


class ChatResponse(BaseModel):
    request_id: str
    message_id: str
    case_id: str
    conversation_id: str
    status: str = "completed"
    question: str
    answer: str
    grounding_status: str = "supported_by_record"
    claims: List[AnswerClaimSchema] = Field(default_factory=list)
    citations: List[Citation] = Field(default_factory=list)
    grounding: GroundingReport
    connections: List[Dict[str, Any]] = Field(default_factory=list)
    contradictions: List[Dict[str, Any]] = Field(default_factory=list)
    missing_information: List[str] = Field(default_factory=list)
    suggested_questions: List[str] = Field(default_factory=list)
    assistant_state: str
    limitations: List[str] = Field(default_factory=list)
    search_scope: str = "case_only"
    created_at: datetime


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    case_id: str
    user_id: Optional[str] = None
    title: str
    created_at: datetime
    updated_at: datetime


class ChatHistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: Optional[str] = None
    case_id: str
    role: str
    content: str
    grounding_status: str = "supported_by_record"
    assistant_state: str = "responding"
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    grounding_report: Dict[str, Any] = Field(default_factory=dict)
    search_scope: str
    created_at: datetime


# --- Investigation Analysis & Reporting ---

class InvestigatorSubmissionCreateRequest(BaseModel):
    submission_type: str = Field(default="observation", pattern="^(observation|situation|statement|clarification)$")
    title: str = Field(..., min_length=2, max_length=255)
    content: str = Field(..., min_length=5, max_length=15000)
    event_date_raw: Optional[str] = Field(default=None, max_length=64)
    event_time_raw: Optional[str] = Field(default=None, max_length=64)
    source_reference: Optional[str] = Field(default=None, max_length=1000)
    linked_document_id: Optional[str] = None
    visibility: VisibilityClassification = VisibilityClassification.INVESTIGATOR_ONLY


class InvestigatorSubmissionRevisionRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=255)
    content: Optional[str] = Field(default=None, min_length=5, max_length=15000)
    event_date_raw: Optional[str] = Field(default=None, max_length=64)
    event_time_raw: Optional[str] = Field(default=None, max_length=64)
    source_reference: Optional[str] = Field(default=None, max_length=1000)
    visibility: Optional[VisibilityClassification] = None
    reason: str = Field(..., min_length=2, max_length=1000)


class InvestigatorSubmissionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    case_id: str
    author_username: str
    submission_type: str
    title: str
    content: str
    event_date_raw: Optional[str] = None
    event_time_raw: Optional[str] = None
    source_reference: Optional[str] = None
    linked_document_id: Optional[str] = None
    epistemic_status: str
    verification_status: str
    visibility: str
    revision_number: int
    revision_history: List[Dict[str, Any]] = Field(default_factory=list)
    analysis_result: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class GapItemSchema(BaseModel):
    gap_id: str
    gap_type: str
    gap_category: str = "documented_gap"
    description: str
    supporting_references: List[Dict[str, Any]] = Field(default_factory=list)
    reason_for_detection: str
    suggested_review_action: str
    review_status: str
    visibility: str = "investigator_only"
    updated_at: Optional[datetime] = None


class MissingInformationResponse(BaseModel):
    case_id: str
    gaps: List[GapItemSchema] = Field(default_factory=list)
    referenced_unavailable_documents: List[Dict[str, Any]]
    incomplete_evidence_items: List[Dict[str, Any]]
    unverified_relationships: List[Dict[str, Any]]
    missing_source_references: List[Dict[str, Any]]
    unanswered_questions: List[str]
    suggested_review_questions: List[str] = Field(default_factory=list)
    failed_or_empty_pages: List[Dict[str, Any]]


class EvidenceEvolutionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    case_id: str
    trigger_document_id: str
    trigger_filename: str
    newly_available_documents: List[Dict[str, Any]] = Field(default_factory=list)
    newly_extracted_observations: Dict[str, Any] = Field(default_factory=dict)
    newly_supported_relationships: List[Dict[str, Any]] = Field(default_factory=list)
    newly_detected_inconsistencies: List[Dict[str, Any]] = Field(default_factory=list)
    resolved_workspace_gaps: List[Dict[str, Any]] = Field(default_factory=list)
    remaining_workspace_gaps: List[Dict[str, Any]] = Field(default_factory=list)
    processing_warnings: List[Dict[str, Any]] = Field(default_factory=list)
    supporting_sources: List[Dict[str, Any]] = Field(default_factory=list)
    created_at: datetime


class ContradictionsResponse(BaseModel):
    case_id: str
    conflicting_dates: List[Dict[str, Any]]
    potential_statement_contradictions: List[Dict[str, Any]]
    perspective_differences: List[Dict[str, Any]]
    disclaimer: str = (
        "Discrepancies are presented neutrally for investigator review. "
        "The system does not determine witness truthfulness."
    )


class InvestigationSummaryResponse(BaseModel):
    case_id: str
    case_title: str
    case_status: CaseStatus
    documents_processed: int
    total_pages: int
    ocr_pages: int
    entities_by_category: Dict[str, int]
    evidence_by_category: Dict[str, int]
    timeline_events: int
    connections_total: int
    connections_verified: int
    connections_pending_review: int
    missing_information_count: int
    contradiction_count: int
    disclaimer: str = (
        "Summary reflects only documented materials currently indexed in this case. "
        "It does not constitute a legal finding or determination of guilt."
    )


# --- Assistant Visual State ---

class AssistantStateResponse(BaseModel):
    case_id: str
    conversation_id: Optional[str] = None
    request_id: Optional[str] = None
    state: AssistantState
    message: str
    updated_at: Optional[datetime] = None
