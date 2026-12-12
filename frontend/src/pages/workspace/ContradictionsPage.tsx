import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, Check, Edit3, Plus, Scale, X } from "lucide-react";
import { api, ApiError } from "../../api/client";
import { EmptyCasePrompt } from "../../components/EmptyCasePrompt";
import { PdfCitationModal } from "../../components/PdfCitationModal";
import { useAuth } from "../../context/AuthContext";
import { useCaseContext } from "../../context/CaseContext";
import type { VisibilityClassification } from "../../types/api";

export const ContradictionsPage: React.FC = () => {
  const { activeCaseId, activeCase } = useCaseContext();
  const { user, pushNotification } = useAuth();
  const queryClient = useQueryClient();
  const isInvestigator = user?.role === "investigator";

  const [sitTitle, setSitTitle] = useState("");
  const [sitContent, setSitContent] = useState("");
  const [sitDate, setSitDate] = useState("");
  const [sitTime, setSitTime] = useState("");
  const [sitVis, setSitVis] = useState<VisibilityClassification>("investigator_only");
  const [sitError, setSitError] = useState<string | null>(null);
  const [editingSubId, setEditingSubId] = useState<string | null>(null);
  const [editContent, setEditContent] = useState("");
  const [editReason, setEditReason] = useState("");

  const [modalTarget, setModalTarget] = useState<{
    documentId: string;
    filename: string;
    pageNumber: number;
    passage: string;
  } | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["case-contradictions", activeCaseId],
    queryFn: () => api.getContradictions(activeCaseId!),
    enabled: Boolean(activeCaseId),
  });

  const { data: docs = [] } = useQuery({
    queryKey: ["case-documents", activeCaseId],
    queryFn: () => api.listDocuments(activeCaseId!),
    enabled: Boolean(activeCaseId),
  });

  const { data: submissions = [] } = useQuery({
    queryKey: ["case-submissions", activeCaseId],
    queryFn: () => api.listSubmissions(activeCaseId!),
    enabled: Boolean(activeCaseId),
    refetchInterval: 20000,
  });

  const situationMutation = useMutation({
    mutationFn: () =>
      api.createSubmission(activeCaseId!, {
        submission_type: "situation",
        title: sitTitle.trim(),
        content: sitContent.trim(),
        event_date_raw: sitDate.trim() || undefined,
        event_time_raw: sitTime.trim() || undefined,
        visibility: sitVis,
      }),
    onSuccess: () => {
      setSitError(null);
      setSitTitle("");
      setSitContent("");
      setSitDate("");
      setSitTime("");
      [
        "case-submissions",
        "case-contradictions",
        "case-timeline",
        "case-connections",
        "case-graph",
        "case-missing",
        "case-summary",
      ].forEach((k) => queryClient.invalidateQueries({ queryKey: [k, activeCaseId] }));
      pushNotification({
        title: "Situation Analysis Completed",
        detail: "Compared against case records and synchronized across modules.",
        kind: "info",
      });
    },
    onError: (err) => setSitError(err instanceof ApiError ? err.message : "Failed to analyze situation."),
  });

  const reviseMutation = useMutation({
    mutationFn: ({ id, content, reason }: { id: string; content: string; reason: string }) =>
      api.reviseSubmission(id, { content, reason }),
    onSuccess: () => {
      setEditingSubId(null);
      setEditContent("");
      setEditReason("");
      queryClient.invalidateQueries({ queryKey: ["case-submissions", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["case-contradictions", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["case-timeline", activeCaseId] });
    },
  });

  const reviewMutation = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: "VERIFIED" | "REJECTED" }) =>
      api.reviewContradiction(id, decision),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["case-contradictions", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["case-summary", activeCaseId] });
    },
  });

  if (!activeCaseId || !activeCase) {
    return <EmptyCasePrompt />;
  }

  const docName = (docId: string) => docs.find((d) => d.id === docId)?.original_filename || docId;

  const renderPairCard = (item: Record<string, unknown>, idx: number, kindLabel: string) => {
    const id = String(item.id || `${kindLabel}_${idx}`);
    const subject = String(item.subject || item.topic || kindLabel);
    const classification = String(item.classification || "requires_human_review");
    const reviewStatus = String(item.review_status || "PENDING_REVIEW");
    const passageA = String(item.passage_a || item.statement_a || item.date_a || "");
    const passageB = String(item.passage_b || item.statement_b || item.date_b || "");
    const docAId = String(item.document_a_id || "");
    const docBId = String(item.document_b_id || "");
    const pageA = Number(item.page_a || 1);
    const pageB = Number(item.page_b || 1);
    const explanation = String(item.explanation || item.description || "");

    return (
      <div key={id} className="surface-panel" style={{ padding: "1.2rem", display: "flex", flexDirection: "column", gap: "0.85rem" }}>
        <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: "0.6rem" }}>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem", alignItems: "center" }}>
            <span className="badge badge-crimson">
              <Scale size={11} /> {kindLabel}
            </span>
            <span className="badge badge-neutral">{classification.replace(/_/g, " ")}</span>
            <span className={`badge ${reviewStatus === "VERIFIED" ? "badge-success" : "badge-warning"}`}>
              {reviewStatus.replace(/_/g, " ")}
            </span>
          </div>

          {item.id && isInvestigator ? (
            <div style={{ display: "flex", gap: "0.4rem" }}>
              <button
                type="button"
                className="btn-icon"
                title="Confirm potential inconsistency for review"
                aria-label="Confirm contradiction"
                onClick={() => reviewMutation.mutate({ id, decision: "VERIFIED" })}
              >
                <Check size={14} color="#22C55E" />
              </button>
              <button
                type="button"
                className="btn-icon"
                title="Dismiss inconsistency"
                aria-label="Dismiss contradiction"
                onClick={() => reviewMutation.mutate({ id, decision: "REJECTED" })}
              >
                <X size={14} color="#D90416" />
              </button>
            </div>
          ) : null}
        </div>

        <h3 className="font-serif" style={{ fontSize: "1.06rem" }}>
          {subject}
        </h3>
        {explanation && <p style={{ fontSize: "0.84rem", color: "#B8B8B8" }}>{explanation}</p>}

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "0.85rem" }}>
          <div style={{ padding: "0.85rem", backgroundColor: "#121212", border: "1px solid #292929", borderRadius: "3px" }}>
            <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "0.45rem", fontSize: "0.75rem", color: "#A0A0A0" }}>
              <span>Source Record A</span>
              {docAId && (
                <button
                  type="button"
                  onClick={() =>
                    setModalTarget({
                      documentId: docAId,
                      filename: docName(docAId),
                      pageNumber: pageA,
                      passage: passageA,
                    })
                  }
                  style={{ background: "transparent", border: "none", color: "#D90416", cursor: "pointer", display: "inline-flex", alignItems: "center", gap: "0.3rem", fontSize: "0.73rem" }}
                >
                  <BookOpen size={11} /> {docName(docAId)} · p.{pageA}
                </button>
              )}
            </div>
            <p style={{ fontSize: "0.82rem", color: "#E8E8E8", lineHeight: 1.5 }}>{passageA}</p>
          </div>

          <div style={{ padding: "0.85rem", backgroundColor: "#121212", border: "1px solid #292929", borderRadius: "3px" }}>
            <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "0.45rem", fontSize: "0.75rem", color: "#A0A0A0" }}>
              <span>Source Record B</span>
              {docBId && (
                <button
                  type="button"
                  onClick={() =>
                    setModalTarget({
                      documentId: docBId,
                      filename: docName(docBId),
                      pageNumber: pageB,
                      passage: passageB,
                    })
                  }
                  style={{ background: "transparent", border: "none", color: "#D90416", cursor: "pointer", display: "inline-flex", alignItems: "center", gap: "0.3rem", fontSize: "0.73rem" }}
                >
                  <BookOpen size={11} /> {docName(docBId)} · p.{pageB}
                </button>
              )}
            </div>
            <p style={{ fontSize: "0.82rem", color: "#E8E8E8", lineHeight: 1.5 }}>{passageB}</p>
          </div>
        </div>
      </div>
    );
  };

  const totalItems =
    (data?.conflicting_dates.length || 0) +
    (data?.potential_statement_contradictions.length || 0) +
    (data?.perspective_differences.length || 0);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1.4rem" }}>
      <div>
        <div style={{ fontSize: "0.7rem", letterSpacing: "0.14em", textTransform: "uppercase", color: "#D90416" }}>
          Contradiction Engine
        </div>
        <h1 className="font-serif" style={{ fontSize: "1.75rem", marginTop: "0.25rem" }}>
          Contradiction & Situation Analysis — {activeCase.title}
        </h1>
        <p style={{ fontSize: "0.86rem", color: "#A0A0A0", marginTop: "0.25rem" }}>
          {data?.disclaimer ||
            "Comparisons present both supporting source passages neutrally for human review without adjudicating truthfulness."}
        </p>
      </div>

      {/* Interactive SITUATION ANALYSIS (Investigator only) */}
      {isInvestigator && (
        <section className="surface-panel" style={{ padding: "1.25rem", borderLeft: "2px solid #D90416" }}>
          <div style={{ fontSize: "0.72rem", letterSpacing: "0.14em", textTransform: "uppercase", color: "#D90416", marginBottom: "0.45rem" }}>
            SITUATION ANALYSIS · INTERACTIVE CASE COMPARISON
          </div>
          <p style={{ fontSize: "0.82rem", color: "#A0A0A0", marginBottom: "0.85rem" }}>
            Enter a situation, field update, or statement to evaluate against documented case records, flag potential
            discrepancies neutrally, and generate clarification questions.
          </p>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              situationMutation.mutate();
            }}
            style={{ display: "flex", flexDirection: "column", gap: "0.6rem" }}
          >
            <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr 1fr 1fr", gap: "0.55rem" }}>
              <input
                className="input"
                placeholder="Situation title (e.g. Shift guard timeline comparison)"
                value={sitTitle}
                onChange={(e) => setSitTitle(e.target.value)}
                required
              />
              <input
                className="input"
                placeholder="Date (e.g. 09 August 2024)"
                value={sitDate}
                onChange={(e) => setSitDate(e.target.value)}
              />
              <input
                className="input"
                placeholder="Time (e.g. 04:00 AM)"
                value={sitTime}
                onChange={(e) => setSitTime(e.target.value)}
              />
              <select className="select" value={sitVis} onChange={(e) => setSitVis(e.target.value as VisibilityClassification)}>
                <option value="investigator_only">Investigator Only</option>
                <option value="shared_with_analysts">Shared with Analysts</option>
                <option value="shared_with_viewers">Shared with Viewers</option>
              </select>
            </div>
            <textarea
              className="textarea"
              rows={2}
              placeholder="Describe the observed situation, witness clarification, or timeline discrepancy to analyze..."
              value={sitContent}
              onChange={(e) => setSitContent(e.target.value)}
              required
            />
            {sitError && <div style={{ color: "#FCA5A5", fontSize: "0.8rem" }}>{sitError}</div>}
            <div>
              <button type="submit" className="btn btn-primary" disabled={situationMutation.isPending}>
                <Plus size={14} /> {situationMutation.isPending ? "Analyzing Situation..." : "Analyze Situation & Sync"}
              </button>
            </div>
          </form>
        </section>
      )}

      {submissions.length > 0 && (
        <section className="surface-panel" style={{ padding: "1.2rem", display: "flex", flexDirection: "column", gap: "0.85rem" }}>
          <h2 className="font-serif" style={{ fontSize: "1.12rem", margin: 0 }}>
            Investigator Situation Submissions ({submissions.length})
          </h2>
          {submissions.map((sub) => (
            <div key={sub.id} style={{ padding: "0.9rem", backgroundColor: "#121212", border: "1px solid #282828", borderRadius: "4px" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.5rem", flexWrap: "wrap", marginBottom: "0.45rem" }}>
                <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap" }}>
                  <span className="badge badge-crimson">{sub.submission_type}</span>
                  <span className="badge badge-neutral">{sub.epistemic_status.replace(/_/g, " ")}</span>
                  <span className="badge badge-warning">{sub.analysis_result?.classification || sub.verification_status}</span>
                </div>
                {isInvestigator && (
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ fontSize: "0.73rem", padding: "0.3rem 0.6rem" }}
                    onClick={() => {
                      setEditingSubId(sub.id);
                      setEditContent(sub.content);
                      setEditReason("");
                    }}
                  >
                    <Edit3 size={12} /> Revise (Audited)
                  </button>
                )}
              </div>
              <div style={{ fontWeight: 600, color: "#FFFFFF", fontSize: "0.94rem" }}>{sub.title}</div>
              <p style={{ fontSize: "0.83rem", color: "#D6D6D6", marginTop: "0.3rem", lineHeight: 1.5 }}>{sub.content}</p>
              {editingSubId === sub.id && (
                <div style={{ marginTop: "0.65rem", display: "flex", flexDirection: "column", gap: "0.45rem", padding: "0.65rem", backgroundColor: "#181818", borderRadius: "3px" }}>
                  <textarea className="textarea" rows={2} value={editContent} onChange={(e) => setEditContent(e.target.value)} />
                  <div style={{ display: "flex", gap: "0.45rem" }}>
                    <input className="input" placeholder="Audit reason for revision (required)" value={editReason} onChange={(e) => setEditReason(e.target.value)} />
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={!editReason.trim() || reviseMutation.isPending}
                      onClick={() => reviseMutation.mutate({ id: sub.id, content: editContent, reason: editReason.trim() })}
                    >
                      Save Revision
                    </button>
                  </div>
                </div>
              )}
              {sub.analysis_result?.comparisons && sub.analysis_result.comparisons.length > 0 && (
                <div style={{ marginTop: "0.65rem", display: "flex", flexDirection: "column", gap: "0.45rem" }}>
                  {sub.analysis_result.comparisons.map((cmp, ci) => (
                    <div key={ci} style={{ fontSize: "0.78rem", padding: "0.55rem", backgroundColor: "#161616", borderLeft: "2px solid #D90416" }}>
                      <strong>{String(cmp.classification || "Comparison")}:</strong> {String(cmp.explanation || "")}
                      <div style={{ color: "#A0A0A0", marginTop: "0.2rem" }}>
                        Document Record ({String(cmp.source_b || "")}): “{String(cmp.statement_b || "")}”
                      </div>
                    </div>
                  ))}
                </div>
              )}
              {sub.analysis_result?.follow_up_questions && sub.analysis_result.follow_up_questions.length > 0 && (
                <div style={{ marginTop: "0.6rem", fontSize: "0.78rem", color: "#A0A0A0" }}>
                  <strong>Neutral Follow-Up Questions:</strong>{" "}
                  {sub.analysis_result.follow_up_questions.join(" · ")}
                </div>
              )}
            </div>
          ))}
        </section>
      )}

      {isLoading ? (
        <div className="surface-panel" style={{ padding: "1.5rem", color: "#A0A0A0" }}>
          Comparing documented statements and dates across case records...
        </div>
      ) : totalItems === 0 ? (
        <div className="surface-panel" style={{ padding: "2rem", color: "#A0A0A0" }}>
          {submissions.length === 0
            ? "No case information available for analysis."
            : "No conflicting dates, potential statement contradictions, or perspective differences detected across current records."}
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
          {data?.conflicting_dates.map((item, idx) => renderPairCard(item, idx, "Conflicting Date"))}
          {data?.potential_statement_contradictions.map((item, idx) =>
            renderPairCard(item, idx, "Potential Statement Inconsistency")
          )}
          {data?.perspective_differences.map((item, idx) =>
            renderPairCard(item, idx, "Perspective Difference")
          )}
        </div>
      )}

      {modalTarget && (
        <PdfCitationModal
          documentId={modalTarget.documentId}
          filename={modalTarget.filename}
          initialPage={modalTarget.pageNumber}
          highlightPassage={modalTarget.passage}
          onClose={() => setModalTarget(null)}
        />
      )}
    </div>
  );
};
