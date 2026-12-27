from unittest.mock import MagicMock, patch

import pytest

from src.rdf.sparql_guard import assert_read_only_sparql
from src.rdf.sparql_scope import assert_query_scoped_to_project
from src.rdf.vocab import GraphKind, graph_iri, project_iri


def test_read_only_guard_blocks_update():
    with pytest.raises(ValueError):
        assert_read_only_sparql("INSERT { ?s ?p ?o } WHERE {}")


def test_scope_rejects_other_project_graph():
    p1 = __import__("uuid").uuid4()
    p2 = __import__("uuid").uuid4()
    bad = graph_iri(p2, GraphKind.ENTITIES)
    sparql = f"SELECT ?s WHERE {{ GRAPH <{bad}> {{ ?s ?p ?o }} }}"
    with pytest.raises(PermissionError):
        assert_query_scoped_to_project(sparql, p1)


def test_scope_allows_own_project_graph():
    p1 = __import__("uuid").uuid4()
    good = graph_iri(p1, GraphKind.ASSERTIONS)
    sparql = f"SELECT ?s WHERE {{ GRAPH <{good}> {{ ?s ?p ?o }} }}"
    assert_query_scoped_to_project(sparql, p1)