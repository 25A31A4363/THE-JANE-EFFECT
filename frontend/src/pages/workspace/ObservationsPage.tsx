import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, Check, Search, X } from "lucide-react";
import { api } from "../../api/client";
import { EmptyCasePrompt } from "../../components/EmptyCasePrompt";
import { PdfCitationModal } from "../../components/PdfCitationModal";
import { useAuth } from "../../context/AuthContext";
import { useCaseContext } from "../../context/CaseContext";

export const ObservationsPage: React.FC = () => {
  const { activeCaseId, activeCase } = useCaseContext();
  const { user } = useAuth();
  const isInvestigator = user?.role === "investigator";
  const queryClient = useQueryClient();

  const [tab, setTab] = useState<"evidence" | "entities">("evidence");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [epistemicFilter, setEpistemicFilter] = useState("");
  const [search, setSearch] = useState("");
  const [modalTarget, setModalTarget] = useState<{
    documentId: string;
    filename: string;
    pageNumber: number;
    passage: string;
  } | null>(null);

  const { data: docs = [] } = useQuery({
    queryKey: ["case-documents", activeCaseId],
    queryFn: () => api.listDocuments(activeCaseId!),
    enabled: Boolean(activeCaseId),
  });

  const { data: evidence = [], isLoading: loadingEvidence } = useQuery({
    queryKey: ["case-evidence", activeCaseId],
    queryFn: () => api.listEvidence(activeCaseId!),
    enabled: Boolean(activeCaseId),
    refetchInterval: 10000,
  });

  const { data: entities = [], isLoading: loadingEntities } = useQuery({
    queryKey: ["case-entities", activeCaseId],
    queryFn: () => api.listEntities(activeCaseId!),
    enabled: Boolean(activeCaseId),
    refetchInterval: 10000,
  });

  const reviewEvidenceMutation = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: "VERIFIED" | "REJECTED" }) =>
      api.reviewEvidence(id, decision),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["case-evidence", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["case-summary", activeCaseId] });
    },
  });

  if (!activeCaseId || !activeCase) {
    return <EmptyCasePrompt />;
  }

  const docName = (docId: string) => docs.find((d) => d.id === docId)?.original_filename || docId;

  const filteredEvidence = evidence.filter((ev) => {
    if (categoryFilter && ev.category !== categoryFilter) return false;
    if (epistemicFilter && ev.epistemic_status !== epistemicFilter) return false;
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      ev.title.toLowerCase().includes(q) ||
      ev.description.toLowerCase().includes(q) ||
      ev.source_passage.toLowerCase().includes(q)
    );
  });

  const filteredEntities = entities.filter((ent) => {
    if (categoryFilter && ent.category !== categoryFilter) return false;
    if (epistemicFilter && ent.epistemic_status !== epistemicFilter) return false;
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      ent.name.toLowerCase().includes(q) ||
      ent.subcategory.toLowerCase().includes(q) ||
      ent.source_passage.toLowerCase().includes(q)
    );
  });

  const categories = Array.from(
    new Set(tab === "evidence" ? evidence.map((e) => e.category) : entities.map((e) => e.category))
  );
  const epistemicTypes = Array.from(
    new Set(
      tab === "evidence"
        ? evidence.map((e) => e.epistemic_status)
        : entities.map((e) => e.epistemic_status)
    )
  );

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1.4rem" }}>
      <div>
        <div style={{ fontSize: "0.7rem", letterSpacing: "0.14em", textTransform: "uppercase", color: "#D90416" }}>
          Observation Engine
        </div>
        <h1 className="font-serif" style={{ fontSize: "1.75rem", marginTop: "0.25rem" }}>
          Extracted Observations — {activeCase.title}
        </h1>
        <p style={{ fontSize: "0.86rem", color: "#A0A0A0", marginTop: "0.25rem" }}>
          Distinguishes documented facts, witness statements, allegations, expert opinions, and judicial findings.
        </p>
      </div>

      {/* Controls */}
      <div
        className="surface-panel"
        style={{
          padding: "0.95rem 1.15rem",
          display: "flex",
          flexWrap: "wrap",
          gap: "0.75rem",
          alignItems: "center",
          justifyContent: "space-between",
        }}
      >
        <div style={{ display: "flex", gap: "0.5rem" }}>
          <button
            type="button"
            className={`btn ${tab === "evidence" ? "btn-primary" : "btn-secondary"}`}
            onClick={() => {
              setTab("evidence");
              setCategoryFilter("");
            }}
          >
            Evidence & Statements ({evidence.length})
          </button>
          <button
            type="button"
            className={`btn ${tab === "entities" ? "btn-primary" : "btn-secondary"}`}
            onClick={() => {
              setTab("entities");
              setCategoryFilter("");
            }}
          >
            People, Locations & Orgs ({entities.length})
          </button>
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.6rem", alignItems: "center" }}>
          <div style={{ position: "relative" }}>
            <Search size={13} color="#777777" style={{ position: "absolute", left: "0.65rem", top: "50%", transform: "translateY(-50%)" }} />
            <input
              type="search"
              className="input"
              placeholder="Search observations..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              style={{ paddingLeft: "2rem", width: "190px", fontSize: "0.8rem" }}
            />
          </div>

          <select
            className="select"
            aria-label="Filter by category"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            style={{ width: "auto", fontSize: "0.8rem" }}
          >
            <option value="">All Categories</option>
            {categories.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>

          <select
            className="select"
            aria-label="Filter by epistemic attribution"
            value={epistemicFilter}
            onChange={(e) => setEpistemicFilter(e.target.value)}
            style={{ width: "auto", fontSize: "0.8rem" }}
          >
            <option value="">All Attributions</option>
            {epistemicTypes.map((ep) => (
              <option key={ep} value={ep}>
                {ep.replace(/_/g, " ")}
              </option>
            ))}
          </select>
        </div>
      </div>

      {tab === "evidence" ? (
        loadingEvidence ? (
          <div className="surface-panel" style={{ padding: "1.5rem", color: "#A0A0A0" }}>
            Loading evidence observations...
          </div>
        ) : filteredEvidence.length === 0 ? (
          <div className="surface-panel" style={{ padding: "2rem", color: "#A0A0A0" }}>
            No evidence items match your filters.
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: "0.85rem" }}>
            {filteredEvidence.map((ev) => (
              <div key={ev.id} className="surface-panel" style={{ padding: "1.15rem", display: "flex", flexDirection: "column", gap: "0.6rem" }}>
                <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "flex-start", gap: "0.6rem" }}>
                  <div>
                    <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem", marginBottom: "0.35rem" }}>
                      <span className="badge badge-crimson">{ev.category}</span>
                      <span className="badge badge-neutral">{ev.epistemic_status.replace(/_/g, " ")}</span>
                      <span
                        className={`badge ${
                          ev.review_status === "VERIFIED"
                            ? "badge-success"
                            : ev.review_status === "REJECTED"
                            ? "badge-crimson"
                            : "badge-warning"
                        }`}
                      >
                        {ev.review_status}
                      </span>
                      {ev.is_reference_only && <span className="badge badge-warning">Referenced Only</span>}
                    </div>
                    <h3 className="font-serif" style={{ fontSize: "1.06rem", color: "#FFFFFF" }}>
                      {ev.title}
                    </h3>
                  </div>

                  <div style={{ display: "flex", gap: "0.4rem" }}>
                    <button
                      type="button"
                      className="btn btn-secondary"
                      style={{ fontSize: "0.75rem", padding: "0.38rem 0.65rem" }}
                      onClick={() =>
                        setModalTarget({
                          documentId: ev.document_id,
                          filename: docName(ev.document_id),
                          pageNumber: ev.page_number,
                          passage: ev.source_passage,
                        })
                      }
                    >
                      <BookOpen size={12} /> {docName(ev.document_id)} · p.{ev.page_number}
                    </button>
                    {isInvestigator && (
                      <>
                        <button
                          type="button"
                          className="btn-icon"
                          title="Mark verified"
                          aria-label="Verify evidence"
                          onClick={() => reviewEvidenceMutation.mutate({ id: ev.id, decision: "VERIFIED" })}
                        >
                          <Check size={14} color="#22C55E" />
                        </button>
                        <button
                          type="button"
                          className="btn-icon"
                          title="Reject observation"
                          aria-label="Reject evidence"
                          onClick={() => reviewEvidenceMutation.mutate({ id: ev.id, decision: "REJECTED" })}
                        >
                          <X size={14} color="#D90416" />
                        </button>
                      </>
                    )}
                  </div>
                </div>

                <p style={{ fontSize: "0.86rem", color: "#D4D4D4", lineHeight: 1.55 }}>{ev.description}</p>

                {ev.recovery_location && (
                  <div style={{ fontSize: "0.76rem", color: "#A0A0A0" }}>
                    Documented Recovery Location: {ev.recovery_location}
                  </div>
                )}

                <blockquote
                  style={{
                    margin: 0,
                    padding: "0.6rem 0.85rem",
                    backgroundColor: "#111111",
                    borderLeft: "2px solid #333333",
                    fontSize: "0.78rem",
                    color: "#9E9E9E",
                    lineHeight: 1.5,
                  }}
                >
                  “{ev.source_passage}”
                </blockquote>
              </div>
            ))}
          </div>
        )
      ) : loadingEntities ? (
        <div className="surface-panel" style={{ padding: "1.5rem", color: "#A0A0A0" }}>
          Loading extracted entities...
        </div>
      ) : filteredEntities.length === 0 ? (
        <div className="surface-panel" style={{ padding: "2rem", color: "#A0A0A0" }}>
          No extracted entities match your filters.
        </div>
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(330px, 1fr))", gap: "0.9rem" }}>
          {filteredEntities.map((ent) => (
            <div key={ent.id} className="surface-panel" style={{ padding: "1.1rem", display: "flex", flexDirection: "column", gap: "0.55rem" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "0.5rem" }}>
                <div>
                  <span className="badge badge-crimson" style={{ marginRight: "0.35rem" }}>
                    {ent.category}
                  </span>
                  <span className="badge badge-neutral">{ent.subcategory}</span>
                </div>
                {ent.is_ambiguous && <span className="badge badge-warning">Ambiguous Identity</span>}
              </div>

              <h3 className="font-serif" style={{ fontSize: "1.05rem", color: "#FFFFFF" }}>
                {ent.name}
              </h3>

              <div style={{ fontSize: "0.75rem", color: "#A0A0A0" }}>
                Attribution: {ent.epistemic_status.replace(/_/g, " ")}
              </div>

              {ent.ambiguity_note && (
                <div style={{ fontSize: "0.75rem", color: "#FDE047" }}>{ent.ambiguity_note}</div>
              )}

              <p style={{ fontSize: "0.78rem", color: "#9C9C9C", lineHeight: 1.45 }}>
                “{ent.source_passage.slice(0, 180)}”
              </p>

              <button
                type="button"
                className="btn btn-secondary"
                style={{ alignSelf: "flex-start", fontSize: "0.74rem", padding: "0.35rem 0.65rem" }}
                onClick={() =>
                  setModalTarget({
                    documentId: ent.document_id,
                    filename: docName(ent.document_id),
                    pageNumber: ent.page_number,
                    passage: ent.source_passage,
                  })
                }
              >
                <BookOpen size={12} /> {docName(ent.document_id)} · p.{ent.page_number}
              </button>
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
