# RFC 0004: RDF + SPARQL Graph Store and Incremental Ingest

| Metadata | Value |
| :--- | :--- |
| **RFC ID** | 0004 |
| **Title** | RDF + SPARQL Graph Store and Incremental Ingest |
| **Status** | Accepted |
| **Created** | 2026-12-28 |
| **Authors** | Condensate Core |

## Summary

Condensate already models knowledge as subject–predicate–object assertions, but it stores and queries that graph as relational rows plus `ILIKE` scans. Short, frequent writes also re-run expensive condensation work, which can slow process ingestion by orders of magnitude as a project grows.

This RFC proposes two tightly coupled changes:

1. **Incremental, coalesced ingest** so a short update stores cheaply and condenses only new items, in batches.
2. **An RDF 1.2 / SPARQL 1.2 projection** of the causal graph, with bulk load, named graphs, and SPARQL query, so large datasets can be loaded and queried without scanning the whole project.

Postgres remains the system of record for HITL review, proof envelopes, and transactional writes. RDF is the query and bulk-exchange layer.

## Motivation

Agents and ingest jobs write many small observations: one file, one chat turn, one tool result. The current hot paths treat each of those writes as a full condensation job. Query paths then recover graph structure with substring search instead of indexed triple patterns.

That combination is the wrong shape for large datasets:

- Write amplification grows with project size on the v1/SDK path.
- Per-item condensation pays NER, canonicalization, guardrails, synapse scoring, and consolidation even when the payload is one sentence.
- Graph queries cannot express multi-hop patterns, named-graph isolation, or bulk dump/load.
- There is no standard interchange format for already-structured triples.

RDF and SPARQL are the W3C standards for this graph shape. They do not replace condensation of raw text. They make structured load and graph query efficient after facts exist.

## Current architecture (assessment)

### Write paths

| Entry | Store | Condensation trigger | Scope of work |
| :--- | :--- | :--- | :--- |
| `POST /api/v1/episodic` and Python SDK `store_memory` | One `EpisodicItem` + one embedding + one Qdrant upsert | `_condense_project_background` | **Every episodic item in the project** |
| MCP `store_memory` | Same single-item store | `run_async_condensation` | The new item only, but as a batch of 1 |
| `POST /api/v1/episodic/bulk` | Batched embed/store | `process_and_condense_batch` | Chunks of `CONDENSE_BATCH_SIZE` (default 40) |
| Ingest jobs (`IngestService`) | Parallel fetch, hash skip, bulk artifacts | One background batch condense | New artifacts in the run |
| `ingest_codebase.py` | One MCP `store_memory` per file, 8 workers | One condensation per file | Per file |
| Embedded SQLite SDK | Insert + regex triple extract | Immediate, local | Per item, no NER/LLM |

`EpisodicItem` has no condensed/processed marker. Distillation never records which items have already been consumed, so any “condense this project” call reprocesses history.

### Condensation cost per invocation

`Condenser.distill` always runs, even for a one-item batch:

1. Optional GLiNER NER (`urchade/gliner_small-v2`) unless the batch is entirely source code.
2. Deterministic L3 extraction over concatenated batch text.
3. Optional sequential LLM extraction, one generate call per item.
4. Entity canonicalization with a batch-scoped lookup, then a commit.
5. Pairwise `co_occurs_with` edge synthesis, capped at 40 entities.
6. Per-fact duplicate `SELECT` on subject/predicate/object text, then guardrails + HMAC envelope.
7. Per-assertion supersession lookup.
8. Synapse creation: O(k²) over new assertions in the batch.
9. If synapses are enabled (default), a full Louvain consolidation cycle over the project’s strong synapses.

PR #8 batched the ingest-job and bulk paths. The SDK, v1 single-item, MCP, and `ingest_codebase.py` paths still miss that work.

### Query paths

