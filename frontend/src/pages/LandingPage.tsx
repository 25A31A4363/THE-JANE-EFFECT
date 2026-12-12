import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Bell,
  Crosshair,
  Layers,
  Menu,
  Scale,
  Share2,
  User,
  X,
} from "lucide-react";
import { api } from "../api/client";
import { BrandLogo } from "../components/BrandLogo";
import { useAuth } from "../context/AuthContext";
import type { ArchitectureEngineSpec } from "../types/api";
import "./LandingPage.css";

const NAV_ITEMS = [
  { num: "01.", label: "Cases", path: "/workspace/cases" },
  { num: "02.", label: "Intelligence", path: "/workspace/ask-jane" },
  { num: "03.", label: "Evidence Graph", path: "/workspace/graph" },
  { num: "04.", label: "Timeline", path: "/workspace/timeline" },
  { num: "05.", label: "Reports", path: "/workspace/reports" },
];

const CAPABILITIES = [
  {
    num: "01",
    title: "Document Intelligence",
    desc: "Extract, read and understand evidence from real case files.",
    icon: Layers,
    target: "/workspace/documents",
  },
  {
    num: "02",
    title: "Evidence Connections",
    desc: "Link people, events and documents with explainable relationships.",
    icon: Share2,
    target: "/workspace/connections",
  },
  {
    num: "03",
    title: "Contradiction Analysis",
    desc: "Surface conflicting statements with cited sources.",
    icon: Scale,
    target: "/workspace/contradictions",
  },
  {
    num: "04",
    title: "Investigation Gaps",
    desc: "Detect what's missing, unknown or unavailable.",
    icon: Crosshair,
    target: "/workspace/blind-spots",
  },
];

