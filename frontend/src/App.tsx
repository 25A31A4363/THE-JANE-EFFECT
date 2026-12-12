import React, { Suspense, lazy } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { WorkspaceLayout } from "./layouts/WorkspaceLayout";
import { LandingPage } from "./pages/LandingPage";
import { CaseDiscoveryPage } from "./pages/CaseDiscoveryPage";
import { LoginPage } from "./pages/LoginPage";
import { AdminConsolePage } from "./pages/workspace/AdminConsolePage";
import { AskJanePage } from "./pages/workspace/AskJanePage";
import { BlindSpotsPage } from "./pages/workspace/BlindSpotsPage";
import { CasesPage } from "./pages/workspace/CasesPage";
import { ConnectionsPage } from "./pages/workspace/ConnectionsPage";
import { ContradictionsPage } from "./pages/workspace/ContradictionsPage";
import { EvolutionPage } from "./pages/workspace/EvolutionPage";
import { ObservationsPage } from "./pages/workspace/ObservationsPage";
import { OverviewPage } from "./pages/workspace/OverviewPage";
import { ReportsPage } from "./pages/workspace/ReportsPage";
import { SearchResultsPage } from "./pages/workspace/SearchResultsPage";
import { SettingsStatusPage } from "./pages/workspace/SettingsStatusPage";
import { TimelinePage } from "./pages/workspace/TimelinePage";

const DocumentsPage = lazy(() =>
  import("./pages/workspace/DocumentsPage").then((m) => ({ default: m.DocumentsPage }))
);
const EvidenceGraphPage = lazy(() =>
  import("./pages/workspace/EvidenceGraphPage").then((m) => ({ default: m.EvidenceGraphPage }))
);

const LazyFallback: React.FC = () => (
  <div className="surface-panel" style={{ padding: "2rem", color: "#A0A0A0" }}>
    Loading module...
  </div>
);

export const App: React.FC = () => {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/discover" element={<CaseDiscoveryPage />} />
      <Route path="/login" element={<LoginPage />} />

      <Route
        path="/workspace"
        element={
          <ProtectedRoute>
            <WorkspaceLayout />
          </ProtectedRoute>
        }
      >
        <Route index element={<Navigate to="/workspace/overview" replace />} />
        <Route path="overview" element={<OverviewPage />} />
        <Route path="cases" element={<CasesPage />} />
        <Route path="ask-jane" element={<AskJanePage />} />
        <Route
          path="documents"
          element={
            <Suspense fallback={<LazyFallback />}>
              <DocumentsPage />
            </Suspense>
          }
        />
        <Route path="observations" element={<ObservationsPage />} />
        <Route path="connections" element={<ConnectionsPage />} />
        <Route
          path="graph"
          element={
            <Suspense fallback={<LazyFallback />}>
              <EvidenceGraphPage />
            </Suspense>
          }
        />
        <Route path="timeline" element={<TimelinePage />} />
        <Route path="contradictions" element={<ContradictionsPage />} />
        <Route path="blind-spots" element={<BlindSpotsPage />} />
        <Route path="evolution" element={<EvolutionPage />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route path="search" element={<SearchResultsPage />} />
        <Route path="settings" element={<SettingsStatusPage />} />
        <Route path="admin" element={<AdminConsolePage />} />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
};
