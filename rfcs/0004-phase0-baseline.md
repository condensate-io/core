# Phase 0 baseline — short-write condensation (pre-change)

Recorded for **P0-01** on `main` lineage before incremental ingest (commit `8f6a095`).

## Observed write paths

| Path | Store | Condensation trigger | Scope |
| :--- | :--- | :--- | :--- |
| `POST /api/v1/episodic` | `IngressAgent.process_memory` (1 item) | `_condense_project_background` | **All** `EpisodicItem` rows for the project |
| MCP `store_memory` | Same store | `run_async_condensation` | **One** item per request (`Condenser.distill([item])`) |
| `POST /api/v1/episodic/bulk` | `process_and_condense_batch` | Same request (when `wait=true`) | New items in the batch only |

## Code anchors

`POST /api/v1/episodic` schedules full-project condensation:

```171:172:src/server/v1_api.py
    background_tasks.add_task(_condense_project_background, api_key.project_id)
```

`_condense_project_background` loads every episodic item:

```277:282:src/server/v1_api.py
        stmt = select(EpisodicItem).where(EpisodicItem.project_id == project_id)
        items = db.execute(stmt).scalars().all()
        ...
        await condenser.distill(project_id, items)
```

MCP queues single-item condensation:

```60:63:src/server/mcp.py
            background_tasks.add_task(
                run_async_condensation, str(target_project_id), str(new_item.id)
            )
```

There is no `condensed_at` on `EpisodicItem`; repeat condensation cannot be skipped.

## Write amplification model

For *N* sequential `/v1/episodic` writes on the same project (no bulk path):

- Write *k* triggers condensation over all *k* items (not only the new row).
- Total item-visits across the sequence: `1 + 2 + … + N = N(N+1)/2` — **O(N²)** in project size.

For *N* MCP `store_memory` calls:

- *N* separate `distill` jobs, each paying pipeline setup (NER when enabled, canonicalization commit, edge synth, optional consolidation cycle).

## Live stack measurement

Not run on this baseline snapshot (cloud agent VM; no live Condensate stack with API key in this step). P0-12 will record post-change counts using `tests/test_incremental_condense.py` job/log assertions and optional integration timing.

## Expected post–Phase 0 behavior

- Each item condensed **once** (`condensed_at` set).
- Short writes **coalesced** per project.
- Second full condense on unchanged history is a **no-op**.

## Post–Phase 0 measurement (5-write scenario)

| Metric | Pre-change | Post-change |
| :--- | :--- | :--- |
| `/v1/episodic` condensation scope per write | All items in project (O(N²) visits) | Uncondensed items only, coalesced flush |
| MCP `store_memory` distill jobs per write | 1 immediate job | 0 until coalescer flush (batched) |
| `Condenser.distill` on fully condensed project | Re-runs pipeline | No-op (skip rows with `condensed_at`) |
| Evidence | Code review (above) | `tests/test_incremental_condense.py` |

Live job-log counts for five sequential HTTP writes are optional integration follow-up; unit tests assert coalescer batching and condensed skip semantics.