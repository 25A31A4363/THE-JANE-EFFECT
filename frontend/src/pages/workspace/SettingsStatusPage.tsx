import React from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Cpu, RefreshCw, ShieldAlert, XCircle } from "lucide-react";
import { api } from "../../api/client";

export const SettingsStatusPage: React.FC = () => {
  const queryClient = useQueryClient();

  const { data: readiness, isLoading: loadingReady, isFetching: fetchingReady } = useQuery({
    queryKey: ["system-ready"],
    queryFn: api.ready,
  });

  const { data: aiStatus, isLoading: loadingAi } = useQuery({
    queryKey: ["system-ai-status"],
    queryFn: api.aiStatus,
  });

  const { data: health } = useQuery({
    queryKey: ["system-health"],
    queryFn: api.health,
  });

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1.5rem" }}>
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "flex-end", gap: "1rem" }}>
        <div>
          <div style={{ fontSize: "0.7rem", letterSpacing: "0.14em", textTransform: "uppercase", color: "#D90416" }}>
            Diagnostics & Runtime Health
          </div>
          <h1 className="font-serif" style={{ fontSize: "1.75rem", marginTop: "0.25rem" }}>
            System Settings & Readiness
          </h1>
          <p style={{ fontSize: "0.86rem", color: "#A0A0A0", marginTop: "0.25rem" }}>
            Live backend diagnostic status across database, vector store, embeddings, Ollama AI, OCR, and background worker.
          </p>
        </div>

        <button
          type="button"
          className="btn btn-secondary"
          disabled={fetchingReady}
          onClick={() => {
            queryClient.invalidateQueries({ queryKey: ["system-ready"] });
            queryClient.invalidateQueries({ queryKey: ["system-ai-status"] });
            queryClient.invalidateQueries({ queryKey: ["system-health"] });
          }}
        >
          <RefreshCw size={14} /> {fetchingReady ? "Probing Backend..." : "Refresh Diagnostics"}
        </button>
      </div>

      {/* AI Provider Card */}
      <section className="surface-panel" style={{ padding: "1.35rem" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.9rem" }}>
          <h2 className="font-serif" style={{ fontSize: "1.15rem", display: "flex", alignItems: "center", gap: "0.5rem" }}>
            <Cpu size={17} color="#D90416" /> AI Provider Configuration
          </h2>
          {aiStatus && (
            <span className={`badge ${aiStatus.available ? "badge-success" : "badge-warning"}`}>
              {aiStatus.available ? "Available" : "Retrieval-Only Fallback"}
            </span>
          )}
        </div>

        {loadingAi ? (
          <p style={{ color: "#A0A0A0", fontSize: "0.84rem" }}>Checking AI provider status...</p>
        ) : aiStatus ? (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: "0.85rem" }}>
            <div style={{ padding: "0.8rem", backgroundColor: "#121212", border: "1px solid #262626", borderRadius: "3px" }}>
              <div style={{ fontSize: "0.72rem", color: "#A0A0A0" }}>Active Provider</div>
              <div className="font-mono" style={{ fontSize: "0.95rem", marginTop: "0.2rem" }}>
                {aiStatus.active_provider}
              </div>
            </div>
            <div style={{ padding: "0.8rem", backgroundColor: "#121212", border: "1px solid #262626", borderRadius: "3px" }}>
              <div style={{ fontSize: "0.72rem", color: "#A0A0A0" }}>Model</div>
              <div className="font-mono" style={{ fontSize: "0.95rem", marginTop: "0.2rem" }}>
                {aiStatus.model_name}
              </div>
            </div>
            <div style={{ padding: "0.8rem", backgroundColor: "#121212", border: "1px solid #262626", borderRadius: "3px" }}>
              <div style={{ fontSize: "0.72rem", color: "#A0A0A0" }}>Execution Mode</div>
              <div className="font-mono" style={{ fontSize: "0.95rem", marginTop: "0.2rem" }}>
                {aiStatus.execution_mode}
              </div>
            </div>
            <div style={{ padding: "0.8rem", backgroundColor: "#121212", border: "1px solid #262626", borderRadius: "3px" }}>
              <div style={{ fontSize: "0.72rem", color: "#A0A0A0" }}>Cloud Data Sharing</div>
              <div className="font-mono" style={{ fontSize: "0.95rem", marginTop: "0.2rem" }}>
                {aiStatus.cloud_processing_allowed ? "Explicitly Enabled" : "Disabled (Local Only)"}
              </div>
            </div>
          </div>
        ) : null}

        {aiStatus?.configuration_errors && aiStatus.configuration_errors.length > 0 && (
          <div style={{ marginTop: "0.85rem", fontSize: "0.82rem", color: "#FDE047" }}>
            Configuration Notes: {aiStatus.configuration_errors.join(" · ")}
          </div>
        )}
      </section>

      {/* Readiness Checklist */}
      <section className="surface-panel" style={{ padding: "1.35rem" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
          <h2 className="font-serif" style={{ fontSize: "1.15rem" }}>
            Backend Readiness Matrix{" "}
            {readiness
              ? `(${readiness.passed_checks ?? Object.values(readiness.checks || {}).filter((c) => Boolean(c.ok ?? c.available)).length}/${
                  readiness.total_checks ?? Object.keys(readiness.checks || {}).length
                } Passing)`
              : ""}
          </h2>
          {readiness && (
            <span
              className={`badge ${
                readiness.status === "ready"
                  ? "badge-success"
                  : readiness.status === "degraded"
                  ? "badge-warning"
                  : "badge-crimson"
              }`}
            >
              {readiness.status.toUpperCase()}
            </span>
          )}
        </div>

        {loadingReady ? (
          <p style={{ color: "#A0A0A0", fontSize: "0.84rem" }}>Running backend readiness diagnostics...</p>
        ) : readiness ? (
          <>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "0.75rem" }}>
              {Object.entries(readiness.checks).map(([key, check]) => {
                const ok = Boolean(check.ok ?? check.available);
                const detail = String(
                  check.detail ||
                    check.error ||
                    (check.model_name ? `${check.active_provider}: ${check.model_name}` : "") ||
                    (check.model ? String(check.model) : "") ||
                    (check.backend ? String(check.backend) : "") ||
                    (check.mode ? String(check.mode) : "") ||
                    (check.indexed_chunks !== undefined ? `Indexed chunks: ${check.indexed_chunks}` : "") ||
                    (key === "ocr" && !ok ? "Tesseract binary not installed on host" : "") ||
                    ""
                );
                return (
                  <div
                    key={key}
                    style={{
                      padding: "0.85rem",
                      backgroundColor: "#121212",
                      border: `1px solid ${ok ? "#262626" : "rgba(234, 179, 8, 0.45)"}`,
                      borderRadius: "3px",
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "flex-start",
                      gap: "0.5rem",
                    }}
                  >
                    <div>
                      <div style={{ fontSize: "0.82rem", fontWeight: 600, textTransform: "capitalize" }}>
                        {key.replace(/_/g, " ")}
                      </div>
                      {detail && <div style={{ fontSize: "0.74rem", color: "#A0A0A0", marginTop: "0.25rem" }}>{detail}</div>}
                    </div>
                    {ok ? <CheckCircle2 size={16} color="#22C55E" /> : <XCircle size={16} color="#EAB308" />}
                  </div>
                );
              })}
            </div>

            {readiness.warnings.length > 0 && (
              <div
                style={{
                  marginTop: "1rem",
                  padding: "0.85rem",
                  backgroundColor: "rgba(234, 179, 8, 0.08)",
                  border: "1px solid rgba(234, 179, 8, 0.3)",
                  borderRadius: "3px",
                  fontSize: "0.8rem",
                  color: "#FDE047",
                  display: "flex",
                  gap: "0.5rem",
                }}
              >
                <ShieldAlert size={16} style={{ flexShrink: 0, marginTop: "2px" }} />
                <div>{readiness.warnings.join(" ")}</div>
              </div>
            )}
          </>
        ) : null}

        {health && (
          <div style={{ marginTop: "1rem", fontSize: "0.76rem", color: "#888888" }}>
            Backend Build: {health.app} v{health.version} · DB Engine: {health.database_backend}
          </div>
        )}
      </section>
    </div>
  );
};
