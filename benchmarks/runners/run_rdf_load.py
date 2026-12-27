"""RFC 0004 P3-05: bulk RDF load and lookup latency benchmark."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import tempfile
import time
import uuid
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from src.db.models import Assertion, Entity  # noqa: E402
from src.rdf import nquads  # noqa: E402
from src.rdf.projector import ProjectProjector  # noqa: E402
from src.rdf.queries import light_entity_assertions_sparql  # noqa: E402
from src.rdf.store import RdfStore  # noqa: E402
from src.rdf.vocab import GraphKind, graph_iri  # noqa: E402


def _generate_nquads(count: int) -> tuple[str, uuid.UUID]:
    project_id = uuid.uuid4()
    proj = ProjectProjector(project_id)
    for i in range(count):
        ent = Entity(
            id=uuid.uuid4(),
            project_id=project_id,
            canonical_name=f"Entity{i}",
            type="concept",
            aliases=[],
            confidence=0.8,
        )
        assertion = Assertion(
            id=uuid.uuid4(),
            project_id=project_id,
            subject_text=f"Entity{i}",
            predicate="relates_to",
            object_text=f"Target{i % 17}",
            status="active",
            polarity=1,
            confidence=0.7 + (i % 10) * 0.02,
            provenance=[],
        )
        proj.project_entity(ent)
        proj.project_assertion(assertion)
    return nquads.serialize_quads(proj._quads), project_id


def _time_bulk_load(data: str, iterations: int = 3) -> float:
    samples: list[float] = []
    for _ in range(iterations):
        with tempfile.TemporaryDirectory() as tmp:
            store = RdfStore(tmp)
            t0 = time.perf_counter()
            store.load_nquads(data)
            samples.append(time.perf_counter() - t0)
            store.close()
    return min(samples)


def _time_per_line_load(lines: list[str]) -> float:
    with tempfile.TemporaryDirectory() as tmp:
        store = RdfStore(tmp)
        t0 = time.perf_counter()
        for line in lines:
            if line.strip():
                store.load_nquads(line + "\n")
        elapsed = time.perf_counter() - t0
        store.close()
    return elapsed


def _time_sparql(store: RdfStore, project_id: uuid.UUID, keyword: str) -> float:
    sparql = light_entity_assertions_sparql(project_id, [keyword], 25)
    t0 = time.perf_counter()
    store.raw.query(sparql)
    return time.perf_counter() - t0


def _time_ilike(count: int, keyword: str) -> float:
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE assertions (subject_text TEXT, object_text TEXT, predicate TEXT)"
    )
    rows = [
        (f"Entity{i}", f"Target{i % 17}", "relates_to")
        for i in range(count)
    ]
    conn.executemany(
        "INSERT INTO assertions VALUES (?,?,?)",
        rows,
    )
    pattern = f"%{keyword}%"
    t0 = time.perf_counter()
    for _ in range(50):
        conn.execute(
            "SELECT subject_text, predicate, object_text FROM assertions "
            "WHERE subject_text LIKE ? OR object_text LIKE ? LIMIT 25",
            (pattern, pattern),
        ).fetchall()
    return (time.perf_counter() - t0) / 50


def run_benchmark(*, triple_count: int = 500) -> dict:
    data, project_id = _generate_nquads(triple_count)
    line_chunks = [ln for ln in data.splitlines() if ln.strip()]

    bulk_s = _time_bulk_load(data)
    per_item_s = _time_per_line_load(line_chunks)

    with tempfile.TemporaryDirectory() as tmp:
        store = RdfStore(tmp)
        store.load_nquads(data)
        sparql_s = _time_sparql(store, project_id, "entity5")
        store.close()
    ilike_s = _time_ilike(triple_count, "entity5")

    return {
        "triple_count": triple_count,
        "nquad_bytes": len(data.encode("utf-8")),
        "bulk_load_seconds": round(bulk_s, 4),
        "per_line_load_seconds": round(per_item_s, 4),
        "bulk_speedup_vs_per_line": round(per_item_s / bulk_s, 2) if bulk_s > 0 else None,
        "sparql_lookup_seconds": round(sparql_s, 6),
        "ilike_lookup_seconds": round(ilike_s, 6),
        "sparql_vs_ilike_ratio": round(ilike_s / sparql_s, 2) if sparql_s > 0 else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="RFC 0004 RDF load/query benchmark")
    parser.add_argument("--count", type=int, default=500, help="Assertion count to generate")
    parser.add_argument("--json", action="store_true", help="Print JSON only")
    args = parser.parse_args()

    report = run_benchmark(triple_count=args.count)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())