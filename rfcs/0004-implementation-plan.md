# Implementation Plan: RDF + SPARQL and Incremental Ingest (Phases 0–4)

| Field | Value |
| :--- | :--- |
| **Status** | Active |
| **RFC** | [RFC 0004](./0004-rdf-sparql-incremental-ingest.md) |
| **Tracker (source of truth)** | [0004-implementation-tracker.md](./0004-implementation-tracker.md) |
| **Base branch** | `main` |
| **Created** | 2026-12-28 |

This plan turns RFC 0004 into agent-sized work. The tracker is the live status board. If this plan and the tracker disagree, **the tracker wins**, and the agent that noticed the drift must update the tracker before doing more work.

## Locked decisions

These close the open questions in RFC 0004.

| Decision | Choice | Implication |
| :--- | :--- | :--- |
| Oxigraph placement | **In-process** | Use Python bindings (`pyoxigraph`) inside `condensate-core`. Persist with `RDF_STORE_PATH`. Do not add an Oxigraph sidecar service. |
| Public SPARQL Update | **Admin only** | Project API keys may run SPARQL Query. `UPDATE`, Graph Store `PUT`/`POST`/`DELETE`, and rebuild writes require `verify_admin` (HTTP Basic `ADMIN_USERNAME` / `ADMIN_PASSWORD`). |
| SQL graph fallback | **Keep through Phase 4, then one gated cleanup** | `RDF_SQL_FALLBACK=1` stays the default until Phase 4 items P4-01–P4-08 are `done` **and** ContradictionBench plus LoCoMo mini still match the pre-SPARQL baseline on that commit. Then P4-09 removes the SQL graph fallback. Vector search and raw episodic text lookup stay. |
| Phase 0 ships alone | **Yes** | Incremental ingest lands and is measured before RDF work starts. |
| Testing | **WSL throwaway containers** | Every verify command uses WSL + `docker compose ... run --rm`. No host Python. |

## Goals

1. Short writes store immediately and condense only new items, in coalesced batches.
2. Condensed projects project to an in-process Oxigraph dataset with named graphs per project.
3. Graph reads can run as tenant-scoped SPARQL.
4. Structured triples bulk-load without the NER/LLM path.
5. Default retrieve uses SPARQL for graph hops after the SQL fallback gate.

## Non-goals

- Replacing Postgres as the transactional system of record.
- An Oxigraph sidecar or separate SPARQL server process.
- Public SPARQL Update for ordinary API keys.
- OWL reasoning.
- Changing ContradictionBench or LoCoMo scoring rules.
- Embedded SQLite SDK Oxigraph projection (later follow-up).

## Target architecture

```
Short write (SDK / v1 / MCP)
        │
        ▼
  Persist EpisodicItem + vector     ← request path, cheap
        │
        ▼
  Per-project coalescer            ← debounce / batch size
        │
        ▼
  Condenser.distill(uncondensed)   ← mark condensed_at
        │
        ▼
  Postgres commit (system of record)
        │
        ▼
  RDF projector → in-process Oxigraph
        │
        ├── SPARQL Query  (API key, project graphs only)
        └── SPARQL Update / Graph Store write  (admin only)
```

Postgres remains authoritative. Oxigraph is rebuilt from Postgres if the store files are lost. `store_memory` never dual-writes RDF on the request path.

## Runtime config

| Variable | Default | Meaning |
| :--- | :--- | :--- |
| `CONDENSE_BATCH_SIZE` | `40` | Existing condensation chunk size; coalescer flush threshold. |
| `CONDENSE_COALESCE_MS` | `150` | Per-project debounce window for short writes. |
| `RDF_STORE_PATH` | `/data/rdf` in Docker, `~/.condensate/rdf` otherwise | In-process Oxigraph directory. |
| `RDF_QUERY_BACKEND` | `sql` until Phase 4 default flip | `sql` or `sparql`. |
| `RDF_SQL_FALLBACK` | `1` until P4-09 | If SPARQL graph lookup fails or is disabled, use current SQL/`ILIKE` graph path. |
| `RDF_PROJECT_ON_CONDENSE` | `1` from Phase 2 | After condensation commit, project deltas into Oxigraph. |

