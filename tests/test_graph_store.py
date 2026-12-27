import uuid

import pytest

from src.rdf.vocab import GraphKind, graph_iri
from src.server.graph_store_api import router


def test_graph_store_router_mounted():
    paths = [getattr(r, "path", "") for r in router.routes]
    assert "" in paths