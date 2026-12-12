import React, { useEffect, useRef, useState } from "react";
import * as pdfjsLib from "pdfjs-dist";
import pdfWorkerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { ChevronLeft, ChevronRight, Download, FileText, X, ZoomIn, ZoomOut } from "lucide-react";
import { api, fetchAuthenticatedBytes } from "../api/client";
import type { DocumentPageResponse } from "../types/api";

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

interface PdfCitationModalProps {
  documentId: string;
  filename: string;
  initialPage: number;
  highlightPassage?: string;
  onClose: () => void;
}

function renderHighlightedText(fullText: string, snippet?: string): React.ReactNode {
  const cleanSnippet = (snippet || "").replace(/\.\.\.$/, "").trim();
  if (!cleanSnippet || cleanSnippet.length < 12) {
    return fullText;
  }
  const probe = cleanSnippet.slice(0, 64).toLowerCase();
  const idx = fullText.toLowerCase().indexOf(probe);
  if (idx === -1) return fullText;
  const end = Math.min(fullText.length, idx + cleanSnippet.length);
  return (
    <>
      {fullText.slice(0, idx)}
      <mark
        style={{
          backgroundColor: "rgba(217, 4, 22, 0.28)",
          color: "#FFFFFF",
          padding: "0.08rem 0.2rem",
          borderBottom: "1px solid #D90416",
        }}
      >
        {fullText.slice(idx, end)}
      </mark>
      {fullText.slice(end)}
    </>
  );
}

