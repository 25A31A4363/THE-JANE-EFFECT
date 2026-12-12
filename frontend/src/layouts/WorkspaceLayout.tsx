import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  Bell,
  Clock,
  Eye,
  FileSearch,
  FileText,
  FolderKanban,
  GitBranch,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  Network,
  Scale,
  Search,
  Settings,
  Shield,
  User,
  X,
} from "lucide-react";
import { api } from "../api/client";
import { BrandLogo } from "../components/BrandLogo";
import { useAuth } from "../context/AuthContext";
import { useCaseContext } from "../context/CaseContext";
import "./WorkspaceLayout.css";

interface NavItem {
  to: string;
  label: string;
  icon: React.ReactNode;
}

const INVESTIGATOR_CORE_NAV: NavItem[] = [
  { to: "/workspace/overview", label: "Overview", icon: <LayoutDashboard size={16} /> },
  { to: "/workspace/cases", label: "Cases", icon: <FolderKanban size={16} /> },
  { to: "/workspace/ask-jane", label: "Intelligence", icon: <MessageSquare size={16} /> },
  { to: "/workspace/documents", label: "Documents", icon: <FileText size={16} /> },
];

const ENGINES_NAV: NavItem[] = [
  { to: "/workspace/observations", label: "Observations", icon: <Eye size={16} /> },
  { to: "/workspace/connections", label: "Evidence Connections", icon: <Network size={16} /> },
  { to: "/workspace/graph", label: "Evidence Graph", icon: <GitBranch size={16} /> },
  { to: "/workspace/timeline", label: "Timeline", icon: <Clock size={16} /> },
  { to: "/workspace/contradictions", label: "Contradictions", icon: <Scale size={16} /> },
  { to: "/workspace/blind-spots", label: "Blind Spots", icon: <AlertTriangle size={16} /> },
  { to: "/workspace/evolution", label: "Evidence Evolution", icon: <Activity size={16} /> },
];

const OUTPUT_NAV: NavItem[] = [
  { to: "/workspace/reports", label: "Reports", icon: <FileSearch size={16} /> },
  { to: "/workspace/settings", label: "Settings", icon: <Settings size={16} /> },
];

const VIEWER_CORE_NAV: NavItem[] = [
  { to: "/workspace/overview", label: "Overview", icon: <LayoutDashboard size={16} /> },
  { to: "/workspace/cases", label: "Cases", icon: <FolderKanban size={16} /> },
  { to: "/workspace/timeline", label: "Approved Timeline", icon: <Clock size={16} /> },
  { to: "/workspace/reports", label: "Shared PDF Reports", icon: <FileSearch size={16} /> },
  { to: "/workspace/settings", label: "Settings", icon: <Settings size={16} /> },
];

const ADMIN_CORE_NAV: NavItem[] = [
  { to: "/workspace/admin", label: "Admin Console", icon: <Shield size={16} /> },
  { to: "/workspace/cases", label: "Assigned Cases", icon: <FolderKanban size={16} /> },
  { to: "/workspace/overview", label: "Overview", icon: <LayoutDashboard size={16} /> },
  { to: "/workspace/settings", label: "Settings", icon: <Settings size={16} /> },
];

