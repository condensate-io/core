# Specification: RDF Vocabulary

This document is the **Source of Truth** for how Condensate's Postgres model ([Memory Schema](memory-schema.md)) maps to RDF. It implements the mapping in [RFC 0004](../rfcs/0004-rdf-sparql-incremental-ingest.md). The code is `src/rdf/vocab.py` (IRIs) and `src/rdf/projector.py` (quads).

Postgres remains the system of record. The RDF dataset is a projection of it.

## 1. Namespaces

| Prefix | IRI |
| :--- | :--- |
| `cdt:` | `https://condensate.io/ns#` |
| `rdf:` | `http://www.w3.org/1999/02/22-rdf-syntax-ns#` |
| `rdfs:` | `http://www.w3.org/2000/01/rdf-schema#` |
| `xsd:` | `http://www.w3.org/2001/XMLSchema#` |
| `prov:` | `http://www.w3.org/ns/prov#` |
| `skos:` | `http://www.w3.org/2004/02/skos/core#` |

## 2. Resource IRIs

`{id}` is always a canonical lowercase hyphenated UUID.

| Resource | IRI |
| :--- | :--- |
| Project | `https://condensate.io/project/{project_id}` |
| Entity | `https://condensate.io/entity/{id}` |
| Assertion | `https://condensate.io/assertion/{id}` |
| Episodic item | `https://condensate.io/episodic/{id}` |
| Ontology node | `https://condensate.io/ontology/{id}` |
| Relation | `https://condensate.io/relation/{id}` |
| Evidence entry | `https://condensate.io/assertion/{id}/evidence/{index}` |
| Proof envelope | `https://condensate.io/assertion/{id}/proof/{index}` |
| Assertion predicate | `https://condensate.io/predicate/{percent-encoded predicate}` |

`{index}` is the zero-based position of the entry in `Assertion.provenance`.

Assertion predicates are free text, so they get their own namespace. An extracted predicate named `status` cannot collide with `cdt:status`. Every byte outside `A-Z a-z 0-9 _ . - ~` is percent-encoded, so the original string can be recovered exactly.

Relation types become `cdt:{percent-encoded relation_type}` (for example `cdt:is_a`, `cdt:part_of`, `cdt:co_occurs_with`). A relation type that equals a term of this vocabulary (for example `status`) becomes `cdt:relation/{name}` instead.

## 3. Named graphs

One dataset per deployment. Each project has its own graphs, and project isolation is graph isolation.

| Graph IRI | Contents |
| :--- | :--- |
| `https://condensate.io/project/{project_id}/episodic` | Episodic items |
| `https://condensate.io/project/{project_id}/assertions` | Assertion reifiers, active and historical |
| `https://condensate.io/project/{project_id}/entities` | Entities, types, aliases |
| `https://condensate.io/project/{project_id}/relations` | Relation edges and their annotations |
| `https://condensate.io/project/{project_id}/ontology` | Ontology nodes (SKOS) |
| `https://condensate.io/project/{project_id}/provenance` | Derivation links, evidence, proof envelopes, supersession |

## 4. Assertions

### 4.1 Reifier pattern

The assertion IRI is the reifier of the claim. The projector writes the SPARQL 1.1-compatible reification pattern that RFC 0004 allows when triple terms are unavailable, so the output loads into any N-Quads 1.1 parser:

```turtle
<https://condensate.io/assertion/{id}>
    a rdf:Statement, cdt:Assertion ;
    rdf:subject   <https://condensate.io/entity/{subject_id}> ;
    rdf:predicate <https://condensate.io/predicate/uses> ;
    rdf:object    "PostgreSQL" ;
    cdt:subjectText "api" ;
    cdt:objectText  "PostgreSQL" ;
    cdt:status "active" ;
    cdt:polarity 1 ;
    cdt:confidence "0.9"^^xsd:double .
```

