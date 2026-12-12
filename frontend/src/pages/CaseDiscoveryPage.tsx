import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  ArrowRight,
  Eye,
  FileText,
  FolderOpen,
  Lock,
  ShieldCheck,
} from "lucide-react";
import { api, API_BASE_URL } from "../api/client";
import { BrandLogo } from "../components/BrandLogo";
import { useAuth } from "../context/AuthContext";
import { useCaseContext } from "../context/CaseContext";
import type { PublicCaseSummaryResponse } from "../types/api";

export const CaseDiscoveryPage: React.FC = () => {
  const { isAuthenticated, user } = useAuth();
  const { setActiveCaseId } = useCaseContext();
  const navigate = useNavigate();
  const [selectedCase, setSelectedCase] = useState<PublicCaseSummaryResponse | null>(null);

  const { data: discoverable = [], isLoading, error } = useQuery({
    queryKey: ["discover-cases", isAuthenticated, user?.id],
    queryFn: api.discoverCases,
  });

  const handleProtectedAction = (caseItem: PublicCaseSummaryResponse, targetArea: "overview" | "reports") => {
    const dest = `/workspace/${targetArea}?case=${encodeURIComponent(caseItem.id)}`;
    if (!isAuthenticated || caseItem.requires_authentication) {
      navigate(`/login?redirect=${encodeURIComponent(dest)}`);
      return;
    }
    setActiveCaseId(caseItem.id);
    navigate(dest);
  };

  return (
    <div style={{ minHeight: "100vh", backgroundColor: "#080808", color: "#FFFFFF" }}>
      <header
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          padding: "1.25rem 2.5rem",
          borderBottom: "1px solid #1E1E1E",
          backgroundColor: "#0D0D0D",
        }}
      >
        <Link to="/" style={{ textDecoration: "none" }}>
          <BrandLogo size={32} />
        </Link>
        <div style={{ display: "flex", gap: "0.75rem", alignItems: "center" }}>
          <Link to="/" className="btn btn-secondary" style={{ fontSize: "0.78rem" }}>
            <ArrowLeft size={14} /> Home
          </Link>
          {isAuthenticated && user ? (
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => navigate("/workspace/cases")}
            >
              Workspace ({user.role})
              <ArrowRight size={14} />
            </button>
          ) : (
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => navigate("/login?redirect=%2Fdiscover")}
            >
              <Lock size={14} /> Sign In
            </button>
          )}
        </div>
      </header>

      <main style={{ maxWidth: 1180, margin: "0 auto", padding: "2.5rem 1.5rem 4rem" }}>
        <div style={{ marginBottom: "2rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.55rem" }}>
            <span style={{ width: 22, height: 1, backgroundColor: "#D90416" }} />
            <span style={{ fontSize: "0.7rem", letterSpacing: "0.18em", textTransform: "uppercase", color: "#A0A0A0" }}>
              CASE DISCOVERY REGISTRY
            </span>
          </div>
          <h1 className="font-serif" style={{ fontSize: "2rem", margin: 0 }}>
            Discover Registered Investigations
          </h1>
          <p style={{ fontSize: "0.9rem", color: "#A0A0A0", marginTop: "0.45rem", maxWidth: 740, lineHeight: 1.6 }}>
            {isAuthenticated
              ? `Signed in as ${user?.full_name} (${user?.role}). Showing cases permitted under your assigned memberships and approved public summaries.`
              : "Displaying approved public case summaries only. Protected evidence rooms, witness accounts, and investigator notes require authentication."}
          </p>
        </div>

        {isLoading ? (
          <div className="surface-panel" style={{ padding: "2rem", color: "#A0A0A0" }}>
            Loading permitted investigation registry...
          </div>
        ) : error ? (
          <div className="surface-panel" style={{ padding: "1.5rem", borderColor: "#D90416", color: "#FCA5A5" }}>
            <div>Unable to load case registry. Verify the backend server is reachable.</div>
            <div className="mono-meta" style={{ marginTop: "0.5rem", color: "#A0A0A0" }}>
              Target API: {API_BASE_URL || "(not configured)"} · {error instanceof Error ? error.message : "Request failed"}
            </div>
          </div>
        ) : discoverable.length === 0 ? (
          <div className="surface-panel" style={{ padding: "2.4rem", textAlign: "center" }}>
            <ShieldCheck size={28} color="#D90416" style={{ marginBottom: "0.75rem" }} />
            <h2 className="font-serif" style={{ fontSize: "1.3rem", marginBottom: "0.45rem" }}>
              No Public or Assigned Cases Available
            </h2>
            <p style={{ fontSize: "0.86rem", color: "#A0A0A0", maxWidth: 520, margin: "0 auto 1.25rem", lineHeight: 1.6 }}>
              No investigations are currently marked for public discovery, or you have not yet signed in with an
              authorized role.
            </p>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => navigate("/login?redirect=%2Fworkspace%2Fcases")}
            >
              <Lock size={14} /> Sign In for Authorized Access
            </button>
          </div>
        ) : (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(340px, 1fr))", gap: "1.15rem" }}>
            {discoverable.map((c) => (
              <article
                key={c.id}
                className="surface-panel"
                style={{
                  padding: "1.35rem",
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "space-between",
                  gap: "1rem",
                  border: selectedCase?.id === c.id ? "1px solid #D90416" : "1px solid #262626",
                }}
              >
                <div>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.5rem", marginBottom: "0.55rem" }}>
                    <span className="mono-meta" style={{ color: "#D90416" }}>{c.case_number}</span>
                    <span className="badge badge-neutral">{c.status.replace(/_/g, " ")}</span>
                  </div>
                  <h2 className="font-serif" style={{ fontSize: "1.2rem", margin: "0 0 0.5rem" }}>
                    {c.title}
                  </h2>
                  <p style={{ fontSize: "0.84rem", color: "#B8B8B8", lineHeight: 1.55, margin: 0 }}>
                    {c.approved_description}
                  </p>
                </div>

                <div style={{ borderTop: "1px solid #222222", paddingTop: "0.8rem", fontSize: "0.78rem", color: "#A0A0A0", display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.4rem" }}>
                  <div>Registered: {new Date(c.created_at).toLocaleDateString()}</div>
                  <div>Updated: {new Date(c.updated_at).toLocaleDateString()}</div>
                  <div>Authorized Docs: {c.authorized_document_count}</div>
                  <div>Approved Reports: {c.available_reports_count}</div>
                </div>

                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem" }}>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ fontSize: "0.76rem", padding: "0.45rem 0.7rem" }}
                    onClick={() => setSelectedCase(c)}
                  >
                    <Eye size={13} /> View Case Details
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ fontSize: "0.76rem", padding: "0.45rem 0.7rem" }}
                    onClick={() => handleProtectedAction(c, "reports")}
                  >
                    <FileText size={13} /> View Available Reports
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary"
                    style={{ fontSize: "0.76rem", padding: "0.45rem 0.75rem" }}
                    onClick={() => handleProtectedAction(c, "overview")}
                  >
                    <FolderOpen size={13} /> {c.is_member ? "Continue Investigation" : "Open Case"}
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}

        {selectedCase && (
          <section
            className="surface-panel"
            style={{ marginTop: "1.75rem", padding: "1.5rem", borderColor: "#D90416" }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "1rem", flexWrap: "wrap" }}>
              <div>
                <div className="mono-meta" style={{ color: "#D90416" }}>
                  APPROVED SUMMARY · {selectedCase.case_number}
                </div>
                <h3 className="font-serif" style={{ fontSize: "1.4rem", margin: "0.25rem 0 0.5rem" }}>
                  {selectedCase.title}
                </h3>
              </div>
              <button type="button" className="btn btn-secondary" onClick={() => setSelectedCase(null)}>
                Close Details
              </button>
            </div>
            <p style={{ fontSize: "0.88rem", color: "#D8D8D8", lineHeight: 1.6 }}>
              {selectedCase.approved_description}
            </p>
            <div style={{ display: "flex", gap: "1.5rem", flexWrap: "wrap", fontSize: "0.8rem", color: "#A0A0A0", margin: "0.85rem 0 1.15rem" }}>
              <span>Jurisdiction: {selectedCase.district}, {selectedCase.state}, {selectedCase.country}</span>
              <span>Status: {selectedCase.status.replace(/_/g, " ")}</span>
              <span>Authorized Docs: {selectedCase.authorized_document_count}</span>
              <span>Available PDF Reports: {selectedCase.available_reports_count}</span>
            </div>
            <div style={{ display: "flex", gap: "0.65rem", flexWrap: "wrap" }}>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => handleProtectedAction(selectedCase, "overview")}
              >
                {selectedCase.requires_authentication ? (
                  <>
                    <Lock size={14} /> Sign In to Open Case
                  </>
                ) : (
                  <>
                    <ArrowRight size={14} /> Open Investigation Workspace
                  </>
                )}
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => handleProtectedAction(selectedCase, "reports")}
              >
                <FileText size={14} /> View Available Reports
              </button>
            </div>
          </section>
        )}
      </main>
    </div>
  );
};
