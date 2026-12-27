"""SPARQL-backed /v1/graph/assertions listing."""

from __future__ import annotations

import json
import uuid
from typing import Any, Dict, List, Optional

from pyoxigraph import QueryResultsFormat

from src.rdf.queries import light_entity_assertions_sparql
from src.rdf.sparql_guard import assert_read_only_sparql
from src.rdf.store import get_rdf_store
from src.rdf.vocab import ASSERTION_NS, ENTITY_NS, GraphKind, entity_iri, graph_iri


def list_assertions_via_sparql(
    project_id: uuid.UUID,
    *,
    subject: Optional[str] = None,
    limit: int = 100,
) -> List[Dict[str, Any]]:
    g = graph_iri(project_id, GraphKind.ASSERTIONS)
    lim = max(1, int(limit))
    if subject:
        try:
            eid = uuid.UUID(subject)
            ei = entity_iri(eid)
            sparql = f"""
            PREFIX cdt: <https://condensate.io/ns#>
            PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
            SELECT ?a ?subjectText ?predicate ?objectText ?confidence ?status WHERE {{
              GRAPH <{g}> {{
                ?a a cdt:Assertion ;
                   rdf:subject <{ei}> ;
                   rdf:predicate ?pred ;
                   cdt:subjectText ?subjectText ;
                   cdt:objectText ?objectText ;
                   cdt:confidence ?confidence ;
                   cdt:status ?status .
                BIND(STR(?pred) AS ?predicate)
              }}
            }}
            LIMIT {lim}
            """
        except ValueError:
            sparql = light_entity_assertions_sparql(project_id, [subject], lim)
    else:
        sparql = f"""
        PREFIX cdt: <https://condensate.io/ns#>
        PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
        SELECT ?a ?subjectText ?predicate ?objectText ?confidence ?status WHERE {{
          GRAPH <{g}> {{
            ?a a cdt:Assertion ;
               rdf:predicate ?pred ;
               cdt:subjectText ?subjectText ;
               cdt:objectText ?objectText ;
               cdt:confidence ?confidence ;
               cdt:status ?status .
            BIND(STR(?pred) AS ?predicate)
          }}
        }}
        LIMIT {lim}
        """

    assert_read_only_sparql(sparql)
    raw = get_rdf_store().raw.query(sparql).serialize(format=QueryResultsFormat.JSON)
    payload = json.loads(raw)
    out: List[Dict[str, Any]] = []
    for row in payload.get("results", {}).get("bindings", []):
        ai = row.get("a", {}).get("value", "")
        aid = ai.rsplit("/", 1)[-1] if ai.startswith(ASSERTION_NS) else ai
        subj_id: Optional[str] = None
        if subject:
            try:
                uuid.UUID(subject)
                subj_id = subject
            except ValueError:
                pass
        out.append(
            {
                "id": aid,
                "project_id": str(project_id),
                "subject": row.get("subjectText", {}).get("value"),
                "subject_id": subj_id,
                "predicate": row.get("predicate", {}).get("value", ""),
                "object": row.get("objectText", {}).get("value"),
                "object_id": None,
                "confidence": float(row.get("confidence", {}).get("value", "0") or 0),
                "status": row.get("status", {}).get("value", "active"),
                "provenance": [],
            }
        )
    return out[:lim]