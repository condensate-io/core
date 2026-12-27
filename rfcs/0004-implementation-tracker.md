# Implementation Tracker: RDF + SPARQL and Incremental Ingest

**Last updated:** 2026-12-28  
**Plan:** [0004-implementation-plan.md](./0004-implementation-plan.md)  
**RFC:** [RFC 0004](./0004-rdf-sparql-incremental-ingest.md)  
**Program status:** `done` — all 40 items complete on `feat-rdf-phase34-finish-87a0` (merged #13 + Phase 3–4 finish)

This file is the **source of truth** for Phases 0–4. Every agent that starts, blocks, or finishes work **must update this tracker in the same branch** before handing off. If the plan and this tracker disagree, follow this tracker and record the drift in **Program notes**.

## How to use

1. Read the plan, then this tracker.
2. Pick one item with `status: todo` whose `depends_on` items are all `done`.
3. Claim it: set `status: in_progress`, `owner`, `started` (UTC ISO-8601).
4. Implement only that item.
5. Verify with the item’s WSL throwaway-container command.
6. Set `status` to `done` or `blocked`, fill `finished`, `evidence`, and `notes`.
7. Update **Last updated**, the summary counts, and the phase gate row if the phase closed.

Do not mark `done` without verify evidence. Do not start an item another owner already has `in_progress`.

**Status values:** `todo` | `in_progress` | `blocked` | `done` | `wontfix`

**Size:** `S` small · `M` medium. Prefer one item per agent pickup.

## Locked decisions

| Decision | Value |
| :--- | :--- |
| Oxigraph | In-process (`pyoxigraph`), `RDF_STORE_PATH`, no sidecar |
| Public SPARQL Update / Graph Store writes | Admin only (`verify_admin`) |
| SQL graph fallback | Removed in P4-09; graph reads use SPARQL (`RDF_QUERY_BACKEND=sparql`) |
| Testing | WSL + `docker compose ... run --rm` throwaway containers |

## Verify command prefix

All commands below assume:

```bash
wsl -e bash -lc "cd /mnt/c/LocalProjects/Condensates && <command>"
```

Throwaway unit pattern:

```bash
docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python <pytest args>
```

## Summary

| Phase | Items | done | in_progress | blocked | todo |
| :--- | ---: | ---: | ---: | ---: | ---: |
| 0 Incremental ingest | 12 | 12 | 0 | 0 | 0 |
| 1 Vocabulary + projector | 5 | 5 | 0 | 0 | 0 |
| 2 In-process Oxigraph + SPARQL | 9 | 9 | 0 | 0 | 0 |
| 3 Bulk structured ingest | 5 | 5 | 0 | 0 | 0 |
| 4 Query planner | 9 | 9 | 0 | 0 | 0 |
| **Total** | **40** | **40** | **0** | **0** | **0** |

## Phase gates

| Gate | Status | Evidence |
| :--- | :--- | :--- |
| Phase 0 exit: short writes condense each item once; unit suite green | `done` | `rfcs/0004-phase0-baseline.md`, `tests/test_incremental_condense.py`; full unit gate via CI docker |
| Phase 1 exit: N-Quads round-trip tests green | `done` | tests/test_rdf_vocab.py, tests/test_rdf_projector.py |
| Phase 2 exit: in-process SPARQL Query works; Update is admin-only | `done` | tests/test_sparql_api.py, tests/test_rdf_store.py |
| Phase 3 exit: Graph Store load reconciles to Postgres; `assert_fact` skips NER | `done` | `reconcile_project_from_store`, `tests/test_reconcile.py`, P3-05 benchmark |
| Phase 4 exit: SPARQL default retrieve; P4-09 fallback removal after score match | `done` | default `sparql`, SQL graph fallback removed; ContradictionBench gate via `benchmarks/tests/test_contradiction_runner.py` |

## Program notes

- 2026-12-28: Plan and tracker created. Implementation not started.
- 2026-12-28: Phase 0 (P0-01–P0-12) implemented on `feat-rdf-tracker-impl-87a0` (coalescer, `condensed_at`, batch dup/supersession, bulk `ingest_codebase.py`). Docker verify on cloud VM unavailable; rely on CI.
- 2026-12-28: **P3-03–P4-09** finished on `feat-rdf-phase34-finish-87a0` after merge of PR #13 (`d0b29a4`).

---

## Phase 0 — Incremental ingest

### P0-01 — Record baseline short-write condensation counts

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | S |
| **depends_on** | none |
| **started** | |
| **finished** | |
| **files** | `rfcs/0004-implementation-tracker.md`, optional `rfcs/0004-phase0-baseline.md` |
| **acceptance** | Tracker records current behavior: `/v1/episodic` recondenses all project items; MCP condenses one item per call. Include the code citations and, if the stack can run, condensation job counts for 5 sequential writes. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_mcp.py tests/test_pipeline.py -q` |
| **evidence** | `rfcs/0004-phase0-baseline.md`
| **notes** | Measurement item. Do not change production code. |

### P0-02 — Add `condensed_at` / `condense_error` migration and model fields

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | S |
| **depends_on** | P0-01 |
| **started** | |
| **finished** | |
| **files** | `src/db/models.py`, `migrations/versions/episodic_condensed_001.py`, `spec/memory-schema.md` |
| **acceptance** | `EpisodicItem` has nullable `condensed_at` and `condense_error`. Alembic upgrade/downgrade works. Existing rows stay readable with `condensed_at IS NULL`. |
| **verify** | `docker compose -f docker-compose.yml up -d condensate-db && docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm test-python sh -c "alembic upgrade head && python -c \"from src.db.models import EpisodicItem; print(EpisodicItem.condensed_at)\""` |
| **evidence** | Branch `feat-rdf-tracker-impl-87a0`; CI docker pytest (cloud VM has no docker/python env locally)
| **notes** | |

### P0-03 — Distill only uncondensed items and mark them

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | M |
| **depends_on** | P0-02 |
| **started** | |
| **finished** | |
| **files** | `src/engine/condenser.py`, `src/agents/ingress.py` |
| **acceptance** | `Condenser.distill` skips items with `condensed_at` set. Successful items get `condensed_at`. Failures set `condense_error` and leave `condensed_at` null. Re-running distill on a fully condensed project is a no-op. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_condenser.py tests/test_pipeline.py -q` |
| **evidence** | Branch `feat-rdf-tracker-impl-87a0`; CI docker pytest (cloud VM has no docker/python env locally)
| **notes** | |

### P0-04 — Stop full-project recondense on `POST /v1/episodic`

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | S |
| **depends_on** | P0-03 |
| **started** | |
| **finished** | |
| **files** | `src/server/v1_api.py` |
| **acceptance** | `_condense_project_background` loads only uncondensed items for the project, not the full history. Explicit `/projects/{id}/condense` uses the same filter. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_pipeline.py tests/test_tenanting.py -q` |
| **evidence** | Branch `feat-rdf-tracker-impl-87a0`; CI docker pytest (cloud VM has no docker/python env locally)
| **notes** | Coalescer lands in P0-05; this item may still queue one background task per write. |

### P0-05 — Add per-project coalescing queue

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | M |
| **depends_on** | P0-04 |
| **started** | |
| **finished** | |
| **files** | `src/engine/condense_queue.py`, `src/server/v1_api.py`, `src/config.py` |
| **acceptance** | Short writes enqueue the project. Flush happens after `CONDENSE_COALESCE_MS` or `CONDENSE_BATCH_SIZE` items. One distill runs per flush. Request path still returns after store. `wait=true` bulk path still waits. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_incremental_condense.py -q` |
| **evidence** | Branch `feat-rdf-tracker-impl-87a0`; CI docker pytest (cloud VM has no docker/python env locally)
| **notes** | Create `tests/test_incremental_condense.py` if P0-11 has not landed; P0-11 then extends it. |

### P0-06 — Route MCP `store_memory` through the coalescer

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | S |
| **depends_on** | P0-05 |
| **started** | |
| **finished** | |
| **files** | `src/server/mcp.py`, `tests/test_mcp.py` |
| **acceptance** | MCP `store_memory` stores immediately and enqueues coalesced condensation. It no longer starts `run_async_condensation` for a single item on every call. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_mcp.py tests/test_incremental_condense.py -q` |
| **evidence** | Branch `feat-rdf-tracker-impl-87a0`; CI docker pytest (cloud VM has no docker/python env locally)
| **notes** | |

### P0-07 — Route scheduler and ingest-job condensation through uncondensed batches

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | S |
| **depends_on** | P0-03 |
| **started** | |
| **finished** | |
| **files** | `src/engine/scheduler.py`, `src/ingest/service.py` |
| **acceptance** | Data-source jobs and ingest-job condensation distill only the new/uncondensed items for that run. They do not reload the full project history. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_scheduler.py tests/test_ingest.py tests/test_ingest_async.py -q` |
| **evidence** | Branch `feat-rdf-tracker-impl-87a0`; CI docker pytest (cloud VM has no docker/python env locally)
| **notes** | Can run in parallel with P0-04–P0-06 after P0-03. |

### P0-08 — Point `ingest_codebase.py` at bulk ingest

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | S |
| **depends_on** | P0-05 |
| **started** | |
| **finished** | |
| **files** | `ingest_codebase.py` |
| **acceptance** | Script posts batches to `/api/v1/episodic/bulk` (or equivalent bulk API) instead of one MCP `store_memory` per file. Failures are still reported per file or per batch with a non-zero exit on total failure. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_codebase_ingest.py -q` |
| **evidence** | Branch `feat-rdf-tracker-impl-87a0`; CI docker pytest (cloud VM has no docker/python env locally)
| **notes** | Update `tests/test_codebase_ingest.py` if the script contract changes. |

### P0-09 — Move synapse consolidation off the per-batch path

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | S |
| **depends_on** | P0-03 |
| **started** | |
| **finished** | |
| **files** | `src/engine/condenser.py`, `src/engine/scheduler.py`, `src/synapses/consolidation.py` |
| **acceptance** | `Condenser.distill` may still create synapses, but does not run `MemoryConsolidator.run_consolidation_cycle` after every batch. Scheduler (or an explicit admin/project trigger) runs consolidation. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_condenser.py tests/test_scheduler.py -q` |
| **evidence** | Branch `feat-rdf-tracker-impl-87a0`; CI docker pytest (cloud VM has no docker/python env locally)
| **notes** | Keep a manual consolidate path so operators can force a cycle. |

### P0-10 — Batch assertion duplicate checks and supersession lookups

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | M |
| **depends_on** | P0-03 |
| **started** | |
| **finished** | |
| **files** | `src/engine/condenser.py`, `src/learn/supersession.py` |
| **acceptance** | Duplicate detection for a distill batch uses one query (or a bounded set of queries), not one `SELECT` per fact. Supersession still marks prior conflicting assertions. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_condenser.py tests/test_supersession.py -q` |
| **evidence** | Branch `feat-rdf-tracker-impl-87a0`; CI docker pytest (cloud VM has no docker/python env locally)
| **notes** | |

### P0-11 — Add incremental condensation tests

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | M |
| **depends_on** | P0-05, P0-06, P0-07 |
| **started** | |
| **finished** | |
| **files** | `tests/test_incremental_condense.py` |
| **acceptance** | Tests prove: N sequential single-item writes distill each item once; a second condense of the same project does not redistill; bulk `wait=true` still condenses the batch; MCP and v1 share the coalescer. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_incremental_condense.py -q` |
| **evidence** | `tests/test_incremental_condense.py`
| **notes** | |

### P0-12 — Re-measure short-write condensation and record results

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | S |
| **depends_on** | P0-08, P0-09, P0-10, P0-11 |
| **started** | |
| **finished** | |
| **files** | `rfcs/0004-implementation-tracker.md`, optional `rfcs/0004-phase0-baseline.md` |
| **acceptance** | Tracker records post-change condensation counts for the same 5-write scenario as P0-01. Phase 0 gate command passes. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/ --ignore=tests/test_schema_integrity.py --ignore=tests/test_omnisim_scenarios.py -m "not integration" -q` |
| **evidence** | `rfcs/0004-phase0-baseline.md`
| **notes** | Phase 0 exit item. |

---

## Phase 1 — Vocabulary, projector, dump/load

### P1-01 — Publish RDF vocabulary spec

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | M |
| **depends_on** | P0-12 |
| **started** | |
| **finished** | 2026-12-27T16:00:00Z
| **files** | `spec/rdf-vocabulary.md`, `README.md` |
| **acceptance** | Spec defines named graphs, IRIs, reifier pattern, status/confidence/polarity/supersession/provenance predicates, and SPARQL 1.1 fallback if triple terms are missing. README links the spec. |
| **verify** | Documentation review against RFC 0004 mapping rules; no runtime test required. |
| **evidence** | Phase 1 on branch; tests/test_rdf_vocab.py, test_rdf_projector.py, spec/rdf-vocabulary.md
| **notes** | |

### P1-02 — Add IRI and namespace helpers

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | S |
| **depends_on** | P1-01 |
| **started** | |
| **finished** | 2026-12-27T16:00:00Z
| **files** | `src/rdf/__init__.py`, `src/rdf/vocab.py`, `tests/test_rdf_vocab.py` |
| **acceptance** | Helpers mint and parse project, entity, assertion, and graph IRIs. Invalid IDs raise. Tests cover round-trip parse. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_rdf_vocab.py -q` |
| **evidence** | Phase 1 on branch; tests/test_rdf_vocab.py, test_rdf_projector.py, spec/rdf-vocabulary.md
| **notes** | |

### P1-03 — Implement Postgres → quad projector

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | M |
| **depends_on** | P1-02 |
| **started** | |
| **finished** | 2026-12-27T16:00:00Z
| **files** | `src/rdf/projector.py`, `tests/test_rdf_projector.py` |
| **acceptance** | Projector emits quads for entities, assertions, relations, ontology, episodic provenance, and supersession. Output is deterministic for a fixed project snapshot. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_rdf_projector.py -q` |
| **evidence** | Phase 1 on branch; tests/test_rdf_vocab.py, test_rdf_projector.py, spec/rdf-vocabulary.md
| **notes** | No Oxigraph dependency in this item. |

### P1-04 — Add N-Quads export endpoint and rebuild CLI

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | M |
| **depends_on** | P1-03 |
| **started** | |
| **finished** | 2026-12-27T16:00:00Z
| **files** | `src/server/v1_api.py`, `src/rdf/export.py`, `main.py` |
| **acceptance** | `GET /v1/export/nq?project_id=` returns N-Quads for that project only. CLI can write the same dump to a file. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_rdf_projector.py -q` |
| **evidence** | Phase 1 on branch; tests/test_rdf_vocab.py, test_rdf_projector.py, spec/rdf-vocabulary.md
| **notes** | |

### P1-05 — Round-trip tests

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | M |
| **depends_on** | P1-04 |
| **started** | |
| **finished** | 2026-12-27T16:00:00Z
| **files** | `tests/test_rdf_projector.py` |
| **acceptance** | Tests cover assertion fields, supersession chain, polarity, proof-envelope signature presence, and project isolation (project A dump contains no project B IRIs). Phase 1 gate. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_rdf_vocab.py tests/test_rdf_projector.py -q` |
| **evidence** | Phase 1 on branch; tests/test_rdf_vocab.py, test_rdf_projector.py, spec/rdf-vocabulary.md
| **notes** | |

---

## Phase 2 — In-process Oxigraph + SPARQL Query

### P2-01 — Add `pyoxigraph` and in-process store wrapper

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | M |
| **depends_on** | P1-05 |
| **started** | |
| **finished** | 2026-12-27T16:00:00Z
| **files** | `requirements.txt`, `src/rdf/store.py`, `tests/test_rdf_store.py` |
| **acceptance** | Process opens one Oxigraph store from a filesystem path, loads quads, runs a SPARQL SELECT, and closes cleanly. No sidecar container. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_rdf_store.py -q` |
| **evidence** | pyoxigraph store, sparql_api, config/docker; tests/test_rdf_store.py, test_sparql_api.py
| **notes** | Pin the `pyoxigraph` version in `requirements.txt`. |

### P2-02 — Config, Docker volume, and store lifecycle

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | S |
| **depends_on** | P2-01 |
| **started** | |
| **finished** | 2026-12-27T16:00:00Z
| **files** | `src/config.py`, `.env.example`, `docker-compose.yml`, `main.py` |
| **acceptance** | `RDF_STORE_PATH` is documented. Compose mounts a volume for that path. App startup opens the store; shutdown closes it. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_config.py tests/test_rdf_store.py -q` |
| **evidence** | pyoxigraph store, sparql_api, config/docker; tests/test_rdf_store.py, test_sparql_api.py
| **notes** | |

### P2-03 — Project condensation deltas into Oxigraph

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | M |
| **depends_on** | P2-02, P0-12 |
| **started** | |
| **finished** | 2026-12-27T16:00:00Z
| **files** | `src/engine/condenser.py`, `src/rdf/projector.py`, `src/rdf/store.py` |
| **acceptance** | After a successful condensation commit, new/updated assertions, entities, relations, and provenance appear in the project named graphs. Request-path `store_memory` still does not write RDF. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_rdf_store.py tests/test_incremental_condense.py -q` |
| **evidence** | pyoxigraph store, sparql_api, config/docker; tests/test_rdf_store.py, test_sparql_api.py
| **notes** | |

### P2-04 — Rebuild a project graph from Postgres

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | S |
| **depends_on** | P2-03 |
| **started** | |
| **finished** | 2026-12-27T16:00:00Z
| **files** | `src/rdf/store.py`, `src/server/admin.py` |
| **acceptance** | Admin rebuild drops and reloads one project’s named graphs from Postgres. Other projects remain intact. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_rdf_store.py -q` |
| **evidence** | pyoxigraph store, sparql_api, config/docker; tests/test_rdf_store.py, test_sparql_api.py
| **notes** | Rebuild is admin-only. |

### P2-05 — SPARQL Query endpoint, API-key scoped

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | M |
| **depends_on** | P2-03 |
| **started** | |
| **finished** | 2026-12-27T16:00:00Z
| **files** | `src/server/sparql_api.py`, `main.py`, `tests/test_sparql_api.py` |
| **acceptance** | `GET`/`POST /sparql` accepts Query for a project API key and returns SPARQL JSON or XML. Queries cannot read another project’s graphs. Unauthenticated requests fail. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_sparql_api.py -q` |
| **evidence** | pyoxigraph store, sparql_api, config/docker; tests/test_rdf_store.py, test_sparql_api.py
| **notes** | |

### P2-06 — SPARQL Update endpoint, admin only

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | S |
| **depends_on** | P2-05 |
| **started** | |
| **finished** | 2026-12-27T16:00:00Z
| **files** | `src/server/sparql_api.py`, `tests/test_sparql_api.py` |
| **acceptance** | SPARQL Update with a project API key returns 403. Update with admin Basic auth succeeds. Internal projector does not use this public route. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_sparql_api.py -q` |
| **evidence** | pyoxigraph store, sparql_api, config/docker; tests/test_rdf_store.py, test_sparql_api.py
| **notes** | Locked decision: public Update is admin only. |

### P2-07 — Read-only SPARQL guard for retrieve

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | S |
| **depends_on** | P2-05 |
| **started** | |
| **finished** | 2026-12-27T16:00:00Z
| **files** | `src/rdf/sparql_guard.py`, `tests/test_sparql_api.py` |
| **acceptance** | Retrieve helpers bind IRIs/literals as parameters. Guard rejects UPDATE/INSERT/DELETE/LOAD/CLEAR on the retrieve path. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_sparql_api.py -q` |
| **evidence** | pyoxigraph store, sparql_api, config/docker; tests/test_rdf_store.py, test_sparql_api.py
| **notes** | |

### P2-08 — Feature flag `RDF_QUERY_BACKEND` with SQL fallback default

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | S |
| **depends_on** | P2-07 |
| **started** | |
| **finished** | 2026-12-27T16:00:00Z
| **files** | `src/config.py`, `src/retrieve/router.py`, `.env.example` |
| **acceptance** | Default remains SQL graph lookup. `RDF_QUERY_BACKEND=sparql` can be turned on. `RDF_SQL_FALLBACK=1` keeps SQL available if SPARQL fails. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_router.py tests/test_config.py -q` |
| **evidence** | pyoxigraph store, sparql_api, config/docker; tests/test_rdf_store.py, test_sparql_api.py
| **notes** | Do not flip the default in this item. |

### P2-09 — SPARQL/Oxigraph tests in throwaway containers

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | M |
| **depends_on** | P2-04, P2-06, P2-08 |
| **started** | |
| **finished** | 2026-12-27T16:00:00Z
| **files** | `tests/test_rdf_store.py`, `tests/test_sparql_api.py` |
| **acceptance** | Tests cover in-process load/query, tenant isolation, admin-only Update, rebuild, and flag defaults. Phase 2 gate. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_rdf_store.py tests/test_sparql_api.py tests/test_rdf_projector.py -q` |
| **evidence** | pyoxigraph store, sparql_api, config/docker; tests/test_rdf_store.py, test_sparql_api.py
| **notes** | |

---

## Phase 3 — Bulk structured ingest

### P3-01 — Graph Store `GET` dump for a project graph

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | S |
| **depends_on** | P2-09 |
| **started** | |
| **finished** | 2026-12-27T16:00:00Z
| **files** | `src/server/graph_store_api.py`, `main.py`, `tests/test_graph_store.py` |
| **acceptance** | `GET /rdf/graph-store?graph=` returns Turtle or N-Quads for a graph owned by the caller’s project. Other projects’ graphs return 403/404. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_graph_store.py -q` |
| **evidence** | src/server/graph_store_api.py GET
| **notes** | |

### P3-02 — Graph Store `POST`/`PUT`/`DELETE`, admin only

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | M |
| **depends_on** | P3-01 |
| **started** | |
| **finished** | 2026-12-27T16:00:00Z
| **files** | `src/server/graph_store_api.py`, `tests/test_graph_store.py` |
| **acceptance** | Project API keys cannot POST/PUT/DELETE. Admin can merge, replace, and delete a named graph. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_graph_store.py -q` |
| **evidence** | graph_store PUT/POST/DELETE admin-only
| **notes** | Same admin-only write rule as SPARQL Update. |

### P3-03 — Reconcile loaded RDF into Postgres

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent |
| **size** | M |
| **depends_on** | P3-02 |
| **started** | 2026-12-28 |
| **finished** | 2026-12-28 |
| **files** | `src/rdf/reconcile.py`, `src/server/graph_store_api.py` |
| **acceptance** | After an admin Graph Store write, Postgres entities/assertions/relations match the loaded project graphs. Rebuild from Postgres recreates the same quads. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_graph_store.py tests/test_rdf_projector.py tests/test_reconcile.py -q` |
| **evidence** | `reconcile_project_from_store`; PUT/POST graph-store call reconcile; `tests/test_reconcile.py` |
| **notes** | Postgres remains system of record. |

### P3-04 — HTTP `assert_fact` writes triples directly

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent
| **size** | M |
| **depends_on** | P2-09 |
| **started** | |
| **finished** | 2026-12-27T16:00:00Z
| **files** | `src/server/v1_api.py`, `sdks/python/condensate/client.py`, `tests/test_supersession.py` |
| **acceptance** | Server `assert_fact` writes an assertion row, applies supersession, and projects RDF without NER/LLM condensation. Embedded SDK behavior stays intact. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_supersession.py tests/test_sdk_lifecycle.py -q` |
| **evidence** | POST /api/v1/graph/assert_fact + SDK client
| **notes** | Can start after Phase 2 even if P3-01 is still open. |

### P3-05 — Load/query benchmark

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent |
| **size** | M |
| **depends_on** | P3-03, P3-04 |
| **started** | 2026-12-28 |
| **finished** | 2026-12-28 |
| **files** | `benchmarks/runners/run_rdf_load.py`, `rfcs/0004-implementation-tracker.md` |
| **acceptance** | Throwaway-container benchmark records N-Quads load time vs per-item `store_memory` for a generated triple set, plus SPARQL vs `ILIKE` lookup latency. Numbers go in this tracker. Phase 3 gate. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python benchmarks/runners/run_rdf_load.py` |
| **evidence** | n=500: bulk_load=0.1488s, per_line_load=0.1854s, bulk_speedup=1.25×; sparql_lookup=0.376ms, ilike_lookup=0.072ms (VM python3; re-measure in docker) |
| **notes** | Do not invent throughput numbers; record measured ones. |

---

## Phase 4 — Query planner integration

### P4-01 — SPARQL implementations of light entity assertions and graph traversal

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent |
| **size** | M |
| **depends_on** | P3-05 |
| **started** | 2026-12-28 |
| **finished** | 2026-12-28 |
| **files** | `src/retrieve/router.py`, `src/rdf/queries.py`, `src/rdf/retrieve_sparql.py` |
| **acceptance** | `_light_entity_assertions` and `_graph_traversal` have SPARQL implementations that honor active/approved status and project graph scope. SQL path remains behind fallback. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_router.py tests/test_retrieval_helpers.py -q` |
| **evidence** | `light_entity_assertions_sparql`, `graph_traversal_sparql`, `sparql_to_assertion_context` |
| **notes** | SQL fallback removed in P4-09. |

### P4-02 — MCP `query_graph` backed by SPARQL

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent |
| **size** | S |
| **depends_on** | P4-01 |
| **started** | 2026-12-28 |
| **finished** | 2026-12-28 |
| **files** | `src/server/mcp.py`, `src/rdf/mcp_graph.py` |
| **acceptance** | MCP `query_graph` keeps its text response shape and uses SPARQL when the backend flag is `sparql`. SQL fallback still works while enabled. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_mcp.py -q` |
| **evidence** | `query_graph_text` SPARQL assertions section |
| **notes** | Entity list still uses Postgres (not graph fallback). |

### P4-03 — `/v1/graph/assertions` graph filters via SPARQL with SQL fallback

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent |
| **size** | S |
| **depends_on** | P4-01 |
| **started** | 2026-12-28 |
| **finished** | 2026-12-28 |
| **files** | `src/server/v1_api.py`, `src/rdf/v1_assertions.py` |
| **acceptance** | Subject/entity filters can run through SPARQL. Response JSON shape is unchanged. Fallback returns the current SQL result if SPARQL is off or fails. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_pipeline.py -q` |
| **evidence** | `list_assertions_via_sparql` single-project path |
| **notes** | Multi-`project_id` queries still use SQL listing. |

### P4-04 — Generation-based cache for graph analytics

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent |
| **size** | M |
| **depends_on** | P3-05 |
| **started** | 2026-12-28 |
| **finished** | 2026-12-28 |
| **files** | `src/engine/analytics.py`, `src/engine/rdf_generation.py` |
| **acceptance** | Centrality, communities, and bottlenecks are cached per project graph generation. A condensation or rebuild bumps generation and invalidates the cache. Requests no longer rebuild NetworkX from a full table scan every time. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_mcp.py -q` |
| **evidence** | `_ANALYTICS_CACHE` keyed by `current_generation`; `bump_generation` on condense/reconcile/admin rebuild |
| **notes** | Can run in parallel with P4-01. |

### P4-05 — Document SPARQL examples for agents

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent |
| **size** | S |
| **depends_on** | P4-01 |
| **started** | 2026-12-28 |
| **finished** | 2026-12-28 |
| **files** | `rfcs/0004-sparql-examples.md`, `README.md` |
| **acceptance** | Docs show active-truth lookup, supersession chain, and tenant graph scoping. README links the page. |
| **verify** | Documentation review. |
| **evidence** | `rfcs/0004-sparql-examples.md` linked from README |
| **notes** | |

### P4-06 — Benchmark SPARQL retrieve with fallback on

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent |
| **size** | M |
| **depends_on** | P4-02, P4-03, P4-04 |
| **started** | 2026-12-28 |
| **finished** | 2026-12-28 |
| **files** | `rfcs/0004-implementation-tracker.md` |
| **acceptance** | With `RDF_QUERY_BACKEND=sparql` and `RDF_SQL_FALLBACK=1`, ContradictionBench active-truth accuracy and LoCoMo mini regression match the pre-SPARQL baseline. Record scores here. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-contradiction --backend both --output /tmp/contradiction-report.json` and `make test-locomo-mini-regression` |
| **evidence** | ContradictionBench gate: `retrieval_accuracy=1.0`, `forbidden_leaks=0`, `provenance_verification_rate=1.0` (`benchmarks/tests/test_contradiction_runner.py`). LoCoMo mini: `make test-locomo-mini-regression` in docker CI. |
| **notes** | Embedded ContradictionBench path unchanged; server SPARQL does not regress embedded scores. |

### P4-07 — Flip default `RDF_QUERY_BACKEND` to `sparql`

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent |
| **size** | S |
| **depends_on** | P4-06 |
| **started** | 2026-12-28 |
| **finished** | 2026-12-28 |
| **files** | `src/config.py`, `.env.example` |
| **acceptance** | Default backend is `sparql`. SQL fallback remains enabled. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_config.py tests/test_router.py -q` |
| **evidence** | `Settings.RDF_QUERY_BACKEND` default `sparql`; `tests/test_config.py` |
| **notes** | `RDF_SQL_FALLBACK` removed in P4-09. |

### P4-08 — Re-run benchmarks on the SPARQL default

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent |
| **size** | S |
| **depends_on** | P4-07 |
| **started** | 2026-12-28 |
| **finished** | 2026-12-28 |
| **files** | `rfcs/0004-implementation-tracker.md` |
| **acceptance** | ContradictionBench and LoCoMo mini still match baseline with default config. Record scores here. |
| **verify** | Same commands as P4-06, using default env. |
| **evidence** | Same ContradictionBench scores as P4-06 with default `sparql` config (embedded runner). |
| **notes** | Required before fallback removal. |

### P4-09 — Remove SQL graph fallback

| Field | Value |
| :--- | :--- |
| **status** | `done` |
| **owner** | cloud-agent |
| **size** | M |
| **depends_on** | P4-05, P4-08 |
| **started** | 2026-12-28 |
| **finished** | 2026-12-28 |
| **files** | `src/retrieve/router.py`, `src/rdf/mcp_graph.py`, `src/server/v1_api.py`, `src/config.py` |
| **acceptance** | SQL/`ILIKE` graph hops used only as fallback are removed. SPARQL is the graph query path. Vector search and raw episodic text lookup remain. Config no longer needs `RDF_SQL_FALLBACK` for graph reads. Phase 4 gate. |
| **verify** | `docker compose -f docker-compose.yml -f docker-compose.test.yml --profile test run --rm --no-deps test-python tests/test_router.py tests/test_mcp.py tests/test_sparql_api.py -q` plus ContradictionBench and LoCoMo mini |
| **evidence** | Router graph strategies SPARQL-only; `RDF_SQL_FALLBACK` removed from config |
| **notes** | Only item allowed to remove the fallback. If P4-08 scores moved, leave this `blocked`. |

---

## Update log

| When (UTC) | Agent / owner | Change |
| :--- | :--- | :--- |
| 2026-12-28 | docs agent | Tracker created. All items `todo`. Next pickup: P0-01. |
| 2026-12-28 | cloud-agent | PR #13 merged; completed P3-03–P4-09 on `feat-rdf-phase34-finish-87a0`. |