## Testing contract

All verification runs in **WSL throwaway containers** (`docker compose ... run --rm`). Do not run pytest, pip, or npm on the host.

Repo path used by existing Make targets:

```bash
wsl -e bash -lc "cd /mnt/c/LocalProjects/Condensates && <command>"
```

Default unit suite:

```bash
wsl -e bash -lc "cd /mnt/c/LocalProjects/Condensates && docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/ --ignore=tests/test_schema_integrity.py --ignore=tests/test_omnisim_scenarios.py -m 'not integration' benchmarks/tests/ -q"
```

Integration (Postgres + Qdrant up, test container thrown away):

```bash
wsl -e bash -lc "cd /mnt/c/LocalProjects/Condensates && docker compose -f docker-compose.yml up -d condensate-db condensate-vector && docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm test-python sh -c 'alembic upgrade head && pytest tests/test_integration_stack.py -v -m integration'"
```

ContradictionBench:

```bash
wsl -e bash -lc "cd /mnt/c/LocalProjects/Condensates && docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-contradiction --backend both --output /tmp/contradiction-report.json"
```

LoCoMo mini regression:

```bash
wsl -e bash -lc "cd /mnt/c/LocalProjects/Condensates && make test-locomo-mini-regression"
```

Each tracker item lists the smallest command that proves that item. Phase exit still requires the phase gate commands in the tracker.

If a command fails because Docker or WSL is unavailable, mark the item `blocked` in the tracker with the error. Do not mark it `done`.

## Agent contract

Smaller agents pick **one tracker item** unless the tracker lists a paired item.

Before coding:

1. Read this plan and [0004-implementation-tracker.md](./0004-implementation-tracker.md).
2. Choose an item whose `status` is `todo` and whose `depends_on` items are all `done`.
3. Update the tracker **in the same branch**: set `status=in_progress`, `owner=<agent or branch>`, `started=<UTC ISO time>`.
4. Do not start an item another owner already has `in_progress`.

While working:

- Stay inside the item’s file list unless a compile or test failure forces a one-line adjacent fix. Record that in `notes`.
- Do not expand into the next item.
- Keep the tracker accurate if scope, blockers, or files change.

When finishing:

1. Run the item’s verify command in WSL throwaway containers.
2. Update the tracker: `status=done` or `blocked`, `finished`, `evidence` (command + result summary), `notes`.
3. If the item is a phase gate, run the phase gate commands and record them.
4. Commit tracker updates with the code. A code change without a tracker update is incomplete.

Status values: `todo` | `in_progress` | `blocked` | `done` | `wontfix`.

## Repository map

| Area | Current files | Planned files |
| :--- | :--- | :--- |
| Ingest API | `src/server/v1_api.py`, `src/server/mcp.py`, `src/agents/ingress.py` | `src/engine/condense_queue.py` |
| Condenser | `src/engine/condenser.py`, `src/learn/canonicalize.py`, `src/learn/supersession.py` | condensation markers on `EpisodicItem` |
| Schema | `src/db/models.py`, `migrations/versions/` | `migrations/versions/episodic_condensed_001.py` |
| RDF | none | `src/rdf/vocab.py`, `src/rdf/projector.py`, `src/rdf/store.py`, `src/rdf/sparql_guard.py` |
| SPARQL HTTP | none | `src/server/sparql_api.py`, `src/server/graph_store_api.py` |
| Retrieve | `src/retrieve/router.py`, `src/engine/analytics.py` | SPARQL-backed graph strategies |
| Specs | `spec/memory-schema.md` | `spec/rdf-vocabulary.md` |
| Tests | `tests/test_mcp.py`, `tests/test_ingest.py`, `tests/test_pipeline.py` | `tests/test_incremental_condense.py`, `tests/test_rdf_projector.py`, `tests/test_sparql_api.py`, `tests/test_graph_store.py` |

