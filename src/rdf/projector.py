"""Postgres models → N-Quads (spec/rdf-vocabulary.md)."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.db.models import (
    Assertion,
    Entity,
    EpisodicItem,
    OntologyNode,
    Relation,
)
from src.rdf import nquads
from src.rdf.vocab import (
    CDT,
    PROV,
    RDF,
    RDFS,
    SKOS,
    XSD,
    GraphKind,
    assertion_iri,
    cdt,
    entity_iri,
    episodic_iri,
    graph_iri,
    ontology_iri,
    predicate_iri,
    relation_iri,
    relation_predicate_iri,
)

Triple = Tuple[str, str, str, str]


def _dt(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.isoformat() + "Z"
    return value.isoformat()


def _proof_index(provenance: List[Dict[str, Any]], idx: int) -> bool:
    if idx >= len(provenance):
        return False
    entry = provenance[idx]
    return isinstance(entry, dict) and "signature" in entry and "payload" in entry


def _evidence_index(provenance: List[Dict[str, Any]], idx: int) -> bool:
    if idx >= len(provenance):
        return False
    entry = provenance[idx]
    return isinstance(entry, dict) and (
        "quote" in entry or "episodic_id" in entry
    )


class ProjectProjector:
    def __init__(self, project_id: uuid.UUID) -> None:
        self.project_id = project_id
        self._quads: List[Triple] = []
        self._entity_ids: Set[uuid.UUID] = set()
        self._episodic_hashes: Dict[str, uuid.UUID] = {}

    def _add(self, s: str, p: str, o: str, g: str) -> None:
        self._quads.append((s, p, o, g))

    def _lit(self, s: str, p: str, value: Optional[str], g: str, *, datatype: str | None = None) -> None:
        if value is None:
            return
        self._add(s, p, nquads.literal(value, datatype=datatype), g)

    def _lit_dt(self, s: str, p: str, value: Optional[datetime], g: str) -> None:
        text = _dt(value)
        if text:
            self._lit(s, p, text, g, datatype=XSD + "dateTime")

    def _lit_float(self, s: str, p: str, value: Optional[float], g: str) -> None:
        if value is None:
            return
        self._lit(s, p, f"{value:.17g}", g, datatype=XSD + "double")

    def _lit_int(self, s: str, p: str, value: Optional[int], g: str) -> None:
        if value is None:
            return
        self._lit(s, p, str(int(value)), g, datatype=XSD + "integer")

    def load_context(self, db: Session) -> None:
        ents = db.execute(
            select(Entity.id).where(Entity.project_id == self.project_id)
        ).scalars().all()
        self._entity_ids = set(ents)
        rows = db.execute(
            select(EpisodicItem.id, EpisodicItem.text).where(
                EpisodicItem.project_id == self.project_id
            )
        ).all()
        self._episodic_hashes = {
            hashlib.sha256(text.encode()).hexdigest(): eid for eid, text in rows
        }

    def project_episodic(self, item: EpisodicItem) -> None:
        g = graph_iri(self.project_id, GraphKind.EPISODIC)
        s = episodic_iri(item.id)
        self._add(s, RDF + "type", cdt("EpisodicItem"), g)
        self._lit(s, cdt("source"), item.source, g)
        self._lit(s, cdt("text"), item.text, g)
        self._lit_dt(s, cdt("condensedAt"), item.condensed_at, g)

    def project_entity(self, entity: Entity) -> None:
        g = graph_iri(self.project_id, GraphKind.ENTITIES)
        s = entity_iri(entity.id)
        self._add(s, RDF + "type", cdt("Entity"), g)
        self._lit(s, RDFS + "label", entity.canonical_name, g)
        self._lit(s, cdt("entityType"), entity.type, g)
        self._lit_float(s, cdt("confidence"), entity.confidence, g)
        for alias in entity.aliases or []:
            if alias:
                self._lit(s, cdt("alias"), alias, g)

    def _assertion_term(
        self, entity_id: Optional[uuid.UUID], text: Optional[str]
    ) -> str:
        if entity_id and entity_id in self._entity_ids:
            return entity_iri(entity_id)
        return nquads.literal(text or "")

    def project_assertion(self, assertion: Assertion) -> None:
        g_assert = graph_iri(self.project_id, GraphKind.ASSERTIONS)
        g_prov = graph_iri(self.project_id, GraphKind.PROVENANCE)
        s = assertion_iri(assertion.id)
        subj = self._assertion_term(assertion.subject_entity_id, assertion.subject_text)
        pred = predicate_iri(assertion.predicate or "")
        obj = self._assertion_term(assertion.object_entity_id, assertion.object_text)

        self._add(s, RDF + "type", cdt("Assertion"), g_assert)
        self._add(s, RDF + "type", RDF + "Statement", g_assert)
        self._add(s, RDF + "subject", subj if subj.startswith('"') else subj, g_assert)
        self._add(s, RDF + "predicate", pred, g_assert)
        self._add(s, RDF + "object", obj if obj.startswith('"') else obj, g_assert)

        self._lit(s, cdt("subjectText"), assertion.subject_text, g_assert)
        self._lit(s, cdt("objectText"), assertion.object_text, g_assert)
        self._lit(s, cdt("status"), assertion.status, g_assert)
        self._lit_int(s, cdt("polarity"), assertion.polarity, g_assert)
        self._lit_float(s, cdt("confidence"), assertion.confidence, g_assert)
        self._lit_float(s, cdt("strength"), assertion.strength, g_assert)
        self._lit(s, cdt("stratum"), assertion.stratum, g_assert)
        self._lit_dt(s, cdt("validFrom"), assertion.valid_from, g_assert)
        self._lit_dt(s, cdt("validUntil"), assertion.valid_until, g_assert)
        self._lit_int(s, cdt("evidenceCount"), assertion.evidence_count, g_assert)
        if assertion.temporal_step is not None:
            self._lit_int(s, cdt("temporalStep"), assertion.temporal_step, g_assert)

        if assertion.supersedes_id:
            old = assertion_iri(assertion.supersedes_id)
            self._add(s, cdt("supersedes"), old, g_prov)

        self._project_provenance(assertion.id, assertion.provenance or [], g_prov)

    def _project_provenance(
        self,
        assertion_id: uuid.UUID,
        provenance: List[Dict[str, Any]],
        g_prov: str,
    ) -> None:
        airi = assertion_iri(assertion_id)
        for idx, entry in enumerate(provenance):
            if not isinstance(entry, dict):
                continue
            if _proof_index(provenance, idx):
                proof_iri = f"{airi}/proof/{idx}"
                self._add(airi, cdt("proofEnvelope"), proof_iri, g_prov)
                self._add(proof_iri, RDF + "type", cdt("ProofEnvelope"), g_prov)
                self._lit(proof_iri, cdt("signature"), entry.get("signature"), g_prov)
                self._add(proof_iri, cdt("envelope"), nquads.literal_json(entry), g_prov)
                prov = entry.get("provenance") or {}
                self._lit(proof_iri, cdt("method"), prov.get("method"), g_prov)
                self._lit(proof_iri, cdt("model"), prov.get("model"), g_prov)
                for h in prov.get("input_hashes") or []:
                    if h:
                        self._lit(proof_iri, cdt("inputHash"), str(h), g_prov)
                        epi = self._episodic_hashes.get(str(h))
                        if epi:
                            self._add(
                                proof_iri,
                                PROV + "wasDerivedFrom",
                                episodic_iri(epi),
                                g_prov,
                            )
            elif _evidence_index(provenance, idx):
                ev_iri = f"{airi}/evidence/{idx}"
                self._add(airi, cdt("evidence"), ev_iri, g_prov)
                self._add(ev_iri, RDF + "type", cdt("Evidence"), g_prov)
                self._lit(ev_iri, cdt("quote"), entry.get("quote"), g_prov)
                eid = entry.get("episodic_id")
                if eid:
                    try:
                        parsed = uuid.UUID(str(eid))
                        self._add(
                            ev_iri,
                            PROV + "wasDerivedFrom",
                            episodic_iri(parsed),
                            g_prov,
                        )
                    except ValueError:
                        pass

    def _endpoint_iri(self, kind: str, node_id: uuid.UUID) -> str:
        if kind == "entity":
            return entity_iri(node_id)
        return ontology_iri(node_id)

    def project_relation(self, relation: Relation) -> None:
        g_rel = graph_iri(self.project_id, GraphKind.RELATIONS)
        g_prov = graph_iri(self.project_id, GraphKind.PROVENANCE)
        from_iri = self._endpoint_iri(relation.from_kind, relation.from_id)
        to_iri = self._endpoint_iri(relation.to_kind, relation.to_id)
        pred = relation_predicate_iri(relation.relation_type)

        self._add(from_iri, pred, to_iri, g_rel)

        s = relation_iri(relation.id)
        self._add(s, RDF + "type", cdt("Relation"), g_rel)
        self._add(s, RDF + "type", RDF + "Statement", g_rel)
        self._add(s, RDF + "subject", from_iri, g_rel)
        self._add(s, RDF + "predicate", pred, g_rel)
        self._add(s, RDF + "object", to_iri, g_rel)
        self._lit(s, cdt("relationType"), relation.relation_type, g_rel)
        self._lit_float(s, cdt("confidence"), relation.confidence, g_rel)
        self._lit_float(s, cdt("strength"), relation.strength, g_rel)
        if relation.temporal_start is not None:
            self._lit_int(s, cdt("temporalStart"), relation.temporal_start, g_rel)
        if relation.temporal_end is not None:
            self._lit_int(s, cdt("temporalEnd"), relation.temporal_end, g_rel)
        for prov_entry in relation.provenance or []:
            if isinstance(prov_entry, dict):
                for item_id in prov_entry.get("item_ids") or []:
                    try:
                        parsed = uuid.UUID(str(item_id))
                        self._add(
                            s,
                            PROV + "wasDerivedFrom",
                            episodic_iri(parsed),
                            g_prov,
                        )
                    except ValueError:
                        continue

    def project_ontology(self, node: OntologyNode) -> None:
        g = graph_iri(self.project_id, GraphKind.ONTOLOGY)
        s = ontology_iri(node.id)
        self._add(s, RDF + "type", SKOS + "Concept", g)
        self._lit(s, SKOS + "prefLabel", node.label, g)
        self._lit(s, cdt("nodeType"), node.node_type, g)
        self._lit_float(s, cdt("confidence"), node.confidence, g)
        for parent in node.parent_ids or []:
            try:
                pid = uuid.UUID(str(parent))
                self._add(s, SKOS + "broader", ontology_iri(pid), g)
            except ValueError:
                continue

    def project_all(self, db: Session) -> str:
        self._quads = []
        self.load_context(db)
        for item in db.execute(
            select(EpisodicItem).where(EpisodicItem.project_id == self.project_id)
        ).scalars():
            self.project_episodic(item)
        for ent in db.execute(
            select(Entity).where(Entity.project_id == self.project_id)
        ).scalars():
            self.project_entity(ent)
        for assertion in db.execute(
            select(Assertion).where(Assertion.project_id == self.project_id)
        ).scalars():
            self.project_assertion(assertion)
        for rel in db.execute(
            select(Relation).where(Relation.project_id == self.project_id)
        ).scalars():
            self.project_relation(rel)
        for node in db.execute(
            select(OntologyNode).where(OntologyNode.project_id == self.project_id)
        ).scalars():
            self.project_ontology(node)
        return nquads.serialize_quads(self._quads)

    def project_assertions_delta(
        self, assertions: Iterable[Assertion]
    ) -> List[Triple]:
        """Quads for a condensation batch (entities must already be in context)."""
        out: List[Triple] = []
        before = len(self._quads)
        for assertion in assertions:
            self.project_assertion(assertion)
        out = self._quads[before:]
        return out