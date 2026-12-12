import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { BookOpen, Search } from "lucide-react";
import { api } from "../../api/client";
import { EmptyCasePrompt } from "../../components/EmptyCasePrompt";
import { PdfCitationModal } from "../../components/PdfCitationModal";
import { useCaseContext } from "../../context/CaseContext";
import type { SearchHit } from "../../types/api";

export const SearchResultsPage: React.FC = () => {
  const { activeCaseId, activeCase } = useCaseContext();
  const [searchParams, setSearchParams] = useSearchParams();
  const initialQ = searchParams.get("q") || "";

  const [query, setQuery] = useState(initialQ);
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [loading, setLoading] = useState(false);
  const [searchedQuery, setSearchedQuery] = useState("");
  const [modalHit, setModalHit] = useState<SearchHit | null>(null);

  useEffect(() => {
    const q = searchParams.get("q") || "";
    setQuery(q);
    if (q && activeCaseId) {
      setLoading(true);
      api
        .hybridSearch(activeCaseId, q)
        .then((res) => {
          setHits(res.hits);
          setSearchedQuery(res.query);
        })
        .finally(() => setLoading(false));
    }
  }, [searchParams, activeCaseId]);

  if (!activeCaseId || !activeCase) {
    return <EmptyCasePrompt />;
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1.4rem" }}>
      <div>
        <div style={{ fontSize: "0.7rem", letterSpacing: "0.14em", textTransform: "uppercase", color: "#D90416" }}>
          Hybrid Lexical & Vector Retrieval
        </div>
        <h1 className="font-serif" style={{ fontSize: "1.75rem", marginTop: "0.25rem" }}>
          Case Document Search — {activeCase.title}
        </h1>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!query.trim()) return;
          setSearchParams({ q: query.trim() });
        }}
        style={{ display: "flex", gap: "0.6rem" }}
      >
        <input
          className="input"
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search forensic reports, witness statements, names, dates..."
          style={{ flex: 1 }}
        />
        <button type="submit" className="btn btn-primary" disabled={loading || !query.trim()}>
          <Search size={14} /> {loading ? "Searching..." : "Hybrid Search"}
        </button>
      </form>

      {loading ? (
        <div className="surface-panel" style={{ padding: "1.5rem", color: "#A0A0A0" }}>
          Executing hybrid keyword + semantic search across case records...
        </div>
      ) : searchedQuery && hits.length === 0 ? (
        <div className="surface-panel" style={{ padding: "2rem", color: "#A0A0A0" }}>
          No matching passages found in {activeCase.title} for “{searchedQuery}”.
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: "0.85rem" }}>
          {hits.map((h) => (
            <div key={h.chunk_id} className="surface-panel" style={{ padding: "1.1rem", display: "flex", flexDirection: "column", gap: "0.55rem" }}>
              <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: "0.5rem" }}>
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem", alignItems: "center" }}>
                  <span style={{ fontWeight: 600, fontSize: "0.9rem" }}>{h.original_filename}</span>
                  <span className="badge badge-crimson">Page {h.page_number}</span>
                  <span className="badge badge-neutral">{h.document_classification.replace(/_/g, " ")}</span>
                  <span className="badge badge-neutral">{h.extraction_method}</span>
                </div>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ fontSize: "0.75rem", padding: "0.35rem 0.65rem" }}
                  onClick={() => setModalHit(h)}
                >
                  <BookOpen size={12} /> Open Document Page
                </button>
              </div>
              <p style={{ fontSize: "0.84rem", color: "#DCDCDC", lineHeight: 1.55 }}>{h.text}</p>
            </div>
          ))}
        </div>
      )}

      {modalHit && (
        <PdfCitationModal
          documentId={modalHit.document_id}
          filename={modalHit.original_filename}
          initialPage={modalHit.page_number}
          highlightPassage={modalHit.text.slice(0, 120)}
          onClose={() => setModalHit(null)}
        />
      )}
    </div>
  );
};
