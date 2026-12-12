export type UserRole = "admin" | "investigator" | "analyst" | "viewer";

export type VisibilityClassification =
  | "public"
  | "shared_with_viewers"
  | "shared_with_analysts"
  | "investigator_only"
  | "restricted";

export type ApprovalStatus = "pending" | "approved" | "rejected";

export type CaseStatus =
  | "CREATED"
  | "DOCUMENTS_UPLOADED"
  | "PROCESSING"
  | "UNDER_REVIEW"
  | "INVESTIGATION_ONGOING"
  | "SOLVED_CONFIRMED_BY_INVESTIGATOR"
  | "CLOSED_BY_INVESTIGATOR";

export type AssistantState =
  | "idle"
  | "listening"
  | "thinking"
  | "reading"
  | "observing"
  | "analyzing"
  | "searching"
  | "connecting_clues"
  | "questioning"
  | "uncertain"
  | "responding"
  | "error"
  | "case_solved"
  | "case_closed";

export type DocumentClassification =
  | "court_judgment"
  | "court_order"
  | "fir"
  | "chargesheet"
  | "witness_statement"
  | "medical_report"
  | "forensic_report"
  | "investigation_report"
  | "news_article"
  | "supporting_document"
  | "unknown_document";

export interface UserResponse {
  id: string;
  username: string;
  email: string | null;
  full_name: string;
  role: UserRole;
  requested_role?: string | null;
  approval_status?: ApprovalStatus;
  approved_by?: string | null;
  approved_at?: string | null;
  is_active: boolean;
  created_at: string;
}

export interface AdminSettingsResponse {
  max_investigators: number;
  active_investigators: number;
}

export interface AdminInvitationResponse {
  id: string;
  invitation_token?: string | null;
  email: string;
  full_name: string;
  role: UserRole;
  case_id: string | null;
  created_by: string;
  expires_at: string;
  used_at: string | null;
  used_by: string | null;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string | null;
  token_type: string;
  expires_in_minutes: number;
  user: UserResponse;
}

export interface AIStatusResponse {
  active_provider: string;
  model_name: string;
  available: boolean;
  execution_mode: "local" | "cloud" | "retrieval_only";
  cloud_processing_allowed: boolean;
  capabilities: Record<string, unknown>;
  configuration_errors: string[];
}

export interface SystemReadinessResponse {
  status: "ready" | "degraded" | "unavailable";
  passed_checks: number;
  total_checks: number;
  database: string;
  vector_store: Record<string, unknown>;
  checks: Record<string, Record<string, unknown>>;
  warnings: string[];
  errors: string[];
}

export interface CaseResponse {
  id: string;
  title: string;
  description: string;
  country: string;
  state: string;
  district: string;
  incident_date: string | null;
  status: CaseStatus;
  is_public?: boolean;
  public_summary?: string | null;
  max_investigators?: number;
  created_by: string | null;
  created_at: string;
  updated_at: string;
  status_updated_by: string | null;
  status_updated_at: string | null;
  status_reason: string | null;
  document_count: number;
  evidence_count: number;
  entity_count: number;
  timeline_event_count: number;
  connection_count: number;
}

export interface PublicCaseSummaryResponse {
  id: string;
  case_number: string;
  title: string;
  approved_description: string;
  country: string;
  state: string;
  district: string;
  status: CaseStatus;
  created_at: string;
  updated_at: string;
  authorized_document_count: number;
  available_reports_count: number;
  requires_authentication: boolean;
  is_member: boolean;
}

export interface DocumentResponse {
  id: string;
  case_id: string;
  original_filename: string;
  content_type: string;
  file_size_bytes: number;
  sha256_hash: string;
  page_count: number;
  classification: string;
  classification_verified: boolean;
  source_url: string | null;
  provenance: string;
  current_version: number;
  visibility?: VisibilityClassification;
  redacted_file_path?: string | null;
  processing_status: string;
  processing_error: string | null;
  failed_pages: Array<{ page_number: number; reason: string }>;
  ocr_pages: number[];
  doc_metadata: Record<string, unknown>;
  uploaded_by: string | null;
  uploaded_at: string;
  processed_at: string | null;
  job_id: string | null;
  duplicate_of_document_id: string | null;
}

export interface DocumentPageResponse {
  id: string;
  document_id: string;
  case_id: string;
  page_number: number;
  printed_page_label: string | null;
  extracted_text: string;
  extraction_method: string;
  ocr_confidence: number | null;
  char_count: number;
  ocr_applied: boolean;
  extraction_status: string;
  error_message: string | null;
}

