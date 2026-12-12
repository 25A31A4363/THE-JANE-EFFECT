import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Copy, KeyRound, ShieldAlert, UserCheck, UserX } from "lucide-react";
import { api, ApiError } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import type { UserRole } from "../../types/api";

export const AdminConsolePage: React.FC = () => {
  const { user, pushNotification } = useAuth();
  const queryClient = useQueryClient();

  const [limitInput, setLimitInput] = useState<string>("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteName, setInviteName] = useState("");
  const [inviteRole, setInviteRole] = useState<Exclude<UserRole, "admin">>("investigator");
  const [createdToken, setCreatedToken] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const isAdmin = user?.role === "admin";

  const { data: settings } = useQuery({
    queryKey: ["admin-settings"],
    queryFn: api.adminGetSettings,
    enabled: isAdmin,
  });

  const { data: users = [] } = useQuery({
    queryKey: ["admin-users"],
    queryFn: api.adminListUsers,
    enabled: isAdmin,
  });

  const { data: invitations = [] } = useQuery({
    queryKey: ["admin-invitations"],
    queryFn: api.adminListInvitations,
    enabled: isAdmin,
  });

  const { data: auditLogs = [] } = useQuery({
    queryKey: ["admin-audit"],
    queryFn: api.adminAuditLogs,
    enabled: isAdmin,
  });

  const invalidateAdmin = () => {
    queryClient.invalidateQueries({ queryKey: ["admin-users"] });
    queryClient.invalidateQueries({ queryKey: ["admin-settings"] });
    queryClient.invalidateQueries({ queryKey: ["admin-invitations"] });
    queryClient.invalidateQueries({ queryKey: ["admin-audit"] });
  };

  const approveMutation = useMutation({
    mutationFn: (id: string) => api.adminApproveUser(id),
    onSuccess: (u) => {
      setError(null);
      invalidateAdmin();
      pushNotification({ title: "User Approved", detail: `${u.username} activated as ${u.role}.`, kind: "info" });
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Approval failed."),
  });

  const rejectMutation = useMutation({
    mutationFn: (id: string) => api.adminRejectUser(id),
    onSuccess: () => {
      setError(null);
      invalidateAdmin();
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Rejection failed."),
  });

  const revokeMutation = useMutation({
    mutationFn: (id: string) => api.adminRevokeUser(id),
    onSuccess: () => {
      setError(null);
      invalidateAdmin();
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Revocation failed."),
  });

  const limitMutation = useMutation({
    mutationFn: (n: number) => api.adminUpdateInvestigatorLimit(n),
    onSuccess: (res) => {
      setError(null);
      setLimitInput("");
      invalidateAdmin();
      pushNotification({
        title: "Investigator Capacity Updated",
        detail: `MAX_INVESTIGATORS set to ${res.max_investigators}.`,
        kind: "info",
      });
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Failed to update limit."),
  });

  const inviteMutation = useMutation({
    mutationFn: () =>
      api.adminCreateInvitation({
        email: inviteEmail.trim(),
        full_name: inviteName.trim(),
        role: inviteRole,
      }),
    onSuccess: (inv) => {
      setError(null);
      setCreatedToken(inv.invitation_token || null);
      setInviteEmail("");
      setInviteName("");
      invalidateAdmin();
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : "Failed to create invitation."),
  });

  if (!isAdmin) {
    return (
      <div className="surface-panel" style={{ padding: "2rem", borderColor: "#D90416" }}>
        <ShieldAlert size={24} color="#D90416" />
        <h1 className="font-serif" style={{ fontSize: "1.4rem", marginTop: "0.5rem" }}>
          Administrator Access Required
        </h1>
        <p style={{ color: "#A0A0A0", fontSize: "0.86rem" }}>
          Only platform administrators may approve pending investigators, issue invitation tokens, or modify investigator capacity.
        </p>
      </div>
    );
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1.4rem" }}>
      <div>
        <div style={{ fontSize: "0.7rem", letterSpacing: "0.14em", textTransform: "uppercase", color: "#D90416" }}>
          Platform Access & Capacity Control
        </div>
        <h1 className="font-serif" style={{ fontSize: "1.75rem", marginTop: "0.25rem" }}>
          Administrator Console
        </h1>
        <p style={{ fontSize: "0.86rem", color: "#A0A0A0", marginTop: "0.25rem" }}>
          Manage investigator registrations, invitation tokens, and active investigator capacity. Administrators do not
          bypass case confidentiality unless explicitly assigned as case members.
        </p>
      </div>

      {error && (
        <div role="alert" className="surface-panel" style={{ padding: "0.85rem 1rem", borderColor: "#D90416", color: "#FCA5A5", fontSize: "0.84rem" }}>
          {error}
        </div>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: "1rem" }}>
        <section className="surface-panel" style={{ padding: "1.25rem" }}>
          <h2 className="font-serif" style={{ fontSize: "1.12rem", marginBottom: "0.5rem" }}>
            Investigator Capacity
          </h2>
          <div style={{ fontSize: "1.6rem", fontWeight: 700, color: "#FFFFFF", marginBottom: "0.35rem" }}>
            {settings ? `${settings.active_investigators} / ${settings.max_investigators}` : "..."}
          </div>
          <p style={{ fontSize: "0.8rem", color: "#A0A0A0", marginBottom: "0.85rem" }}>
            Analysts and Viewers are exempt from investigator capacity limits.
          </p>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const parsed = Number(limitInput);
              if (Number.isInteger(parsed) && parsed >= 1) limitMutation.mutate(parsed);
            }}
            style={{ display: "flex", gap: "0.5rem" }}
          >
            <input
              type="number"
              min={1}
              max={100}
              className="input"
              placeholder={String(settings?.max_investigators ?? 5)}
              value={limitInput}
              onChange={(e) => setLimitInput(e.target.value)}
            />
            <button type="submit" className="btn btn-primary" disabled={limitMutation.isPending}>
              Update Limit
            </button>
          </form>
        </section>

        <section className="surface-panel" style={{ padding: "1.25rem" }}>
          <h2 className="font-serif" style={{ fontSize: "1.12rem", marginBottom: "0.65rem" }}>
            Issue Role Invitation
          </h2>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              inviteMutation.mutate();
            }}
            style={{ display: "flex", flexDirection: "column", gap: "0.55rem" }}
          >
            <input
              className="input"
              type="email"
              placeholder="Recipient email"
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              required
            />
            <div style={{ display: "flex", gap: "0.5rem" }}>
              <input
                className="input"
                type="text"
                placeholder="Full name"
                value={inviteName}
                onChange={(e) => setInviteName(e.target.value)}
                required
              />
              <select className="select" value={inviteRole} onChange={(e) => setInviteRole(e.target.value as Exclude<UserRole, "admin">)}>
                <option value="investigator">Investigator</option>
                <option value="analyst">Analyst</option>
                <option value="viewer">Viewer</option>
              </select>
            </div>
            <button type="submit" className="btn btn-primary" disabled={inviteMutation.isPending}>
              <KeyRound size={14} /> Generate Invitation Token
            </button>
          </form>

          {createdToken && (
            <div style={{ marginTop: "0.75rem", padding: "0.65rem", backgroundColor: "#141414", border: "1px solid #D90416", fontSize: "0.76rem" }}>
              <div style={{ color: "#FCA5A5", marginBottom: "0.25rem" }}>One-time Invitation Token:</div>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "0.4rem" }}>
                <code style={{ wordBreak: "break-all" }}>{createdToken}</code>
                <button
                  type="button"
                  className="btn-icon"
                  onClick={() => navigator.clipboard?.writeText(createdToken)}
                  aria-label="Copy token"
                >
                  <Copy size={13} />
                </button>
              </div>
            </div>
          )}
        </section>
      </div>

      <section className="surface-panel" style={{ padding: "1.25rem" }}>
        <h2 className="font-serif" style={{ fontSize: "1.15rem", marginBottom: "0.85rem" }}>
          Registered Users ({users.length})
        </h2>
        <div style={{ display: "flex", flexDirection: "column", gap: "0.55rem" }}>
          {users.map((u) => (
            <div
              key={u.id}
              style={{
                display: "flex",
                flexWrap: "wrap",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "0.75rem",
                padding: "0.75rem",
                backgroundColor: "#121212",
                border: "1px solid #262626",
                borderRadius: "3px",
              }}
            >
              <div>
                <div style={{ fontWeight: 600, fontSize: "0.88rem" }}>
                  {u.full_name} <span style={{ color: "#A0A0A0", fontWeight: 400 }}>@{u.username}</span>
                </div>
                <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap", marginTop: "0.3rem" }}>
                  <span className="badge badge-neutral">{u.role}</span>
                  {u.requested_role && <span className="badge badge-crimson">Requested: {u.requested_role}</span>}
                  <span className={`badge ${u.approval_status === "approved" && u.is_active ? "badge-success" : "badge-warning"}`}>
                    {u.approval_status || (u.is_active ? "approved" : "inactive")}
                  </span>
                </div>
              </div>
              <div style={{ display: "flex", gap: "0.4rem" }}>
                {u.approval_status === "pending" && (
                  <>
                    <button type="button" className="btn btn-primary" style={{ fontSize: "0.74rem", padding: "0.35rem 0.65rem" }} onClick={() => approveMutation.mutate(u.id)}>
                      <UserCheck size={13} /> Approve
                    </button>
                    <button type="button" className="btn btn-secondary" style={{ fontSize: "0.74rem", padding: "0.35rem 0.65rem" }} onClick={() => rejectMutation.mutate(u.id)}>
                      <UserX size={13} /> Reject
                    </button>
                  </>
                )}
                {u.is_active && u.id !== user?.id && (
                  <button type="button" className="btn btn-secondary" style={{ fontSize: "0.74rem", padding: "0.35rem 0.65rem" }} onClick={() => revokeMutation.mutate(u.id)}>
                    Revoke Access
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      </section>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: "1rem" }}>
        <section className="surface-panel" style={{ padding: "1.25rem" }}>
          <h2 className="font-serif" style={{ fontSize: "1.08rem", marginBottom: "0.75rem" }}>
            Invitations ({invitations.length})
          </h2>
          {invitations.slice(0, 8).map((inv) => (
            <div key={inv.id} style={{ padding: "0.5rem 0", borderTop: "1px solid #222222", fontSize: "0.78rem", display: "flex", justifyContent: "space-between" }}>
              <span>{inv.full_name} ({inv.role})</span>
              <span style={{ color: inv.used_at ? "#22C55E" : "#EAB308" }}>
                {inv.used_at ? <><Check size={12} /> Redeemed by {inv.used_by}</> : "Active Invite"}
              </span>
            </div>
          ))}
        </section>

        <section className="surface-panel" style={{ padding: "1.25rem" }}>
          <h2 className="font-serif" style={{ fontSize: "1.08rem", marginBottom: "0.75rem" }}>
            Platform Audit Log ({auditLogs.length})
          </h2>
          {auditLogs.slice(0, 10).map((log, i) => (
            <div key={String(log.id || i)} style={{ padding: "0.45rem 0", borderTop: "1px solid #222222", fontSize: "0.76rem", color: "#B8B8B8" }}>
              <strong style={{ color: "#FFFFFF" }}>{String(log.action)}</strong> · {String(log.username || "system")} · {new Date(String(log.created_at)).toLocaleString()}
            </div>
          ))}
        </section>
      </div>
    </div>
  );
};
