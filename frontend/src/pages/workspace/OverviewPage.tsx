import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Clock,
  FileText,
  GitBranch,
  MessageSquare,
  Plus,
  RefreshCw,
  Scale,
} from "lucide-react";
import { api } from "../../api/client";
import { EmptyCasePrompt } from "../../components/EmptyCasePrompt";
import { useAuth } from "../../context/AuthContext";
import { useCaseContext } from "../../context/CaseContext";

export const OverviewPage: React.FC = () => {
  const { activeCaseId, activeCase } = useCaseContext();
  const { user, pushNotification } = useAuth();
  const queryClient = useQueryClient();
  const isInvestigator = user?.role === "investigator";
  const isViewer = user?.role === "viewer";

  const [noteTitle, setNoteTitle] = useState("");
  const [noteContent, setNoteContent] = useState("");

  const { data: summary, isLoading: loadingSummary } = useQuery({
    queryKey: ["case-summary", activeCaseId],
    queryFn: () => api.getSummary(activeCaseId!),
    enabled: Boolean(activeCaseId),
    refetchInterval: 10000,
  });

  const { data: evolution = [] } = useQuery({
    queryKey: ["case-evolution", activeCaseId],
    queryFn: () => api.getEvolution(activeCaseId!),
    enabled: Boolean(activeCaseId) && !isViewer,
    refetchInterval: 10000,
  });

  const { data: notes = [] } = useQuery({
    queryKey: ["case-notes", activeCaseId],
    queryFn: () => api.listNotes(activeCaseId!),
    enabled: Boolean(activeCaseId) && !isViewer,
    refetchInterval: 10000,
  });

  const analyzeMutation = useMutation({
    mutationFn: () => api.runAnalysis(activeCaseId!),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["case-summary", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["case-contradictions", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["case-missing", activeCaseId] });
      pushNotification({
        title: "Case Analysis Refreshed",
        detail: "Contradictions and Blind Spot engines re-evaluated active documents.",
        kind: "info",
      });
    },
  });

  const addNoteMutation = useMutation({
    mutationFn: () =>
      api.createNote(activeCaseId!, {
        title: noteTitle.trim(),
        content: noteContent.trim(),
      }),
    onSuccess: () => {
      setNoteTitle("");
      setNoteContent("");
      queryClient.invalidateQueries({ queryKey: ["case-notes", activeCaseId] });
    },
  });

  if (!activeCaseId || !activeCase) {
    return <EmptyCasePrompt />;
  }

  const metrics = summary
    ? [
        { label: "Documents Processed", value: summary.documents_processed, to: "/workspace/documents", icon: <FileText size={16} color="#D90416" /> },
        { label: "Extracted Pages", value: summary.total_pages, to: "/workspace/documents", icon: <FileText size={16} color="#A0A0A0" /> },
        { label: "Timeline Events", value: summary.timeline_events, to: "/workspace/timeline", icon: <Clock size={16} color="#D90416" /> },
        { label: "Connections (Verified)", value: `${summary.connections_total} (${summary.connections_verified})`, to: "/workspace/connections", icon: <GitBranch size={16} color="#D90416" /> },
        { label: "Potential Inconsistencies", value: summary.contradiction_count, to: "/workspace/contradictions", icon: <Scale size={16} color="#D90416" /> },
        { label: "Workspace Gaps", value: summary.missing_information_count, to: "/workspace/blind-spots", icon: <AlertTriangle size={16} color="#D90416" /> },
      ]
    : [];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1.5rem" }}>
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "space-between",
          alignItems: "flex-end",
          gap: "1rem",
        }}
      >
        <div>
          <div style={{ fontSize: "0.7rem", letterSpacing: "0.14em", textTransform: "uppercase", color: "#D90416" }}>
            {activeCase.district}, {activeCase.state} · {activeCase.country}
          </div>
          <h1 className="font-serif" style={{ fontSize: "1.75rem", marginTop: "0.25rem" }}>
            {activeCase.title}
          </h1>
          <p style={{ fontSize: "0.86rem", color: "#A0A0A0", marginTop: "0.3rem", maxWidth: "740px" }}>
            {activeCase.description || "Isolated criminal investigation workspace."}
          </p>
        </div>

        <div style={{ display: "flex", gap: "0.65rem", flexWrap: "wrap" }}>
          {isInvestigator && (
            <>
              <button
                type="button"
                className="btn btn-secondary"
                disabled={analyzeMutation.isPending}
                onClick={() => analyzeMutation.mutate()}
              >
                <RefreshCw size={14} /> {analyzeMutation.isPending ? "Re-analyzing..." : "Run Analysis Pass"}
              </button>
              <Link to="/workspace/documents" className="btn btn-secondary">
                Upload Documents
              </Link>
            </>
          )}
          {isViewer ? (
            <>
              <Link to="/workspace/timeline" className="btn btn-secondary">
                Approved Timeline
              </Link>
              <Link to="/workspace/reports" className="btn btn-primary">
                Shared PDF Reports <ArrowRight size={14} />
              </Link>
            </>
          ) : (
            <Link to="/workspace/ask-jane" className="btn btn-primary">
              <MessageSquare size={14} /> Ask Jane <ArrowRight size={14} />
            </Link>
          )}
        </div>
      </div>

      {loadingSummary ? (
        <div className="surface-panel" style={{ padding: "1.5rem", color: "#A0A0A0" }}>
          Loading actual case record summary...
        </div>
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: "0.9rem" }}>
          {metrics.map((m) => (
            <Link
              key={m.label}
              to={m.to}
              className="surface-panel"
              style={{
                padding: "1.1rem 1.2rem",
                textDecoration: "none",
                color: "inherit",
                display: "flex",
                flexDirection: "column",
                gap: "0.5rem",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span style={{ fontSize: "0.75rem", color: "#A0A0A0" }}>{m.label}</span>
                {m.icon}
              </div>
              <div className="font-mono" style={{ fontSize: "1.55rem", fontWeight: 600, color: "#FFFFFF" }}>
                {m.value}
              </div>
            </Link>
          ))}
        </div>
      )}

      {summary?.disclaimer && (
        <div
          style={{
            padding: "0.85rem 1.1rem",
            backgroundColor: "#121212",
            borderLeft: "2px solid #D90416",
            borderRadius: "2px",
            fontSize: "0.8rem",
            color: "#C4C4C4",
          }}
        >
          {summary.disclaimer}
        </div>
      )}

      {!isViewer && (
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(360px, 1fr))", gap: "1.25rem" }}>
        <section className="surface-panel" style={{ padding: "1.35rem" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
            <h2 className="font-serif" style={{ fontSize: "1.1rem", display: "flex", alignItems: "center", gap: "0.5rem" }}>
              <Activity size={16} color="#D90416" /> Recent Live Evidence Evolution
            </h2>
            <Link to="/workspace/evolution" style={{ fontSize: "0.78rem", color: "#D90416", textDecoration: "none" }}>
              View all →
            </Link>
          </div>
          {evolution.length === 0 ? (
            <p style={{ fontSize: "0.84rem", color: "#A0A0A0" }}>
              Upload a document to generate incremental observation deltas and gap resolution reports.
            </p>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
              {evolution.slice(0, 3).map((ev) => (
                <div
                  key={ev.id}
                  style={{
                    padding: "0.85rem",
                    backgroundColor: "#141414",
                    border: "1px solid #262626",
                    borderRadius: "3px",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.82rem", fontWeight: 600 }}>
                    <span>{ev.trigger_filename}</span>
                    <span className="font-mono" style={{ fontSize: "0.72rem", color: "#A0A0A0" }}>
                      {new Date(ev.created_at).toLocaleString()}
                    </span>
                  </div>
                  <div style={{ fontSize: "0.76rem", color: "#A0A0A0", marginTop: "0.35rem" }}>
                    Resolved gaps: {ev.resolved_workspace_gaps.length} · Remaining gaps: {ev.remaining_workspace_gaps.length} · New links:{" "}
                    {ev.newly_supported_relationships.length}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="surface-panel" style={{ padding: "1.35rem" }}>
          <h2 className="font-serif" style={{ fontSize: "1.1rem", marginBottom: "0.9rem" }}>
            Investigator Workspace Notes
          </h2>

          {isInvestigator && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!noteTitle.trim() || !noteContent.trim()) return;
              addNoteMutation.mutate();
            }}
            style={{ display: "flex", flexDirection: "column", gap: "0.65rem", marginBottom: "1rem" }}
          >
            <input
              className="input"
              placeholder="Note title..."
              value={noteTitle}
              onChange={(e) => setNoteTitle(e.target.value)}
              required
            />
            <textarea
              className="textarea"
              rows={2}
              placeholder="Record manual review observation or question (kept separate from case document evidence)..."
              value={noteContent}
              onChange={(e) => setNoteContent(e.target.value)}
              required
            />
            <button type="submit" className="btn btn-secondary" disabled={addNoteMutation.isPending} style={{ alignSelf: "flex-end" }}>
              <Plus size={14} /> {addNoteMutation.isPending ? "Saving..." : "Save Note"}
            </button>
          </form>
          )}

          {notes.length === 0 ? (
            <p style={{ fontSize: "0.82rem", color: "#777777" }}>No investigator notes recorded for this case.</p>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem", maxHeight: "220px", overflowY: "auto" }}>
              {notes.map((n) => (
                <div key={n.id} style={{ padding: "0.75rem", backgroundColor: "#141414", border: "1px solid #262626", borderRadius: "3px" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.8rem", fontWeight: 600 }}>
                    <span>{n.title}</span>
                    <span style={{ fontSize: "0.7rem", color: "#A0A0A0" }}>{n.author_username}</span>
                  </div>
                  <p style={{ fontSize: "0.78rem", color: "#B8B8B8", marginTop: "0.3rem", lineHeight: 1.45 }}>{n.content}</p>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
      )}
    </div>
  );
};
