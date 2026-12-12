import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, Check, Info, Network, X } from "lucide-react";
import { api } from "../../api/client";
import { EmptyCasePrompt } from "../../components/EmptyCasePrompt";
import { PdfCitationModal } from "../../components/PdfCitationModal";
import { useAuth } from "../../context/AuthContext";
import { useCaseContext } from "../../context/CaseContext";
import type { EvidenceConnectionResponse } from "../../types/api";

export const ConnectionsPage: React.FC = () => {
  const { activeCaseId, activeCase } = useCaseContext();
  const { user } = useAuth();
  const isInvestigator = user?.role === "investigator";
  const queryClient = useQueryClient();

  const [classFilter, setClassFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [selectedExplain, setSelectedExplain] = useState<Record<string, unknown> | null>(null);
  const [modalTarget, setModalTarget] = useState<{
    documentId: string;
    filename: string;
    pageNumber: number;
    passage: string;
  } | null>(null);

  const { data: connections = [], isLoading } = useQuery({
    queryKey: ["case-connections", activeCaseId],
    queryFn: () => api.listConnections(activeCaseId!),
    enabled: Boolean(activeCaseId),
    refetchInterval: 10000,
  });

  const { data: docs = [] } = useQuery({
    queryKey: ["case-documents", activeCaseId],
    queryFn: () => api.listDocuments(activeCaseId!),
    enabled: Boolean(activeCaseId),
  });

  const verifyMutation = useMutation({
    mutationFn: ({ id, decision, note }: { id: string; decision: "VERIFIED" | "REJECTED"; note?: string }) =>
      api.verifyConnection(activeCaseId!, id, decision, note),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["case-connections", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["case-graph", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["case-summary", activeCaseId] });
    },
  });

  if (!activeCaseId || !activeCase) {
    return <EmptyCasePrompt />;
  }

  const docName = (docId: string) => docs.find((d) => d.id === docId)?.original_filename || docId;

  const filtered = connections.filter((c) => {
    if (classFilter && c.classification !== classFilter) return false;
    if (statusFilter && c.verification_status !== statusFilter) return false;
    return true;
  });

  const handleExplain = async (conn: EvidenceConnectionResponse) => {
    const info = await api.explainConnection(activeCaseId, conn.id);
    setSelectedExplain(info);
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1.4rem" }}>
      <div>
        <div style={{ fontSize: "0.7rem", letterSpacing: "0.14em", textTransform: "uppercase", color: "#D90416" }}>
          Connection Engine
        </div>
        <h1 className="font-serif" style={{ fontSize: "1.75rem", marginTop: "0.25rem" }}>
          Evidence Connections — {activeCase.title}
        </h1>
        <p style={{ fontSize: "0.86rem", color: "#A0A0A0", marginTop: "0.25rem" }}>
          Every relationship requires supporting passages from uploaded case documents. Candidate suggestions require human
          verification and never infer guilt or criminal involvement.
        </p>
      </div>

      <div className="surface-panel" style={{ padding: "0.9rem 1.15rem", display: "flex", flexWrap: "wrap", gap: "0.75rem" }}>
        <select
          className="select"
          aria-label="Filter by classification"
          value={classFilter}
          onChange={(e) => setClassFilter(e.target.value)}
          style={{ width: "auto" }}
        >
          <option value="">All Classifications</option>
          {Array.from(new Set(connections.map((c) => c.classification))).map((cls) => (
            <option key={cls} value={cls}>
              {cls.replace(/_/g, " ")}
            </option>
          ))}
        </select>

        <select
          className="select"
          aria-label="Filter by verification status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          style={{ width: "auto" }}
        >
          <option value="">All Verification States</option>
          <option value="PENDING_REVIEW">Pending Review</option>
          <option value="VERIFIED">Verified</option>
          <option value="REJECTED">Rejected</option>
        </select>
      </div>

      {isLoading ? (
        <div className="surface-panel" style={{ padding: "1.5rem", color: "#A0A0A0" }}>
          Loading documented evidence relationships...
        </div>
      ) : filtered.length === 0 ? (
        <div className="surface-panel" style={{ padding: "2rem", color: "#A0A0A0" }}>
          {connections.length === 0
            ? "Upload case documents to identify evidence connections."
            : "No documented connections match your filters."}
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: "0.85rem" }}>
          {filtered.map((conn) => (
            <div key={conn.id} className="surface-panel" style={{ padding: "1.15rem", display: "flex", flexDirection: "column", gap: "0.65rem" }}>
              <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "flex-start", gap: "0.65rem" }}>
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem", alignItems: "center" }}>
                  <span className="badge badge-crimson">
                    <Network size={11} /> {conn.relationship_type}
                  </span>
                  <span className="badge badge-neutral">{conn.classification.replace(/_/g, " ")}</span>
                  <span
                    className={`badge ${
                      conn.verification_status === "VERIFIED"
                        ? "badge-success"
                        : conn.verification_status === "REJECTED"
                        ? "badge-crimson"
                        : "badge-warning"
                    }`}
                  >
                    {conn.verification_status.replace(/_/g, " ")}
                  </span>
                  {conn.suggested_by_ai && <span className="badge badge-warning">Requires Human Review</span>}
                </div>

                <div style={{ display: "flex", gap: "0.45rem", alignItems: "center" }}>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ fontSize: "0.75rem", padding: "0.38rem 0.65rem" }}
                    onClick={() => handleExplain(conn)}
                  >
                    <Info size={12} /> Explain Why
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ fontSize: "0.75rem", padding: "0.38rem 0.65rem" }}
                    onClick={() =>
                      setModalTarget({
                        documentId: conn.supporting_document_id,
                        filename: docName(conn.supporting_document_id),
                        pageNumber: conn.supporting_page_number,
                        passage: conn.supporting_passage,
                      })
                    }
                  >
                    <BookOpen size={12} /> {docName(conn.supporting_document_id)} · p.{conn.supporting_page_number}
                  </button>
                  {isInvestigator && (
                    <>
                      <button
                        type="button"
                        className="btn-icon"
                        title="Verify documented relationship"
                        aria-label="Verify connection"
                        onClick={() => {
                          const note = window.prompt("Optional investigator verification reason:", "Confirmed from source document");
                          if (note !== null) verifyMutation.mutate({ id: conn.id, decision: "VERIFIED", note: note || undefined });
                        }}
                      >
                        <Check size={14} color="#22C55E" />
                      </button>
                      <button
                        type="button"
                        className="btn-icon"
                        title="Reject relationship"
                        aria-label="Reject connection"
                        onClick={() => {
                          const note = window.prompt("Reason for rejecting candidate connection:", "Insufficient or unrelated link");
                          if (note !== null) verifyMutation.mutate({ id: conn.id, decision: "REJECTED", note: note || undefined });
                        }}
                      >
                        <X size={14} color="#D90416" />
                      </button>
                    </>
                  )}
                </div>
              </div>

              <div style={{ fontSize: "0.92rem", color: "#FFFFFF", fontWeight: 500 }}>{conn.description}</div>

              <blockquote
                style={{
                  margin: 0,
                  padding: "0.6rem 0.85rem",
                  backgroundColor: "#111111",
                  borderLeft: "2px solid #D90416",
                  fontSize: "0.78rem",
                  color: "#A8A8A8",
                  lineHeight: 1.5,
                }}
              >
                Supporting passage: “{conn.supporting_passage}”
              </blockquote>
            </div>
          ))}
        </div>
      )}

      {selectedExplain && (
        <div
          role="dialog"
          aria-modal="true"
          style={{
            position: "fixed",
            inset: 0,
            backgroundColor: "rgba(0,0,0,0.78)",
            display: "grid",
            placeItems: "center",
            padding: "1.25rem",
            zIndex: 80,
          }}
        >
          <div className="surface-panel" style={{ maxWidth: "600px", width: "100%", padding: "1.5rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.85rem" }}>
              <h3 className="font-serif" style={{ fontSize: "1.15rem" }}>
                Explainable Evidence Lineage
              </h3>
              <button type="button" className="btn-icon" onClick={() => setSelectedExplain(null)}>
                <X size={15} />
              </button>
            </div>
            <pre
              className="font-mono"
              style={{
                whiteSpace: "pre-wrap",
                fontSize: "0.78rem",
                backgroundColor: "#121212",
                padding: "1rem",
                borderRadius: "3px",
                color: "#D4D4D4",
                maxHeight: "360px",
                overflowY: "auto",
              }}
            >
              {JSON.stringify(selectedExplain, null, 2)}
            </pre>
          </div>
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
