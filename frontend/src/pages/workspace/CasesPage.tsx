import React, { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import {
  CheckCircle2,
  FolderOpen,
  MapPin,
  Plus,
  Search,
  ShieldAlert,
  X,
} from "lucide-react";
import { api, ApiError } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { useCaseContext } from "../../context/CaseContext";
import type { CaseResponse, CaseStatus, UserRole } from "../../types/api";

const CASE_STATUSES: CaseStatus[] = [
  "CREATED",
  "DOCUMENTS_UPLOADED",
  "PROCESSING",
  "UNDER_REVIEW",
  "INVESTIGATION_ONGOING",
  "SOLVED_CONFIRMED_BY_INVESTIGATOR",
  "CLOSED_BY_INVESTIGATOR",
];

export const CasesPage: React.FC = () => {
  const { user, pushNotification } = useAuth();
  const { cases, activeCaseId, setActiveCaseId, isLoadingCases, refetchCases } = useCaseContext();
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [sortBy, setSortBy] = useState<"updated" | "title" | "docs">("updated");
  const [showCreate, setShowCreate] = useState(false);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [country, setCountry] = useState("India");
  const [stateName, setStateName] = useState("West Bengal");
  const [district, setDistrict] = useState("Kolkata");
  const [incidentDate, setIncidentDate] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const [statusTarget, setStatusTarget] = useState<CaseResponse | null>(null);
  const [nextStatus, setNextStatus] = useState<CaseStatus>("UNDER_REVIEW");
  const [statusReason, setStatusReason] = useState("");
  const [manageTarget, setManageTarget] = useState<CaseResponse | null>(null);
  const [pubSummary, setPubSummary] = useState("");
  const [isPublic, setIsPublic] = useState(false);
  const [memberUsername, setMemberUsername] = useState("");
  const [memberRole, setMemberRole] = useState<UserRole>("analyst");
  const [canRestricted, setCanRestricted] = useState(false);

  const canModifyCase = user?.role === "investigator";
  const canAssignMembers = user?.role === "investigator" || user?.role === "admin";

  const createMutation = useMutation({
    mutationFn: () =>
      api.createCase({
        title: title.trim(),
        description: description.trim(),
        country: country.trim() || "India",
        state: stateName.trim() || "Unknown",
        district: district.trim() || "Unknown",
        incident_date: incidentDate.trim() || null,
      }),
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ["cases"] });
      refetchCases();
      setActiveCaseId(created.id);
      setShowCreate(false);
      setTitle("");
      setDescription("");
      setIncidentDate("");
      setFormError(null);
      pushNotification({
        title: "Case Created",
        detail: `${created.title} initialized in isolated workspace.`,
        kind: "info",
      });
    },
    onError: (err) => {
      setFormError(err instanceof ApiError ? err.message : "Failed to create investigation case.");
    },
  });

  const visibilityMutation = useMutation({
    mutationFn: () =>
      api.updateCaseVisibility(manageTarget!.id, {
        is_public: isPublic,
        public_summary: pubSummary.trim() || undefined,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["cases"] });
      queryClient.invalidateQueries({ queryKey: ["discover-cases"] });
      refetchCases();
      setManageTarget(null);
      pushNotification({ title: "Case Discovery Updated", detail: "Public visibility updated cleanly.", kind: "info" });
    },
    onError: (err) => setFormError(err instanceof ApiError ? err.message : "Unable to update visibility."),
  });

  const memberMutation = useMutation({
    mutationFn: () =>
      api.addCaseMember(manageTarget!.id, {
        username: memberUsername.trim(),
        case_role: memberRole,
        can_view_restricted: canRestricted,
      }),
    onSuccess: () => {
      setMemberUsername("");
      setManageTarget(null);
      pushNotification({ title: "Member Assigned", detail: "Case membership permissions saved.", kind: "info" });
    },
    onError: (err) => setFormError(err instanceof ApiError ? err.message : "Unable to assign member."),
  });

  const statusMutation = useMutation({
    mutationFn: () => {
      if (!statusTarget) throw new Error("No target case selected.");
      return api.updateCaseStatus(statusTarget.id, nextStatus, statusReason.trim() || undefined);
    },
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ["cases"] });
      queryClient.invalidateQueries({ queryKey: ["case-summary", updated.id] });
      refetchCases();
      setStatusTarget(null);
      setStatusReason("");
      pushNotification({
        title: "Workspace Status Updated",
        detail: `${updated.title} set to ${updated.status.replace(/_/g, " ")}.`,
        kind: "info",
      });
    },
    onError: (err) => {
      setFormError(err instanceof ApiError ? err.message : "Unable to update case status.");
    },
  });

  const filteredCases = cases
    .filter((c) => {
      if (statusFilter && c.status !== statusFilter) return false;
      const q = search.trim().toLowerCase();
      if (!q) return true;
      return (
        c.title.toLowerCase().includes(q) ||
        c.description.toLowerCase().includes(q) ||
        c.district.toLowerCase().includes(q) ||
        c.state.toLowerCase().includes(q) ||
        c.id.toLowerCase().includes(q)
      );
    })
    .sort((a, b) => {
      if (sortBy === "title") return a.title.localeCompare(b.title);
      if (sortBy === "docs") return b.document_count - a.document_count;
      return new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime();
    });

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
            Isolated Investigation Workspaces
          </div>
          <h1 className="font-serif" style={{ fontSize: "1.75rem", marginTop: "0.25rem" }}>
            Case Management
          </h1>
          <p style={{ fontSize: "0.86rem", color: "#A0A0A0", marginTop: "0.25rem" }}>
            Every case maintains strict document, evidence, graph, and conversation isolation.
          </p>
        </div>

        <div style={{ display: "flex", gap: "0.75rem", alignItems: "center", flexWrap: "wrap" }}>
          <div style={{ position: "relative" }}>
            <Search
              size={14}
              color="#777777"
              style={{ position: "absolute", left: "0.7rem", top: "50%", transform: "translateY(-50%)" }}
            />
            <input
              type="search"
              className="input"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter cases..."
              aria-label="Filter cases"
              style={{ paddingLeft: "2.1rem", width: "200px" }}
            />
          </div>
          <select
            className="select"
            aria-label="Filter cases by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            style={{ width: "auto" }}
          >
            <option value="">All Statuses</option>
            {CASE_STATUSES.map((st) => (
              <option key={st} value={st}>
                {st.replace(/_/g, " ")}
              </option>
            ))}
          </select>
          <select
            className="select"
            aria-label="Sort cases"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as "updated" | "title" | "docs")}
            style={{ width: "auto" }}
          >
            <option value="updated">Sort: Last Updated</option>
            <option value="title">Sort: Title</option>
            <option value="docs">Sort: Document Count</option>
          </select>
          <button
            type="button"
            className="btn btn-primary"
            disabled={!canModifyCase}
            onClick={() => {
              setFormError(null);
              setShowCreate(true);
            }}
          >
            <Plus size={15} /> Create Case
          </button>
        </div>
      </div>

      {formError && (
        <div
          role="alert"
          style={{
            padding: "0.8rem 1rem",
            backgroundColor: "rgba(217, 4, 22, 0.12)",
            border: "1px solid rgba(217, 4, 22, 0.45)",
            borderRadius: "4px",
            color: "#FCA5A5",
            fontSize: "0.85rem",
          }}
        >
          {formError}
        </div>
      )}

      {showCreate && (
        <div className="surface-panel" style={{ padding: "1.5rem" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
            <h2 className="font-serif" style={{ fontSize: "1.2rem" }}>
              Initialize Investigation Case
            </h2>
            <button type="button" className="btn-icon" aria-label="Close create case form" onClick={() => setShowCreate(false)}>
              <X size={15} />
            </button>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!title.trim()) {
                setFormError("Case title is required.");
                return;
              }
              createMutation.mutate();
            }}
            style={{ display: "flex", flexDirection: "column", gap: "1rem" }}
          >
            <div>
              <label htmlFor="case-title" className="field-label">
                Case Title
              </label>
              <input
                id="case-title"
                className="input"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. Case Investigation Title"
                required
              />
            </div>

            <div>
              <label htmlFor="case-description" className="field-label">
                Investigation Scope / Description
              </label>
              <textarea
                id="case-description"
                className="textarea"
                rows={3}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Document-grounded workspace scope and authorized public records summary..."
              />
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: "0.85rem" }}>
              <div>
                <label htmlFor="case-country" className="field-label">
                  Country
                </label>
                <input id="case-country" className="input" value={country} onChange={(e) => setCountry(e.target.value)} />
              </div>
              <div>
                <label htmlFor="case-state" className="field-label">
                  State
                </label>
                <input id="case-state" className="input" value={stateName} onChange={(e) => setStateName(e.target.value)} />
              </div>
              <div>
                <label htmlFor="case-district" className="field-label">
                  District
                </label>
                <input id="case-district" className="input" value={district} onChange={(e) => setDistrict(e.target.value)} />
              </div>
              <div>
                <label htmlFor="case-date" className="field-label">
                  Documented Incident Date (Optional)
                </label>
                <input
                  id="case-date"
                  type="date"
                  className="input"
                  value={incidentDate}
                  onChange={(e) => setIncidentDate(e.target.value)}
                />
              </div>
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.75rem" }}>
              <button type="button" className="btn btn-secondary" onClick={() => setShowCreate(false)}>
                Cancel
              </button>
              <button type="submit" className="btn btn-primary" disabled={createMutation.isPending}>
                {createMutation.isPending ? "Creating Case..." : "Create Investigation Case"}
              </button>
            </div>
          </form>
        </div>
      )}

      {isLoadingCases ? (
        <div className="surface-panel" style={{ padding: "2rem", color: "#A0A0A0" }}>
          Loading authorized investigation cases...
        </div>
      ) : filteredCases.length === 0 ? (
        <div className="surface-panel" style={{ padding: "2.5rem", textAlign: "center" }}>
          <h3 className="font-serif" style={{ fontSize: "1.15rem", marginBottom: "0.4rem" }}>
            {cases.length === 0 ? "No Investigation Cases Yet" : "No Matching Cases"}
          </h3>
          <p style={{ fontSize: "0.86rem", color: "#A0A0A0", marginBottom: "1rem" }}>
            {cases.length === 0
              ? "No cases registered. Create a new investigation to get started."
              : "Adjust your search filter to inspect other authorized cases."}
          </p>
          {cases.length === 0 && canModifyCase && (
            <button type="button" className="btn btn-primary" onClick={() => setShowCreate(true)}>
              <Plus size={15} /> Create First Case
            </button>
          )}
        </div>
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(360px, 1fr))", gap: "1rem" }}>
          {filteredCases.map((c) => {
            const isActive = c.id === activeCaseId;
            return (
              <div
                key={c.id}
                className="surface-panel"
                style={{
                  padding: "1.35rem",
                  borderColor: isActive ? "#D90416" : "#2D2D2D",
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "space-between",
                  gap: "1rem",
                }}
              >
                <div>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "0.5rem" }}>
                    <span
                      className={`badge ${
                        c.status.includes("SOLVED") || c.status.includes("CLOSED")
                          ? "badge-success"
                          : "badge-neutral"
                      }`}
                    >
                      {c.status.replace(/_/g, " ")}
                    </span>
                    {isActive && (
                      <span className="badge badge-crimson">
                        <CheckCircle2 size={11} /> Active Workspace
                      </span>
                    )}
                  </div>

                  <h3 className="font-serif" style={{ fontSize: "1.15rem", marginTop: "0.75rem", color: "#FFFFFF" }}>
                    {c.title}
                  </h3>
                  <p
                    style={{
                      fontSize: "0.83rem",
                      color: "#A0A0A0",
                      marginTop: "0.4rem",
                      lineHeight: 1.5,
                      display: "-webkit-box",
                      WebkitLineClamp: 2,
                      WebkitBoxOrient: "vertical",
                      overflow: "hidden",
                    }}
                  >
                    {c.description || "No case summary recorded."}
                  </p>

                  <div
                    style={{
                      display: "flex",
                      flexWrap: "wrap",
                      gap: "0.75rem",
                      marginTop: "0.85rem",
                      fontSize: "0.76rem",
                      color: "#8E8E8E",
                    }}
                  >
                    <span style={{ display: "inline-flex", alignItems: "center", gap: "0.3rem" }}>
                      <MapPin size={12} /> {c.district}, {c.state}
                    </span>
                    <span className="font-mono">Docs: {c.document_count}</span>
                    <span className="font-mono">Evidence: {c.evidence_count}</span>
                    <span className="font-mono">Links: {c.connection_count}</span>
                  </div>
                </div>

                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    paddingTop: "0.85rem",
                    borderTop: "1px solid #222222",
                    gap: "0.5rem",
                  }}
                >
                  <button
                    type="button"
                    className={isActive ? "btn btn-secondary" : "btn btn-primary"}
                    style={{ fontSize: "0.78rem", padding: "0.45rem 0.85rem" }}
                    onClick={() => {
                      setActiveCaseId(c.id);
                      navigate("/workspace/overview");
                    }}
                  >
                    <FolderOpen size={13} /> {isActive ? "Open Overview" : "Select & Open"}
                  </button>

                  <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap" }}>
                    {canAssignMembers && (
                      <button
                        type="button"
                        className="btn btn-secondary"
                        style={{ fontSize: "0.74rem", padding: "0.42rem 0.65rem" }}
                        onClick={() => {
                          setManageTarget(c);
                          setIsPublic(Boolean(c.is_public));
                          setPubSummary(c.public_summary || "");
                        }}
                      >
                        Access & Sharing
                      </button>
                    )}
                    {canModifyCase && (
                      <button
                        type="button"
                        className="btn btn-secondary"
                        style={{ fontSize: "0.76rem", padding: "0.45rem 0.75rem" }}
                        onClick={() => {
                          setStatusTarget(c);
                          setNextStatus(c.status);
                          setStatusReason("");
                        }}
                      >
                        Update Status
                      </button>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {manageTarget && (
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
          <div className="surface-panel" style={{ maxWidth: "500px", width: "100%", padding: "1.5rem", display: "flex", flexDirection: "column", gap: "1rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <h3 className="font-serif" style={{ fontSize: "1.15rem" }}>
                Discovery & Membership — {manageTarget.title}
              </h3>
              <button type="button" className="btn-icon" aria-label="Close modal" onClick={() => setManageTarget(null)}>
                <X size={15} />
              </button>
            </div>
            {canModifyCase && (
              <div style={{ display: "flex", flexDirection: "column", gap: "0.55rem", paddingBottom: "0.85rem", borderBottom: "1px solid #242424" }}>
                <label style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontSize: "0.84rem" }}>
                  <input type="checkbox" checked={isPublic} onChange={(e) => setIsPublic(e.target.checked)} />
                  <span>List approved summary in Public Case Discovery</span>
                </label>
                <textarea
                  className="textarea"
                  rows={2}
                  placeholder="Approved public case summary (never reveal confidential internal details)"
                  value={pubSummary}
                  onChange={(e) => setPubSummary(e.target.value)}
                />
                <button type="button" className="btn btn-primary" onClick={() => visibilityMutation.mutate()} disabled={visibilityMutation.isPending}>
                  Save Public Discovery Setting
                </button>
              </div>
            )}
            <div style={{ display: "flex", flexDirection: "column", gap: "0.55rem" }}>
              <div style={{ fontSize: "0.78rem", color: "#A0A0A0", fontWeight: 600 }}>Assign Case Member</div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.5rem" }}>
                <input className="input" placeholder="Username" value={memberUsername} onChange={(e) => setMemberUsername(e.target.value)} />
                <select className="select" value={memberRole} onChange={(e) => setMemberRole(e.target.value as UserRole)}>
                  <option value="analyst">Analyst (Read-Only)</option>
                  <option value="viewer">Viewer (Approved PDFs Only)</option>
                  <option value="investigator">Investigator (Capacity Checked)</option>
                </select>
              </div>
              <label style={{ display: "flex", alignItems: "center", gap: "0.45rem", fontSize: "0.8rem", color: "#A0A0A0" }}>
                <input type="checkbox" checked={canRestricted} onChange={(e) => setCanRestricted(e.target.checked)} />
                <span>Permit restricted documents</span>
              </label>
              <button type="button" className="btn btn-secondary" onClick={() => memberMutation.mutate()} disabled={!memberUsername.trim() || memberMutation.isPending}>
                Assign to Case
              </button>
            </div>
          </div>
        </div>
      )}

      {statusTarget && (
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
          <div className="surface-panel" style={{ maxWidth: "460px", width: "100%", padding: "1.5rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.75rem" }}>
              <h3 className="font-serif" style={{ fontSize: "1.15rem" }}>
                Update Workspace Case Status
              </h3>
              <button type="button" className="btn-icon" aria-label="Close modal" onClick={() => setStatusTarget(null)}>
                <X size={15} />
              </button>
            </div>
            <p style={{ fontSize: "0.82rem", color: "#A0A0A0", marginBottom: "1rem", lineHeight: 1.5 }}>
              Only authorized human investigators may mark a workspace solved or closed. Workspace status does not reflect
              official judicial proceedings.
            </p>

            <div style={{ display: "flex", flexDirection: "column", gap: "0.85rem" }}>
              <div>
                <label htmlFor="status-select" className="field-label">
                  New Workspace Status
                </label>
                <select
                  id="status-select"
                  className="select"
                  value={nextStatus}
                  onChange={(e) => setNextStatus(e.target.value as CaseStatus)}
                >
                  {CASE_STATUSES.map((s) => (
                    <option key={s} value={s}>
                      {s.replace(/_/g, " ")}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="status-reason" className="field-label">
                  Investigator Justification / Audit Note
                </label>
                <textarea
                  id="status-reason"
                  className="textarea"
                  rows={2}
                  value={statusReason}
                  onChange={(e) => setStatusReason(e.target.value)}
                  placeholder="Recorded reason for workspace status transition..."
                />
              </div>

              {(nextStatus === "SOLVED_CONFIRMED_BY_INVESTIGATOR" || nextStatus === "CLOSED_BY_INVESTIGATOR") && (
                <div
                  style={{
                    display: "flex",
                    gap: "0.5rem",
                    padding: "0.65rem",
                    backgroundColor: "rgba(217, 4, 22, 0.1)",
                    border: "1px solid rgba(217, 4, 22, 0.35)",
                    borderRadius: "3px",
                    fontSize: "0.76rem",
                    color: "#E8E8E8",
                  }}
                >
                  <ShieldAlert size={15} color="#D90416" style={{ flexShrink: 0 }} />
                  <span>This action logs an immutable investigator audit trail entry.</span>
                </div>
              )}

              <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.6rem", marginTop: "0.4rem" }}>
                <button type="button" className="btn btn-secondary" onClick={() => setStatusTarget(null)}>
                  Cancel
                </button>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={statusMutation.isPending}
                  onClick={() => statusMutation.mutate()}
                >
                  {statusMutation.isPending ? "Saving..." : "Confirm Status Change"}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