- Memory retrieval mixes Qdrant vector search with `ILIKE '%keyword%'` over assertions, events, and episodic text.
- Graph traversal seeds entities by `canonical_name` substring, then spreading activation over `relations`.
- MCP `query_graph` is another `ILIKE` over entity names and assertion text.
- Graph analytics loads **all** project entities and relations into NetworkX on every request.
- There is no SPARQL endpoint, no named graph, no Turtle/N-Quads dump, and no Graph Store Protocol.

The relational schema is already close to RDF: `Assertion` is documented as a subject–predicate–object triple with provenance. Identity, graph names, and query language are the missing standards layer.

## Root cause: short updates

The orders-of-magnitude ingest regression is write amplification, not RDF absence.

### 1. v1/SDK recondenses the whole project on every write

```267:282:src/server/v1_api.py
async def _condense_project_background(project_id: uuid.UUID) -> None:
    ...
        stmt = select(EpisodicItem).where(EpisodicItem.project_id == project_id)
        items = db.execute(stmt).scalars().all()
        if not items:
            return
        condenser = Condenser(db)
        await condenser.distill(project_id, items)
```

Python `CondensateClient.store_memory` posts to `/api/v1/episodic`. After *N* short writes, condensation work is proportional to `1 + 2 + … + N = O(N²)` item-visits, and each visit still pays pipeline setup. At 10 items this is noise. At 10,000 items it is the dominant cost.

### 2. MCP and codebase ingest condense one item at a time

MCP `store_memory` stores quickly, then queues `Condenser.distill(project_id, [item])`. FastAPI `BackgroundTasks` run after the response, per request. A burst of short updates becomes a queue of batch-size-1 jobs. Each job still:

- loads ontology labels
- may run GLiNER
- canonicalizes and commits
- synthesizes edges
- runs per-fact duplicate checks
- may run a project-wide consolidation cycle

`ingest_codebase.py` uses this path with 8 parallel workers, so condensation jobs also contend for the DB and the NER singleton.

### 3. Batching exists, but the default agent path does not use it

`IngressAgent.process_and_condense_batch` already chunks at 40 items, batches embeddings, and bulk-upserts Qdrant. `/episodic/bulk` and ingest jobs use it. The public SDK and MCP tools do not.

### 4. Query cost grows with graph size independently of ingest

Even after ingest is fixed, `ILIKE` and full-graph NetworkX loads will not stay efficient at millions of assertions. SPARQL over SPO/POS/OSP indexes is the standard remedy.

## Goals

- Short writes stay cheap: persist the episodic item and return; do not recondense history.
- Condensation is incremental and coalesced: only uncondensed items, in batches.
- Structured facts can be bulk-loaded as RDF without walking the NER/LLM pipeline.
- Graph queries use SPARQL (property paths, named graphs, filters on status/time).
- Existing REST/MCP/SDK contracts keep working.
- Provenance, supersession, polarity, and project isolation survive the RDF mapping.
- Embedded/zero-config mode still works: local Oxigraph (or equivalent) beside SQLite.

## Non-goals

- Replacing Postgres as the transactional system of record in the first phases.
- Using an LLM to answer SPARQL.
- Making raw-text condensation itself “RDF fast.” NER/LLM remain the slow path for unstructured input.
- Full OWL reasoning in v1 of this work.
- Changing ContradictionBench or LoCoMo scoring semantics.

## Proposed design

### A. Incremental ingest (must land first)

RDF bulk load cannot fix a pipeline that recondenses the project on every SDK write.

1. **Mark condensation state** on `episodic_items`: `condensed_at`, `condense_error`, content hash already available via text.
2. **Stop full-project recondense** on `POST /v1/episodic`. Queue only the new item id.
3. **Coalesce short writes** per project: a debounce window (for example 50–250 ms) or a size threshold (`CONDENSE_BATCH_SIZE`) flushes one batch.
4. **Route MCP `store_memory` and `ingest_codebase.py` through the same coalescer**, and add a bulk MCP/`store_memory` batch tool.
5. **Skip already-condensed items** inside `Condenser.distill`.
6. **Move consolidation off the per-batch path.** Run Louvain/LLM consolidation on a timer or after N new assertions, not after every write.
7. **Batch duplicate detection and supersession** instead of one `SELECT` per fact.
8. **Keep `/episodic/bulk?wait=true`** as the synchronous benchmark path.

