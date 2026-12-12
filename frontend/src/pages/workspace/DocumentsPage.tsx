import React, { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Eye,
  FileUp,
  RefreshCw,
  Trash2,
  UploadCloud,
  XCircle,
} from "lucide-react";
import { api, ApiError } from "../../api/client";
import { EmptyCasePrompt } from "../../components/EmptyCasePrompt";
import { PdfCitationModal } from "../../components/PdfCitationModal";
import { useAuth } from "../../context/AuthContext";
import { useCaseContext } from "../../context/CaseContext";
import type {
  DocumentClassification,
  DocumentResponse,
  IngestionJobResponse,
  VisibilityClassification,
} from "../../types/api";

const ALLOWED_EXTENSIONS = [".pdf", ".txt", ".jpg", ".jpeg", ".png"];
const MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024;

const CLASSIFICATIONS: DocumentClassification[] = [
  "court_judgment",
  "court_order",
  "fir",
  "chargesheet",
  "witness_statement",
  "medical_report",
  "forensic_report",
  "investigation_report",
  "news_article",
  "supporting_document",
  "unknown_document",
];

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export const DocumentsPage: React.FC = () => {
  const { activeCaseId, activeCase } = useCaseContext();
  const { pushNotification, user } = useAuth();
  const queryClient = useQueryClient();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [provenance, setProvenance] = useState("public_court_record");
  const [sourceUrl, setSourceUrl] = useState("");
  const [dragActive, setDragActive] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [jobMap, setJobMap] = useState<Record<string, IngestionJobResponse>>({});
  const [viewingDoc, setViewingDoc] = useState<DocumentResponse | null>(null);

  const canModify = user?.role === "investigator";

  const { data: documents = [], isLoading } = useQuery({
    queryKey: ["case-documents", activeCaseId],
    queryFn: () => api.listDocuments(activeCaseId!),
    enabled: Boolean(activeCaseId),
    refetchInterval: (query) => {
      const docs = query.state.data || [];
      const anyActive = docs.some((d) =>
        ["QUEUED", "VALIDATING", "EXTRACTING", "OCR_PROCESSING", "CHUNKING", "EMBEDDING", "INDEXING", "ANALYZING", "PROCESSING"].includes(
          d.processing_status.toUpperCase()
        )
      );
      return anyActive ? 2000 : false;
    },
  });

  const prevStatusRef = useRef<Record<string, string>>({});

  useEffect(() => {
    let anyJustFinished = false;
    for (const d of documents) {
      const prev = prevStatusRef.current[d.id];
      const curr = d.processing_status.toUpperCase();
      if (prev && prev !== curr && (curr === "COMPLETED" || curr === "COMPLETED_WITH_WARNINGS")) {
        anyJustFinished = true;
      }
      prevStatusRef.current[d.id] = curr;
    }
    if (anyJustFinished && activeCaseId) {
      [
        "case-evidence",
        "case-entities",
        "case-timeline",
        "case-connections",
        "case-graph",
        "case-contradictions",
        "case-missing",
        "case-reports",
        "case-summary",
        "case-evolution",
        "cases",
      ].forEach((key) => queryClient.invalidateQueries({ queryKey: [key] }));
    }
  }, [documents, activeCaseId, queryClient]);

  useEffect(() => {
    const activeJobIds = documents
      .filter((d) => d.job_id)
      .map((d) => d.job_id as string);
    if (activeJobIds.length === 0) return;

    let cancelled = false;
    Promise.all(
      activeJobIds.map((jid) =>
        api
          .getJob(jid)
          .then((j) => [jid, j] as const)
          .catch(() => null)
      )
    ).then((pairs) => {
      if (cancelled) return;
      const next: Record<string, IngestionJobResponse> = {};
      for (const p of pairs) {
        if (p) next[p[0]] = p[1];
      }
      setJobMap(next);
    });

    return () => {
      cancelled = true;
    };
  }, [documents]);

  const validateAndAddFiles = (incoming: FileList | null) => {
    if (!incoming) return;
    setUploadError(null);
    const valid: File[] = [];
    for (const f of Array.from(incoming)) {
      const lower = f.name.toLowerCase();
      if (!ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext))) {
        setUploadError(`Unsupported file type: ${f.name}. Allowed: PDF, TXT, JPG, PNG.`);
        continue;
      }
      if (f.size > MAX_FILE_SIZE_BYTES) {
        setUploadError(`File too large (${formatBytes(f.size)}): ${f.name}. Maximum is 50 MB.`);
        continue;
      }
      if (f.size === 0) {
        setUploadError(`Empty file rejected: ${f.name}.`);
        continue;
      }
      valid.push(f);
    }
    if (valid.length > 0) {
      setSelectedFiles((prev) => [...prev, ...valid]);
    }
  };

  const uploadMutation = useMutation({
    mutationFn: () =>
      api.uploadDocuments(
        activeCaseId!,
        selectedFiles,
        provenance.trim() || "investigator_upload",
        sourceUrl.trim() || undefined
      ),
    onSuccess: (uploaded) => {
      setSelectedFiles([]);
      setSourceUrl("");
      setUploadError(null);
      queryClient.invalidateQueries({ queryKey: ["case-documents", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["cases"] });
      queryClient.invalidateQueries({ queryKey: ["case-evidence", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["case-entities", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["case-timeline", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["case-connections", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["case-graph", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["case-contradictions", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["case-missing", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["case-reports", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["case-summary", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["case-evolution", activeCaseId] });
      pushNotification({
        title: "Documents Queued for Ingestion",
        detail: `${uploaded.length} file(s) hashed and submitted to the ingestion pipeline.`,
        kind: "info",
      });
    },
    onError: (err) => {
      setUploadError(err instanceof ApiError ? err.message : "Upload failed.");
    },
  });

  const visibilityMutation = useMutation({
    mutationFn: ({ docId, visibility }: { docId: string; visibility: VisibilityClassification }) =>
      api.updateDocumentVisibility(docId, visibility, "Updated via Document Intelligence workspace"),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["case-documents", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["case-reports", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["cases"] });
    },
  });

  const redactedMutation = useMutation({
    mutationFn: ({ docId, file }: { docId: string; file: File }) => api.uploadRedactedDocument(docId, file),
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ["case-documents", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["case-reports", activeCaseId] });
      pushNotification({
        title: "Redacted Copy Attached",
        detail: `${updated.original_filename} now serves a redacted PDF for restricted roles.`,
        kind: "info",
      });
    },
    onError: (err) => setUploadError(err instanceof ApiError ? err.message : "Failed to attach redacted PDF."),
  });

  const classifyMutation = useMutation({
    mutationFn: ({ docId, classification }: { docId: string; classification: string }) =>
      api.updateDocumentClassification(docId, classification, true),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["case-documents", activeCaseId] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (docId: string) => api.deleteDocument(docId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["case-documents", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["case-summary", activeCaseId] });
      queryClient.invalidateQueries({ queryKey: ["cases"] });
    },
    onError: (err) => {
      setUploadError(err instanceof ApiError ? err.message : "Unable to delete document.");
    },
  });

  const retryMutation = useMutation({
    mutationFn: (jobId: string) => api.retryJob(jobId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["case-documents", activeCaseId] }),
  });

  const cancelMutation = useMutation({
    mutationFn: (jobId: string) => api.cancelJob(jobId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["case-documents", activeCaseId] }),
  });

  if (!activeCaseId || !activeCase) {
    return <EmptyCasePrompt />;
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1.5rem" }}>
      <div>
        <div style={{ fontSize: "0.7rem", letterSpacing: "0.14em", textTransform: "uppercase", color: "#D90416" }}>
          Ingestion, Hashing & OCR Pipeline
        </div>
        <h1 className="font-serif" style={{ fontSize: "1.75rem", marginTop: "0.25rem" }}>
          Document Intelligence — {activeCase.title}
        </h1>
        <p style={{ fontSize: "0.86rem", color: "#A0A0A0", marginTop: "0.25rem" }}>
          Uploaded files are SHA-256 hashed, checked for duplicates, extracted page-by-page, embedded, and analyzed.
        </p>
      </div>

      {/* Upload Dropzone (Investigators only) */}
      {canModify ? (
      <section className="surface-panel" style={{ padding: "1.4rem" }}>
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragActive(false);
            validateAndAddFiles(e.dataTransfer.files);
          }}
          style={{
            border: `1px dashed ${dragActive ? "#D90416" : "#3A3A3A"}`,
            backgroundColor: dragActive ? "rgba(217, 4, 22, 0.06)" : "#121212",
            borderRadius: "4px",
            padding: "2rem 1.25rem",
            textAlign: "center",
          }}
        >
          <UploadCloud size={26} color="#D90416" style={{ margin: "0 auto 0.65rem" }} />
          <div style={{ fontSize: "0.94rem", fontWeight: 500, color: "#FFFFFF" }}>
            Drag and drop investigation PDFs, TXT records, or scanned page images
          </div>
          <div style={{ fontSize: "0.78rem", color: "#A0A0A0", marginTop: "0.3rem", marginBottom: "1rem" }}>
            Accepted: .pdf, .txt, .jpg, .png · Max 50 MB per file · Treated strictly as untrusted data
          </div>
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept=".pdf,.txt,.jpg,.jpeg,.png"
            style={{ display: "none" }}
            onChange={(e) => {
              validateAndAddFiles(e.target.files);
              e.target.value = "";
            }}
          />
          <button
            type="button"
            className="btn btn-secondary"
            disabled={!canModify}
            onClick={() => fileInputRef.current?.click()}
          >
            <FileUp size={14} /> Select Files
          </button>
        </div>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
            gap: "0.85rem",
            marginTop: "1rem",
          }}
        >
          <div>
            <label htmlFor="doc-provenance" className="field-label">
              Document Provenance
            </label>
            <input
              id="doc-provenance"
              className="input"
              value={provenance}
              onChange={(e) => setProvenance(e.target.value)}
              placeholder="e.g. public_court_record"
            />
          </div>
          <div>
            <label htmlFor="doc-source-url" className="field-label">
              Source URL (Optional)
            </label>
            <input
              id="doc-source-url"
              className="input"
              type="url"
              value={sourceUrl}
              onChange={(e) => setSourceUrl(e.target.value)}
              placeholder="https://..."
            />
          </div>
        </div>

        {selectedFiles.length > 0 && (
          <div style={{ marginTop: "1rem", borderTop: "1px solid #222222", paddingTop: "0.9rem" }}>
            <div style={{ fontSize: "0.78rem", fontWeight: 600, marginBottom: "0.5rem" }}>
              Queued for Upload ({selectedFiles.length})
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: "0.4rem", marginBottom: "0.85rem" }}>
              {selectedFiles.map((f, idx) => (
                <div
                  key={`${f.name}-${idx}`}
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    padding: "0.45rem 0.7rem",
                    backgroundColor: "#161616",
                    borderRadius: "3px",
                    fontSize: "0.8rem",
                  }}
                >
                  <span>
                    {f.name} <span style={{ color: "#888888" }}>({formatBytes(f.size)})</span>
                  </span>
                  <button
                    type="button"
                    className="btn-icon"
                    aria-label={`Remove ${f.name}`}
                    onClick={() => setSelectedFiles((prev) => prev.filter((_, i) => i !== idx))}
                  >
                    <XCircle size={14} />
                  </button>
                </div>
              ))}
            </div>
            <button
              type="button"
              className="btn btn-primary"
              disabled={uploadMutation.isPending}
              onClick={() => uploadMutation.mutate()}
            >
              {uploadMutation.isPending ? "Uploading & Hashing..." : `Upload ${selectedFiles.length} File(s) to Case`}
            </button>
          </div>
        )}

        {uploadError && (
          <div
            role="alert"
            style={{
              marginTop: "0.9rem",
              padding: "0.75rem",
              backgroundColor: "rgba(217, 4, 22, 0.12)",
              border: "1px solid rgba(217, 4, 22, 0.4)",
              borderRadius: "3px",
              color: "#FCA5A5",
              fontSize: "0.82rem",
            }}
          >
            {uploadError}
          </div>
        )}
      </section>
      ) : (
        <section className="surface-panel" style={{ padding: "1rem 1.25rem", borderLeft: "2px solid #D90416", fontSize: "0.84rem", color: "#B8B8B8" }}>
          Read-only permissions active ({user?.role}). Document uploads, deletion, visibility sharing, and redaction uploads are restricted to authorized investigators.
        </section>
      )}

      {/* Documents List */}
      <section className="surface-panel" style={{ padding: "1.35rem" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
          <h2 className="font-serif" style={{ fontSize: "1.15rem" }}>
            Case Documents ({documents.length})
          </h2>
          <button
            type="button"
            className="btn btn-secondary"
            style={{ fontSize: "0.76rem", padding: "0.4rem 0.75rem" }}
            onClick={() => queryClient.invalidateQueries({ queryKey: ["case-documents", activeCaseId] })}
          >
            <RefreshCw size={13} /> Refresh Status
          </button>
        </div>

        {isLoading ? (
          <p style={{ fontSize: "0.85rem", color: "#A0A0A0" }}>Loading case documents...</p>
        ) : documents.length === 0 ? (
          <p style={{ fontSize: "0.85rem", color: "#A0A0A0" }}>
            No documents uploaded.
          </p>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
            {documents.map((doc) => {
              const job = doc.job_id ? jobMap[doc.job_id] : undefined;
              const statusUpper = (job?.status || doc.processing_status).toUpperCase();
              const isInProgress = [
                "QUEUED",
                "VALIDATING",
                "EXTRACTING",
                "OCR_PROCESSING",
                "CHUNKING",
                "EMBEDDING",
                "INDEXING",
                "ANALYZING",
                "PROCESSING",
              ].includes(statusUpper);

              return (
                <div
                  key={doc.id}
                  style={{
                    padding: "1rem",
                    backgroundColor: "#121212",
                    border: "1px solid #282828",
                    borderRadius: "4px",
                    display: "flex",
                    flexDirection: "column",
                    gap: "0.65rem",
                  }}
                >
                  <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "flex-start", gap: "0.75rem" }}>
                    <div>
                      <div style={{ display: "flex", alignItems: "center", gap: "0.55rem", flexWrap: "wrap" }}>
                        <span style={{ fontWeight: 600, fontSize: "0.94rem", color: "#FFFFFF" }}>
                          {doc.original_filename}
                        </span>
                        <span
                          className={`badge ${
                            statusUpper === "COMPLETED"
                              ? "badge-success"
                              : statusUpper.includes("WARNING")
                              ? "badge-warning"
                              : statusUpper === "FAILED"
                              ? "badge-crimson"
                              : "badge-neutral"
                          }`}
                        >
                          {statusUpper === "COMPLETED" && <CheckCircle2 size={11} />}
                          {statusUpper.includes("WARNING") && <AlertTriangle size={11} />}
                          {job?.current_stage ? `${statusUpper} (${job.current_stage})` : statusUpper}
                        </span>
                        {doc.duplicate_of_document_id && (
                          <span className="badge badge-warning">Duplicate SHA-256 Detected</span>
                        )}
                      </div>

                      <div
                        className="font-mono"
                        style={{ fontSize: "0.72rem", color: "#888888", marginTop: "0.35rem", wordBreak: "break-all" }}
                      >
                        SHA-256: {doc.sha256_hash.slice(0, 16)}... · {formatBytes(doc.file_size_bytes)} · Pages: {doc.page_count} · OCR Pages:{" "}
                        {doc.ocr_pages.length} · Provenance: {doc.provenance}
                      </div>
                    </div>

                    <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem", alignItems: "center" }}>
                      <label htmlFor={`cls-${doc.id}`} className="visually-hidden">
                        Document Classification
                      </label>
                      <select
                        id={`cls-${doc.id}`}
                        className="select"
                        style={{ width: "auto", fontSize: "0.76rem", padding: "0.38rem 0.6rem" }}
                        value={doc.classification}
                        disabled={!canModify || classifyMutation.isPending}
                        onChange={(e) =>
                          classifyMutation.mutate({ docId: doc.id, classification: e.target.value })
                        }
                      >
                        {CLASSIFICATIONS.map((c) => (
                          <option key={c} value={c}>
                            {c.replace(/_/g, " ")}
                          </option>
                        ))}
                      </select>

                      {canModify && (
                        <>
                          <select
                            aria-label={`Visibility for ${doc.original_filename}`}
                            className="select"
                            style={{ width: "auto", fontSize: "0.74rem", padding: "0.35rem 0.55rem" }}
                            value={doc.visibility || "investigator_only"}
                            disabled={visibilityMutation.isPending}
                            onChange={(e) =>
                              visibilityMutation.mutate({
                                docId: doc.id,
                                visibility: e.target.value as VisibilityClassification,
                              })
                            }
                          >
                            <option value="investigator_only">Investigator Only</option>
                            <option value="shared_with_analysts">Shared with Analysts</option>
                            <option value="shared_with_viewers">Shared with Viewers</option>
                            <option value="restricted">Restricted</option>
                            <option value="public">Public Approved</option>
                          </select>
                          <label
                            className="btn btn-secondary"
                            style={{ fontSize: "0.72rem", padding: "0.35rem 0.6rem", cursor: "pointer" }}
                            title="Upload redacted PDF version for Analyst/Viewer roles"
                          >
                            {doc.redacted_file_path ? "Redacted Attached" : "Attach Redacted PDF"}
                            <input
                              type="file"
                              accept=".pdf"
                              style={{ display: "none" }}
                              onChange={(e) => {
                                const f = e.target.files?.[0];
                                if (f) redactedMutation.mutate({ docId: doc.id, file: f });
                                e.target.value = "";
                              }}
                            />
                          </label>
                        </>
                      )}

                      <button
                        type="button"
                        className="btn btn-secondary"
                        style={{ fontSize: "0.76rem", padding: "0.4rem 0.7rem" }}
                        onClick={() => setViewingDoc(doc)}
                      >
                        <Eye size={13} /> View
                      </button>

                      {doc.job_id && statusUpper === "FAILED" && (
                        <button
                          type="button"
                          className="btn btn-secondary"
                          style={{ fontSize: "0.76rem", padding: "0.4rem 0.7rem" }}
                          onClick={() => retryMutation.mutate(doc.job_id!)}
                        >
                          Retry Job
                        </button>
                      )}

                      {doc.job_id && isInProgress && (
                        <button
                          type="button"
                          className="btn btn-secondary"
                          style={{ fontSize: "0.76rem", padding: "0.4rem 0.7rem" }}
                          onClick={() => cancelMutation.mutate(doc.job_id!)}
                        >
                          Cancel
                        </button>
                      )}

                      {canModify && (
                        <button
                          type="button"
                          className="btn-icon"
                          title="Delete document"
                          aria-label={`Delete ${doc.original_filename}`}
                          onClick={() => {
                            if (window.confirm(`Delete ${doc.original_filename} and its derived index chunks?`)) {
                              deleteMutation.mutate(doc.id);
                            }
                          }}
                        >
                          <Trash2 size={14} color="#D90416" />
                        </button>
                      )}
                    </div>
                  </div>

                  {doc.processing_error && (
                    <div style={{ fontSize: "0.78rem", color: "#FCA5A5" }}>Error: {doc.processing_error}</div>
                  )}

                  {doc.failed_pages && doc.failed_pages.length > 0 && (
                    <div style={{ fontSize: "0.78rem", color: "#FDE047" }}>
                      Unreadable / Warning Pages:{" "}
                      {doc.failed_pages.map((fp) => `Page ${fp.page_number} (${fp.reason})`).join(", ")}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>

      {viewingDoc && (
        <PdfCitationModal
          documentId={viewingDoc.id}
          filename={viewingDoc.original_filename}
          initialPage={1}
          onClose={() => setViewingDoc(null)}
        />
      )}
    </div>
  );
};
