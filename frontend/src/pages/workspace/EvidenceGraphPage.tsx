import React, { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Background,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import { BookOpen, GitBranch, RotateCcw, Route, Search } from "lucide-react";
import { api } from "../../api/client";
import { EmptyCasePrompt } from "../../components/EmptyCasePrompt";
import { PdfCitationModal } from "../../components/PdfCitationModal";
import { useCaseContext } from "../../context/CaseContext";
import type { GraphEdge, GraphNode, GraphPathResponse } from "../../types/api";

export const EvidenceGraphPage: React.FC = () => {
  const { activeCaseId, activeCase } = useCaseContext();

  const [searchQuery, setSearchQuery] = useState("");
  const [nodeTypeFilter, setNodeTypeFilter] = useState("");
  const [edgeTypeFilter, setEdgeTypeFilter] = useState("");
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [selectedEdge, setSelectedEdge] = useState<GraphEdge | null>(null);
  const [layoutSeed, setLayoutSeed] = useState(0);

  const [pathStart, setPathStart] = useState("");
  const [pathEnd, setPathEnd] = useState("");
  const [pathResult, setPathResult] = useState<GraphPathResponse | null>(null);

  const [modalTarget, setModalTarget] = useState<{
    documentId: string;
    filename: string;
    pageNumber: number;
    passage: string;
  } | null>(null);

  const { data: graph, isLoading } = useQuery({
    queryKey: ["case-graph", activeCaseId],
    queryFn: () => api.getGraph(activeCaseId!),
    enabled: Boolean(activeCaseId),
    refetchInterval: 10000,
  });

  const { data: docs = [] } = useQuery({
    queryKey: ["case-documents", activeCaseId],
    queryFn: () => api.listDocuments(activeCaseId!),
    enabled: Boolean(activeCaseId),
  });

  useEffect(() => {
    setSelectedNode(null);
    setSelectedEdge(null);
    setPathResult(null);
  }, [activeCaseId]);

  const docName = (docId: string | null) =>
    docId ? docs.find((d) => d.id === docId)?.original_filename || docId : "Unknown document";

  const { flowNodes, flowEdges } = useMemo(() => {
    if (!graph) return { flowNodes: [] as Node[], flowEdges: [] as Edge[] };

    const q = searchQuery.trim().toLowerCase();
    const visibleRawNodes = graph.nodes.filter((n) => {
      if (nodeTypeFilter && n.node_type !== nodeTypeFilter) return false;
      if (q && !n.label.toLowerCase().includes(q) && !n.node_type.toLowerCase().includes(q)) return false;
      return true;
    });
    const visibleNodeIds = new Set(visibleRawNodes.map((n) => n.id));
    const highlightedEdgeIds = new Set(pathResult?.edges.map((e) => e.id) || []);
    const highlightedNodeIds = new Set(pathResult?.node_path.map((n) => n.id) || []);

    const cols = Math.max(3, Math.ceil(Math.sqrt(visibleRawNodes.length || 1)));
    const fNodes: Node[] = visibleRawNodes.map((n, i) => {
      const col = i % cols;
      const row = Math.floor(i / cols);
      const isSelected = selectedNode?.id === n.id || highlightedNodeIds.has(n.id);
      return {
        id: n.id,
        position: { x: col * 240 + (row % 2) * 35 + layoutSeed * 0, y: row * 125 },
        data: { label: `${n.label} (${n.node_type})` },
        style: {
          backgroundColor: isSelected ? "#1F0E10" : "#141414",
          color: "#FFFFFF",
          border: isSelected ? "1.5px solid #D90416" : "1px solid #333333",
          borderRadius: "4px",
          fontSize: "12px",
          padding: "8px 12px",
          width: 210,
        },
      };
    });

    const fEdges: Edge[] = graph.edges
      .filter((e) => visibleNodeIds.has(e.source) && visibleNodeIds.has(e.target))
      .filter((e) => !edgeTypeFilter || e.relationship_type === edgeTypeFilter)
      .map((e) => {
        const isHighlighted = selectedEdge?.id === e.id || highlightedEdgeIds.has(e.id);
        const isPending = e.verification_status === "PENDING_REVIEW";
        return {
          id: e.id,
          source: e.source,
          target: e.target,
          label: e.relationship_type,
          animated: isHighlighted,
          markerEnd: {
            type: MarkerType.ArrowClosed,
            color: isHighlighted ? "#D90416" : "#777777",
          },
          style: {
            stroke: isHighlighted ? "#D90416" : isPending ? "#A0A0A0" : "#FFFFFF",
            strokeWidth: isHighlighted ? 2.2 : 1.3,
            strokeDasharray: isPending ? "5 4" : undefined,
          },
          labelStyle: { fill: "#B8B8B8", fontSize: 10 },
          labelBgStyle: { fill: "#0D0D0D" },
        };
      });

    return { flowNodes: fNodes, flowEdges: fEdges };
  }, [graph, searchQuery, nodeTypeFilter, edgeTypeFilter, selectedNode, selectedEdge, pathResult, layoutSeed]);

  if (!activeCaseId || !activeCase) {
    return <EmptyCasePrompt />;
  }

  const runPathSearch = async () => {
    if (!pathStart || !pathEnd) return;
    const res = await api.findGraphPath(activeCaseId, pathStart, pathEnd);
    setPathResult(res);
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "flex-end", gap: "1rem" }}>
        <div>
          <div style={{ fontSize: "0.7rem", letterSpacing: "0.14em", textTransform: "uppercase", color: "#D90416" }}>
            Explainable Knowledge Graph
          </div>
          <h1 className="font-serif" style={{ fontSize: "1.75rem", marginTop: "0.25rem" }}>
            Evidence Graph — {activeCase.title}
          </h1>
          <p style={{ fontSize: "0.84rem", color: "#A0A0A0" }}>
            Solid lines denote verified or documented links; dashed lines denote candidate relationships awaiting human review.
          </p>
        </div>

        <button
          type="button"
          className="btn btn-secondary"
          onClick={() => {
            setSearchQuery("");
            setNodeTypeFilter("");
            setEdgeTypeFilter("");
            setPathResult(null);
            setLayoutSeed((s) => s + 1);
          }}
        >
          <RotateCcw size={14} /> Reset View & Filters
        </button>
      </div>

      {/* Filters & Path Query */}
      <div className="surface-panel" style={{ padding: "0.85rem 1rem", display: "flex", flexWrap: "wrap", gap: "0.65rem", alignItems: "center" }}>
        <div style={{ position: "relative" }}>
          <Search size={13} color="#777777" style={{ position: "absolute", left: "0.65rem", top: "50%", transform: "translateY(-50%)" }} />
          <input
            type="search"
            className="input"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search nodes..."
            style={{ paddingLeft: "2rem", width: "175px", fontSize: "0.78rem" }}
          />
        </div>

        <select
          className="select"
          aria-label="Filter node type"
          value={nodeTypeFilter}
          onChange={(e) => setNodeTypeFilter(e.target.value)}
          style={{ width: "auto", fontSize: "0.78rem" }}
        >
          <option value="">All Node Types</option>
          {Array.from(new Set(graph?.nodes.map((n) => n.node_type) || [])).map((nt) => (
            <option key={nt} value={nt}>
              {nt}
            </option>
          ))}
        </select>

        <select
          className="select"
          aria-label="Filter relationship type"
          value={edgeTypeFilter}
          onChange={(e) => setEdgeTypeFilter(e.target.value)}
          style={{ width: "auto", fontSize: "0.78rem" }}
        >
          <option value="">All Edge Types</option>
          {Array.from(new Set(graph?.edges.map((e) => e.relationship_type) || [])).map((et) => (
            <option key={et} value={et}>
              {et}
            </option>
          ))}
        </select>

        {graph && graph.nodes.length >= 2 && (
          <div style={{ display: "flex", gap: "0.45rem", alignItems: "center", marginLeft: "auto", flexWrap: "wrap" }}>
            <select
              className="select"
              aria-label="Path start node"
              value={pathStart}
              onChange={(e) => setPathStart(e.target.value)}
              style={{ width: "155px", fontSize: "0.76rem" }}
            >
              <option value="">Source node...</option>
              {graph.nodes.map((n) => (
                <option key={n.id} value={n.id}>
                  {n.label}
                </option>
              ))}
            </select>
            <select
              className="select"
              aria-label="Path target node"
              value={pathEnd}
              onChange={(e) => setPathEnd(e.target.value)}
              style={{ width: "155px", fontSize: "0.76rem" }}
            >
              <option value="">Target node...</option>
              {graph.nodes.map((n) => (
                <option key={n.id} value={n.id}>
                  {n.label}
                </option>
              ))}
            </select>
            <button type="button" className="btn btn-primary" style={{ fontSize: "0.76rem", padding: "0.42rem 0.75rem" }} onClick={runPathSearch}>
              <Route size={13} /> Find Path
            </button>
          </div>
        )}
      </div>

      {pathResult && (
        <div
          className="surface-panel"
          style={{
            padding: "0.75rem 1rem",
            borderColor: pathResult.found ? "#D90416" : "#333333",
            fontSize: "0.82rem",
          }}
        >
          <strong>Evidence Path Result:</strong> {pathResult.message}{" "}
          {pathResult.contains_unverified_edge && (
            <span className="badge badge-warning" style={{ marginLeft: "0.5rem" }}>
              Contains Unverified Edge
            </span>
          )}
        </div>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "1fr 310px", gap: "1rem", minHeight: "540px" }} className="graph-grid">
        <div className="surface-panel" style={{ height: "560px", overflow: "hidden", position: "relative" }}>
          {isLoading ? (
            <div style={{ padding: "2rem", color: "#A0A0A0" }}>Building graph from backend evidence records...</div>
          ) : flowNodes.length === 0 ? (
            <div style={{ padding: "2rem", color: "#A0A0A0" }}>
              {graph && graph.nodes.length > 0
                ? "No graph nodes match your current filters."
                : "No evidence relationships available."}
            </div>
          ) : (
            <ReactFlow
              key={`${activeCaseId}-${layoutSeed}`}
              nodes={flowNodes}
              edges={flowEdges}
              fitView
              onNodeClick={(_, node) => {
                const found = graph?.nodes.find((n) => n.id === node.id) || null;
                setSelectedNode(found);
                setSelectedEdge(null);
              }}
              onEdgeClick={(_, edge) => {
                const found = graph?.edges.find((e) => e.id === edge.id) || null;
                setSelectedEdge(found);
                setSelectedNode(null);
              }}
            >
              <Background color="#242424" gap={20} />
              <Controls />
              <MiniMap nodeColor="#D90416" maskColor="rgba(8, 8, 8, 0.75)" />
            </ReactFlow>
          )}
        </div>

        {/* Inspector Drawer */}
        <aside className="surface-panel" style={{ padding: "1.1rem", display: "flex", flexDirection: "column", gap: "0.85rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.45rem", fontSize: "0.72rem", textTransform: "uppercase", letterSpacing: "0.12em", color: "#D90416" }}>
            <GitBranch size={14} /> Graph Inspector
          </div>

          {selectedNode ? (
            <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem" }}>
              <span className="badge badge-crimson" style={{ alignSelf: "flex-start" }}>
                {selectedNode.node_type} · {selectedNode.category}
              </span>
              <h3 className="font-serif" style={{ fontSize: "1.1rem" }}>
                {selectedNode.label}
              </h3>
              {selectedNode.epistemic_status && (
                <div style={{ fontSize: "0.78rem", color: "#A0A0A0" }}>
                  Attribution: {selectedNode.epistemic_status.replace(/_/g, " ")}
                </div>
              )}
              {selectedNode.document_id && selectedNode.page_number && (
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ fontSize: "0.76rem" }}
                  onClick={() =>
                    setModalTarget({
                      documentId: selectedNode.document_id!,
                      filename: docName(selectedNode.document_id),
                      pageNumber: selectedNode.page_number!,
                      passage: selectedNode.label,
                    })
                  }
                >
                  <BookOpen size={13} /> Open {docName(selectedNode.document_id)} · p.{selectedNode.page_number}
                </button>
              )}
            </div>
          ) : selectedEdge ? (
            <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem" }}>
              <span className="badge badge-crimson" style={{ alignSelf: "flex-start" }}>
                {selectedEdge.relationship_type}
              </span>
              <span className="badge badge-neutral" style={{ alignSelf: "flex-start" }}>
                {selectedEdge.verification_status}
              </span>
              <p style={{ fontSize: "0.84rem", color: "#E8E8E8", lineHeight: 1.5 }}>{selectedEdge.description}</p>
              <blockquote
                style={{
                  margin: 0,
                  padding: "0.55rem 0.7rem",
                  backgroundColor: "#121212",
                  borderLeft: "2px solid #D90416",
                  fontSize: "0.76rem",
                  color: "#A0A0A0",
                }}
              >
                “{selectedEdge.supporting_passage}”
              </blockquote>
              <button
                type="button"
                className="btn btn-secondary"
                style={{ fontSize: "0.76rem" }}
                onClick={() =>
                  setModalTarget({
                    documentId: selectedEdge.supporting_document_id,
                    filename: docName(selectedEdge.supporting_document_id),
                    pageNumber: selectedEdge.supporting_page_number,
                    passage: selectedEdge.supporting_passage,
                  })
                }
              >
                <BookOpen size={13} /> Inspect Source Page (p.{selectedEdge.supporting_page_number})
              </button>
            </div>
          ) : (
            <p style={{ fontSize: "0.82rem", color: "#888888", lineHeight: 1.55 }}>
              Select any node or edge on the canvas to inspect its documented source attribution and open the supporting PDF page.
            </p>
          )}

          {graph && (
            <div style={{ marginTop: "auto", paddingTop: "0.8rem", borderTop: "1px solid #222222", fontSize: "0.76rem", color: "#A0A0A0" }}>
              Total Stored Nodes: {graph.node_count} · Edges: {graph.edge_count}
            </div>
          )}
        </aside>
      </div>

      {modalTarget && (
        <PdfCitationModal
          documentId={modalTarget.documentId}
          filename={modalTarget.filename}
          initialPage={modalTarget.pageNumber}
          highlightPassage={modalTarget.passage}
          onClose={() => setModalTarget(null)}
        />
      )}

      <style>{`
        @media (max-width: 1080px) {
          .graph-grid {
            grid-template-columns: 1fr !important;
          }
        }
      `}</style>
    </div>
  );
};
