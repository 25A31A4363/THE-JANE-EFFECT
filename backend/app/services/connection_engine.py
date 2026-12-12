"""Persistent Case Knowledge Graph backed by NetworkX and SQLAlchemy."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, Optional

import networkx as nx
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.database.models import (
    Document,
    Entity,
    EvidenceConnection,
    EvidenceItem,
    RelationshipSource,
    Statement,
    TimelineEvent,
    User,
)
from app.database.schemas import (
    ConnectionClassification,
    EvidenceGraphResponse,
    GraphEdge,
    GraphNode,
    GraphNodeType,
    GraphPathResponse,
    GraphRelationshipType,
    VerificationStatus,
)
from app.intelligence.relationship_rules import derive_evidence_connections
from app.services.visibility_service import filter_records_by_visibility


def _upsert_relationship(
    db: Session,
    *,
    case_id: str,
    source_evidence_id: Optional[str],
    target_evidence_id: Optional[str],
    source_node_id: str,
    source_node_type: str,
    target_node_id: str,
    target_node_type: str,
    relationship_type: str,
    description: str,
    supporting_document_id: str,
    supporting_page_number: int,
    supporting_passage: str,
    classification: str,
    verification_status: str,
    suggested_by_ai: bool,
) -> Optional[EvidenceConnection]:
    existing = (
        db.query(EvidenceConnection)
        .filter(
            EvidenceConnection.case_id == case_id,
            EvidenceConnection.source_node_id == source_node_id,
            EvidenceConnection.target_node_id == target_node_id,
            EvidenceConnection.relationship_type == relationship_type,
        )
        .first()
    )
    if existing is not None:
        return None

    conn = EvidenceConnection(
        case_id=case_id,
        source_evidence_id=source_evidence_id,
        target_evidence_id=target_evidence_id,
        source_node_id=source_node_id,
        source_node_type=source_node_type,
        target_node_id=target_node_id,
        target_node_type=target_node_type,
        relationship_type=relationship_type,
        description=description,
        supporting_document_id=supporting_document_id,
        supporting_page_number=supporting_page_number,
        supporting_passage=supporting_passage,
        classification=classification,
        verification_status=verification_status,
        suggested_by_ai=suggested_by_ai,
    )
    db.add(conn)
    db.flush()
    db.add(
        RelationshipSource(
            relationship_id=conn.id,
            document_id=supporting_document_id,
            page_number=supporting_page_number,
            supporting_passage=supporting_passage,
        )
    )
    return conn


def rebuild_case_connections(db: Session, case_id: str) -> int:
    """Derive documented evidence connections and knowledge-graph links across active records."""
    active_doc_ids = {
        d.id
        for d in db.query(Document)
        .filter(Document.case_id == case_id, Document.is_deleted.is_(False))
        .all()
    }
    if not active_doc_ids:
        return 0

    items = (
        db.query(EvidenceItem)
        .filter(EvidenceItem.case_id == case_id, EvidenceItem.document_id.in_(active_doc_ids))
        .all()
    )
    created_count = 0

    # 1. Explicit rule-based evidence-to-evidence links (Location -> Recovery -> Forensic exam, etc.)
    if len(items) >= 2:
        proposals = derive_evidence_connections(items)
        for prop in proposals:
            res = _upsert_relationship(
                db,
                case_id=case_id,
                source_evidence_id=prop.source_evidence_id,
                target_evidence_id=prop.target_evidence_id,
                source_node_id=prop.source_evidence_id,
                source_node_type=GraphNodeType.EVIDENCE_ITEM.value,
                target_node_id=prop.target_evidence_id,
                target_node_type=GraphNodeType.EVIDENCE_ITEM.value,
                relationship_type=prop.relationship_type,
                description=prop.description,
                supporting_document_id=prop.supporting_document_id,
                supporting_page_number=prop.supporting_page_number,
                supporting_passage=prop.supporting_passage,
                classification=prop.classification.value,
                verification_status=prop.verification_status.value,
                suggested_by_ai=prop.suggested_by_ai,
            )
            if res is not None:
                created_count += 1

    # 2. Explicit provenance edges: EvidenceItem -> Document (DOCUMENTED_BY)
    for ev in items:
        res = _upsert_relationship(
            db,
            case_id=case_id,
            source_evidence_id=ev.id,
            target_evidence_id=None,
            source_node_id=ev.id,
            source_node_type=GraphNodeType.EVIDENCE_ITEM.value,
            target_node_id=ev.document_id,
            target_node_type=GraphNodeType.DOCUMENT.value,
            relationship_type=GraphRelationshipType.DOCUMENTED_BY.value,
            description=f"Evidence item '{ev.title}' is documented on page {ev.page_number}.",
            supporting_document_id=ev.document_id,
            supporting_page_number=ev.page_number,
            supporting_passage=ev.source_passage,
            classification=ConnectionClassification.EXPLICITLY_DOCUMENTED.value,
            verification_status=VerificationStatus.VERIFIED.value,
            suggested_by_ai=False,
        )
        if res is not None:
            created_count += 1

    db.commit()
    return created_count


def _build_networkx_graph(db: Session, case_id: str, user: Optional[User] = None) -> nx.DiGraph:
    graph = nx.DiGraph()

    docs = (
        db.query(Document)
        .filter(Document.case_id == case_id, Document.is_deleted.is_(False))
        .all()
    )
    if user is not None:
        docs = filter_records_by_visibility(db, case_id=case_id, user=user, records=docs, owner_attr="uploaded_by")
    doc_ids = {d.id for d in docs}
    for doc in docs:
        graph.add_node(
            doc.id,
            label=doc.original_filename,
            node_type=GraphNodeType.DOCUMENT.value,
            category=doc.classification,
            document_id=doc.id,
            page_number=1,
            epistemic_status="directly_documented_fact",
            recovery_location=None,
        )

    items = (
        db.query(EvidenceItem)
        .filter(EvidenceItem.case_id == case_id, EvidenceItem.document_id.in_(doc_ids))
        .all()
    )
    for item in items:
        ntype = (
            GraphNodeType.JUDICIAL_FINDING.value
            if item.epistemic_status == "judicial_finding"
            else GraphNodeType.EXPERT_OPINION.value
            if item.epistemic_status == "expert_opinion"
            else GraphNodeType.STATEMENT.value
            if item.category == "witness_statement"
            else GraphNodeType.EVIDENCE_ITEM.value
        )
        graph.add_node(
            item.id,
            label=item.title,
            node_type=ntype,
            category=item.category,
            document_id=item.document_id,
            page_number=item.page_number,
            epistemic_status=item.epistemic_status,
            recovery_location=item.recovery_location,
        )

    entities = (
        db.query(Entity)
        .filter(Entity.case_id == case_id, Entity.document_id.in_(doc_ids))
        .all()
    )
    for ent in entities:
        if ent.category in {"PERSON", "LOCATION", "ORGANIZATION"}:
            ntype = (
                GraphNodeType.PERSON.value
                if ent.category == "PERSON"
                else GraphNodeType.ORGANIZATION.value
                if ent.category == "ORGANIZATION"
                else GraphNodeType.LOCATION.value
            )
            graph.add_node(
                ent.id,
                label=ent.name,
                node_type=ntype,
                category=ent.subcategory,
                document_id=ent.document_id,
                page_number=ent.page_number,
                epistemic_status=ent.epistemic_status,
                recovery_location=None,
            )

    events = (
        db.query(TimelineEvent)
        .filter(TimelineEvent.case_id == case_id, TimelineEvent.document_id.in_(doc_ids))
        .all()
    )
    for ev in events:
        graph.add_node(
            ev.id,
            label=f"{ev.event_type} ({ev.event_date_raw or 'undocumented date'})",
            node_type=GraphNodeType.EVENT.value,
            category=ev.event_type,
            document_id=ev.document_id,
            page_number=ev.page_number,
            epistemic_status=ev.epistemic_status,
            recovery_location=None,
        )

    statements = (
        db.query(Statement)
        .filter(Statement.case_id == case_id, Statement.document_id.in_(doc_ids))
        .all()
    )
    for st in statements:
        graph.add_node(
            st.id,
            label=f"Statement (p.{st.page_number})",
            node_type=GraphNodeType.STATEMENT.value,
            category=st.speaker_role,
            document_id=st.document_id,
            page_number=st.page_number,
            epistemic_status=st.epistemic_status,
            recovery_location=None,
        )

    connections = (
        db.query(EvidenceConnection)
        .filter(
            EvidenceConnection.case_id == case_id,
            EvidenceConnection.verification_status != VerificationStatus.REJECTED.value,
        )
        .all()
    )
    for conn in connections:
        src = conn.source_node_id or conn.source_evidence_id
        tgt = conn.target_node_id or conn.target_evidence_id
        if src in graph and tgt in graph:
            graph.add_edge(
                src,
                tgt,
                id=conn.id,
                relationship_type=conn.relationship_type,
                description=conn.description,
                classification=conn.classification,
                verification_status=conn.verification_status,
                suggested_by_ai=conn.suggested_by_ai,
                supporting_document_id=conn.supporting_document_id,
                supporting_page_number=conn.supporting_page_number,
                supporting_passage=conn.supporting_passage,
            )
    return graph


def _node_to_schema(node_id: str, attrs: Dict) -> GraphNode:
    return GraphNode(
        id=node_id,
        label=attrs["label"],
        node_type=attrs.get("node_type", "EvidenceItem"),
        category=attrs["category"],
        document_id=attrs.get("document_id"),
        page_number=attrs.get("page_number"),
        epistemic_status=attrs.get("epistemic_status"),
        recovery_location=attrs.get("recovery_location"),
    )


def _edge_to_schema(u: str, v: str, attrs: Dict) -> GraphEdge:
    return GraphEdge(
        id=attrs["id"],
        source=u,
        target=v,
        relationship_type=attrs["relationship_type"],
        description=attrs["description"],
        classification=attrs["classification"],
        verification_status=attrs["verification_status"],
        suggested_by_ai=attrs["suggested_by_ai"],
        supporting_document_id=attrs["supporting_document_id"],
        supporting_page_number=attrs["supporting_page_number"],
        supporting_passage=attrs["supporting_passage"],
    )


def build_case_graph(db: Session, case_id: str, user: Optional[User] = None) -> EvidenceGraphResponse:
    """Build a NetworkX graph and serialize nodes + edges for frontend visualization."""
    graph = _build_networkx_graph(db, case_id, user=user)
    nodes = [_node_to_schema(nid, attrs) for nid, attrs in graph.nodes(data=True)]
    edges = [_edge_to_schema(u, v, attrs) for u, v, attrs in graph.edges(data=True)]
    return EvidenceGraphResponse(
        case_id=case_id,
        node_count=graph.number_of_nodes(),
        edge_count=graph.number_of_edges(),
        nodes=nodes,
        edges=edges,
    )


def find_evidence_path(
    db: Session,
    *,
    case_id: str,
    source_node_id: str,
    target_node_id: str,
    max_depth: int = 5,
    user: Optional[User] = None,
) -> GraphPathResponse:
    """Find a documented path between two graph nodes and flag any unverified edges."""
    graph = _build_networkx_graph(db, case_id, user=user)
    if source_node_id not in graph or target_node_id not in graph:
        return GraphPathResponse(
            case_id=case_id,
            found=False,
            contains_unverified_edge=False,
            message="One or both specified nodes were not found in this case graph.",
        )

    undirected = graph.to_undirected()
    try:
        node_ids = nx.shortest_path(undirected, source=source_node_id, target=target_node_id)
    except nx.NetworkXNoPath:
        return GraphPathResponse(
            case_id=case_id,
            found=False,
            contains_unverified_edge=False,
            message="No documented relationship path exists between these items.",
        )

    if len(node_ids) - 1 > max_depth:
        return GraphPathResponse(
            case_id=case_id,
            found=False,
            contains_unverified_edge=False,
            message=f"Shortest path exceeds max_depth={max_depth}.",
        )

    path_nodes = [_node_to_schema(nid, graph.nodes[nid]) for nid in node_ids]
    path_edges: list[GraphEdge] = []
    contains_unverified = False

    for u, v in zip(node_ids[:-1], node_ids[1:]):
        if graph.has_edge(u, v):
            attrs = graph.edges[u, v]
            edge_obj = _edge_to_schema(u, v, attrs)
        else:
            attrs = graph.edges[v, u]
            edge_obj = _edge_to_schema(v, u, attrs)
        if edge_obj.verification_status != VerificationStatus.VERIFIED.value:
            contains_unverified = True
        path_edges.append(edge_obj)

    return GraphPathResponse(
        case_id=case_id,
        found=True,
        contains_unverified_edge=contains_unverified,
        node_path=path_nodes,
        edges=path_edges,
        message=(
            "Path contains at least one unverified relationship pending investigator review."
            if contains_unverified
            else "All edges in this path are verified."
        ),
    )


def verify_connection(
    db: Session,
    *,
    case_id: str,
    connection_id: str,
    decision: VerificationStatus,
    classification: Optional[ConnectionClassification],
    note: Optional[str],
    user: User,
) -> EvidenceConnection:
    conn = (
        db.query(EvidenceConnection)
        .filter(
            EvidenceConnection.id == connection_id,
            EvidenceConnection.case_id == case_id,
        )
        .first()
    )
    if conn is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence connection not found for this case.",
        )
    if decision == VerificationStatus.PENDING_REVIEW:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification decision must be VERIFIED or REJECTED.",
        )

    conn.verification_status = decision.value
    if classification is not None:
        conn.classification = classification.value
    conn.verified_by = user.username
    conn.verified_at = datetime.now(timezone.utc)
    conn.verification_note = note
    db.commit()
    db.refresh(conn)
    return conn


def explain_connection(db: Session, case_id: str, connection_id: str) -> Dict:
    """Return exact supporting documents, pages, and passages explaining a graph edge."""
    conn = (
        db.query(EvidenceConnection)
        .filter(
            EvidenceConnection.id == connection_id,
            EvidenceConnection.case_id == case_id,
        )
        .first()
    )
    if conn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connection not found.")
    doc = db.query(Document).filter(Document.id == conn.supporting_document_id).first()
    return {
        "connection_id": conn.id,
        "relationship_type": conn.relationship_type,
        "description": conn.description,
        "classification": conn.classification,
        "verification_status": conn.verification_status,
        "supporting_sources": [
            {
                "document_id": conn.supporting_document_id,
                "filename": doc.original_filename if doc else "unknown",
                "document_version": doc.current_version if doc else 1,
                "page_number": conn.supporting_page_number,
                "supporting_passage": conn.supporting_passage,
            }
        ],
    }
