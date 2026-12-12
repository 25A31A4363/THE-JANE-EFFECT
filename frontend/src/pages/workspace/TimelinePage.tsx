import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, BookOpen, Calendar, Clock } from "lucide-react";
import { api } from "../../api/client";
import { EmptyCasePrompt } from "../../components/EmptyCasePrompt";
import { PdfCitationModal } from "../../components/PdfCitationModal";
import { useCaseContext } from "../../context/CaseContext";

export const TimelinePage: React.FC = () => {
  const { activeCaseId, activeCase } = useCaseContext();
  const [typeFilter, setTypeFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [modalTarget, setModalTarget] = useState<{
    documentId: string;
    filename: string;
    pageNumber: number;
    passage: string;
  } | null>(null);

  const { data: events = [], isLoading } = useQuery({
    queryKey: ["case-timeline", activeCaseId],
    queryFn: () => api.getTimeline(activeCaseId!),
    enabled: Boolean(activeCaseId),
    refetchInterval: 20000,
  });

  const { data: docs = [] } = useQuery({
    queryKey: ["case-documents", activeCaseId],
    queryFn: () => api.listDocuments(activeCaseId!),
    enabled: Boolean(activeCaseId),
  });

  if (!activeCaseId || !activeCase) {
    return <EmptyCasePrompt />;
  }

  const docName = (docId: string) => docs.find((d) => d.id === docId)?.original_filename || docId;
  const filtered = events.filter((e) => {
    if (typeFilter && e.event_type !== typeFilter) return false;
    if (categoryFilter && (e.event_category || "investigation_date") !== categoryFilter) return false;
    return true;
  });

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1.4rem" }}>
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "flex-end", gap: "1rem" }}>
        <div>
          <div style={{ fontSize: "0.7rem", letterSpacing: "0.14em", textTransform: "uppercase", color: "#D90416" }}>
            Chronological Reconstruction
          </div>
          <h1 className="font-serif" style={{ fontSize: "1.75rem", marginTop: "0.25rem" }}>
            Investigation Timeline — {activeCase.title}
          </h1>
          <p style={{ fontSize: "0.86rem", color: "#A0A0A0", marginTop: "0.25rem" }}>
            Preserves documented date precision and flags conflicting dates across source files without inventing timestamps.
          </p>
        </div>

        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
          <select
            className="select"
            aria-label="Filter timeline date category"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            style={{ width: "auto" }}
          >
            <option value="">All Date Categories</option>
            {Array.from(new Set(events.map((ev) => ev.event_category || "investigation_date"))).map((ec) => (
              <option key={ec} value={ec}>
                {ec.replace(/_/g, " ")}
              </option>
            ))}
          </select>

          <select
            className="select"
            aria-label="Filter timeline event type"
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            style={{ width: "auto" }}
          >
            <option value="">All Event Types</option>
            {Array.from(new Set(events.map((ev) => ev.event_type))).map((et) => (
              <option key={et} value={et}>
                {et.replace(/_/g, " ")}
              </option>
            ))}
          </select>
        </div>
      </div>

      {isLoading ? (
        <div className="surface-panel" style={{ padding: "1.5rem", color: "#A0A0A0" }}>
          Reconstructing chronological timeline from documented records...
        </div>
      ) : filtered.length === 0 ? (
        <div className="surface-panel" style={{ padding: "2rem", color: "#A0A0A0" }}>
          No documented events available.
        </div>
      ) : (
        <div style={{ position: "relative", paddingLeft: "1.5rem", borderLeft: "2px solid #2C2C2C", display: "flex", flexDirection: "column", gap: "1rem" }}>
          {filtered.map((ev) => (
            <div key={ev.id} className="surface-panel" style={{ padding: "1.15rem", position: "relative" }}>
              <span
                style={{
                  position: "absolute",
                  left: "-1.95rem",
                  top: "1.35rem",
                  width: "12px",
                  height: "12px",
                  borderRadius: "50%",
                  backgroundColor: ev.has_date_discrepancy ? "#D90416" : "#FFFFFF",
                  border: "2px solid #080808",
                }}
              />

              <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "flex-start", gap: "0.65rem" }}>
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem", alignItems: "center" }}>
                  <span className="badge badge-crimson">
                    <Calendar size={11} /> {ev.event_date_raw || "Date not established."}
                  </span>
                  <span className="badge badge-neutral">
                    <Clock size={11} /> {ev.event_time_raw || "Time not established."}
                  </span>
                  <span className="badge badge-neutral">
                    Precision: {ev.date_precision}
                  </span>
                  {ev.event_category && (
                    <span className="badge badge-neutral">{ev.event_category.replace(/_/g, " ")}</span>
                  )}
                  <span className="badge badge-neutral">{ev.event_type.replace(/_/g, " ")}</span>
                  <span className="badge badge-neutral">{ev.epistemic_status.replace(/_/g, " ")}</span>
                  {ev.has_date_discrepancy && (
                    <span className="badge badge-warning">
                      <AlertTriangle size={11} /> Date Discrepancy Flagged
                    </span>
                  )}
                </div>

                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ fontSize: "0.75rem", padding: "0.35rem 0.65rem" }}
                  onClick={() =>
                    setModalTarget({
                      documentId: ev.document_id,
                      filename: docName(ev.document_id),
                      pageNumber: ev.page_number,
                      passage: ev.description,
                    })
                  }
                >
                  <BookOpen size={12} /> {docName(ev.document_id)} · p.{ev.page_number}
                </button>
              </div>

              <p style={{ fontSize: "0.9rem", color: "#F2F2F2", marginTop: "0.65rem", lineHeight: 1.55 }}>
                {ev.description}
              </p>

              {ev.discrepancy_note && (
                <div style={{ marginTop: "0.5rem", fontSize: "0.78rem", color: "#FDE047" }}>
                  Discrepancy Note: {ev.discrepancy_note}
                </div>
              )}

              {(ev.related_people.length > 0 || ev.related_evidence.length > 0) && (
                <div style={{ marginTop: "0.65rem", fontSize: "0.76rem", color: "#A0A0A0" }}>
                  {ev.related_people.length > 0 && `People: ${ev.related_people.join(", ")} `}
                  {ev.related_evidence.length > 0 && `· Evidence: ${ev.related_evidence.join(", ")}`}
                </div>
              )}
            </div>
          ))}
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
