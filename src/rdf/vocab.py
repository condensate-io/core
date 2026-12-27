"""Namespaces, vocabulary terms, and IRI mint/parse helpers (spec/rdf-vocabulary.md)."""

from __future__ import annotations

import uuid
from enum import Enum
from typing import Tuple, Union
from urllib.parse import quote, unquote

BASE = "https://condensate.io/"

CDT = f"{BASE}ns#"
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
XSD = "http://www.w3.org/2001/XMLSchema#"
PROV = "http://www.w3.org/ns/prov#"
SKOS = "http://www.w3.org/2004/02/skos/core#"

PROJECT_NS = f"{BASE}project/"
ENTITY_NS = f"{BASE}entity/"
ASSERTION_NS = f"{BASE}assertion/"
EPISODIC_NS = f"{BASE}episodic/"
ONTOLOGY_NS = f"{BASE}ontology/"
RELATION_NS = f"{BASE}relation/"
PREDICATE_NS = f"{BASE}predicate/"

CDT_TERMS = frozenset(
    {
        # classes
        "Assertion",
        "Entity",
        "EpisodicItem",
        "Evidence",
        "ProofEnvelope",
        "Relation",
        # properties
        "alias",
        "condensedAt",
        "confidence",
        "contentHash",
        "entityType",
        "envelope",
        "evidence",
        "evidenceCount",
        "firstSeenAt",
        "inputHash",
        "instructionScore",
        "lastSeenAt",
        "metadata",
        "method",
        "model",
        "nodeType",
        "objectText",
        "polarity",
        "proofEnvelope",
        "quote",
        "recordedAt",
        "rejectionReason",
        "relationType",
        "reviewedAt",
        "reviewedBy",
        "safetyScore",
        "signature",
        "source",
        "status",
        "stratum",
        "strength",
        "subjectText",
        "supersedes",
        "temporalEnd",
        "temporalStart",
        "temporalStep",
        "text",
        "validFrom",
        "validUntil",
    }
)

Identifier = Union[uuid.UUID, str]


class GraphKind(str, Enum):
    EPISODIC = "episodic"
    ASSERTIONS = "assertions"
    ENTITIES = "entities"
    RELATIONS = "relations"
    ONTOLOGY = "ontology"
    PROVENANCE = "provenance"


def cdt(term: str) -> str:
    if term not in CDT_TERMS:
        raise ValueError(f"Unknown cdt: term: {term!r}")
    return f"{CDT}{term}"


def _uuid_text(value: Identifier) -> str:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, str):
        parsed = uuid.UUID(value)
        if str(parsed) == value.lower():
            return str(parsed)
    raise ValueError(f"Not a UUID: {value!r}")


def _parse_uuid_iri(iri: str, namespace: str) -> uuid.UUID:
    if not iri.startswith(namespace):
        raise ValueError(f"IRI {iri!r} is not in namespace {namespace!r}")
    local = iri[len(namespace) :]
    parsed = uuid.UUID(local)
    if str(parsed) != local:
        raise ValueError(f"IRI {iri!r} does not end in a canonical UUID")
    return parsed


def project_iri(project_id: Identifier) -> str:
    return f"{PROJECT_NS}{_uuid_text(project_id)}"


def entity_iri(entity_id: Identifier) -> str:
    return f"{ENTITY_NS}{_uuid_text(entity_id)}"


def assertion_iri(assertion_id: Identifier) -> str:
    return f"{ASSERTION_NS}{_uuid_text(assertion_id)}"


def episodic_iri(item_id: Identifier) -> str:
    return f"{EPISODIC_NS}{_uuid_text(item_id)}"


def ontology_iri(node_id: Identifier) -> str:
    return f"{ONTOLOGY_NS}{_uuid_text(node_id)}"


def relation_iri(relation_id: Identifier) -> str:
    return f"{RELATION_NS}{_uuid_text(relation_id)}"


def graph_iri(project_id: Identifier, kind: GraphKind) -> str:
    return f"{project_iri(project_id)}/{GraphKind(kind).value}"


def parse_project_iri(iri: str) -> uuid.UUID:
    return _parse_uuid_iri(iri, PROJECT_NS)


def parse_entity_iri(iri: str) -> uuid.UUID:
    return _parse_uuid_iri(iri, ENTITY_NS)


def parse_assertion_iri(iri: str) -> uuid.UUID:
    return _parse_uuid_iri(iri, ASSERTION_NS)


def parse_graph_iri(iri: str) -> Tuple[uuid.UUID, GraphKind]:
    project_part, separator, kind = iri.rpartition("/")
    if not separator:
        raise ValueError(f"Not a graph IRI: {iri!r}")
    return parse_project_iri(project_part), GraphKind(kind)


def _encode_name(name: str) -> str:
    if not name or not name.strip():
        raise ValueError("Predicate names must not be blank")
    return quote(name, safe="")


def predicate_iri(predicate: str) -> str:
    return f"{PREDICATE_NS}{_encode_name(predicate)}"


def parse_predicate_iri(iri: str) -> str:
    if not iri.startswith(PREDICATE_NS) or len(iri) == len(PREDICATE_NS):
        raise ValueError(f"Not a predicate IRI: {iri!r}")
    return unquote(iri[len(PREDICATE_NS) :], errors="strict")


def relation_predicate_iri(relation_type: str) -> str:
    encoded = _encode_name(relation_type)
    if encoded in CDT_TERMS:
        return f"{CDT}relation/{encoded}"
    return f"{CDT}{encoded}"