Expected effect: ingest cost becomes linear in *new* items, and short updates share NER/canonicalization/edge work.

### B. RDF data model

Use RDF 1.2 datasets (named graphs + triple terms / annotations). SPARQL 1.2 Query and SPARQL 1.2 Graph Store Protocol are the target standards; SPARQL 1.1 remains acceptable for engines that have not finished 1.2.

**Named graphs (one dataset per deployment, graphs per project and stratum):**

| Graph IRI | Contents |
| :--- | :--- |
| `https://condensate.io/project/{project_id}/episodic` | Episodic items as provenance entities |
| `https://condensate.io/project/{project_id}/assertions` | Active and historical assertion claims |
| `https://condensate.io/project/{project_id}/entities` | Canonical entities, types, aliases |
| `https://condensate.io/project/{project_id}/relations` | `is_a`, `part_of`, `co_occurs_with`, … |
| `https://condensate.io/project/{project_id}/ontology` | Ontology nodes (SKOS) |
| `https://condensate.io/project/{project_id}/provenance` | Proof envelopes, supersession, evidence links |

Project isolation is graph isolation. A SPARQL query is always scoped with `FROM` / `FROM NAMED` or `GRAPH <…>`.

**Vocabulary sketch** (`cdt:` = `https://condensate.io/ns#`):

- Entity: `cdt:Entity`, `rdfs:label`, `cdt:alias`, `cdt:entityType`
- Assertion reifier: each assertion IRI `https://condensate.io/assertion/{id}` `rdf:reifies << s p o >>` (RDF 1.2) or RDF-star equivalent
- Annotation properties: `cdt:confidence`, `cdt:status`, `cdt:polarity`, `cdt:strength`, `cdt:validFrom`, `cdt:validUntil`, `cdt:supersedes`, `cdt:stratum`
- Provenance: PROV-O (`prov:wasDerivedFrom`, `prov:generatedAtTime`) plus `cdt:proofEnvelope` / `cdt:signature`
- Relations: map `relation_type` to `cdt:` predicates; keep Hebbian `cdt:strength` as annotation or named-graph metadata

Literals keep datatypes. Entity objects are IRIs, not strings, once canonicalized. Unresolved `subject_text` / `object_text` remain literals until linked.

Supersession stays explicit: a superseded assertion remains in the graph with `cdt:status "superseded"` and `cdt:validUntil`. Default agent retrieval queries `cdt:status IN ("active", "approved")`. Contradiction audit queries the full chain.

### C. Store and runtime

**Recommended default: Oxigraph** (Rust, SPARQL 1.1 Query/Update, RocksDB, bulk loader, embeddable).

Reasons:

- Matches the existing zero-config / single-binary direction better than a JVM triplestore.
- Bulk loader is the right tool for large N-Quads/Turtle dumps; published loads are hundreds of thousands of triples per second, versus per-row ORM inserts.
- Named graphs and SPARQL Update cover incremental projection after each condensation batch.
- In-process store for server and embedded mode (`RDF_STORE_PATH`). No sidecar. See [implementation plan](./0004-implementation-plan.md).

Postgres stays authoritative. After each successful condensation commit, a projector writes the delta quads for new/updated assertions, entities, relations, and provenance. A rebuild job can dump a project from Postgres to RDF if the Oxigraph files are lost.

Do not dual-write on the request path of `store_memory`. Project asynchronously with the condensation batch.

### D. Load interfaces

Three load speeds, selected by payload type:

| Input | Path | Why |
| :--- | :--- | :--- |
| Raw text / chat / code | Existing condenser, now incremental + coalesced | Facts do not exist yet |
| JSON assertions (`assert_fact`, extraction bundles) | Direct Postgres write + RDF project | Skip NER/LLM |
| Turtle, TriG, N-Triples, N-Quads | SPARQL Graph Store Protocol `POST`/`PUT` into the project graph, then reconcile into Postgres | Bulk structured ingest |

Graph Store Protocol (indirect identification):

- `POST /rdf/graph-store?graph={project-graph}` merges RDF into that graph
- `PUT` replaces a named graph (admin / rebuild)
- `GET` dumps Turtle or N-Quads

Bulk file load for operators: `oxigraph load` / Oxigraph `BulkLoader` with `--non-atomic` for large dumps, then `optimize`.

`assert_fact` should stop round-tripping through natural-language `store_memory` on the server path. The embedded SDK already writes triples directly; the HTTP SDK should do the same.

### E. Query interfaces

- `POST /sparql` and `GET /sparql`: SPARQL 1.1/1.2 Query, API-key scoped to the caller’s project graphs.
- SPARQL Update for internal projector use; public Update stays admin-only.
- Memory router: keep vector search for episodic recall; replace `_graph_traversal`, `_light_entity_assertions`, and MCP `query_graph` with parameterized SPARQL.
- Example active-truth pattern:

```sparql
PREFIX cdt: <https://condensate.io/ns#>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>

SELECT ?subject ?predicate ?object ?confidence WHERE {
  GRAPH <https://condensate.io/project/{pid}/assertions> {
    ?a rdf:reifies << ?subject ?predicate ?object >> ;
       cdt:status ?status ;
       cdt:confidence ?confidence .
    FILTER (?status IN ("active", "approved"))
    FILTER (?subject = <https://condensate.io/entity/{id}> || CONTAINS(LCASE(STR(?subject)), LCASE(?q)))
  }
}
LIMIT 20
```

Spreading activation can stay in process for Hebbian ranking, but neighbor expansion should be SPARQL property paths or indexed SPO lookups, not a Python loop of `Relation.from_id IN (...)`.

Graph analytics should run SPARQL/`CONSTRUCT` extracts or Oxigraph-side queries instead of loading the full NetworkX graph on each HTTP request. Cache centrality until the project graph generation changes.

### F. Compatibility

- REST `/v1/graph/*` remains, implemented on top of SPARQL or Postgres during migration.
- MCP `query_graph` keeps its text response, backed by SPARQL.
- SDKs gain optional `sparql()` and `load_rdf()`; `store_memory` stays.
- Export adds `GET /v1/export/nq` (N-Quads) beside JSONL.

## Implementation plan

### Phase 0 — Incremental ingest (highest leverage)

**Outcome:** short updates no longer recondense history; bursts share one condensation batch.

- Add `condensed_at` (and error) to `episodic_items`.
- Change `_condense_project_background` and MCP condensation to process uncondensed items only.
- Add a per-project coalescing queue used by v1, MCP, scheduler, and SDK.
- Point `ingest_codebase.py` at bulk ingest.
- Defer synapse consolidation to a periodic job.
- Tests: N sequential `store_memory` calls condense each item once; project of size N does not distill N times; bulk wait path still deterministic for benchmarks.

This phase does not require RDF. It is the fix for the reported ingest collapse.

### Phase 1 — Vocabulary, projector, dump/load

**Outcome:** every condensed project can be exported and reloaded as RDF.

- Publish `spec/rdf-vocabulary.md` and SHACL or schema comments for the mapping.
- Implement `src/rdf/projector.py`: Postgres delta → quads.
- Rebuild command: project → N-Quads file.
- Round-trip tests: assertion fields, supersession, polarity, proof envelope hash, project isolation.

### Phase 2 — Oxigraph store + SPARQL query

**Outcome:** graph reads for retrieve/MCP/`query_graph` can run as SPARQL.