## Phase 0 — Incremental ingest

**Outcome:** N short writes condense each item once. Condensation cost is linear in new items.

**Why first:** `/v1/episodic` currently reloads every project item and calls `Condenser.distill` on the full set. MCP condenses one item per request. RDF will not fix that.

**Exit gate:** P0-01 through P0-12 `done`. Sequential `store_memory` / `/v1/episodic` test proves each item is distilled once. `make test` equivalent unit suite passes in throwaway containers.

| ID | Title | Size |
| :--- | :--- | :--- |
| P0-01 | Record baseline short-write condensation counts | S |
| P0-02 | Add `condensed_at` / `condense_error` migration and model fields | S |
| P0-03 | Distill only uncondensed items and mark them | M |
| P0-04 | Stop full-project recondense on `POST /v1/episodic` | S |
| P0-05 | Add per-project coalescing queue | M |
| P0-06 | Route MCP `store_memory` through the coalescer | S |
| P0-07 | Route scheduler and ingest-job condensation through uncondensed batches | S |
| P0-08 | Point `ingest_codebase.py` at bulk ingest | S |
| P0-09 | Move synapse consolidation off the per-batch path | S |
| P0-10 | Batch assertion duplicate checks and supersession lookups | M |
| P0-11 | Add incremental condensation tests | M |
| P0-12 | Re-measure short-write condensation and record results | S |

`POST /v1/episodic` and MCP still return as soon as the episodic row is stored. `/episodic/bulk?wait=true` still waits for store + condensation. Explicit `POST /projects/{id}/condense` processes remaining uncondensed items only.

## Phase 1 — Vocabulary, projector, dump/load

**Outcome:** A condensed project can be exported to N-Quads and checked for round-trip fidelity. Oxigraph is not required yet.

**Depends on:** Phase 0 exit gate.

| ID | Title | Size |
| :--- | :--- | :--- |
| P1-01 | Publish `spec/rdf-vocabulary.md` | M |
| P1-02 | Add IRI and namespace helpers | S |
| P1-03 | Implement Postgres → quad projector | M |
| P1-04 | Add N-Quads export endpoint and rebuild CLI | M |
| P1-05 | Round-trip tests for assertions, supersession, polarity, provenance, tenant isolation | M |

Vocabulary rules:

- Named graphs: `https://condensate.io/project/{project_id}/{episodic\|assertions\|entities\|relations\|ontology\|provenance}`
- Entity IRI: `https://condensate.io/entity/{id}`
- Assertion IRI: `https://condensate.io/assertion/{id}` reifies the SPO claim
- SPARQL 1.1-compatible reifier pattern if triple terms are unavailable
- Default retrieve later filters `cdt:status` to `active` / `approved`

## Phase 2 — In-process Oxigraph + SPARQL Query

**Outcome:** Condensation projects into in-process Oxigraph. Clients can SPARQL Query their project graphs. SPARQL Update is admin-only.

**Depends on:** Phase 1 exit gate.

| ID | Title | Size |
| :--- | :--- | :--- |
| P2-01 | Add `pyoxigraph` and in-process store wrapper | M |
| P2-02 | Config, Docker volume, and store lifecycle | S |
| P2-03 | Project condensation deltas into Oxigraph | M |
| P2-04 | Rebuild a project graph from Postgres | S |
| P2-05 | SPARQL Query endpoint, API-key scoped to project graphs | M |
| P2-06 | SPARQL Update endpoint, admin only | S |
| P2-07 | Read-only SPARQL guard for retrieve (no user-concatenated queries) | S |
| P2-08 | Feature flag `RDF_QUERY_BACKEND` with SQL fallback still default | S |
| P2-09 | SPARQL/Oxigraph tests in throwaway containers | M |

In-process rules:

