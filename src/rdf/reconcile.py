"""Reconcile in-process Oxigraph project graphs into Postgres."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from typing import Dict, List, Optional, Set

from pyoxigraph import QueryResultsFormat
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from src.db.models import Assertion, Entity, Relation
from src.engine.rdf_generation import bump_generation
from src.rdf.store import get_rdf_store
from src.rdf.vocab import (
    ASSERTION_NS,
    ENTITY_NS,
    GraphKind,
    graph_iri,
    parse_assertion_iri,
    parse_entity_iri,
    parse_predicate_iri,
)


@dataclass
class ReconcileStats:
    entities: int = 0
    assertions: int = 0
    relations: int = 0


def _sparql_bindings(sparql: str) -> List[Dict[str, Optional[str]]]:
    raw = get_rdf_store().raw.query(sparql).serialize(format=QueryResultsFormat.JSON)
    payload = json.loads(raw)
    rows: List[Dict[str, Optional[str]]] = []
    for binding in payload.get("results", {}).get("bindings", []):
        rows.append({k: v.get("value") for k, v in binding.items()})
    return rows


def _literal_float(value: Optional[str], default: float = 0.6) -> float:
    if value is None:
        return default
    try:
        return float(value)
    except ValueError:
        return default


def _literal_int(value: Optional[str], default: int = 1) -> int:
    if value is None:
        return default
    try:
        return int(float(value))
    except ValueError:
        return default


def reconcile_project_from_store(db: Session, project_id: uuid.UUID) -> ReconcileStats:
    """Upsert Postgres rows from Oxigraph named graphs for one project."""
    stats = ReconcileStats()
    g_ent = graph_iri(project_id, GraphKind.ENTITIES)
    g_assert = graph_iri(project_id, GraphKind.ASSERTIONS)
    g_rel = graph_iri(project_id, GraphKind.RELATIONS)

    entity_rows = _sparql_bindings(
        f"""
        PREFIX cdt: <https://condensate.io/ns#>
        PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
        SELECT ?e ?label ?type ?conf WHERE {{
          GRAPH <{g_ent}> {{
            ?e a cdt:Entity .
            OPTIONAL {{ ?e rdfs:label ?label }}
            OPTIONAL {{ ?e cdt:entityType ?type }}
            OPTIONAL {{ ?e cdt:confidence ?conf }}
          }}
        }}
        """
    )
    seen_entities: Set[uuid.UUID] = set()
    for row in entity_rows:
        eiri = row.get("e")
        if not eiri or not eiri.startswith(ENTITY_NS):
            continue
        eid = parse_entity_iri(eiri)
        seen_entities.add(eid)
        ent = db.get(Entity, eid)
        if ent is None:
            ent = Entity(
                id=eid,
                project_id=project_id,
                canonical_name=row.get("label") or "unknown",
                type=row.get("type") or "concept",
                aliases=[],
                confidence=_literal_float(row.get("conf"), 0.5),
            )
            db.add(ent)
        else:
            if row.get("label"):
                ent.canonical_name = row["label"]
            if row.get("type"):
                ent.type = row["type"]
            ent.confidence = _literal_float(row.get("conf"), ent.confidence)
        stats.entities += 1

    assertion_rows = _sparql_bindings(
        f"""
        PREFIX cdt: <https://condensate.io/ns#>
        PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
        SELECT ?a ?subj ?pred ?obj ?status ?polarity ?confidence ?subjectText ?objectText WHERE {{
          GRAPH <{g_assert}> {{
            ?a a cdt:Assertion .
            ?a rdf:subject ?subj ;
               rdf:predicate ?pred ;
               rdf:object ?obj .
            OPTIONAL {{ ?a cdt:status ?status }}
            OPTIONAL {{ ?a cdt:polarity ?polarity }}
            OPTIONAL {{ ?a cdt:confidence ?confidence }}
            OPTIONAL {{ ?a cdt:subjectText ?subjectText }}
            OPTIONAL {{ ?a cdt:objectText ?objectText }}
          }}
        }}
        """
    )
    seen_assertions: Set[uuid.UUID] = set()
    for row in assertion_rows:
        ai = row.get("a")
        if not ai or not ai.startswith(ASSERTION_NS):
            continue
        aid = parse_assertion_iri(ai)
        seen_assertions.add(aid)
        subj_ent: Optional[uuid.UUID] = None
        subj_text = row.get("subjectText")
        subj_term = row.get("subj") or ""
        if subj_term.startswith(ENTITY_NS):
            try:
                subj_ent = parse_entity_iri(subj_term)
            except ValueError:
                subj_text = subj_text or subj_term
        elif subj_term and not subj_text:
            subj_text = subj_term

        obj_ent: Optional[uuid.UUID] = None
        obj_text = row.get("objectText")
        obj_term = row.get("obj") or ""
        if obj_term.startswith(ENTITY_NS):
            try:
                obj_ent = parse_entity_iri(obj_term)
            except ValueError:
                obj_text = obj_text or obj_term
        elif obj_term and not obj_text:
            obj_text = obj_term

        pred_iri = row.get("pred") or ""
        predicate = (
            parse_predicate_iri(pred_iri) if pred_iri.startswith("https://condensate.io/predicate/") else pred_iri
        )

        assertion = db.get(Assertion, aid)
        if assertion is None:
            assertion = Assertion(
                id=aid,
                project_id=project_id,
                subject_entity_id=subj_ent,
                subject_text=subj_text,
                predicate=predicate or "related_to",
                object_entity_id=obj_ent,
                object_text=obj_text,
                polarity=_literal_int(row.get("polarity"), 1),
                confidence=_literal_float(row.get("confidence"), 0.6),
                status=row.get("status") or "active",
                provenance=[],
            )
            db.add(assertion)
        else:
            assertion.subject_entity_id = subj_ent
            assertion.subject_text = subj_text
            assertion.predicate = predicate or assertion.predicate
            assertion.object_entity_id = obj_ent
            assertion.object_text = obj_text
            assertion.polarity = _literal_int(row.get("polarity"), assertion.polarity)
            assertion.confidence = _literal_float(row.get("confidence"), assertion.confidence)
            if row.get("status"):
                assertion.status = row["status"]
        stats.assertions += 1

    rel_rows = _sparql_bindings(
        f"""
        PREFIX cdt: <https://condensate.io/ns#>
        PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
        SELECT ?from ?to ?pred ?rtype WHERE {{
          GRAPH <{g_rel}> {{
            ?from ?pred ?to .
            FILTER (STRSTARTS(STR(?pred), "https://condensate.io/ns#"))
            BIND(REPLACE(STR(?pred), "https://condensate.io/ns#", "") AS ?rtype)
          }}
        }}
        """
    )
    seen_rel_keys: Set[tuple] = set()
    for row in rel_rows:
        fterm = row.get("from") or ""
        tterm = row.get("to") or ""
        if not (fterm.startswith(ENTITY_NS) and tterm.startswith(ENTITY_NS)):
            continue
        try:
            fid = parse_entity_iri(fterm)
            tid = parse_entity_iri(tterm)
        except ValueError:
            continue
        rtype = (row.get("rtype") or "related_to").replace("relation/", "")
        key = (fid, tid, rtype)
        if key in seen_rel_keys:
            continue
        seen_rel_keys.add(key)
        existing = (
            db.execute(
                select(Relation).where(
                    Relation.project_id == project_id,
                    Relation.from_id == fid,
                    Relation.to_id == tid,
                    Relation.relation_type == rtype,
                )
            )
            .scalars()
            .first()
        )
        if existing is None:
            db.add(
                Relation(
                    project_id=project_id,
                    from_id=fid,
                    to_id=tid,
                    from_kind="entity",
                    to_kind="entity",
                    relation_type=rtype,
                    confidence=0.5,
                    provenance=[],
                )
            )
            stats.relations += 1

    if seen_entities:
        db.execute(
            delete(Entity).where(
                Entity.project_id == project_id, Entity.id.not_in(seen_entities)
            )
        )
    if seen_assertions:
        db.execute(
            delete(Assertion).where(
                Assertion.project_id == project_id,
                Assertion.id.not_in(seen_assertions),
            )
        )

    db.commit()
    bump_generation(project_id)
    return stats


def reconcile_project_from_postgres(db: Session, project_id: uuid.UUID) -> None:
    """Rebuild Oxigraph from authoritative Postgres rows."""
    get_rdf_store().rebuild_project(db, project_id)
    bump_generation(project_id)