export const LandingPage: React.FC = () => {
  const navigate = useNavigate();
  const { isAuthenticated, user, notifications } = useAuth();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [showNotifPanel, setShowNotifPanel] = useState(false);
  const [showProfilePanel, setShowProfilePanel] = useState(false);
  const [showFeatureDetails, setShowFeatureDetails] = useState(false);
  const [selectedEngineId, setSelectedEngineId] = useState<string>("observation_engine");

  const { data: arch } = useQuery({
    queryKey: ["system-architecture"],
    queryFn: api.getArchitecture,
    enabled: showFeatureDetails,
  });

  const navigateProtected = (targetPath: string) => {
    if (isAuthenticated) {
      navigate(targetPath);
    } else {
      navigate(`/login?redirect=${encodeURIComponent(targetPath)}`);
    }
  };

  const handleStartInvestigation = () => {
    navigate("/discover");
  };

  const handleExploreFeatures = () => {
    setShowFeatureDetails(true);
    setTimeout(() => {
      document.getElementById("feature-details")?.scrollIntoView({ behavior: "smooth" });
    }, 30);
  };

  return (
    <div className="landing-shell">
      <div className="landing-atmosphere">
        {/* Seamless Full-Viewport Hero Portrait & Atmospheric Evidence Board Backdrop */}
        <div className="landing-hero-backdrop" aria-hidden="true">
          <img
            src="/assets/portraits/hero-backdrop.jpg"
            alt=""
            className="landing-hero-bg-img"
            onError={(e) => {
              const img = e.currentTarget;
              if (!img.dataset.fallback) {
                img.dataset.fallback = "1";
                img.src = "/assets/portraits/hero-idle.jpg";
              }
            }}
          />
          <div className="landing-hero-vignette" />
        </div>

        {/* Top Navigation Bar */}
        <header className="landing-header">
          <div className="landing-header-left">
            <Link to="/" aria-label="The Jane Effect Home" style={{ textDecoration: "none" }}>
              <BrandLogo />
            </Link>
            <div className="landing-crimson-divider" aria-hidden="true" />
            <nav className="landing-nav" aria-label="Primary Navigation">
              {NAV_ITEMS.map((item) => (
                <button
                  key={item.num}
                  type="button"
                  onClick={() => navigateProtected(item.path)}
                  className="landing-nav-link"
                  style={{ background: "none", borderTop: "none", borderLeft: "none", borderRight: "none", cursor: "pointer" }}
                >
                  <span className="nav-num">{item.num}</span>
                  {item.label}
                </button>
              ))}
            </nav>
          </div>

          <div className="landing-header-actions">
            <div style={{ position: "relative" }}>
              <button
                type="button"
                className="landing-bell-btn"
                aria-label="Notifications"
                onClick={() => {
                  setShowNotifPanel((v) => !v);
                  setShowProfilePanel(false);
                }}
              >
                <Bell size={18} />
                <span
                  style={{
                    position: "absolute",
                    top: 6,
                    right: 6,
                    width: 6,
                    height: 6,
                    borderRadius: "50%",
                    backgroundColor: "#D90416",
                  }}
                />
              </button>
              {showNotifPanel && (
                <div
                  className="surface-panel"
                  style={{
                    position: "absolute",
                    right: 0,
                    top: "44px",
                    width: 290,
                    padding: "0.85rem",
                    zIndex: 50,
                  }}
                >
                  <div style={{ fontSize: "0.78rem", fontWeight: 600, color: "#FFFFFF", marginBottom: "0.5rem" }}>
                    Operational Notifications
                  </div>
                  {notifications.length === 0 ? (
                    <p style={{ margin: 0, fontSize: "0.8rem", color: "#A0A0A0" }}>
                      No active investigation notifications.
                    </p>
                  ) : (
                    notifications.slice(0, 4).map((n) => (
                      <div key={n.id} style={{ padding: "0.45rem 0", borderTop: "1px solid #242424", fontSize: "0.78rem" }}>
                        <div style={{ color: "#FFFFFF", fontWeight: 500 }}>{n.title}</div>
                        <div style={{ color: "#A0A0A0" }}>{n.detail}</div>
                      </div>
                    ))
                  )}
                </div>
              )}
            </div>

            <div style={{ position: "relative" }}>
              <button
                type="button"
                className="landing-profile-btn"
                aria-label="User Profile"
                onClick={() => {
                  setShowProfilePanel((v) => !v);
                  setShowNotifPanel(false);
                }}
              >
                <User size={16} />
              </button>
              {showProfilePanel && (
                <div
                  className="surface-panel"
                  style={{
                    position: "absolute",
                    right: 0,
                    top: "44px",
                    width: 240,
                    padding: "0.85rem",
                    zIndex: 50,
                  }}
                >
                  {isAuthenticated && user ? (
                    <>
                      <div style={{ fontSize: "0.85rem", fontWeight: 600, color: "#FFFFFF" }}>{user.full_name}</div>
                      <div className="mono-meta" style={{ marginBottom: "0.65rem" }}>
                        @{user.username} · {user.role}
                      </div>
                      <button
                        type="button"
                        className="btn-crimson"
                        style={{ width: "100%", padding: "0.5rem" }}
                        onClick={() => navigate("/workspace/cases")}
                      >
                        Open Workspace
                      </button>
                    </>
                  ) : (
                    <>
                      <div style={{ fontSize: "0.82rem", color: "#A0A0A0", marginBottom: "0.65rem" }}>
                        Sign in to access case workspaces and evidence documents.
                      </div>
                      <button
                        type="button"
                        className="btn-crimson"
                        style={{ width: "100%", padding: "0.5rem" }}
                        onClick={() => navigate("/login")}
                      >
                        Sign In
                      </button>
                    </>
                  )}
                </div>
              )}
            </div>

            <button
              type="button"
              className="landing-mobile-menu-btn"
              aria-label="Toggle Menu"
              onClick={() => setMobileMenuOpen((v) => !v)}
            >
              {mobileMenuOpen ? <X size={17} /> : <Menu size={17} />}
            </button>
          </div>
        </header>

        {mobileMenuOpen && (
          <nav
            aria-label="Mobile Navigation"
            style={{
              position: "relative",
              zIndex: 25,
              backgroundColor: "#0D0D0D",
              borderBottom: "1px solid #333333",
              padding: "0.85rem 1.25rem",
              display: "flex",
              flexDirection: "column",
              gap: "0.55rem",
            }}
          >
            {NAV_ITEMS.map((item) => (
              <button
                key={item.num}
                type="button"
                className="landing-nav-link"
                style={{ background: "none", border: "none", textAlign: "left", cursor: "pointer" }}
                onClick={() => {
                  setMobileMenuOpen(false);
                  navigateProtected(item.path);
                }}
              >
                <span className="nav-num">{item.num}</span>
                {item.label}
              </button>
            ))}
          </nav>
        )}

        {/* Hero Composition */}
        <main className="landing-hero-main">
          <div className="landing-hero-copy">
            <div className="landing-eyebrow">
              <span className="landing-eyebrow-line" aria-hidden="true" />
              <span className="landing-eyebrow-text">
                A DOCUMENT INTELLIGENCE SYSTEM FOR REAL-WORLD INVESTIGATIONS
              </span>
            </div>

            <h1 className="landing-title">
              THE <span className="landing-title-crimson">JANE</span> EFFECT
            </h1>

            <p className="landing-subtitle">
              Turn documents into connected evidence, uncover hidden patterns, resolve
              contradictions and find what&apos;s still missing.
            </p>

            <div className="landing-cta-row">
              <button
                type="button"
                className="landing-cta-primary"
                onClick={handleStartInvestigation}
              >
                Start Investigation
                <ArrowRight size={16} />
              </button>
              <button
                type="button"
                className="landing-cta-secondary"
                onClick={handleExploreFeatures}
              >
                Explore Features
              </button>
            </div>
          </div>

          <div className="landing-mobile-portrait-card">
            <img
              src="/assets/portraits/hero-backdrop.jpg"
              alt="Editorial black-and-white portrait with crimson rim lighting"
              onError={(e) => {
                const img = e.currentTarget;
                if (!img.dataset.fallback) {
                  img.dataset.fallback = "1";
                  img.src = "/assets/portraits/hero-idle.jpg";
                }
              }}
            />
          </div>
        </main>

        {/* Bottom Four Capability Columns */}
        <section id="capabilities" className="landing-capabilities" aria-label="Core Investigative Capabilities">
          {CAPABILITIES.map((cap) => {
            const Icon = cap.icon;
            return (
              <button
                key={cap.num}
                type="button"
                className="landing-cap-col"
                onClick={() => navigateProtected(cap.target)}
              >
                <Icon size={28} color="#D90416" strokeWidth={1.65} className="landing-cap-icon" />
                <div className="landing-cap-body">
                  <h2 className="landing-cap-title">{cap.title}</h2>
                  <p className="landing-cap-desc">{cap.desc}</p>
                </div>
              </button>
            );
          })}
        </section>
      </div>

      {/* Detailed Capabilities Section opened when Explore Features is clicked */}
      {showFeatureDetails && (() => {
        const flow = arch?.flow || [
          { id: "input", label: "Uploaded Documents + Investigator Information", stage: 1 },
          { id: "extraction", label: "Document Extraction and OCR", stage: 2 },
          { id: "classification", label: "Information Classification", stage: 3 },
          { id: "observation", label: "Observation Engine", stage: 4 },
          { id: "analysis_parallel", label: "Connection Engine + Contradiction Engine + Blind Spot Engine", stage: 5 },
          { id: "truth_gate", label: "Truth Gate", stage: 6 },
          { id: "workspaces", label: "Intelligence Assistant + Evidence Graph + Timeline + Investigation Workspace", stage: 7 },
        ];
        const engines: ArchitectureEngineSpec[] = arch?.engines || [
          {
            id: "observation_engine",
            name: "Observation Engine",
            purpose: "Extracts structured entities, evidence descriptions, statements, locations, organizations, dates, times, and judicial findings from uploaded documents and investigator submissions.",
            inputs: ["Page-level extracted text", "Investigator submissions", "Document classification metadata"],
            processing_methodology: "Sentence segmentation, entity/date/time extraction, epistemic attribution classification, and surname-collision ambiguity preservation.",
            outputs: ["Entities", "Evidence Items", "Timeline Events", "Page-level supporting passages"],
            connections: "Feeds structured observations into the Connection Engine, Contradiction Engine, Blind Spot Engine, Evidence Graph, and Timeline.",
            verification_mechanism: "Requires explicit document ID, page number, and supporting passage; investigator corrections are logged via RecordRevision.",
            practical_example: "Separates witness statements from judicial findings on page 4 without merging similarly named individuals.",
            limitations: "Rule-based patterns may miss unformatted vernacular names; unreadable scanned pages require OCR.",
          },
          {
            id: "connection_engine",
            name: "Connection Engine",
            purpose: "Identifies explicitly documented relationships across evidence items, documents, statements, and events and builds a NetworkX knowledge graph.",
            inputs: ["Extracted Evidence Items", "Entities & Events", "Investigator submissions"],
            processing_methodology: "Source-anchored relationship rules (location recovery -> forensic exam, statement citation). Co-occurrence alone never establishes a link.",
            outputs: ["Explainable relationships", "Persistent NetworkX graph", "Shortest evidence paths"],
            connections: "Surfaces explainable graph edges to Evidence Connections, Evidence Graph, and Intelligence Assistant.",
            verification_mechanism: "Every edge stores supporting document, page, and passage; candidate links require human review with written reason.",
            practical_example: "Links recovered swab to DNA examination report referencing the same recovery location with page citation.",
            limitations: "Does not infer guilt or criminal involvement; implicit cross-paragraph links require human verification.",
          },
          {
            id: "contradiction_engine",
            name: "Contradiction Engine",
            purpose: "Compares statements, dates, and investigator situation details neutrally to surface potential inconsistencies.",
            inputs: ["Timeline events", "Statements", "Investigator Situation Analysis submissions"],
            processing_methodology: "Groups records sharing anchor terms and detects conflicting dates, times, or polarity differences while separating different perspectives.",
            outputs: ["Conflicting dates", "Potential statement inconsistencies", "Side-by-side citations"],
            connections: "Updates Contradiction Analysis, Timeline discrepancy flags, and Live Evidence Evolution.",
            verification_mechanism: "Preserves both Statement A and Statement B neutrally for investigator review without declaring anyone untruthful.",
            practical_example: "Flags 03:15 AM vs 04:00 AM discrepancy across two witness statements with both passages attached.",
            limitations: "Neutral comparison only; paraphrased contradictions across indirect claims require human review.",
          },
          {
            id: "blind_spot_engine",
            name: "Blind Spot Engine",
            purpose: "Proactively detects unavailable referenced documents, unreadable pages, incomplete descriptions, and unresolved chronological references.",
            inputs: ["Document pages", "Extracted evidence/events", "Unverified relationships", "Investigator questions"],
            processing_methodology: "Scans for unattached annexures/reports, OCR warnings, and missing date/time anchors; separates documented gaps from potential verification gaps.",
            outputs: ["Documented gaps", "Potential gaps", "Suggested neutral review actions", "Gap resolution history"],
            connections: "Reevaluates open workspace gaps automatically whenever new documents or submissions arrive.",
            verification_mechanism: "Marks a gap resolved only when newly ingested records satisfy referenced tokens without negation cues.",
            practical_example: "Flags missing 'CCTV Footage Annexure' until the actual CCTV annexure report is uploaded.",
            limitations: "Workspace absence indicates the record is missing from uploaded files, not necessarily from the official real-world inquiry.",
          },
          {
            id: "truth_gate",
            name: "Truth Gate",
            purpose: "Mandatory final verification filter enforcing citation existence, case isolation, role visibility, and claim support before delivering answers.",
            inputs: ["Draft response", "Authorized retrieved chunks", "Case & role visibility rules"],
            processing_methodology: "Deterministic overlap/passage checks and claim attribution verification prior to response delivery; strips unsupported claims.",
            outputs: ["Verified response", "Claim statuses", "Page citations", "Explicit limitations"],
            connections: "Validates upstream outputs for Intelligence Assistant and enforces sufficient-evidence refusals.",
            verification_mechanism: "Never trusts LLM self-confidence alone; refuses invented evidence and filters unauthorized files prior to retrieval.",
            practical_example: "Rejects fabricated witness details and replies that available records do not contain sufficient information.",
            limitations: "Falls back to retrieval-only excerpts when Ollama is unavailable; cannot verify external unuploaded facts.",
          },
        ];
        const activeEngine = engines.find((e) => e.id === selectedEngineId) || engines[0];

        return (
          <section
            id="feature-details"
            aria-label="Platform Architecture Details"
            style={{
              padding: "3.25rem clamp(1.25rem, 4vw, 3.5rem)",
              backgroundColor: "#0D0D0D",
              borderTop: "1px solid #262626",
            }}
          >
            <div style={{ maxWidth: 1180, margin: "0 auto", display: "flex", flexDirection: "column", gap: "1.75rem" }}>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: "1rem" }}>
                <div>
                  <div className="mono-meta" style={{ color: "#D90416", marginBottom: "0.35rem" }}>
                    ACTUAL DATA FLOW ARCHITECTURE · CLICK ANY ENGINE TO INSPECT
                  </div>
                  <h2 style={{ fontFamily: "var(--font-serif)", margin: 0, fontSize: "1.65rem", color: "#FFFFFF" }}>
                    Five Document-Grounded Intelligence Engines
                  </h2>
                </div>
                <button type="button" className="landing-cta-primary" onClick={handleStartInvestigation}>
                  Open Case Discovery
                  <ArrowRight size={15} />
                </button>
              </div>

              {/* Interactive End-to-End Flow */}
              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  alignItems: "center",
                  gap: "0.5rem",
                  padding: "1rem",
                  backgroundColor: "#121212",
                  border: "1px solid #262626",
                  borderRadius: "4px",
                }}
              >
                {flow.map((step, i) => (
                  <React.Fragment key={step.id}>
                    <div
                      style={{
                        padding: "0.45rem 0.7rem",
                        backgroundColor: "#171717",
                        border: "1px solid #303030",
                        borderRadius: "3px",
                        fontSize: "0.76rem",
                        color: "#E8E8E8",
                      }}
                    >
                      <span style={{ color: "#D90416", fontWeight: 700, marginRight: "0.35rem" }}>0{step.stage}.</span>
                      {step.label}
                    </div>
                    {i < flow.length - 1 && <span style={{ color: "#D90416", fontWeight: 700 }}>→</span>}
                  </React.Fragment>
                ))}
              </div>

              {/* Clickable 5-Engine Selector */}
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))",
                  gap: "0.85rem",
                }}
              >
                {engines.map((item, idx) => {
                  const isActive = activeEngine.id === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setSelectedEngineId(item.id)}
                      className="surface-card"
                      style={{
                        padding: "1.05rem",
                        textAlign: "left",
                        cursor: "pointer",
                        border: isActive ? "1px solid #D90416" : "1px solid #2A2A2A",
                        backgroundColor: isActive ? "#1A1113" : "#141414",
                      }}
                    >
                      <div className="mono-meta" style={{ color: "#D90416", marginBottom: "0.3rem" }}>
                        ENGINE 0{idx + 1}
                      </div>
                      <h3 style={{ margin: "0 0 0.45rem", fontSize: "0.96rem", color: "#FFFFFF" }}>
                        {item.name}
                      </h3>
                      <p style={{ margin: 0, fontSize: "0.8rem", lineHeight: 1.5, color: "#A0A0A0" }}>
                        {item.purpose}
                      </p>
                    </button>
                  );
                })}
              </div>

              {/* Clicked Engine Full Specification */}
              <div
                className="surface-panel"
                style={{ padding: "1.4rem", borderColor: "#D90416", display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(270px, 1fr))", gap: "1rem" }}
              >
                <div>
                  <div className="mono-meta" style={{ color: "#D90416" }}>ENGINE SPECIFICATION</div>
                  <h3 className="font-serif" style={{ fontSize: "1.35rem", margin: "0.2rem 0 0.6rem" }}>
                    {activeEngine.name}
                  </h3>
                  <p style={{ fontSize: "0.84rem", color: "#D8D8D8", lineHeight: 1.6 }}>
                    <strong>Purpose:</strong> {activeEngine.purpose}
                  </p>
                  <p style={{ fontSize: "0.82rem", color: "#B8B8B8", lineHeight: 1.55, marginTop: "0.6rem" }}>
                    <strong>Processing Methodology:</strong> {activeEngine.processing_methodology}
                  </p>
                  <p style={{ fontSize: "0.82rem", color: "#B8B8B8", lineHeight: 1.55, marginTop: "0.6rem" }}>
                    <strong>Connections:</strong> {activeEngine.connections}
                  </p>
                </div>

                <div style={{ display: "flex", flexDirection: "column", gap: "0.65rem", fontSize: "0.82rem", color: "#C8C8C8" }}>
                  <div>
                    <strong style={{ color: "#FFFFFF" }}>Inputs:</strong> {activeEngine.inputs.join(" · ")}
                  </div>
                  <div>
                    <strong style={{ color: "#FFFFFF" }}>Outputs:</strong> {activeEngine.outputs.join(" · ")}
                  </div>
                  <div>
                    <strong style={{ color: "#FFFFFF" }}>Verification Mechanism:</strong> {activeEngine.verification_mechanism}
                  </div>
                  <div>
                    <strong style={{ color: "#FFFFFF" }}>Practical Example:</strong> {activeEngine.practical_example}
                  </div>
                  <div style={{ padding: "0.65rem", backgroundColor: "#141414", borderLeft: "2px solid #D90416", color: "#B0B0B0" }}>
                    <strong style={{ color: "#FFFFFF" }}>Current Limitations:</strong> {activeEngine.limitations}
                  </div>
                </div>
              </div>
            </div>
          </section>
        );
      })()}
    </div>
  );
};