- One process-wide store handle, opened from `RDF_STORE_PATH`.
- No `oxigraph` service in `docker-compose.yml`.
- Store files live on a volume so container restart keeps the dataset; rebuild remains available.
- Query endpoint injects `FROM NAMED` / `GRAPH` restrictions for the caller’s `project_id`. A query cannot read another project’s graphs.

Admin Update rules:

- Reuse `verify_admin` from `src/server/admin.py`.
- Ordinary Bearer API keys receive 403 on Update.
- Internal projector writes through the Python store API, not the public Update route.

## Phase 3 — Bulk structured ingest

**Outcome:** Turtle / TriG / N-Triples / N-Quads and `assert_fact` load without NER/LLM.

**Depends on:** Phase 2 exit gate.

| ID | Title | Size |
| :--- | :--- | :--- |
| P3-01 | Graph Store `GET` dump for a project graph | S |
| P3-02 | Graph Store `POST`/`PUT`/`DELETE`, admin only | M |
| P3-03 | Reconcile loaded RDF into Postgres | M |
| P3-04 | HTTP `assert_fact` writes triples directly | M |
| P3-05 | Load/query benchmark: N-Quads vs per-item `store_memory` | M |

Graph Store writes are admin-only, matching SPARQL Update. Query/dump `GET` may use a project API key and must stay inside that project’s graphs.

Postgres reconciliation is required because Postgres stays the system of record. A Graph Store load that only updates Oxigraph is incomplete.

## Phase 4 — Query planner integration

**Outcome:** Default graph retrieve uses SPARQL. Analytics no longer rebuild NetworkX on every request. SQL graph fallback is removed only after the gate.

**Depends on:** Phase 3 exit gate.

| ID | Title | Size |
| :--- | :--- | :--- |
| P4-01 | SPARQL implementations of light entity assertions and graph traversal | M |
| P4-02 | MCP `query_graph` backed by SPARQL | S |
| P4-03 | `/v1/graph/assertions` graph filters via SPARQL with SQL fallback | S |
| P4-04 | Generation-based cache for centrality / communities / bottlenecks | M |
| P4-05 | Document SPARQL examples for agents | S |
| P4-06 | ContradictionBench + LoCoMo mini with `RDF_QUERY_BACKEND=sparql` and fallback on | M |
| P4-07 | Flip default `RDF_QUERY_BACKEND` to `sparql` after P4-06 matches baseline | S |
| P4-08 | Re-run ContradictionBench + LoCoMo mini on the new default | S |
| P4-09 | Remove SQL graph fallback after P4-08 matches baseline | M |

SQL fallback lifetime, decided here:

- From Phase 2 through P4-08, SQL graph lookup remains available and default-safe.
- P4-09 is the only item allowed to delete the fallback.
- P4-09 may start only when P4-07 and P4-08 are `done` and the tracker records matching ContradictionBench active-truth accuracy and a passing LoCoMo mini regression.
- If scores move, keep fallback, set P4-09 to `blocked`, and fix retrieve before retrying.

## Cross-cutting rules

- Tenant isolation is mandatory on every new read and write.
- Parameterize SPARQL. Retrieve must not interpolate raw user text into query strings.
- Keep HMAC proof envelopes. RDF projection copies them; it does not replace them.
- Do not add `TODO`, stub routes, or fake loaders.
- New tests run in Docker via WSL throwaway containers.
- Update this plan only when a locked decision or phase boundary changes. Day-to-day status belongs in the tracker.

## Suggested pickup order

Sequential spine:

`P0-01 → P0-02 → P0-03 → P0-04 → P0-05 → P0-06 → P0-11 → P0-12`

Parallel after P0-03: P0-07, P0-08, P0-09, P0-10.

Then Phase 1 → 2 → 3 → 4 in order. Inside a phase, follow `depends_on` in the tracker.

## Done means

The program is complete when every tracker item P0-01 through P4-09 is `done`, SQL graph fallback is removed, in-process Oxigraph serves tenant-scoped SPARQL Query, public Update remains admin-only, and the tracker’s phase-gate evidence is filled in.
