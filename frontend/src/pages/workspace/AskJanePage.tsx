import React, { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  BookOpen,
  FilePlus2,
  MessageSquarePlus,
  Plus,
  Send,
  ShieldCheck,
  Square,
  X,
} from "lucide-react";
import { api, ApiError, streamChat } from "../../api/client";
import { EmptyCasePrompt } from "../../components/EmptyCasePrompt";
import { PdfCitationModal } from "../../components/PdfCitationModal";
import { useAuth } from "../../context/AuthContext";
import { useCaseContext } from "../../context/CaseContext";
import type { AssistantState, ChatResponse, Citation, VisibilityClassification } from "../../types/api";

interface ThreadItem {
  id: string;
  role: "user" | "assistant";
  content: string;
  groundingStatus?: string;
  claims?: ChatResponse["claims"];
  citations?: Citation[];
  suggestedQuestions?: string[];
  limitations?: string[];
  createdAt: string;
}

export const AskJanePage: React.FC = () => {
  const { activeCaseId, activeCase } = useCaseContext();
  const { user, pushNotification } = useAuth();
  const queryClient = useQueryClient();

  const [conversationId, setConversationId] = useState<string | null>(null);
  const [thread, setThread] = useState<ThreadItem[]>([]);
  const [question, setQuestion] = useState("");
  const [includeOtherCases, setIncludeOtherCases] = useState(false);
  const [isStreaming, setIsStreaming] = useState(false);
  const [assistantState, setAssistantState] = useState<AssistantState>("idle");
  const [stateMessage, setStateMessage] = useState("Ready to examine the active case record.");
  const [activeCitations, setActiveCitations] = useState<Citation[]>([]);
  const [chatError, setChatError] = useState<string | null>(null);
  const [modalCitation, setModalCitation] = useState<Citation | null>(null);

  const [showAddInfo, setShowAddInfo] = useState(false);
  const [subType, setSubType] = useState<"observation" | "situation" | "statement" | "clarification">("observation");
  const [subTitle, setSubTitle] = useState("");
  const [subContent, setSubContent] = useState("");
  const [subDate, setSubDate] = useState("");
  const [subTime, setSubTime] = useState("");
  const [subRef, setSubRef] = useState("");
  const [subVisibility, setSubVisibility] = useState<VisibilityClassification>("investigator_only");
  const [subSaving, setSubSaving] = useState(false);

  const isInvestigator = user?.role === "investigator";
  const isViewer = user?.role === "viewer";

  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const { data: conversations = [] } = useQuery({
    queryKey: ["case-conversations", activeCaseId],
    queryFn: () => api.listConversations(activeCaseId!),
    enabled: Boolean(activeCaseId),
  });

  const { data: documents = [] } = useQuery({
    queryKey: ["case-documents", activeCaseId],
    queryFn: () => api.listDocuments(activeCaseId!),
    enabled: Boolean(activeCaseId),
    refetchInterval: 20000,
  });

  const { data: evidencePreview = [] } = useQuery({
    queryKey: ["case-evidence", activeCaseId],
    queryFn: () => api.listEvidence(activeCaseId!),
    enabled: Boolean(activeCaseId) && !isViewer,
    refetchInterval: 10000,
  });

  const { data: submissions = [] } = useQuery({
    queryKey: ["case-submissions", activeCaseId],
    queryFn: () => api.listSubmissions(activeCaseId!),
    enabled: Boolean(activeCaseId) && !isViewer,
    refetchInterval: 10000,
  });

  const { data: backendState } = useQuery({
    queryKey: ["assistant-state", activeCaseId],
    queryFn: () => api.getAssistantState(activeCaseId!),
    enabled: Boolean(activeCaseId),
  });

  const { data: aiStatus } = useQuery({
    queryKey: ["system-ai-status"],
    queryFn: api.aiStatus,
  });

  useEffect(() => {
    setConversationId(null);
    setThread([]);
    setActiveCitations([]);
    setChatError(null);
    if (activeCase?.status === "SOLVED_CONFIRMED_BY_INVESTIGATOR") {
      setAssistantState("case_solved");
      setStateMessage("The investigator has confirmed this case workspace status as solved.");
    } else if (activeCase?.status === "CLOSED_BY_INVESTIGATOR") {
      setAssistantState("case_closed");
      setStateMessage("The investigator has marked this case workspace as closed.");
    } else {
      setAssistantState("idle");
      setStateMessage("Ready to examine uploaded case records.");
    }
  }, [activeCaseId, activeCase?.status]);

  useEffect(() => {
    if (backendState?.state && !isStreaming) {
      setAssistantState(backendState.state);
      if (backendState.message) setStateMessage(backendState.message);
    }
  }, [backendState, isStreaming]);

  useEffect(() => {
    if (!activeCaseId || !conversationId) return;
    api
      .getConversationMessages(conversationId)
      .then((items) => {
        setThread(
          items.map((m) => ({
            id: m.id,
            role: m.role,
            content: m.content,
            groundingStatus: m.grounding_status,
            citations: m.citations,
            createdAt: m.created_at,
          }))
        );
        const lastWithCites = [...items].reverse().find((m) => m.citations && m.citations.length > 0);
        if (lastWithCites) setActiveCitations(lastWithCites.citations);
      })
      .catch(() => {
        // Keep current thread if loading fails
      });
  }, [activeCaseId, conversationId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [thread, isStreaming]);

  if (!activeCaseId || !activeCase) {
    return (
      <EmptyCasePrompt
        description="Select or create a case and provide investigation information to begin."
      />
    );
  }

  if (isViewer) {
    return (
      <div className="surface-panel" style={{ padding: "2rem", borderColor: "#D90416" }}>
        <h1 className="font-serif" style={{ fontSize: "1.4rem", marginBottom: "0.5rem" }}>
          Intelligence Assistant Restricted for Viewer Accounts
        </h1>
        <p style={{ fontSize: "0.86rem", color: "#A0A0A0", lineHeight: 1.6, marginBottom: "1rem" }}>
          Viewer accounts receive approved case summaries and explicitly shared PDF reports only. Open Reports to inspect
          shared case PDFs.
        </p>
        <Link to="/workspace/reports" className="btn btn-primary">
          Open Shared PDF Reports
        </Link>
      </div>
    );
  }

  const handleSaveSubmission = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!subTitle.trim() || !subContent.trim()) return;
    setSubSaving(true);
    try {
      await api.createSubmission(activeCaseId, {
        submission_type: subType,
        title: subTitle.trim(),
        content: subContent.trim(),
        event_date_raw: subDate.trim() || undefined,
        event_time_raw: subTime.trim() || undefined,
        source_reference: subRef.trim() || undefined,
        visibility: subVisibility,
      });
      setShowAddInfo(false);
      setSubTitle("");
      setSubContent("");
      setSubDate("");
      setSubTime("");
      setSubRef("");
      [
        "case-submissions",
        "case-evidence",
        "case-entities",
        "case-timeline",
        "case-connections",
        "case-graph",
        "case-contradictions",
        "case-missing",
        "case-summary",
        "cases",
      ].forEach((k) => queryClient.invalidateQueries({ queryKey: [k] }));
      pushNotification({
        title: "Investigation Information Recorded",
        detail: "Synchronized across Timeline, Contradiction Analysis, Connections, and Blind Spots.",
        kind: "info",
      });
    } catch (err) {
      setChatError(err instanceof ApiError ? err.message : "Failed to save investigator submission.");
    } finally {
      setSubSaving(false);
    }
  };

  const submitQuestion = async (textOverride?: string) => {
    const promptText = (textOverride ?? question).trim();
    if (!promptText || isStreaming) return;

    setChatError(null);
    if (!textOverride) setQuestion("");
    setIsStreaming(true);
    setAssistantState("listening");
    setStateMessage("Receiving investigative query...");

    const userMsg: ThreadItem = {
      id: `local_user_${Date.now()}`,
      role: "user",
      content: promptText,
      createdAt: new Date().toISOString(),
    };
    setThread((prev) => [...prev, userMsg]);

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const response = await streamChat(
        activeCaseId,
        {
          question: promptText,
          conversation_id: conversationId,
          include_other_cases: includeOtherCases,
          top_k: 8,
        },
        {
          onState: (ev) => {
            if (ev.state) setAssistantState(ev.state as AssistantState);
            if (ev.message) setStateMessage(ev.message);
          },
          onProgress: (ev) => {
            if (ev.message) setStateMessage(ev.message);
          },
          onError: (msg) => {
            setChatError(msg);
            setAssistantState("error");
            setStateMessage(msg);
          },
        },
        controller.signal
      );

      if (response) {
        setConversationId(response.conversation_id);
        setAssistantState(response.assistant_state);
        setStateMessage(
          response.status === "retrieval_only_response"
            ? "Retrieval-only mode: returning grounded source passages."
            : "Here is what the available records establish."
        );
        if (response.citations.length > 0) {
          setActiveCitations(response.citations);
        }
        setThread((prev) => [
          ...prev,
          {
            id: response.message_id || response.request_id,
            role: "assistant",
            content: response.answer,
            groundingStatus: response.grounding_status,
            claims: response.claims,
            citations: response.citations,
            suggestedQuestions: response.suggested_questions,
            limitations: response.limitations,
            createdAt: response.created_at,
          },
        ]);
        queryClient.invalidateQueries({ queryKey: ["case-conversations", activeCaseId] });
      }
    } catch (err) {
      if ((err as Error).name === "AbortError") {
        setAssistantState("idle");
        setStateMessage("Generation halted by investigator.");
      } else {
        const msg = err instanceof ApiError ? err.message : "Failed to complete investigative query.";
        setChatError(msg);
        setAssistantState("error");
        setStateMessage(msg);
      }
    } finally {
      setIsStreaming(false);
      abortRef.current = null;
    }
  };

  const quickPrompts = [
    "What forensic evidence is documented in this investigation?",
    "Who are the key individuals documented in the case records?",
    "Are there conflicting statements or dates?",
    "Which investigative questions remain unanswered or missing?",
  ];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1rem", height: "calc(100vh - 118px)", minHeight: "620px" }}>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "250px 1fr 310px",
          gap: "1rem",
          flex: 1,
          minHeight: 0,
        }}
        className="ask-jane-grid"
      >
        {/* Left Panel: Conversations & Context */}
        <aside
          className="surface-panel"
          style={{ display: "flex", flexDirection: "column", padding: "1rem", overflow: "hidden", gap: "0.9rem" }}
        >
          <button
            type="button"
            className="btn btn-primary"
            style={{ width: "100%", fontSize: "0.8rem" }}
            onClick={() => {
              setConversationId(null);
              setThread([]);
              setActiveCitations([]);
              setChatError(null);
            }}
          >
            <MessageSquarePlus size={14} /> New Investigation Thread
          </button>

          <div style={{ flex: 1, overflowY: "auto", display: "flex", flexDirection: "column", gap: "1rem" }}>
            <div>
              <div style={{ fontSize: "0.68rem", textTransform: "uppercase", letterSpacing: "0.12em", color: "#777777", marginBottom: "0.45rem" }}>
                Threads ({conversations.length})
              </div>
              {conversations.length === 0 ? (
                <p style={{ fontSize: "0.76rem", color: "#777777" }}>No saved threads in this case yet.</p>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: "0.3rem" }}>
                  {conversations.map((conv) => (
                    <button
                      key={conv.id}
                      type="button"
                      onClick={() => setConversationId(conv.id)}
                      style={{
                        textAlign: "left",
                        padding: "0.5rem 0.6rem",
                        borderRadius: "3px",
                        border: "1px solid",
                        borderColor: conv.id === conversationId ? "#D90416" : "#242424",
                        backgroundColor: conv.id === conversationId ? "#1A1213" : "#121212",
                        color: "#E8E8E8",
                        fontSize: "0.78rem",
                        cursor: "pointer",
                        overflow: "hidden",
                        textOverflow: "ellipsis",
                        whiteSpace: "nowrap",
                      }}
                    >
                      {conv.title || "Untitled investigation thread"}
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.45rem" }}>
                <span style={{ fontSize: "0.68rem", textTransform: "uppercase", letterSpacing: "0.12em", color: "#777777" }}>
                  Case Files ({documents.length})
                </span>
                <Link to="/workspace/documents" style={{ fontSize: "0.7rem", color: "#D90416", textDecoration: "none" }}>
                  Manage
                </Link>
              </div>
              {documents.length === 0 ? (
                <p style={{ fontSize: "0.76rem", color: "#777777" }}>No documents uploaded to this case.</p>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: "0.3rem" }}>
                  {documents.map((doc) => (
                    <button
                      key={doc.id}
                      type="button"
                      onClick={() =>
                        setModalCitation({
                          source_id: doc.id,
                          document_id: doc.id,
                          document_version: doc.current_version,
                          filename: doc.original_filename,
                          page_number: 1,
                          chunk_id: null,
                          excerpt: "",
                          passage: "",
                          extraction_method: "native_text",
                          citation_tag: `[Document: ${doc.original_filename} | Page: 1]`,
                        })
                      }
                      style={{
                        textAlign: "left",
                        padding: "0.45rem 0.55rem",
                        backgroundColor: "#141414",
                        border: "1px solid #242424",
                        borderRadius: "3px",
                        color: "#B8B8B8",
                        fontSize: "0.74rem",
                        cursor: "pointer",
                        overflow: "hidden",
                        textOverflow: "ellipsis",
                        whiteSpace: "nowrap",
                      }}
                      title={`${doc.original_filename} (${doc.page_count} pages)`}
                    >
                      {doc.original_filename}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>

          <label
            style={{
              display: "flex",
              alignItems: "flex-start",
              gap: "0.45rem",
              fontSize: "0.74rem",
              color: "#A0A0A0",
              borderTop: "1px solid #222222",
              paddingTop: "0.75rem",
              cursor: "pointer",
            }}
          >
            <input
              type="checkbox"
              checked={includeOtherCases}
              onChange={(e) => setIncludeOtherCases(e.target.checked)}
              style={{ marginTop: "2px" }}
            />
            <span>Allow broader authorized cross-case search (default: isolated)</span>
          </label>
        </aside>

        {/* Center Panel: Investigative Chat Stream */}
        <section
          className="surface-panel"
          style={{ display: "flex", flexDirection: "column", overflow: "hidden", minHeight: 0 }}
        >
          <div
            style={{
              padding: "0.85rem 1.15rem",
              borderBottom: "1px solid #222222",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              gap: "0.65rem",
              flexWrap: "wrap",
              backgroundColor: "#0B0B0B",
            }}
          >
            <div>
              <h1 className="font-serif" style={{ fontSize: "1.05rem" }}>
                Investigative Intelligence — {activeCase.title}
              </h1>
              <div style={{ fontSize: "0.73rem", color: "#A0A0A0" }}>
                Document-grounded synthesis · Truth Gate claim & citation verification
              </div>
            </div>
            <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
              {aiStatus && !aiStatus.available && (
                <span className="badge badge-warning">Retrieval-Only Mode Active</span>
              )}
              {isInvestigator && (
                <button
                  type="button"
                  className="btn btn-primary"
                  style={{ fontSize: "0.74rem", padding: "0.4rem 0.7rem" }}
                  onClick={() => setShowAddInfo((v) => !v)}
                >
                  {showAddInfo ? <X size={13} /> : <Plus size={13} />} Add Investigation Information
                </button>
              )}
            </div>
          </div>

          {showAddInfo && isInvestigator && (
            <form
              onSubmit={handleSaveSubmission}
              style={{
                padding: "1rem 1.15rem",
                backgroundColor: "#121212",
                borderBottom: "1px solid #2A2A2A",
                display: "flex",
                flexDirection: "column",
                gap: "0.65rem",
              }}
            >
              <div style={{ fontSize: "0.74rem", fontWeight: 600, color: "#D90416", textTransform: "uppercase" }}>
                Submit Auditable Investigator Information (Epistemic Status: Investigator Submission)
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 2fr 1fr", gap: "0.55rem" }}>
                <select
                  className="select"
                  value={subType}
                  onChange={(e) => setSubType(e.target.value as "observation" | "situation" | "statement" | "clarification")}
                >
                  <option value="observation">Observation</option>
                  <option value="situation">Situation Details</option>
                  <option value="statement">Investigator Statement</option>
                  <option value="clarification">Clarification</option>
                </select>
                <input
                  className="input"
                  placeholder="Submission title"
                  value={subTitle}
                  onChange={(e) => setSubTitle(e.target.value)}
                  required
                />
                <select
                  className="select"
                  value={subVisibility}
                  onChange={(e) => setSubVisibility(e.target.value as VisibilityClassification)}
                >
                  <option value="investigator_only">Investigator Only</option>
                  <option value="shared_with_analysts">Shared with Analysts</option>
                  <option value="shared_with_viewers">Shared with Viewers</option>
                </select>
              </div>
              <textarea
                className="textarea"
                rows={2}
                placeholder="Enter factual situation details, timeline observation, or witness note..."
                value={subContent}
                onChange={(e) => setSubContent(e.target.value)}
                required
              />
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr auto", gap: "0.55rem", alignItems: "center" }}>
                <input className="input" placeholder="Date (e.g. 09 August 2024)" value={subDate} onChange={(e) => setSubDate(e.target.value)} />
                <input className="input" placeholder="Time (e.g. 03:15 AM)" value={subTime} onChange={(e) => setSubTime(e.target.value)} />
                <input className="input" placeholder="Source ref / log number" value={subRef} onChange={(e) => setSubRef(e.target.value)} />
                <button type="submit" className="btn btn-primary" disabled={subSaving}>
                  {subSaving ? "Saving..." : "Submit & Sync Engines"}
                </button>
              </div>
            </form>
          )}

          <div style={{ flex: 1, overflowY: "auto", padding: "1.15rem", display: "flex", flexDirection: "column", gap: "1rem" }}>
            {thread.length === 0 && (
              <div style={{ margin: "auto 0", padding: "1.5rem", border: "1px solid #242424", borderRadius: "4px", backgroundColor: "#111111" }}>
                <h2 className="font-serif" style={{ fontSize: "1.15rem", marginBottom: "0.4rem" }}>
                  Examine the Case Record
                </h2>
                <p style={{ fontSize: "0.84rem", color: "#A0A0A0", lineHeight: 1.55, marginBottom: "1rem" }}>
                  Ask a question grounded in the uploaded documents for <strong>{activeCase.title}</strong>. Every factual
                  statement requires a verifiable document citation.
                </p>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "0.55rem" }}>
                  {quickPrompts.map((qp) => (
                    <button
                      key={qp}
                      type="button"
                      onClick={() => void submitQuestion(qp)}
                      style={{
                        textAlign: "left",
                        padding: "0.65rem 0.8rem",
                        backgroundColor: "#171717",
                        border: "1px solid #2F2F2F",
                        borderRadius: "3px",
                        color: "#E8E8E8",
                        fontSize: "0.78rem",
                        cursor: "pointer",
                      }}
                    >
                      {qp}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {thread.map((msg) => (
              <div
                key={msg.id}
                style={{
                  alignSelf: msg.role === "user" ? "flex-end" : "stretch",
                  maxWidth: msg.role === "user" ? "78%" : "100%",
                  backgroundColor: msg.role === "user" ? "#1E1E1E" : "#111111",
                  border: "1px solid",
                  borderColor: msg.role === "user" ? "#383838" : "#252525",
                  borderRadius: "4px",
                  padding: "0.95rem 1.1rem",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.45rem" }}>
                  <span
                    style={{
                      fontSize: "0.7rem",
                      textTransform: "uppercase",
                      letterSpacing: "0.1em",
                      color: msg.role === "user" ? "#A0A0A0" : "#D90416",
                      fontWeight: 600,
                    }}
                  >
                    {msg.role === "user" ? "Investigator" : "Jane Core"}
                  </span>

                  {msg.role === "assistant" && msg.groundingStatus && (
                    <span className="badge badge-neutral">
                      <ShieldCheck size={11} /> {msg.groundingStatus.replace(/_/g, " ")}
                    </span>
                  )}
                </div>

                <div style={{ fontSize: "0.9rem", color: "#F2F2F2", lineHeight: 1.65, whiteSpace: "pre-wrap" }}>
                  {msg.content}
                </div>

                {msg.claims && msg.claims.length > 0 && (
                  <div style={{ marginTop: "0.85rem", paddingTop: "0.75rem", borderTop: "1px solid #202020" }}>
                    <div style={{ fontSize: "0.7rem", textTransform: "uppercase", letterSpacing: "0.1em", color: "#888888", marginBottom: "0.4rem" }}>
                      Truth Gate Claim Verification
                    </div>
                    <div style={{ display: "flex", flexDirection: "column", gap: "0.35rem" }}>
                      {msg.claims.map((cl) => (
                        <div
                          key={cl.claim_id}
                          style={{
                            fontSize: "0.78rem",
                            padding: "0.4rem 0.6rem",
                            backgroundColor: "#161616",
                            borderLeft: `2px solid ${cl.verification_status === "SUPPORTED_BY_RECORD" || cl.verification_status === "ATTRIBUTED_STATEMENT" ? "#22C55E" : "#D90416"}`,
                            color: "#D6D6D6",
                          }}
                        >
                          <span className="font-mono" style={{ fontSize: "0.68rem", color: "#A0A0A0", marginRight: "0.45rem" }}>
                            [{cl.verification_status}]
                          </span>
                          {cl.text}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {msg.citations && msg.citations.length > 0 && (
                  <div style={{ marginTop: "0.85rem", display: "flex", flexWrap: "wrap", gap: "0.45rem" }}>
                    {msg.citations.map((cit) => (
                      <button
                        key={cit.source_id}
                        type="button"
                        onClick={() => setModalCitation(cit)}
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: "0.35rem",
                          padding: "0.32rem 0.6rem",
                          backgroundColor: "rgba(217, 4, 22, 0.14)",
                          border: "1px solid rgba(217, 4, 22, 0.45)",
                          borderRadius: "3px",
                          color: "#FFFFFF",
                          fontSize: "0.74rem",
                          cursor: "pointer",
                        }}
                      >
                        <BookOpen size={12} color="#D90416" />
                        <span>
                          [Document: {cit.filename} | Page: {cit.page_number}]
                        </span>
                      </button>
                    ))}
                  </div>
                )}

                {msg.limitations && msg.limitations.length > 0 && (
                  <div style={{ marginTop: "0.65rem", fontSize: "0.76rem", color: "#FDE047" }}>
                    Limitations: {msg.limitations.join(" ")}
                  </div>
                )}

                {msg.suggestedQuestions && msg.suggestedQuestions.length > 0 && (
                  <div style={{ marginTop: "0.75rem", display: "flex", flexWrap: "wrap", gap: "0.4rem" }}>
                    {msg.suggestedQuestions.map((sq) => (
                      <button
                        key={sq}
                        type="button"
                        onClick={() => void submitQuestion(sq)}
                        style={{
                          padding: "0.28rem 0.55rem",
                          backgroundColor: "#171717",
                          border: "1px solid #2E2E2E",
                          borderRadius: "2px",
                          color: "#A0A0A0",
                          fontSize: "0.73rem",
                          cursor: "pointer",
                        }}
                      >
                        {sq}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}

            {chatError && (
              <div
                role="alert"
                style={{
                  display: "flex",
                  gap: "0.5rem",
                  padding: "0.75rem 0.9rem",
                  backgroundColor: "rgba(217, 4, 22, 0.12)",
                  border: "1px solid rgba(217, 4, 22, 0.4)",
                  borderRadius: "3px",
                  color: "#FCA5A5",
                  fontSize: "0.82rem",
                }}
              >
                <AlertCircle size={15} />
                <span>{chatError}</span>
              </div>
            )}

            <div ref={bottomRef} />
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              void submitQuestion();
            }}
            style={{
              padding: "0.85rem 1.15rem",
              borderTop: "1px solid #222222",
              backgroundColor: "#0B0B0B",
              display: "flex",
              gap: "0.65rem",
              alignItems: "flex-end",
            }}
          >
            <Link to="/workspace/documents" className="btn-icon" title="Upload additional documents" aria-label="Attach or upload case documents">
              <FilePlus2 size={16} />
            </Link>

            <textarea
              className="textarea"
              rows={2}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  void submitQuestion();
                }
              }}
              placeholder="Ask a documented question about this case (Enter to submit, Shift+Enter for newline)..."
              aria-label="Ask Jane question input"
              style={{ flex: 1, minHeight: "52px", maxHeight: "140px" }}
            />

            {isStreaming ? (
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => abortRef.current?.abort()}
                aria-label="Stop generation"
              >
                <Square size={14} /> Stop
              </button>
            ) : (
              <button type="submit" className="btn btn-primary" disabled={!question.trim()}>
                <Send size={14} /> Send
              </button>
            )}
          </form>
        </section>

        {/* Right Panel: Evidence Workspace Context, Supporting Citations & Observations (NO Portrait) */}
        <aside style={{ display: "flex", flexDirection: "column", gap: "0.85rem", minHeight: 0, overflowY: "auto" }}>
          <div className="surface-panel" style={{ padding: "0.9rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.5rem", marginBottom: "0.35rem" }}>
              <span style={{ fontSize: "0.68rem", textTransform: "uppercase", letterSpacing: "0.12em", color: "#D90416" }}>
                Engine State
              </span>
              <span className="badge badge-neutral" style={{ fontSize: "0.68rem" }}>
                {(assistantState || "idle").replace(/_/g, " ")}
              </span>
            </div>
            <div style={{ fontSize: "0.78rem", color: "#D0D0D0", lineHeight: 1.45 }}>{stateMessage}</div>
          </div>

          <div className="surface-panel" style={{ padding: "0.95rem" }}>
            <div style={{ fontSize: "0.7rem", textTransform: "uppercase", letterSpacing: "0.12em", color: "#D90416", marginBottom: "0.55rem" }}>
              Active Source Passages ({activeCitations.length})
            </div>
            {activeCitations.length === 0 ? (
              <p style={{ fontSize: "0.78rem", color: "#888888", lineHeight: 1.45 }}>
                Cited excerpts retrieved from verified case documents appear here for page-level inspection.
              </p>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: "0.55rem" }}>
                {activeCitations.map((cit) => (
                  <button
                    key={cit.source_id}
                    type="button"
                    onClick={() => setModalCitation(cit)}
                    style={{
                      textAlign: "left",
                      padding: "0.65rem",
                      backgroundColor: "#141414",
                      border: "1px solid #292929",
                      borderRadius: "3px",
                      cursor: "pointer",
                      color: "inherit",
                    }}
                  >
                    <div style={{ fontSize: "0.75rem", fontWeight: 600, color: "#FFFFFF" }}>
                      {cit.filename} · Page {cit.page_number}
                    </div>
                    <div style={{ fontSize: "0.73rem", color: "#A0A0A0", marginTop: "0.25rem", lineHeight: 1.45 }}>
                      “{cit.excerpt || cit.passage.slice(0, 140)}”
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>

          <div className="surface-panel" style={{ padding: "0.95rem", flex: 1 }}>
            <div style={{ fontSize: "0.7rem", textTransform: "uppercase", letterSpacing: "0.12em", color: "#A0A0A0", marginBottom: "0.55rem" }}>
              Extracted Evidence ({evidencePreview.length}) · Submissions ({submissions.length})
            </div>
            {evidencePreview.slice(0, 5).map((ev) => (
              <div key={ev.id} style={{ padding: "0.45rem 0", borderTop: "1px solid #222222", fontSize: "0.75rem" }}>
                <div style={{ color: "#FFFFFF", fontWeight: 500 }}>{ev.title}</div>
                <div style={{ color: "#888888" }}>{ev.category} · p.{ev.page_number}</div>
              </div>
            ))}
            {submissions.slice(0, 3).map((sub) => (
              <div key={sub.id} style={{ padding: "0.45rem 0", borderTop: "1px solid #222222", fontSize: "0.75rem" }}>
                <div style={{ color: "#FCA5A5", fontWeight: 500 }}>[{sub.submission_type}] {sub.title}</div>
                <div style={{ color: "#A0A0A0" }}>{sub.content.slice(0, 90)}</div>
              </div>
            ))}
          </div>
        </aside>
      </div>

      {modalCitation && (
        modalCitation.extraction_method === "investigator_submission" || modalCitation.document_id.startsWith("sub:") ? (
          <div
            role="dialog"
            aria-modal="true"
            style={{
              position: "fixed",
              inset: 0,
              zIndex: 80,
              backgroundColor: "rgba(8, 8, 8, 0.86)",
              display: "grid",
              placeItems: "center",
              padding: "1.25rem",
            }}
          >
            <div className="surface-panel" style={{ maxWidth: "600px", width: "100%", padding: "1.5rem", borderColor: "#D90416" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.75rem" }}>
                <div>
                  <div className="mono-meta" style={{ color: "#D90416" }}>ATTRIBUTED INVESTIGATOR RECORD</div>
                  <h3 className="font-serif" style={{ fontSize: "1.15rem", margin: "0.2rem 0 0" }}>{modalCitation.filename}</h3>
                </div>
                <button type="button" className="btn-icon" aria-label="Close document viewer" onClick={() => setModalCitation(null)}>
                  <X size={15} />
                </button>
              </div>
              <p style={{ fontSize: "0.86rem", color: "#E8E8E8", lineHeight: 1.6, whiteSpace: "pre-wrap" }}>
                {modalCitation.passage || modalCitation.excerpt}
              </p>
              <div style={{ marginTop: "0.9rem", fontSize: "0.76rem", color: "#A0A0A0", borderTop: "1px solid #222222", paddingTop: "0.65rem" }}>
                Attributed separately from original documentary PDFs. Requires investigator review before treating as documentary evidence.
              </div>
            </div>
          </div>
        ) : (
          <PdfCitationModal
            documentId={modalCitation.document_id}
            filename={modalCitation.filename}
            initialPage={modalCitation.page_number}
            highlightPassage={modalCitation.passage || modalCitation.excerpt}
            onClose={() => setModalCitation(null)}
          />
        )
      )}

      <style>{`
        @media (max-width: 1200px) {
          .ask-jane-grid {
            grid-template-columns: 1fr !important;
            height: auto !important;
          }
        }
      `}</style>
    </div>
  );
};
