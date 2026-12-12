import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { BookOpen, Download, FileText, Lock, Search, ShieldCheck } from "lucide-react";
import { api, fetchAuthenticatedBytes } from "../../api/client";
import { EmptyCasePrompt } from "../../components/EmptyCasePrompt";
import { PdfCitationModal } from "../../components/PdfCitationModal";
import { useAuth } from "../../context/AuthContext";
import { useCaseContext } from "../../context/CaseContext";
import type { ReportDocumentItem } from "../../types/api";

export const ReportsPage: React.FC = () => {
  const { activeCaseId, activeCase } = useCaseContext();
  const { user } = useAuth();
  const [searchQuery, setSearchQuery] = useState("");
  const [classFilter, setClassFilter] = useState("");
  const [modalTarget, setModalTarget] = useState<{
    documentId: string;
    filename: string;
    pageNumber: number;
  } | null>(null);

  const { data: reports = [], isLoading } = useQuery({
    queryKey: ["case-reports", activeCaseId, classFilter],
    queryFn: () => api.listReports(activeCaseId!, classFilter || undefined),
    enabled: Boolean(activeCaseId),
    refetchInterval: 10000,
  });

  if (!activeCaseId || !activeCase) {
    return <EmptyCasePrompt />;
  }

  const filtered = reports.filter((r) => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return true;
    return (
      r.original_filename.toLowerCase().includes(q) ||
      r.title.toLowerCase().includes(q) ||
      r.classification.toLowerCase().includes(q)
    );
  });

  const handleDownload = async (item: ReportDocumentItem) => {
    const bytes = await fetchAuthenticatedBytes(item.download_endpoint);
    const copy = new Uint8Array(bytes.byteLength);
    copy.set(bytes);
    const blob = new Blob([copy.buffer], { type: "application/pdf" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = item.serves_redacted ? `REDACTED_${item.original_filename}` : item.original_filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1.4rem" }}>
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "flex-end", gap: "1rem" }}>
        <div>
          <div style={{ fontSize: "0.7rem", letterSpacing: "0.14em", textTransform: "uppercase", color: "#D90416" }}>
            Original Case File Repository
          </div>
          <h1 className="font-serif" style={{ fontSize: "1.75rem", marginTop: "0.25rem" }}>
            Reports & Uploaded Case PDFs — {activeCase.title}
          </h1>
          <p style={{ fontSize: "0.86rem", color: "#A0A0A0", marginTop: "0.25rem" }}>
            Displays authorized original case documents uploaded to this investigation (serving redacted copies for
            restricted roles when configured).
          </p>
        </div>

        <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap" }}>
          <div style={{ position: "relative" }}>
            <Search size={14} color="#888888" style={{ position: "absolute", left: "0.65rem", top: "50%", transform: "translateY(-50%)" }} />
            <input
              type="text"
              className="input"
              placeholder="Search report filename..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              style={{ paddingLeft: "2rem", width: "220px" }}
            />
          </div>

          <select
            className="select"
            aria-label="Filter report document classification"
            value={classFilter}
            onChange={(e) => setClassFilter(e.target.value)}
            style={{ width: "auto" }}
          >
            <option value="">All Classifications</option>
            <option value="fir">FIR</option>
            <option value="chargesheet">Chargesheet</option>
            <option value="court_order">Court Order</option>
            <option value="court_judgment">Court Judgment</option>
            <option value="forensic_report">Forensic Report</option>
            <option value="medical_report">Medical Report</option>
            <option value="witness_statement">Witness Statement</option>
            <option value="investigation_report">Investigation Report</option>
          </select>
        </div>
      </div>

      {user?.role === "viewer" && (
        <div
          style={{
            display: "flex",
            gap: "0.6rem",
            padding: "0.75rem 1rem",
            backgroundColor: "#141414",
            borderLeft: "2px solid #D90416",
            fontSize: "0.82rem",
            color: "#D0D0D0",
          }}
        >
          <Lock size={15} color="#D90416" style={{ flexShrink: 0, marginTop: "2px" }} />
          <span>
            Viewer permissions restrict access strictly to explicitly shared PDF reports and approved case summaries.
          </span>
        </div>
      )}

      {isLoading ? (
        <div className="surface-panel" style={{ padding: "1.5rem", color: "#A0A0A0" }}>
          Loading original case PDF repository...
        </div>
      ) : filtered.length === 0 ? (
        <div className="surface-panel" style={{ padding: "2rem", textAlign: "center", color: "#A0A0A0" }}>
          <ShieldCheck size={24} color="#D90416" style={{ marginBottom: "0.5rem" }} />
          <div>{reports.length === 0 ? "No reports uploaded." : "No authorized original PDF documents match the current filters."}</div>
        </div>
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(330px, 1fr))", gap: "1rem" }}>
          {filtered.map((rep) => (
            <div
              key={rep.document_id}
              className="surface-panel"
              style={{ padding: "1.15rem", display: "flex", flexDirection: "column", justifyContent: "space-between", gap: "0.85rem" }}
            >
              <div>
                <div style={{ display: "flex", justifyContent: "space-between", gap: "0.45rem", flexWrap: "wrap", marginBottom: "0.5rem" }}>
                  <span className="badge badge-crimson">
                    <FileText size={11} /> {rep.classification.replace(/_/g, " ")}
                  </span>
                  <span className="badge badge-neutral">v{rep.document_version} · {rep.page_count} pages</span>
                </div>

                <h2 className="font-serif" style={{ fontSize: "1.08rem", margin: "0 0 0.35rem" }}>
                  {rep.original_filename}
                </h2>

                <div style={{ fontSize: "0.78rem", color: "#A0A0A0", display: "flex", flexDirection: "column", gap: "0.2rem" }}>
                  <span>Visibility: {rep.visibility.replace(/_/g, " ")}</span>
                  <span>Uploaded: {new Date(rep.upload_date).toLocaleString()}</span>
                  {rep.uploaded_by && <span>Uploaded by: {rep.uploaded_by}</span>}
                  {rep.serves_redacted && (
                    <span style={{ color: "#EAB308" }}>Serving authorized redacted copy</span>
                  )}
                </div>
              </div>

              <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", paddingTop: "0.6rem", borderTop: "1px solid #222222" }}>
                <button
                  type="button"
                  className="btn btn-primary"
                  style={{ fontSize: "0.76rem", padding: "0.42rem 0.75rem" }}
                  onClick={() =>
                    setModalTarget({
                      documentId: rep.document_id,
                      filename: rep.serves_redacted ? `${rep.original_filename} (Redacted)` : rep.original_filename,
                      pageNumber: 1,
                    })
                  }
                >
                  <BookOpen size={13} /> Open PDF
                </button>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ fontSize: "0.76rem", padding: "0.42rem 0.75rem" }}
                  onClick={() => void handleDownload(rep)}
                >
                  <Download size={13} /> Download
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {modalTarget && (
        <PdfCitationModal
          documentId={modalTarget.documentId}
          filename={modalTarget.filename}
          initialPage={modalTarget.pageNumber}
          onClose={() => setModalTarget(null)}
        />
      )}
    </div>
  );
};