The equivalent RDF 1.2 form is `<assertion> rdf:reifies <<( s p o )>>`. The projector does not emit triple terms.

The claim `s p o` is **not** asserted as a plain triple. A superseded, rejected, or negated claim therefore never appears as a fact.

### 4.2 Subject and object terms

* A linked entity (`subject_entity_id` / `object_entity_id`) that exists in the same project is an entity IRI.
* Otherwise the term is the literal `subject_text` / `object_text`.
* `cdt:subjectText` and `cdt:objectText` keep the original strings in both cases.

### 4.3 Annotation properties

A property is omitted when the column is null.

| Property | Column | Datatype |
| :--- | :--- | :--- |
| `cdt:status` | `status` | string |
| `cdt:polarity` | `polarity` | `xsd:integer` |
| `cdt:confidence` | `confidence` | `xsd:double` |
| `cdt:strength` | `strength` | `xsd:double` |
| `cdt:stratum` | `stratum` | string |
| `cdt:validFrom` | `valid_from` | `xsd:dateTime` |
| `cdt:validUntil` | `valid_until` | `xsd:dateTime` |
| `cdt:firstSeenAt` | `first_seen_at` | `xsd:dateTime` |
| `cdt:lastSeenAt` | `last_seen_at` | `xsd:dateTime` |
| `cdt:evidenceCount` | `evidence_count` | `xsd:integer` |
| `cdt:temporalStep` | `temporal_step` | `xsd:integer` |
| `cdt:instructionScore` | `instruction_score` | `xsd:double` |
| `cdt:safetyScore` | `safety_score` | `xsd:double` |
| `cdt:reviewedBy` | `reviewed_by` | string |
| `cdt:reviewedAt` | `reviewed_at` | `xsd:dateTime` |
| `cdt:rejectionReason` | `rejection_reason` | string |
| `cdt:metadata` | `metadata` | `rdf:JSON` |

### 4.4 Status and polarity

`status` is one of `pending_review`, `approved`, `rejected`, `active`, `superseded`, `contested`. Default agent retrieval reads `active` and `approved`. Audit queries read the full chain.

`polarity` is `1` for an affirmed claim and `-1` for a negated claim.

```sparql
PREFIX cdt: <https://condensate.io/ns#>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>

SELECT ?subject ?predicate ?object ?polarity ?confidence WHERE {
  GRAPH <https://condensate.io/project/{project_id}/assertions> {
    ?a rdf:subject ?subject ;
       rdf:predicate ?predicate ;
       rdf:object ?object ;
       cdt:status ?status ;
       cdt:polarity ?polarity ;
       cdt:confidence ?confidence .
    FILTER (?status IN ("active", "approved"))
  }
}
```

### 4.5 Supersession

The newer assertion points at the one it replaced, in the provenance graph:

```turtle
<https://condensate.io/assertion/{new}> cdt:supersedes <https://condensate.io/assertion/{old}> .
```

The older assertion stays in the assertions graph with `cdt:status "superseded"` and `cdt:validUntil`. The full chain is `?new cdt:supersedes+ ?older`.

## 5. Provenance

All triples in this section are in the provenance graph.

### 5.1 Derivation

`prov:wasDerivedFrom` links an assertion, relation, or ontology node to an episodic item of the same project. The link comes from:

* an evidence entry's `episodic_id`,
* a relation batch entry's `item_ids`, or
* a proof envelope `input_hashes` value that equals the SHA-256 of an episodic item's text.

Envelope input hashes cover the whole condensation batch, so a link derived from them means "was an input to this derivation", not "contains this exact claim".

### 5.2 Evidence entries

```turtle
<https://condensate.io/assertion/{id}> cdt:evidence <https://condensate.io/assertion/{id}/evidence/0> .
<https://condensate.io/assertion/{id}/evidence/0>
    a cdt:Evidence ;
    cdt:quote "we moved to PostgreSQL" ;
    prov:wasDerivedFrom <https://condensate.io/episodic/{item_id}> .
```

