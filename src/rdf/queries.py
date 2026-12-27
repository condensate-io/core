"""Parameterized SPARQL templates for retrieve (read-only)."""

from __future__ import annotations

import uuid
from typing import List

from src.rdf.vocab import GraphKind, graph_iri


def _sparql_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def light_entity_assertions_sparql(
    project_id: uuid.UUID, keywords: List[str], limit: int
) -> str:
    g = graph_iri(project_id, GraphKind.ASSERTIONS)
    kws = [_sparql_escape(k.lower()) for k in keywords if k and k.strip()]
    if not kws:
        return (
            f"SELECT ?subjectText ?predicate ?objectText ?confidence WHERE {{ "
            f"GRAPH <{g}> {{ ?a <http://www.w3.org/1999/02/22-rdf-syntax-ns#subject> ?s }} }} LIMIT 0"
        )
    keyword_filter = " || ".join(
        f'(CONTAINS(LCASE(?subjectText), "{kw}") || CONTAINS(LCASE(?objectText), "{kw}"))'
        for kw in kws
    )
    return f"""
PREFIX cdt: <https://condensate.io/ns#>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
SELECT ?subjectText ?predicate ?objectText ?confidence WHERE {{
  GRAPH <{g}> {{
    ?a rdf:subject ?s ;
       rdf:predicate ?pred ;
       rdf:object ?o ;
       cdt:status ?status ;
       cdt:confidence ?confidence ;
       cdt:subjectText ?subjectText ;
       cdt:objectText ?objectText .
    BIND(STR(?pred) AS ?predicate)
    FILTER (?status IN ("active", "approved"))
    FILTER ({keyword_filter})
  }}
}}
LIMIT {max(1, int(limit))}
"""