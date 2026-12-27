"""Tenant graph scoping for SPARQL strings."""

from __future__ import annotations

import re
import uuid

from src.rdf.vocab import BASE, project_iri

_GRAPH_IRI = re.compile(r"<(https://condensate\.io/project/[0-9a-f\-]{36}/[a-z]+)>")


def assert_query_scoped_to_project(sparql: str, project_id: uuid.UUID) -> None:
    allowed_prefix = project_iri(project_id) + "/"
    for match in _GRAPH_IRI.finditer(sparql):
        iri = match.group(1)
        if not iri.startswith(allowed_prefix):
            raise PermissionError(f"Graph {iri} is outside project scope")
    if not _GRAPH_IRI.search(sparql) and project_iri(project_id) not in sparql:
        raise PermissionError("Query must reference the authenticated project's graphs")