### 5.3 Proof envelopes

[RFC 0002](../rfcs/0002-proof-envelope.md) envelopes are copied, never re-signed.

| Property | Meaning |
| :--- | :--- |
| `cdt:proofEnvelope` | Assertion to envelope resource (typed `cdt:ProofEnvelope`) |
| `cdt:signature` | HMAC-SHA256 hex signature |
| `cdt:envelope` | The complete envelope as `rdf:JSON`; signature verification runs against this value |
| `cdt:method` | `provenance.method` |
| `cdt:model` | `provenance.model` |
| `cdt:inputHash` | One per `provenance.input_hashes` value |

## 6. Entities

Entities graph.

| Triple | Column |
| :--- | :--- |
| `a cdt:Entity` | |
| `rdfs:label` | `canonical_name` |
| `cdt:entityType` | `type` |
| `cdt:alias` (one per alias) | `aliases` |
| `cdt:confidence` | `confidence` |
| `cdt:firstSeenAt`, `cdt:lastSeenAt` | `first_seen_at`, `last_seen_at` |

## 7. Relations

Relations graph. Each relation is written twice: as a plain edge, so property paths work, and as a reifier that carries annotations.

```turtle
<https://condensate.io/entity/{from}> cdt:part_of <https://condensate.io/entity/{to}> .

<https://condensate.io/relation/{id}>
    a rdf:Statement, cdt:Relation ;
    rdf:subject <https://condensate.io/entity/{from}> ;
    rdf:predicate cdt:part_of ;
    rdf:object <https://condensate.io/entity/{to}> ;
    cdt:relationType "part_of" ;
    cdt:confidence "1.0"^^xsd:double ;
    cdt:strength "1.0"^^xsd:double .
```

`cdt:temporalStart`, `cdt:temporalEnd`, and `cdt:metadata` are added when present. `from_kind` / `to_kind` select the entity or ontology namespace. A relation whose endpoint does not exist in the same project is not projected.

## 8. Ontology

Ontology graph.

| Triple | Column |
| :--- | :--- |
| `a skos:Concept` | |
| `skos:prefLabel` | `label` |
| `cdt:nodeType` | `node_type` |
| `cdt:confidence` | `confidence` |
| `skos:broader` (one per parent in the project) | `parent_ids` |

## 9. Episodic items

Episodic graph.

| Triple | Column |
| :--- | :--- |
| `a cdt:EpisodicItem, prov:Entity` | |
| `cdt:source` | `source` |
| `cdt:text` | `text` |
| `cdt:contentHash` | SHA-256 hex of `text` |
| `prov:generatedAtTime` | `occurred_at` |
| `cdt:recordedAt` | `created_at` |
| `cdt:condensedAt` | `condensed_at` |
| `cdt:metadata` | `metadata` (`rdf:JSON`) |

## 10. Literals and determinism

* Timestamps are UTC `xsd:dateTime` values ending in `Z`. A column without a time zone is read as UTC.
* `rdf:JSON` values are serialized with sorted keys and no insignificant whitespace.
* The projector emits no blank nodes. It removes duplicate quads and sorts the lines, so one project snapshot always produces byte-identical N-Quads.

## 11. Isolation

Every quad is written to a graph of the exported project. References that resolve outside the project (entity, assertion, ontology node, or episodic item) are never emitted as IRIs.

## 12. Not projected

These are not part of the projection, so an export is not a full database backup:

* `events`, `policies`, synapses, API keys, data sources, and ingest jobs
* vector references (`qdrant_point_id`, `embedding_ref`)
* access statistics (`access_count`, `last_accessed_at`) and `condense_error`

## 13. Export

* HTTP: `GET /api/v1/export/nq?project_id={project_id}` with an API key of that project. Returns `application/n-quads`.
* CLI: `python -m src.rdf.export --project-id {project_id} --output dump.nq`
