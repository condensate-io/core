"""Helpers to run read-only SPARQL for retrieve/MCP paths."""

from __future__ import annotations

import json
from typing import List, Tuple

from pyoxigraph import QueryResultsFormat

from src.rdf.sparql_guard import assert_read_only_sparql
from src.rdf.store import get_rdf_store


def sparql_to_assertion_context(sparql: str) -> Tuple[List[str], List[str], float]:
    assert_read_only_sparql(sparql)
    raw = get_rdf_store().raw.query(sparql).serialize(format=QueryResultsFormat.JSON)
    payload = json.loads(raw)
    bindings = payload.get("results", {}).get("bindings", [])
    context_parts: List[str] = []
    sources: List[str] = []
    max_conf = 0.0
    for row in bindings:
        subj = row.get("subjectText", {}).get("value", "")
        pred = row.get("predicate", {}).get("value", "")
        obj = row.get("objectText", {}).get("value", "")
        conf_s = row.get("confidence", {}).get("value", "0")
        try:
            conf = float(conf_s)
        except ValueError:
            conf = 0.0
        max_conf = max(max_conf, conf)
        context_parts.append(
            f"Assertion: {subj} {pred} {obj} (conf: {conf})"
        )
        sources.append(f"sparql:{subj}:{pred}")
    return context_parts, sources, max_conf