export interface IngestionJobResponse {
  id: string;
  case_id: string;
  document_id: string;
  status: string;
  progress_pct: number;
  current_stage: string;
  error_message: string | null;
  retry_count: number;
  cancel_requested: boolean;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface EntityResponse {
  id: string;
  case_id: string;
  document_id: string;
  page_number: number;
  category: string;
  subcategory: string;
  name: string;
  epistemic_status: string;
  is_ambiguous: boolean;
  ambiguity_note: string | null;
  source_passage: string;
  review_status: string;
  visibility?: VisibilityClassification;
  attributes: Record<string, unknown>;
  created_at: string;
}

export interface EvidenceItemResponse {
  id: string;
  case_id: string;
  document_id: string;
  page_number: number;
  category: string;
  title: string;
  description: string;
  recovery_location: string | null;
  handling_info: string | null;
  is_reference_only: boolean;
  epistemic_status: string;
  source_passage: string;
  is_complete: boolean;
  completeness_note: string | null;
  review_status: string;
  visibility?: VisibilityClassification;
  created_at: string;
}

export interface TimelineEventResponse {
  id: string;
  case_id: string;
  document_id: string;
  page_number: number;
  event_type: string;
  event_category?: string;
  description: string;
  event_date_raw: string | null;
  event_time_raw?: string | null;
  event_date_normalized: string | null;
  date_precision: string;
  related_people: string[];
  related_evidence: string[];
  epistemic_status: string;
  has_date_discrepancy: boolean;
  discrepancy_note: string | null;
  visibility?: VisibilityClassification;
  created_at: string;
}

export interface EvidenceConnectionResponse {
  id: string;
  case_id: string;
  source_evidence_id: string | null;
  target_evidence_id: string | null;
  source_node_id: string | null;
  source_node_type: string;
  target_node_id: string | null;
  target_node_type: string;
  relationship_type: string;
  description: string;
  supporting_document_id: string;
  supporting_page_number: number;
  supporting_passage: string;
  classification: string;
  verification_status: "PENDING_REVIEW" | "VERIFIED" | "REJECTED";
  suggested_by_ai: boolean;
  verified_by: string | null;
  verified_at: string | null;
  verification_note: string | null;
  created_at: string;
}

export interface GraphNode {
  id: string;
  label: string;
  node_type: string;
  category: string;
  document_id: string | null;
  page_number: number | null;
  epistemic_status: string | null;
  recovery_location: string | null;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  relationship_type: string;
  description: string;
  classification: string;
  verification_status: string;
  suggested_by_ai: boolean;
  supporting_document_id: string;
  supporting_page_number: number;
  supporting_passage: string;
}

export interface EvidenceGraphResponse {
  case_id: string;
  node_count: number;
  edge_count: number;
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface GraphPathResponse {
  case_id: string;
  found: boolean;
  contains_unverified_edge: boolean;
  node_path: GraphNode[];
  edges: GraphEdge[];
  message: string;
}

export interface AnswerClaimSchema {
  claim_id: string;
  text: string;
  classification: string;
  verification_status: string;
  source_ids: string[];
}

export interface Citation {
  source_id: string;
  document_id: string;
  document_version: number;
  filename: string;
  page_number: number;
  chunk_id: string | null;
  excerpt: string;
  passage: string;
  extraction_method: string;
  citation_tag: string;
}

export interface GroundingReport {
  supported_claims: number;
  total_claims: number;
  grounding_score: number;
  unverified_claims: string[];
  insufficient_evidence: boolean;
}

export interface ChatResponse {
  request_id: string;
  message_id: string;
  case_id: string;
  conversation_id: string;
  status: string;
  question: string;
  answer: string;
  grounding_status: string;
  claims: AnswerClaimSchema[];
  citations: Citation[];
  grounding: GroundingReport;
  connections: Array<Record<string, unknown>>;
  contradictions: Array<Record<string, unknown>>;
  missing_information: string[];
  suggested_questions: string[];
  assistant_state: AssistantState;
  limitations: string[];
  search_scope: string;
  created_at: string;
}

export interface ConversationResponse {
  id: string;
  case_id: string;
  user_id: string | null;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ChatHistoryItem {
  id: string;
  conversation_id: string | null;
  case_id: string;
  role: "user" | "assistant";
  content: string;
  grounding_status: string;
  assistant_state: string;
  citations: Citation[];
  grounding_report: Record<string, unknown>;
  search_scope: string;
  created_at: string;
}

export interface GapItemSchema {
  gap_id: string;
  gap_type: string;
  gap_category?: "documented_gap" | "potential_gap";
  description: string;
  supporting_references: Array<{ document_id?: string; filename?: string; page_number?: number }>;
  reason_for_detection: string;
  suggested_review_action: string;
  review_status: string;
  visibility?: VisibilityClassification;
  updated_at: string | null;
}

export interface MissingInformationResponse {
  case_id: string;
  gaps: GapItemSchema[];
  referenced_unavailable_documents: Array<Record<string, unknown>>;
  incomplete_evidence_items: Array<Record<string, unknown>>;
  unverified_relationships: Array<Record<string, unknown>>;
  missing_source_references: Array<Record<string, unknown>>;
  unanswered_questions: string[];
  suggested_review_questions: string[];
  failed_or_empty_pages: Array<Record<string, unknown>>;
}

export interface ContradictionsResponse {
  case_id: string;
  conflicting_dates: Array<Record<string, unknown>>;
  potential_statement_contradictions: Array<Record<string, unknown>>;
  perspective_differences: Array<Record<string, unknown>>;
  disclaimer: string;
}

export interface EvidenceEvolutionResponse {
  id: string;
  case_id: string;
  trigger_document_id: string;
  trigger_filename: string;
  newly_available_documents: Array<Record<string, unknown>>;
  newly_extracted_observations: Record<string, number>;
  newly_supported_relationships: Array<Record<string, unknown>>;
  newly_detected_inconsistencies: Array<Record<string, unknown>>;
  resolved_workspace_gaps: Array<Record<string, unknown>>;
  remaining_workspace_gaps: Array<Record<string, unknown>>;
  processing_warnings: Array<Record<string, unknown>>;
  supporting_sources: Array<Record<string, unknown>>;
  created_at: string;
}

export interface InvestigationSummaryResponse {
  case_id: string;
  case_title: string;
  case_status: CaseStatus;
  documents_processed: number;
  total_pages: number;
  ocr_pages: number;
  entities_by_category: Record<string, number>;
  evidence_by_category: Record<string, number>;
  timeline_events: number;
  connections_total: number;
  connections_verified: number;
  connections_pending_review: number;
  missing_information_count: number;
  contradiction_count: number;
  disclaimer: string;
}

export interface AssistantStateResponse {
  case_id: string;
  conversation_id: string | null;
  request_id: string | null;
  state: AssistantState;
  message: string;
  updated_at: string | null;
}

export interface InvestigatorNoteResponse {
  id: string;
  case_id: string;
  author_username: string;
  title: string;
  content: string;
  note_origin: string;
  linked_document_id: string | null;
  linked_evidence_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface SearchHit {
  chunk_id: string;
  document_id: string;
  original_filename: string;
  document_classification: string;
  page_number: number;
  extraction_method: string;
  text: string;
  score: number;
  semantic_score: number;
  keyword_score: number;
}

export interface SearchResponse {
  case_id: string;
  query: string;
  total_hits: number;
  hits: SearchHit[];
}

export interface ArchitectureEngineSpec {
  id: string;
  name: string;
  purpose: string;
  inputs: string[];
  processing_methodology: string;
  outputs: string[];
  connections: string;
  verification_mechanism: string;
  practical_example: string;
  limitations: string;
}

export interface ArchitectureResponse {
  application: string;
  flow: Array<{ id: string; label: string; stage: number }>;
  engines: ArchitectureEngineSpec[];
}

export interface ReportDocumentItem {
  document_id: string;
  case_id: string;
  original_filename: string;
  title: string;
  classification: string;
  upload_date: string;
  uploaded_by: string | null;
  page_count: number;
  processing_status: string;
  document_version: number;
  visibility: VisibilityClassification;
  serves_redacted: boolean;
  download_endpoint: string;
}

export interface InvestigatorSubmissionResponse {
  id: string;
  case_id: string;
  author_username: string;
  submission_type: "observation" | "situation" | "statement" | "clarification";
  title: string;
  content: string;
  event_date_raw: string | null;
  event_time_raw: string | null;
  source_reference: string | null;
  linked_document_id: string | null;
  epistemic_status: string;
  verification_status: string;
  visibility: VisibilityClassification;
  analysis_result: {
    classification?: string;
    comparisons?: Array<Record<string, unknown>>;
    follow_up_questions?: string[];
  };
  created_at: string;
  updated_at: string;
}
