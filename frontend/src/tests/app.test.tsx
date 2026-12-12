import React from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { saveStoredSession } from "../api/client";
import { resolveAvatarState } from "../services/avatarRegistry";
import { LandingPage } from "../pages/LandingPage";
import { LoginPage } from "../pages/LoginPage";
import { AskJanePage } from "../pages/workspace/AskJanePage";
import { CasesPage } from "../pages/workspace/CasesPage";
import { ReportsPage } from "../pages/workspace/ReportsPage";
import { SettingsStatusPage } from "../pages/workspace/SettingsStatusPage";
import { AuthProvider } from "../context/AuthContext";
import { CaseProvider } from "../context/CaseContext";

function renderWithProviders(ui: React.ReactElement, initialEntries = ["/"]) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={initialEntries}>
        <AuthProvider>
          <CaseProvider>{ui}</CaseProvider>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("The Jane Effect Frontend Core", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    window.sessionStorage.clear();
  });

  it("renders the exact Landing Page brand, hero headings, CTAs, and 4 capabilities", () => {
    renderWithProviders(<LandingPage />);

    expect(screen.getByText(/EVIDENCE · ANALYSIS · TRUTH/i)).toBeInTheDocument();
    expect(screen.getByText(/A DOCUMENT INTELLIGENCE SYSTEM FOR REAL-WORLD INVESTIGATIONS/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Start Investigation/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Explore Features/i })).toBeInTheDocument();
    expect(screen.getByText("Document Intelligence")).toBeInTheDocument();
    expect(screen.getByText("Evidence Connections")).toBeInTheDocument();
    expect(screen.getByText("Contradiction Analysis")).toBeInTheDocument();
    expect(screen.getByText("Investigation Gaps")).toBeInTheDocument();
  });

  it("maps all 14 Patrick Jane operational states without missing portrait assets", () => {
    const states = [
      "idle",
      "listening",
      "thinking",
      "reading",
      "READING_DOCUMENT",
      "observing",
      "OBSERVING_IMAGE",
      "analyzing",
      "searching",
      "connecting_clues",
      "questioning",
      "uncertain",
      "responding",
      "error",
      "case_solved",
      "case_closed",
    ];
    for (const s of states) {
      const meta = resolveAvatarState(s);
      expect(meta.imageSrc).toMatch(/^\/assets\/portraits\/.+\.jpg$/);
      expect(meta.label.length).toBeGreaterThan(2);
    }
  });

  it("renders Login and Register form without allowing admin self-registration", () => {
    renderWithProviders(<LoginPage />, ["/login"]);

    fireEvent.click(screen.getByRole("button", { name: /^Register$/i }));
    const roleSelect = screen.getByLabelText(/Workspace Role/i) as HTMLSelectElement;
    const optionValues = Array.from(roleSelect.options).map((o) => o.value);
    expect(optionValues).toEqual(["investigator", "analyst", "viewer"]);
    expect(optionValues).not.toContain("admin");

    const pwInput = screen.getByLabelText(/^Password$/i) as HTMLInputElement;
    expect(pwInput.type).toBe("password");
    fireEvent.click(screen.getByRole("button", { name: /Show password/i }));
    expect(pwInput.type).toBe("text");
  });

  it("displays authentic degraded diagnostics from /api/ready without faking passing checks", async () => {
    const fetchMock = vi.fn((url: RequestInfo | URL) => {
      const s = String(url);
      if (s.includes("/api/ready")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              status: "degraded",
              passed_checks: 8,
              total_checks: 9,
              database: "sqlite",
              vector_store: { ok: true, count: 0 },
              checks: {
                database: { ok: true, detail: "SQLite WAL ready" },
                ocr_engine: { ok: false, error: "tesseract executable not found" },
              },
              warnings: ["OCR executable missing on host."],
              errors: [],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (s.includes("/api/system/ai-status")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              active_provider: "ollama",
              model_name: "qwen2.5:7b",
              available: true,
              execution_mode: "local",
              cloud_processing_allowed: false,
              capabilities: {},
              configuration_errors: [],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      return Promise.resolve(
        new Response(
          JSON.stringify({
            status: "ok",
            app: "The Jane Effect",
            version: "3.0.0",
            llm_provider: "ollama",
            database_backend: "sqlite",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        )
      );
    });
    vi.stubGlobal("fetch", fetchMock);

    renderWithProviders(<SettingsStatusPage />);

    await waitFor(() => {
      expect(screen.getByText(/8\/9 Passing/i)).toBeInTheDocument();
    });
    expect(screen.getByText("DEGRADED")).toBeInTheDocument();
    expect(screen.getByText(/tesseract executable not found/i)).toBeInTheDocument();
    expect(screen.getByText("qwen2.5:7b")).toBeInTheDocument();
  });

  it("renders CasesPage empty state and case cards for authenticated investigator", async () => {
    saveStoredSession({ accessToken: "fake-jwt", refreshToken: null });
    vi.stubGlobal(
      "fetch",
      vi.fn((url: RequestInfo | URL) => {
        const s = String(url);
        if (s.includes("/api/auth/me")) {
          return Promise.resolve(
            new Response(
              JSON.stringify({
                id: "u1",
                username: "inv1",
                email: null,
                full_name: "Inspector One",
                role: "investigator",
                is_active: true,
                created_at: "2026-01-01T00:00:00Z",
              }),
              { status: 200, headers: { "Content-Type": "application/json" } }
            )
          );
        }
        if (s.includes("/api/cases")) {
          return Promise.resolve(
            new Response(
              JSON.stringify([
                {
                  id: "case-abc",
                  title: "RG Kar Test Case",
                  description: "Public record verification",
                  country: "India",
                  state: "West Bengal",
                  district: "Kolkata",
                  incident_date: null,
                  status: "UNDER_REVIEW",
                  created_by: "u1",
                  created_at: "2026-01-01T00:00:00Z",
                  updated_at: "2026-01-01T00:00:00Z",
                  status_updated_by: null,
                  status_updated_at: null,
                  status_reason: null,
                  document_count: 2,
                  evidence_count: 4,
                  entity_count: 3,
                  timeline_event_count: 1,
                  connection_count: 1,
                },
              ]),
              { status: 200, headers: { "Content-Type": "application/json" } }
            )
          );
        }
        return Promise.resolve(
          new Response(JSON.stringify([]), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          })
        );
      })
    );

    renderWithProviders(<CasesPage />);
    await waitFor(() => {
      expect(screen.getByText("RG Kar Test Case")).toBeInTheDocument();
    });
    expect(screen.getByText(/Docs: 2/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Create Case/i }));
    expect(screen.getByText(/Initialize Investigation Case/i)).toBeInTheDocument();
  });

  it("renders AskJanePage empty prompt when user has no cases", async () => {
    saveStoredSession({ accessToken: "fake-jwt", refreshToken: null });
    vi.stubGlobal(
      "fetch",
      vi.fn((url: RequestInfo | URL) => {
        const s = String(url);
        if (s.includes("/api/auth/me")) {
          return Promise.resolve(
            new Response(
              JSON.stringify({
                id: "u1",
                username: "inv1",
                email: null,
                full_name: "Inspector One",
                role: "investigator",
                is_active: true,
                created_at: "2026-01-01T00:00:00Z",
              }),
              { status: 200, headers: { "Content-Type": "application/json" } }
            )
          );
        }
        return Promise.resolve(
          new Response(JSON.stringify([]), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          })
        );
      })
    );

    renderWithProviders(<AskJanePage />);
    await waitFor(() => {
      expect(screen.getByText(/No Active Investigation Selected/i)).toBeInTheDocument();
    });
  });

  it("displays non-JANE 5-engine architecture when Explore Features is clicked and removes portrait from internal Intelligence page", async () => {
    renderWithProviders(<LandingPage />);
    fireEvent.click(screen.getByRole("button", { name: /Explore Features/i }));
    await waitFor(() => {
      expect(screen.getAllByText("Observation Engine")[0]).toBeInTheDocument();
    });
    expect(screen.getAllByText("Connection Engine")[0]).toBeInTheDocument();
    expect(screen.getAllByText("Contradiction Engine")[0]).toBeInTheDocument();
    expect(screen.getAllByText("Blind Spot Engine")[0]).toBeInTheDocument();
    expect(screen.getAllByText("Truth Gate")[0]).toBeInTheDocument();
    expect(screen.queryByText("Jane Observation Engine")).not.toBeInTheDocument();

    // Verify internal AskJanePage removes PatrickJaneAvatar completely while keeping case context
    saveStoredSession({ accessToken: "fake-jwt", refreshToken: null });
    window.sessionStorage.setItem("jane_effect_active_case_id", "case-abc");
    vi.stubGlobal(
      "fetch",
      vi.fn((url: RequestInfo | URL) => {
        const s = String(url);
        if (s.includes("/api/auth/me")) {
          return Promise.resolve(
            new Response(
              JSON.stringify({ id: "u1", username: "inv1", full_name: "Inv", role: "investigator", is_active: true, created_at: "2026-01-01T00:00:00Z" }),
              { status: 200, headers: { "Content-Type": "application/json" } }
            )
          );
        }
        if (s.endsWith("/api/cases")) {
          return Promise.resolve(
            new Response(
              JSON.stringify([{ id: "case-abc", title: "RG Kar Test Case", description: "Test", country: "India", state: "WB", district: "Kolkata", incident_date: null, status: "UNDER_REVIEW", created_by: "u1", created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z", status_updated_by: null, status_updated_at: null, status_reason: null, document_count: 1, evidence_count: 0, entity_count: 0, timeline_event_count: 0, connection_count: 0 }]),
              { status: 200, headers: { "Content-Type": "application/json" } }
            )
          );
        }
        if (s.includes("/reports")) {
          return Promise.resolve(
            new Response(
              JSON.stringify([{ document_id: "d1", case_id: "case-abc", original_filename: "original_fir.pdf", title: "original fir", classification: "fir", upload_date: "2026-01-01T00:00:00Z", uploaded_by: "inv1", page_count: 2, processing_status: "COMPLETED", document_version: 1, visibility: "investigator_only", serves_redacted: false, download_endpoint: "/api/documents/d1/download" }]),
              { status: 200, headers: { "Content-Type": "application/json" } }
            )
          );
        }
        return Promise.resolve(new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } }));
      })
    );

    renderWithProviders(<AskJanePage />);
    await waitFor(() => {
      expect(screen.getByText(/Investigative Intelligence — RG Kar Test Case/i)).toBeInTheDocument();
    });
    expect(screen.queryByTestId("patrick-jane-avatar")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Add Investigation Information/i })).toBeInTheDocument();

    renderWithProviders(<ReportsPage />);
    await waitFor(() => {
      expect(screen.getByText("original_fir.pdf")).toBeInTheDocument();
    });
  });
});