export const WorkspaceLayout: React.FC = () => {
  const { user, logout, notifications, markAllNotificationsRead } = useAuth();
  const { cases, activeCase, activeCaseId, setActiveCaseId } = useCaseContext();
  const navigate = useNavigate();

  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [notifOpen, setNotifOpen] = useState(false);

  const { data: aiStatus } = useQuery({
    queryKey: ["system-ai-status"],
    queryFn: api.aiStatus,
    refetchInterval: 45000,
  });

  const { data: readiness } = useQuery({
    queryKey: ["system-ready"],
    queryFn: api.ready,
    refetchInterval: 60000,
  });

  const unreadCount = notifications.filter((n) => !n.read).length;

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchQuery.trim();
    if (!q) return;
    navigate(`/workspace/search?q=${encodeURIComponent(q)}`);
  };

  const handleLogout = async () => {
    await logout();
    navigate("/", { replace: true });
  };

  const renderLink = (item: NavItem) => (
    <NavLink
      key={item.to}
      to={item.to}
      onClick={() => setSidebarOpen(false)}
      className={({ isActive }) => `ws-nav-item ${isActive ? "active" : ""}`}
    >
      {item.icon}
      <span>{item.label}</span>
    </NavLink>
  );

  return (
    <div className="ws-shell">
      <aside className={`ws-sidebar ${sidebarOpen ? "open" : ""}`} aria-label="Workspace navigation">
        <div className="ws-sidebar-header">
          <Link to="/" style={{ textDecoration: "none" }}>
            <BrandLogo compact showTagline={true} size={26} />
          </Link>
          <button
            type="button"
            className="btn-icon ws-mobile-toggle"
            aria-label="Close sidebar"
            onClick={() => setSidebarOpen(false)}
          >
            <X size={16} />
          </button>
        </div>

        <nav className="ws-nav-scroll">
          {user?.role === "viewer" ? (
            <>
              <div className="ws-nav-section-label">Viewer Workspace (Read-Only)</div>
              {VIEWER_CORE_NAV.map(renderLink)}
            </>
          ) : user?.role === "admin" ? (
            <>
              <div className="ws-nav-section-label">Administration</div>
              {ADMIN_CORE_NAV.map(renderLink)}
            </>
          ) : (
            <>
              <div className="ws-nav-section-label">
                {user?.role === "analyst" ? "Analyst Workspace (Read-Only)" : "Workspace"}
              </div>
              {INVESTIGATOR_CORE_NAV.map(renderLink)}
              <div className="ws-nav-section-label">Intelligence Engines</div>
              {ENGINES_NAV.map(renderLink)}
              <div className="ws-nav-section-label">Deliverables & System</div>
              {OUTPUT_NAV.map(renderLink)}
            </>
          )}
        </nav>

        <div className="ws-sidebar-footer">
          <Link
            to="/workspace/settings"
            style={{
              textDecoration: "none",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              padding: "0.5rem 0.65rem",
              backgroundColor: "#141414",
              border: "1px solid #262626",
              borderRadius: "3px",
              fontSize: "0.75rem",
              color: "#E8E8E8",
            }}
          >
            <span style={{ display: "inline-flex", alignItems: "center", gap: "0.45rem" }}>
              <span
                style={{
                  width: "7px",
                  height: "7px",
                  borderRadius: "50%",
                  backgroundColor:
                    readiness?.status === "ready"
                      ? "#22C55E"
                      : readiness?.status === "degraded"
                      ? "#EAB308"
                      : "#D90416",
                }}
              />
              System Status
            </span>
            <span className="font-mono" style={{ color: "#A0A0A0", fontSize: "0.7rem" }}>
              {readiness
                ? `${readiness.passed_checks ?? Object.values(readiness.checks || {}).filter((c) => Boolean(c.ok ?? c.available)).length}/${
                    readiness.total_checks ?? Object.keys(readiness.checks || {}).length
                  }`
                : "..."}
            </span>
          </Link>

          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: "0.5rem",
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: "0.55rem", minWidth: 0 }}>
              <div
                style={{
                  width: "30px",
                  height: "30px",
                  borderRadius: "3px",
                  backgroundColor: "#1F1F1F",
                  border: "1px solid #333333",
                  display: "grid",
                  placeItems: "center",
                  flexShrink: 0,
                }}
              >
                <User size={14} color="#E8E8E8" />
              </div>
              <div style={{ minWidth: 0 }}>
                <div
                  style={{
                    fontSize: "0.8rem",
                    fontWeight: 600,
                    color: "#FFFFFF",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                    whiteSpace: "nowrap",
                  }}
                >
                  {user?.full_name || user?.username}
                </div>
                <div style={{ fontSize: "0.68rem", color: "#A0A0A0", textTransform: "uppercase" }}>
                  {user?.role}
                </div>
              </div>
            </div>

            <button
              type="button"
              className="btn-icon"
              aria-label="Log out"
              title="Log out"
              onClick={handleLogout}
            >
              <LogOut size={15} />
            </button>
          </div>
        </div>
      </aside>

      <div className="ws-main-column">
        <header className="ws-topbar">
          <div className="ws-topbar-left">
            <button
              type="button"
              className="btn-icon ws-mobile-toggle"
              aria-label="Open workspace navigation"
              onClick={() => setSidebarOpen(true)}
            >
              <Menu size={17} />
            </button>

            <label htmlFor="active-case-switcher" className="visually-hidden">
              Active Case
            </label>
            <select
              id="active-case-switcher"
              className="ws-case-select"
              value={activeCaseId || ""}
              onChange={(e) => setActiveCaseId(e.target.value || null)}
              aria-label="Active Case"
            >
              {cases.length === 0 ? (
                <option value="">No active cases</option>
              ) : (
                cases.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.title}
                  </option>
                ))
              )}
            </select>

            {activeCase && (
              <span
                className={`badge ${
                  activeCase.status.includes("SOLVED") || activeCase.status.includes("CLOSED")
                    ? "badge-success"
                    : "badge-neutral"
                }`}
              >
                {activeCase.status.replace(/_/g, " ")}
              </span>
            )}
          </div>

          <div className="ws-topbar-right">
            <form className="ws-search-form" onSubmit={handleSearch}>
              <Search size={14} color="#777777" />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search case records..."
                aria-label="Search active case records"
              />
            </form>

            <Link
              to="/workspace/settings"
              className={`badge ${aiStatus?.available ? "badge-success" : "badge-warning"}`}
              style={{ textDecoration: "none" }}
              title={aiStatus ? `AI Provider: ${aiStatus.active_provider} (${aiStatus.model_name})` : "Checking AI"}
            >
              {aiStatus
                ? aiStatus.available
                  ? `AI: ${aiStatus.model_name}`
                  : "AI: Retrieval-Only"
                : "AI: Checking"}
            </Link>

            <div style={{ position: "relative" }}>
              <button
                type="button"
                className="btn-icon"
                aria-label="Workspace notifications"
                onClick={() => {
                  setNotifOpen((prev) => !prev);
                  markAllNotificationsRead();
                }}
              >
                <Bell size={15} />
                {unreadCount > 0 && (
                  <span
                    style={{
                      position: "absolute",
                      top: "-3px",
                      right: "-3px",
                      width: "9px",
                      height: "9px",
                      borderRadius: "50%",
                      backgroundColor: "#D90416",
                    }}
                  />
                )}
              </button>
              {notifOpen && (
                <div
                  style={{
                    position: "absolute",
                    right: 0,
                    top: "calc(100% + 8px)",
                    width: "300px",
                    backgroundColor: "#141414",
                    border: "1px solid #333333",
                    borderRadius: "4px",
                    padding: "0.9rem",
                    zIndex: 60,
                    boxShadow: "0 14px 36px rgba(0, 0, 0, 0.75)",
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      marginBottom: "0.55rem",
                    }}
                  >
                    <span style={{ fontSize: "0.78rem", fontWeight: 600 }}>Notifications</span>
                    <button
                      type="button"
                      onClick={() => setNotifOpen(false)}
                      style={{
                        background: "transparent",
                        border: "none",
                        color: "#A0A0A0",
                        cursor: "pointer",
                        fontSize: "0.75rem",
                      }}
                    >
                      Close
                    </button>
                  </div>
                  {notifications.length === 0 ? (
                    <p style={{ fontSize: "0.78rem", color: "#A0A0A0" }}>No recent workspace alerts.</p>
                  ) : (
                    <div style={{ display: "flex", flexDirection: "column", gap: "0.45rem", maxHeight: "220px", overflowY: "auto" }}>
                      {notifications.map((n) => (
                        <div key={n.id} style={{ padding: "0.45rem", backgroundColor: "#1B1B1B", borderRadius: "3px" }}>
                          <div style={{ fontSize: "0.75rem", fontWeight: 600 }}>{n.title}</div>
                          <div style={{ fontSize: "0.72rem", color: "#A0A0A0" }}>{n.detail}</div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="ws-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
