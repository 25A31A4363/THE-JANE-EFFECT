import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, BookOpen, HelpCircle } from "lucide-react";
import { api } from "../../api/client";
import { EmptyCasePrompt } from "../../components/EmptyCasePrompt";
import { PdfCitationModal } from "../../components/PdfCitationModal";
import { useCaseContext } from "../../context/CaseContext";

export const BlindSpotsPage: React.FC = () => {
  const { activeCaseId, activeCase } = useCaseContext();
  const [modalTarget, setModalTarget] = useState<{
    documentId: string;
    filename: string;
    pageNumber: number;
  } | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["case-missing", activeCaseId],
    queryFn: () => api.getMissingInfo(activeCaseId!),
    enabled: Boolean(activeCaseId),
    refetchInterval: 20000,
  });

  if (!activeCaseId || !activeCase) {
    return <EmptyCasePrompt />;
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1.4rem" }}>
      <div>
        <div style={{ fontSize: "0.7rem", letterSpacing: "0.14em", textTransform: "uppercase", color: "#D90416" }}>
          Blind Spot Engine
        </div>
        <h1 className="font-serif" style={{ fontSize: "1.75rem", marginTop: "0.25rem" }}>
          Investigation Gaps & Missing Information — {activeCase.title}
        </h1>
        <p style={{ fontSize: "0.86rem", color: "#A0A0A0", marginTop: "0.25rem" }}>
          Identifies material absent from the current uploaded workspace (referenced but un-uploaded documents, unreadable
          pages, incomplete descriptions). Absence from this workspace does not imply absence from official records.
        </p>
      </div>

      {isLoading ? (
        <div className="surface-panel" style={{ padding: "1.5rem", color: "#A0A0A0" }}>
          Inspecting workspace records for unresolved references and blind spots...
        </div>
      ) : !data ? null : (
        <>
          <section className="surface-panel" style={{ padding: "1.25rem" }}>
            <h2 className="font-serif" style={{ fontSize: "1.12rem", marginBottom: "0.9rem" }}>
              Proactively Detected Workspace Gaps ({data.gaps.length})
            </h2>
            {data.gaps.length === 0 ? (
              <p style={{ fontSize: "0.85rem", color: "#A0A0A0" }}>
                Insufficient case information to identify potential gaps.
              </p>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
                {data.gaps.map((g) => (
                  <div
                    key={g.gap_id}
                    style={{
                      padding: "1rem",
                      backgroundColor: "#121212",
                      border: "1px solid #2A2A2A",
                      borderRadius: "4px",
                    }}
                  >
                    <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: "0.5rem", marginBottom: "0.45rem" }}>
                      <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap" }}>
                        <span className="badge badge-crimson">
                          <AlertTriangle size={11} /> {g.gap_type.replace(/_/g, " ")}
                        </span>
                        <span className="badge badge-neutral">
                          {(g.gap_category || "potential_gap").replace(/_/g, " ")}
                        </span>
                        <span className={`badge ${g.review_status === "RESOLVED" ? "badge-success" : "badge-warning"}`}>
                          {g.review_status}
                        </span>
                      </div>
                      {g.supporting_references.map((sr, i) =>
                        sr.document_id ? (
                          <button
                            key={i}
                            type="button"
                            className="btn btn-secondary"
                            style={{ fontSize: "0.73rem", padding: "0.3rem 0.6rem" }}
                            onClick={() =>
                              setModalTarget({
                                documentId: sr.document_id!,
                                filename: sr.filename || sr.document_id!,
                                pageNumber: sr.page_number || 1,
                              })
                            }
                          >
                            <BookOpen size={11} /> {sr.filename || "Source"} · p.{sr.page_number || 1}
                          </button>
                        ) : null
                      )}
                    </div>

                    <div style={{ fontSize: "0.9rem", fontWeight: 500, color: "#FFFFFF" }}>{g.description}</div>
                    <div style={{ fontSize: "0.8rem", color: "#A0A0A0", marginTop: "0.35rem" }}>
                      <strong>Reason detected:</strong> {g.reason_for_detection}
                    </div>
                    <div style={{ fontSize: "0.8rem", color: "#D4D4D4", marginTop: "0.25rem" }}>
                      <strong>Suggested review action:</strong> {g.suggested_review_action}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {data.suggested_review_questions.length > 0 && (
            <section className="surface-panel" style={{ padding: "1.25rem" }}>
              <h2 className="font-serif" style={{ fontSize: "1.08rem", marginBottom: "0.75rem", display: "flex", alignItems: "center", gap: "0.45rem" }}>
                <HelpCircle size={16} color="#D90416" /> Neutral Document-Review Questions
              </h2>
              <ul style={{ margin: 0, paddingLeft: "1.25rem", display: "flex", flexDirection: "column", gap: "0.45rem", color: "#D4D4D4", fontSize: "0.85rem" }}>
                {data.suggested_review_questions.map((q, i) => (
                  <li key={i}>{q}</li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}

      {modalTarget && (
        <PdfCitationModal
          documentId={modalTarget.documentId}
          filename={modalTarget.filename}
          initialPage={modalTarget.pageNumber}
          onClose={() => setModalTarget(null)}
        />
      )}
    </div>
  );
};
