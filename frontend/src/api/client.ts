import { z } from "zod";
import type {
  AIStatusResponse,
  AdminInvitationResponse,
  AdminSettingsResponse,
  ArchitectureResponse,
  AssistantStateResponse,
  CaseResponse,
  CaseStatus,
  ChatHistoryItem,
  ChatResponse,
  ContradictionsResponse,
  ConversationResponse,
  DocumentPageResponse,
  DocumentResponse,
  EntityResponse,
  EvidenceConnectionResponse,
  EvidenceEvolutionResponse,
  EvidenceGraphResponse,
  EvidenceItemResponse,
  GraphPathResponse,
  IngestionJobResponse,
  InvestigationSummaryResponse,
  InvestigatorNoteResponse,
  InvestigatorSubmissionResponse,
  MissingInformationResponse,
  PublicCaseSummaryResponse,
  ReportDocumentItem,
  SearchResponse,
  SystemReadinessResponse,
  TimelineEventResponse,
  TokenResponse,
  UserResponse,
  UserRole,
  VisibilityClassification,
} from "../types/api";

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ||
  import.meta.env.VITE_API_URL ||
  (import.meta.env.DEV ? "http://127.0.0.1:8000" : "")
)
  .trim()
  .replace(/\/$/, "");

function assertApiConfigured(): string {
  if (!API_BASE_URL) {
    throw new ApiError(
      0,
      "Production backend URL is not configured. Set VITE_API_BASE_URL (or VITE_API_URL) in Netlify environment variables."
    );
  }
  return API_BASE_URL;
}

const TOKEN_STORAGE_KEY = "jane_effect_session";

interface StoredSession {
  accessToken: string;
  refreshToken: string | null;
}