export const PdfCitationModal: React.FC<PdfCitationModalProps> = ({
  documentId,
  filename,
  initialPage,
  highlightPassage,
  onClose,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [pdfDoc, setPdfDoc] = useState<pdfjsLib.PDFDocumentProxy | null>(null);
  const [pageNumber, setPageNumber] = useState<number>(Math.max(1, initialPage));
  const [numPages, setNumPages] = useState<number>(Math.max(1, initialPage));
  const [scale, setScale] = useState<number>(1.2);
  const [pageMeta, setPageMeta] = useState<DocumentPageResponse | null>(null);
  const [pdfError, setPdfError] = useState<string | null>(null);
  const [loadingPdf, setLoadingPdf] = useState<boolean>(true);
  const [downloading, setDownloading] = useState<boolean>(false);

  const isPdf = filename.toLowerCase().endsWith(".pdf");

  useEffect(() => {
    const controller = new AbortController();
    let loadedDoc: pdfjsLib.PDFDocumentProxy | null = null;

    if (!isPdf) {
      setLoadingPdf(false);
      return;
    }

    setLoadingPdf(true);
    setPdfError(null);
    fetchAuthenticatedBytes(`/api/documents/${documentId}/download`, controller.signal)
      .then(async (bytes) => {
        const task = pdfjsLib.getDocument({ data: bytes });
        loadedDoc = await task.promise;
        setPdfDoc(loadedDoc);
        setNumPages(loadedDoc.numPages);
        setPageNumber(Math.min(Math.max(1, initialPage), loadedDoc.numPages));
      })
      .catch((err) => {
        if ((err as Error).name !== "AbortError") {
          setPdfError((err as Error).message || "Unable to load PDF binary.");
        }
      })
      .finally(() => setLoadingPdf(false));

    return () => {
      controller.abort();
      if (loadedDoc) {
        void loadedDoc.destroy();
      }
    };
  }, [documentId, initialPage, isPdf]);

  useEffect(() => {
    api
      .getDocumentPage(documentId, pageNumber)
      .then((res) => setPageMeta(res))
      .catch(() => setPageMeta(null));
  }, [documentId, pageNumber]);

  useEffect(() => {
    if (!pdfDoc || !canvasRef.current) return;
    let cancelled = false;
    let renderTask: pdfjsLib.RenderTask | null = null;

    pdfDoc
      .getPage(pageNumber)
      .then((page) => {
        if (cancelled || !canvasRef.current) return;
        const viewport = page.getViewport({ scale });
        const canvas = canvasRef.current;
        const context = canvas.getContext("2d");
        if (!context) return;
        canvas.height = viewport.height;
        canvas.width = viewport.width;
        renderTask = page.render({ canvasContext: context, viewport });
        return renderTask.promise;
      })
      .catch(() => {
        // Ignore cancelled renders
      });

    return () => {
      cancelled = true;
      renderTask?.cancel();
    };
  }, [pdfDoc, pageNumber, scale]);

  const handleDownload = async () => {
    setDownloading(true);
    try {
      const bytes = await fetchAuthenticatedBytes(`/api/documents/${documentId}/download`);
      const blob = new Blob([new Uint8Array(bytes)]);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`Source Document Viewer: ${filename}`}
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 80,
        backgroundColor: "rgba(8, 8, 8, 0.86)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "1.25rem",
      }}
    >
      <div
        className="surface-panel"
        style={{
          width: "min(1240px, 100%)",
          height: "min(88vh, 880px)",
          display: "flex",
          flexDirection: "column",
          overflow: "hidden",
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            padding: "0.75rem 1rem",
            borderBottom: "1px solid var(--border-grey)",
            backgroundColor: "var(--bg-charcoal)",
            gap: "0.75rem",
            flexWrap: "wrap",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
            <FileText size={16} color="#D90416" />
            <strong style={{ fontSize: "0.9rem", color: "#FFFFFF" }}>{filename}</strong>
            <span className="mono-meta">
              Page {pageNumber} / {numPages}
            </span>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "0.45rem", flexWrap: "wrap" }}>
            <button
              type="button"
              className="btn-ghost"
              disabled={pageNumber <= 1}
              onClick={() => setPageNumber((p) => Math.max(1, p - 1))}
              aria-label="Previous page"
            >
              <ChevronLeft size={15} />
              Prev
            </button>
            <button
              type="button"
              className="btn-ghost"
              disabled={pageNumber >= numPages}
              onClick={() => setPageNumber((p) => Math.min(numPages, p + 1))}
              aria-label="Next page"
            >
              Next
              <ChevronRight size={15} />
            </button>
            {isPdf && (
              <>
                <button
                  type="button"
                  className="btn-ghost"
                  onClick={() => setScale((s) => Math.max(0.7, +(s - 0.15).toFixed(2)))}
                  aria-label="Zoom out"
                >
                  <ZoomOut size={15} />
                </button>
                <span className="mono-meta">{Math.round(scale * 100)}%</span>
                <button
                  type="button"
                  className="btn-ghost"
                  onClick={() => setScale((s) => Math.min(2.2, +(s + 0.15).toFixed(2)))}
                  aria-label="Zoom in"
                >
                  <ZoomIn size={15} />
                </button>
              </>
            )}
            <button
              type="button"
              className="btn-ghost"
              disabled={downloading}
              onClick={() => void handleDownload()}
            >
              <Download size={15} />
              {downloading ? "Downloading..." : "Download"}
            </button>
            <button
              type="button"
              className="btn-ghost"
              onClick={onClose}
              aria-label="Close document viewer"
            >
              <X size={16} />
            </button>
          </div>
        </div>

        <div
          style={{
            flex: 1,
            display: "grid",
            gridTemplateColumns: "minmax(0, 1.35fr) minmax(280px, 0.9fr)",
            overflow: "hidden",
          }}
        >
          <div
            style={{
              overflow: "auto",
              padding: "1rem",
              backgroundColor: "#080808",
              display: "flex",
              justifyContent: "center",
              alignItems: "flex-start",
              borderRight: "1px solid var(--border-grey)",
            }}
          >
            {loadingPdf && <p className="mono-meta">Loading authenticated document...</p>}
            {!loadingPdf && pdfError && (
              <div style={{ padding: "1.2rem", color: "#E8E8E8", maxWidth: 460 }}>
                <p style={{ color: "#D90416", fontWeight: 600 }}>PDF Render Unavailable</p>
                <p style={{ fontSize: "0.85rem", color: "#A0A0A0" }}>{pdfError}</p>
              </div>
            )}
            {!loadingPdf && !pdfError && isPdf && (
              <canvas
                ref={canvasRef}
                style={{ maxWidth: "100%", boxShadow: "0 0 0 1px #333333", backgroundColor: "#FFFFFF" }}
              />
            )}
            {!loadingPdf && !isPdf && (
              <div style={{ padding: "1rem", fontSize: "0.85rem", color: "#A0A0A0" }}>
                Non-PDF source file — inspect the extracted text passage on the right or click Download.
              </div>
            )}
          </div>

          <div style={{ overflow: "auto", padding: "1rem 1.15rem", backgroundColor: "var(--bg-deep)" }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "0.75rem" }}>
              <span style={{ fontSize: "0.78rem", letterSpacing: "0.08em", color: "#A0A0A0", textTransform: "uppercase" }}>
                Extracted Source Text
              </span>
              {pageMeta && (
                <span className="badge">
                  {pageMeta.extraction_method}
                  {pageMeta.ocr_applied ? " · OCR" : ""}
                </span>
              )}
            </div>

            {highlightPassage && (
              <div
                style={{
                  padding: "0.65rem 0.8rem",
                  marginBottom: "0.85rem",
                  borderLeft: "2px solid #D90416",
                  backgroundColor: "var(--bg-charcoal)",
                  fontSize: "0.8rem",
                  color: "#E8E8E8",
                }}
              >
                <div className="mono-meta" style={{ marginBottom: "0.25rem", color: "#FFFFFF" }}>
                  Cited Passage Reference
                </div>
                {highlightPassage}
              </div>
            )}

            <div
              style={{
                whiteSpace: "pre-wrap",
                fontSize: "0.84rem",
                lineHeight: 1.65,
                color: "#E8E8E8",
                fontFamily: "var(--font-sans)",
              }}
            >
              {pageMeta
                ? pageMeta.extracted_text
                  ? renderHighlightedText(pageMeta.extracted_text, highlightPassage)
                  : "(No extracted text available for this page.)"
                : "Loading page text..."}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
