# SPARQL examples for Condensate agents (RFC 0004)

Named graphs are scoped per project and kind: entities, relations, assertions, episodic projection. Use `GET /api/v1/rdf/sparql` with a project API key (read-only queries only). Graph Store writes and SPARQL Update require admin credentials.

## Tenant graph scoping

Every query must reference the authenticated project’s graph IRIs, for example:

```sparql
PREFIX cdt: <https://condensate.io/ns#>
SELECT ?label WHERE {
  GRAPH <https://condensate.io/project/PROJECT_UUID/graph/entities> {
    ?e a cdt:Entity ;
       rdfs:label ?label .
  }
}
LIMIT 20
```

Replace `PROJECT_UUID` with the project id tied to your API key.

## Active truth lookup

Return assertions that are still active or approved:

```sparql
PREFIX cdt: <https://condensate.io/ns#>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
SELECT ?subjectText ?predicate ?objectText ?confidence WHERE {
  GRAPH <https://condensate.io/project/PROJECT_UUID/graph/assertions> {
    ?a rdf:subject ?s ;
       rdf:predicate ?pred ;
       rdf:object ?o ;
       cdt:status ?status ;
       cdt:confidence ?confidence ;
       cdt:subjectText ?subjectText ;
       cdt:objectText ?objectText .
    BIND(STR(?pred) AS ?predicate)
    FILTER (?status IN ("active", "approved"))
    FILTER(CONTAINS(LCASE(?subjectText), "acme"))
  }
}
LIMIT 12
```

## Supersession chain

Assertions carry `cdt:status` and optional `cdt:supersedes` links. To inspect superseded vs active facts for one subject:

```sparql
PREFIX cdt: <https://condensate.io/ns#>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
SELECT ?a ?status ?subjectText ?objectText WHERE {
  GRAPH <https://condensate.io/project/PROJECT_UUID/graph/assertions> {
    ?a a cdt:Assertion ;
       cdt:status ?status ;
       cdt:subjectText ?subjectText ;
       cdt:objectText ?objectText .
    FILTER(CONTAINS(LCASE(?subjectText), "widget"))
  }
}
ORDER BY ?status
```

## Retrieve helpers

Server-side retrieve (router, MCP `query_graph`) uses the same active-truth filters via `src/rdf/queries.py`. Export the full project graph as N-Quads with `GET /api/v1/export/nq?project_id=...`.