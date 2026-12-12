import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Activity, CheckCircle2, FilePlus, GitBranch } from "lucide-react";
import { api } from "../../api/client";
import { EmptyCasePrompt } from "../../components/EmptyCasePrompt";
import { useCaseContext } from "../../context/CaseContext";

export const EvolutionPage: React.FC = () => {
  const { activeCaseId, activeCase } = useCaseContext();

  const { data: reports = [], isLoading } = useQuery({
    queryKey: ["case-evolution", activeCaseId],
    queryFn: () => api.getEvolution(activeCaseId!),
    enabled: Boolean(activeCaseId),
  });

  if (!activeCaseId || !activeCase) {
    return <EmptyCasePrompt />;
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1.4rem" }}>
      <div>
        <div style={{ fontSize: "0.7rem", letterSpacing: "0.14em", textTransform: "uppercase", color: "#D90416" }}>
          Incremental Case Intelligence
        </div>
        <h1 className="font-serif" style={{ fontSize: "1.75rem", marginTop: "0.25rem" }}>
          Live Evidence Evolution — {activeCase.title}
        </h1>
        <p style={{ fontSize: "0.86rem", color: "#A0A0A0", marginTop: "0.25rem" }}>
          Tracks exact deltas generated whenever a new document enters the investigation: new observations, new
          supported connections, resolved gaps, and newly surfaced warnings.
        </p>
      </div>

      {isLoading ? (
        <div className="surface-panel" style={{ padding: "1.5rem", color: "#A0A0A0" }}>
          Loading incremental evolution reports...
        </div>
      ) : reports.length === 0 ? (
        <div className="surface-panel" style={{ padding: "2rem", color: "#A0A0A0" }}>
          No evidence evolution reports recorded yet. Upload documents to observe live case evolution.
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
          {reports.map((rep) => (
            <article key={rep.id} className="surface-panel" style={{ padding: "1.3rem", display: "flex", flexDirection: "column", gap: "0.9rem" }}>
              <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: "0.5rem" }}>
                <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                  <Activity size={16} color="#D90416" />
                  <h2 className="font-serif" style={{ fontSize: "1.1rem" }}>
                    Trigger Document: {rep.trigger_filename}
                  </h2>
                </div>
                <span className="font-mono" style={{ fontSize: "0.75rem", color: "#A0A0A0" }}>
                  {new Date(rep.created_at).toLocaleString()}
                </span>
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: "0.75rem" }}>
                <div style={{ padding: "0.75rem", backgroundColor: "#121212", border: "1px solid #262626", borderRadius: "3px" }}>
                  <div style={{ fontSize: "0.72rem", color: "#A0A0A0" }}>Newly Extracted</div>
                  <div className="font-mono" style={{ fontSize: "1rem", marginTop: "0.25rem" }}>
                    {Object.entries(rep.newly_extracted_observations)
                      .map(([k, v]) => `${k}: ${v}`)
                      .join(" · ") || "0"}
                  </div>
                </div>
                <div style={{ padding: "0.75rem", backgroundColor: "#121212", border: "1px solid #262626", borderRadius: "3px" }}>
                  <div style={{ fontSize: "0.72rem", color: "#A0A0A0", display: "flex", alignItems: "center", gap: "0.3rem" }}>
                    <GitBranch size={12} color="#D90416" /> New Relationships
                  </div>
                  <div className="font-mono" style={{ fontSize: "1.2rem", marginTop: "0.2rem" }}>
                    {rep.newly_supported_relationships.length}
                  </div>
                </div>
                <div style={{ padding: "0.75rem", backgroundColor: "#121212", border: "1px solid #262626", borderRadius: "3px" }}>
                  <div style={{ fontSize: "0.72rem", color: "#A0A0A0", display: "flex", alignItems: "center", gap: "0.3rem" }}>
                    <CheckCircle2 size={12} color="#22C55E" /> Resolved Gaps
                  </div>
                  <div className="font-mono" style={{ fontSize: "1.2rem", marginTop: "0.2rem", color: "#86EFAC" }}>
                    {rep.resolved_workspace_gaps.length}
                  </div>
                </div>
                <div style={{ padding: "0.75rem", backgroundColor: "#121212", border: "1px solid #262626", borderRadius: "3px" }}>
                  <div style={{ fontSize: "0.72rem", color: "#A0A0A0", display: "flex", alignItems: "center", gap: "0.3rem" }}>
                    <FilePlus size={12} color="#A0A0A0" /> Remaining Gaps
                  </div>
                  <div className="font-mono" style={{ fontSize: "1.2rem", marginTop: "0.2rem" }}>
                    {rep.remaining_workspace_gaps.length}
                  </div>
                </div>
              </div>

              {rep.resolved_workspace_gaps.length > 0 && (
                <div style={{ fontSize: "0.82rem", color: "#86EFAC" }}>
                  Resolved gaps:{" "}
                  {rep.resolved_workspace_gaps
                    .map((g) => String(g.description || g.gap_id || "Gap"))
                    .join("; ")}
                </div>
              )}

              {rep.newly_detected_inconsistencies.length > 0 && (
                <div style={{ fontSize: "0.82rem", color: "#FDE047" }}>
                  New potential inconsistencies surfaced: {rep.newly_detected_inconsistencies.length}
                </div>
              )}

              {rep.processing_warnings.length > 0 && (
                <div style={{ fontSize: "0.78rem", color: "#FCA5A5" }}>
                  Warnings: {rep.processing_warnings.map((w) => JSON.stringify(w)).join(" · ")}
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </div>
  );
};