- In-process Oxigraph; config `RDF_STORE_PATH`.
- `/sparql` endpoint with tenant graph scoping.
- Public SPARQL Update is admin-only.
- Router graph strategies call SPARQL behind a feature flag; SQL graph fallback stays through Phase 4 and is removed only after ContradictionBench and LoCoMo mini match baseline.
- Implementation work is tracked in [`0004-implementation-tracker.md`](./0004-implementation-tracker.md).

### Phase 3 — Bulk structured ingest

**Outcome:** large already-structured datasets load without the text pipeline.

- Graph Store Protocol routes.
- `assert_fact` HTTP path writes triples directly.
- Benchmarks: N-Quads load throughput vs current per-item `store_memory`; SPARQL latency vs `ILIKE` at 10⁵–10⁷ triples.

### Phase 4 — Query planner integration

**Outcome:** default retrieve uses SPARQL for graph hops; analytics no longer rebuild NetworkX per request.

- Replace remaining `ILIKE` graph lookups.
- Generation-based cache for centrality/communities.
- Document SPARQL examples for agents.

## Success metrics

| Metric | Baseline (today) | Target |
| :--- | :--- | :--- |
| Condensation jobs per N single-item SDK writes | N jobs, each over all project items | ~N / batch_size jobs, each over new items only |
| Repeat condensation of an already processed item | Unbounded | Once, unless content changes |
| Structured ingest of 1e6 triples | 1e6 `store_memory` + condensations | One Graph Store / bulk load |
| Graph lookup | `ILIKE` + optional 2-step SQL activation | Indexed SPARQL, p95 within retrieve budget |
| Tenant isolation | `project_id` filters | Named graphs + API key scope |
| Provenance | HMAC envelope in JSONB | Same envelope, also queryable via PROV-O |

Exact throughput numbers belong in a Phase 0/3 benchmark, run in Docker like the rest of the suite. This RFC does not invent those numbers.

## Risks and mitigations

| Risk | Mitigation |
| :--- | :--- |
| Dual store drift (Postgres vs Oxigraph) | Postgres is source of truth; projector is idempotent; rebuild job |
| SPARQL injection | Parameterized queries / bound IRIs only; no string-concatenated user SPARQL on the agent retrieve path without a read-only, graph-scoped wrapper |
| RDF 1.2 engine support still uneven | Map annotations in a SPARQL 1.1-compatible named-graph + reifier pattern if the chosen build lacks triple terms |
| Coalescing delays visibility of new facts | Return episodic id immediately; retrieve can still vector-search the raw item; `wait=true` and explicit `/condense` remain |
| Consolidation delay changes synapse features | Document eventual consistency; keep a manual consolidate trigger |
| Embedded SDK vs server divergence | Same vocabulary; SQLite embedded path can project to a local Oxigraph file in a later phase |
| Benchmark score movement | Feature-flag SPARQL retrieve until LoCoMo mini and ContradictionBench match current scores |

## Decisions

Locked 2026-12-28. Live work status is [`0004-implementation-tracker.md`](./0004-implementation-tracker.md).

1. **Oxigraph placement:** in-process (`pyoxigraph`, `RDF_STORE_PATH`). No sidecar.
2. **SQL graph fallback:** keep through Phase 4; remove only after SPARQL is the default and ContradictionBench plus LoCoMo mini still match the pre-SPARQL baseline.
3. **Public SPARQL Update and Graph Store writes:** admin only. Project API keys may Query.
4. **Phase 0 ships alone:** yes. Incremental ingest lands and is measured before RDF work.

## Recommendation

Start with Phase 0. Measure short-update ingest before and after. Then add the RDF projection and SPARQL query path so large structured datasets can load and query as graphs, which is the standards work this RFC is for.

RDF + SPARQL is the right model for Condensate’s assertion graph. It is not a substitute for incremental condensation. Both are required for efficient large-dataset load and query.