export class ApiError extends Error {
  status: number;
  detail: string;
  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

const TokenResponseSchema = z.object({
  access_token: z.string(),
  refresh_token: z.string().nullable().optional(),
  token_type: z.string(),
  expires_in_minutes: z.number(),
  user: z.object({
    id: z.string(),
    username: z.string(),
    email: z.string().nullable().optional(),
    full_name: z.string(),
    role: z.string(),
    is_active: z.boolean(),
    created_at: z.string(),
  }),
});

let sessionCache: StoredSession | null = null;
let onUnauthorizedCallback: (() => void) | null = null;

export function setOnUnauthorized(cb: () => void): void {
  onUnauthorizedCallback = cb;
}

export function getStoredSession(): StoredSession | null {
  if (sessionCache) return sessionCache;
  try {
    const raw = window.sessionStorage.getItem(TOKEN_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as StoredSession;
    if (parsed?.accessToken) {
      sessionCache = parsed;
      return parsed;
    }
  } catch {
    // Ignore malformed sessionStorage
  }
  return null;
}

export function saveStoredSession(session: StoredSession | null): void {
  sessionCache = session;
  try {
    if (session) {
      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, JSON.stringify(session));
    } else {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage error
  }
}

let refreshPromise: Promise<string | null> | null = null;

async function attemptTokenRefresh(): Promise<string | null> {
  if (!API_BASE_URL) return null;
  const current = getStoredSession();
  if (!current?.refreshToken) return null;

  if (!refreshPromise) {
    refreshPromise = (async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/api/auth/refresh`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh_token: current.refreshToken }),
        });
        if (!res.ok) {
          saveStoredSession(null);
          return null;
        }
        const data = (await res.json()) as TokenResponse;
        saveStoredSession({
          accessToken: data.access_token,
          refreshToken: data.refresh_token ?? null,
        });
        return data.access_token;
      } catch {
        return null;
      } finally {
        refreshPromise = null;
      }
    })();
  }
  return refreshPromise;
}

async function parseErrorDetail(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body?.detail === "string") return body.detail;
    if (Array.isArray(body?.detail)) {
      return body.detail.map((d: { msg?: string }) => d.msg || JSON.stringify(d)).join("; ");
    }
    return JSON.stringify(body);
  } catch {
    return res.statusText || `HTTP ${res.status}`;
  }
}

async function request<T>(
  path: string,
  options: RequestInit & { skipAuth?: boolean; retryOn401?: boolean } = {}
): Promise<T> {
  const { skipAuth = false, retryOn401 = true, headers: extraHeaders, ...rest } = options;
  const headers = new Headers(extraHeaders || {});
  if (!skipAuth) {
    const sess = getStoredSession();
    if (sess?.accessToken) {
      headers.set("Authorization", `Bearer ${sess.accessToken}`);
    }
  }
  if (rest.body && !(rest.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const baseUrl = assertApiConfigured();
  let res: Response;
  try {
    res = await fetch(`${baseUrl}${path}`, { ...rest, headers });
  } catch {
    throw new ApiError(0, "Backend server is unreachable. Verify it is running at " + baseUrl);
  }

  if (res.status === 401 && !skipAuth && retryOn401) {
    const newToken = await attemptTokenRefresh();
    if (newToken) {
      headers.set("Authorization", `Bearer ${newToken}`);
      res = await fetch(`${baseUrl}${path}`, { ...rest, headers });
    } else {
      saveStoredSession(null);
      onUnauthorizedCallback?.();
    }
  }

  if (!res.ok) {
    throw new ApiError(res.status, await parseErrorDetail(res));
  }

  const contentType = res.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    return (await res.json()) as T;
  }
  return (await res.text()) as unknown as T;
}

export async function fetchAuthenticatedBytes(path: string, signal?: AbortSignal): Promise<Uint8Array> {
  const baseUrl = assertApiConfigured();
  const sess = getStoredSession();
  const headers = new Headers();
  if (sess?.accessToken) {
    headers.set("Authorization", `Bearer ${sess.accessToken}`);
  }
  const res = await fetch(`${baseUrl}${path}`, { headers, signal });
  if (!res.ok) {
    throw new ApiError(res.status, await parseErrorDetail(res));
  }
  const buf = await res.arrayBuffer();
  return new Uint8Array(buf);
}

export interface StreamCallbacks {
  onState?: (payload: { state: string; message?: string }) => void;
  onProgress?: (payload: { state: string; message?: string }) => void;
  onRetrievalComplete?: (payload: { citations_count: number }) => void;
  onVerificationComplete?: (payload: Record<string, unknown>) => void;
  onFinalResponse?: (payload: ChatResponse) => void;
  onError?: (message: string) => void;
}

export async function streamChat(
  caseId: string,
  body: {
    question: string;
    conversation_id?: string | null;
    include_other_cases?: boolean;
    document_classification?: string | null;
    top_k?: number;
  },
  callbacks: StreamCallbacks,
  signal?: AbortSignal
): Promise<ChatResponse | null> {
  const baseUrl = assertApiConfigured();
  const sess = getStoredSession();
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (sess?.accessToken) {
    headers.Authorization = `Bearer ${sess.accessToken}`;
  }

  let res: Response;
  try {
    res = await fetch(`${baseUrl}/api/cases/${caseId}/chat/stream`, {
      method: "POST",
      headers,
      body: JSON.stringify({ ...body, stream: true }),
      signal,
    });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw new ApiError(0, "Network interruption while connecting to Jane Core stream.");
  }

  if (res.status === 401) {
    const newToken = await attemptTokenRefresh();
    if (newToken) {
      headers.Authorization = `Bearer ${newToken}`;
      res = await fetch(`${baseUrl}/api/cases/${caseId}/chat/stream`, {
        method: "POST",
        headers,
        body: JSON.stringify({ ...body, stream: true }),
        signal,
      });
    } else {
      saveStoredSession(null);
      onUnauthorizedCallback?.();
    }
  }

  if (!res.ok || !res.body) {
    throw new ApiError(res.status, await parseErrorDetail(res));
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";
  let finalPayload: ChatResponse | null = null;

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";

    for (const block of blocks) {
      let eventName = "message";
      const dataLines: string[] = [];
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trim());
        }
      }
      if (dataLines.length === 0) continue;
      const rawData = dataLines.join("\n");
      try {
        const parsed = JSON.parse(rawData);
        if (eventName === "state") callbacks.onState?.(parsed);
        else if (eventName === "progress") callbacks.onProgress?.(parsed);
        else if (eventName === "retrieval_complete") callbacks.onRetrievalComplete?.(parsed);
        else if (eventName === "verification_complete") callbacks.onVerificationComplete?.(parsed);
        else if (eventName === "final_response") {
          finalPayload = parsed as ChatResponse;
          callbacks.onFinalResponse?.(finalPayload);
        } else if (eventName === "error") {
          callbacks.onError?.(parsed?.error || "Stream error");
        }
      } catch {
        // Ignore partial chunk parse
      }
    }
  }
  return finalPayload;
}

export const api = {
  // System
  health: () => request<{ status: string; app: string; version: string; llm_provider: string; database_backend: string }>("/api/health", { skipAuth: true }),
  ready: () => request<SystemReadinessResponse>("/api/ready", { skipAuth: true }),
  aiStatus: () => request<AIStatusResponse>("/api/system/ai-status", { skipAuth: true }),
  getArchitecture: () => request<ArchitectureResponse>("/api/system/architecture", { skipAuth: true }),

  // Auth
  async login(username: string, password: string): Promise<TokenResponse> {
    const raw = await request<unknown>("/api/auth/login", {
      method: "POST",
      skipAuth: true,
      body: JSON.stringify({ username, password }),
    });
    const parsed = TokenResponseSchema.parse(raw) as TokenResponse;
    saveStoredSession({ accessToken: parsed.access_token, refreshToken: parsed.refresh_token ?? null });
    return parsed;
  },
  register: (payload: {
    username: string;
    full_name: string;
    email?: string;
    password: string;
    role: Exclude<UserRole, "admin">;
    invitation_token?: string;
  }) =>
    request<UserResponse>("/api/auth/register", {
      method: "POST",
      skipAuth: true,
      body: JSON.stringify(payload),
    }),
  me: () => request<UserResponse>("/api/auth/me"),
  async logout(): Promise<void> {
    const sess = getStoredSession();
    if (sess?.refreshToken) {
      try {
        await request("/api/auth/logout", {
          method: "POST",
          body: JSON.stringify({ refresh_token: sess.refreshToken }),
        });
      } catch {
        // Always clear local session on logout
      }
    }
    saveStoredSession(null);
  },

  // Cases & Discovery
  discoverCases: () => request<PublicCaseSummaryResponse[]>("/api/cases/discover"),
  listCases: () => request<CaseResponse[]>("/api/cases"),
  getCase: (caseId: string) => request<CaseResponse>(`/api/cases/${caseId}`),
  createCase: (payload: { title: string; description: string; country: string; state: string; district: string; incident_date?: string | null }) =>
    request<CaseResponse>("/api/cases", { method: "POST", body: JSON.stringify(payload) }),
  updateCaseStatus: (caseId: string, status: CaseStatus, reason?: string) =>
    request<CaseResponse>(`/api/cases/${caseId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status, reason }),
    }),
  updateCaseVisibility: (caseId: string, payload: { is_public?: boolean; public_summary?: string; max_investigators?: number }) =>
    request<CaseResponse>(`/api/cases/${caseId}/visibility`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  addCaseMember: (caseId: string, payload: { username: string; case_role: UserRole; can_view_restricted?: boolean }) =>
    request<Record<string, unknown>>(`/api/cases/${caseId}/members`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Documents & Jobs
  listDocuments: (caseId: string) => request<DocumentResponse[]>(`/api/cases/${caseId}/documents`),
  uploadDocuments: (caseId: string, files: File[], provenance = "investigator_upload", sourceUrl?: string) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    fd.append("provenance", provenance);
    if (sourceUrl) fd.append("source_url", sourceUrl);
    return request<DocumentResponse[]>(`/api/cases/${caseId}/documents`, {
      method: "POST",
      body: fd,
    });
  },
  getDocumentStatus: (docId: string) => request<Record<string, unknown>>(`/api/documents/${docId}/status`),
  getDocumentPage: (docId: string, pageNumber: number) =>
    request<DocumentPageResponse>(`/api/documents/${docId}/pages/${pageNumber}`),
  updateDocumentClassification: (docId: string, classification: string, verified = true) =>
    request<DocumentResponse>(`/api/documents/${docId}/classification`, {
      method: "PATCH",
      body: JSON.stringify({ classification, verified }),
    }),
  updateDocumentVisibility: (docId: string, visibility: VisibilityClassification, reason?: string) =>
    request<DocumentResponse>(`/api/documents/${docId}/visibility`, {
      method: "PATCH",
      body: JSON.stringify({ visibility, reason }),
    }),
  uploadRedactedDocument: (docId: string, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<DocumentResponse>(`/api/documents/${docId}/redacted`, {
      method: "POST",
      body: fd,
    });
  },
  deleteDocument: (docId: string) => request<{ status: string }>(`/api/documents/${docId}`, { method: "DELETE" }),
  getJob: (jobId: string) => request<IngestionJobResponse>(`/api/jobs/${jobId}`),
  retryJob: (jobId: string) => request<IngestionJobResponse>(`/api/jobs/${jobId}/retry`, { method: "POST" }),
  cancelJob: (jobId: string) => request<IngestionJobResponse>(`/api/jobs/${jobId}/cancel`, { method: "POST" }),

  // Search
  hybridSearch: (caseId: string, query: string, documentClassification?: string) =>
    request<SearchResponse>(`/api/cases/${caseId}/search`, {
      method: "POST",
      body: JSON.stringify({ query, top_k: 12, document_classification: documentClassification || null }),
    }),

  // Chat & Assistant State
  listConversations: (caseId: string) => request<ConversationResponse[]>(`/api/cases/${caseId}/conversations`),
  getConversationMessages: (conversationId: string) =>
    request<ChatHistoryItem[]>(`/api/conversations/${conversationId}/messages`),
  getChatHistory: (caseId: string) => request<ChatHistoryItem[]>(`/api/cases/${caseId}/chat/history`),
  getAssistantState: (caseId: string) => request<AssistantStateResponse>(`/api/cases/${caseId}/assistant-state`),

  // Intelligence Engines
  listEvidence: (caseId: string, category?: string) =>
    request<EvidenceItemResponse[]>(`/api/cases/${caseId}/evidence${category ? `?category=${encodeURIComponent(category)}` : ""}`),
  reviewEvidence: (evidenceId: string, decision: "VERIFIED" | "REJECTED", note?: string) =>
    request<EvidenceItemResponse>(`/api/evidence/${evidenceId}/review`, {
      method: "POST",
      body: JSON.stringify({ decision, note }),
    }),
  correctEvidence: (
    evidenceId: string,
    payload: { category?: string; epistemic_status?: string; visibility?: VisibilityClassification; description?: string; reason: string }
  ) =>
    request<EvidenceItemResponse>(`/api/evidence/${evidenceId}/correct`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  listEntities: (caseId: string, category?: string) =>
    request<EntityResponse[]>(`/api/cases/${caseId}/entities${category ? `?category=${encodeURIComponent(category)}` : ""}`),
  correctEntity: (
    entityId: string,
    payload: { category?: string; subcategory?: string; epistemic_status?: string; visibility?: VisibilityClassification; reason: string }
  ) =>
    request<EntityResponse>(`/api/entities/${entityId}/correct`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  getTimeline: (caseId: string) => request<TimelineEventResponse[]>(`/api/cases/${caseId}/timeline`),
  listConnections: (caseId: string) => request<EvidenceConnectionResponse[]>(`/api/cases/${caseId}/connections`),
  explainConnection: (caseId: string, connectionId: string) =>
    request<Record<string, unknown>>(`/api/cases/${caseId}/connections/${connectionId}/explain`),
  verifyConnection: (caseId: string, connectionId: string, decision: "VERIFIED" | "REJECTED", note?: string) =>
    request<EvidenceConnectionResponse>(`/api/cases/${caseId}/connections/${connectionId}/verify`, {
      method: "POST",
      body: JSON.stringify({ decision, note }),
    }),
  getGraph: (caseId: string) => request<EvidenceGraphResponse>(`/api/cases/${caseId}/graph`),
  findGraphPath: (caseId: string, sourceNodeId: string, targetNodeId: string) =>
    request<GraphPathResponse>(`/api/cases/${caseId}/graph/path`, {
      method: "POST",
      body: JSON.stringify({ source_node_id: sourceNodeId, target_node_id: targetNodeId, max_depth: 5 }),
    }),
  getContradictions: (caseId: string) => request<ContradictionsResponse>(`/api/cases/${caseId}/contradictions`),
  reviewContradiction: (id: string, decision: "VERIFIED" | "REJECTED", note?: string) =>
    request<{ id: string; review_status: string }>(`/api/contradictions/${id}/review`, {
      method: "POST",
      body: JSON.stringify({ decision, note }),
    }),
  getMissingInfo: (caseId: string) => request<MissingInformationResponse>(`/api/cases/${caseId}/missing-information`),
  getEvolution: (caseId: string) => request<EvidenceEvolutionResponse[]>(`/api/cases/${caseId}/evolution`),
  getSummary: (caseId: string) => request<InvestigationSummaryResponse>(`/api/cases/${caseId}/summary`),
  runAnalysis: (caseId: string) => request<Record<string, unknown>>(`/api/cases/${caseId}/analysis`, { method: "POST" }),
  getReport: (caseId: string) => request<Record<string, unknown>>(`/api/cases/${caseId}/report`),
  listReports: (caseId: string, classification?: string) =>
    request<ReportDocumentItem[]>(
      `/api/cases/${caseId}/reports${classification ? `?classification=${encodeURIComponent(classification)}` : ""}`
    ),
  listSubmissions: (caseId: string) => request<InvestigatorSubmissionResponse[]>(`/api/cases/${caseId}/submissions`),
  createSubmission: (
    caseId: string,
    payload: {
      submission_type: "observation" | "situation" | "statement" | "clarification";
      title: string;
      content: string;
      event_date_raw?: string;
      event_time_raw?: string;
      source_reference?: string;
      linked_document_id?: string;
      visibility: VisibilityClassification;
    }
  ) =>
    request<InvestigatorSubmissionResponse>(`/api/cases/${caseId}/submissions`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  reviseSubmission: (
    submissionId: string,
    payload: {
      title?: string;
      content?: string;
      event_date_raw?: string;
      event_time_raw?: string;
      verification_status?: string;
      visibility?: VisibilityClassification;
      reason: string;
    }
  ) =>
    request<InvestigatorSubmissionResponse>(`/api/submissions/${submissionId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  getAuditLogs: (caseId: string) => request<Array<Record<string, unknown>>>(`/api/cases/${caseId}/audit`),

  // Administration & Role Capacity
  adminListUsers: () => request<UserResponse[]>("/api/admin/users"),
  adminApproveUser: (userId: string) => request<UserResponse>(`/api/admin/users/${userId}/approve`, { method: "POST" }),
  adminRejectUser: (userId: string) => request<UserResponse>(`/api/admin/users/${userId}/reject`, { method: "POST" }),
  adminRevokeUser: (userId: string) => request<UserResponse>(`/api/admin/users/${userId}/revoke`, { method: "POST" }),
  adminUpdateUserRole: (userId: string, role: UserRole, is_active?: boolean) =>
    request<UserResponse>(`/api/admin/users/${userId}/role`, {
      method: "PATCH",
      body: JSON.stringify({ role, is_active }),
    }),
  adminGetSettings: () => request<AdminSettingsResponse>("/api/admin/settings"),
  adminUpdateInvestigatorLimit: (maxInvestigators: number) =>
    request<AdminSettingsResponse>("/api/admin/settings/investigator-limit", {
      method: "PATCH",
      body: JSON.stringify({ max_investigators: maxInvestigators }),
    }),
  adminCreateInvitation: (payload: { email: string; full_name: string; role: Exclude<UserRole, "admin">; case_id?: string | null; expires_in_days?: number }) =>
    request<AdminInvitationResponse>("/api/admin/invitations", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  adminListInvitations: () => request<AdminInvitationResponse[]>("/api/admin/invitations"),
  adminAuditLogs: () => request<Array<Record<string, unknown>>>("/api/admin/audit"),

  // Investigator Notes & Bookmarks
  listNotes: (caseId: string) => request<InvestigatorNoteResponse[]>(`/api/cases/${caseId}/notes`),
  createNote: (caseId: string, payload: { title: string; content: string; linked_document_id?: string; linked_evidence_id?: string }) =>
    request<InvestigatorNoteResponse>(`/api/cases/${caseId}/notes`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
