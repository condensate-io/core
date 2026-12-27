"""In-process Oxigraph store (RFC 0004)."""

from __future__ import annotations

import logging
import os
import threading
import uuid
from typing import Optional

from sqlalchemy.orm import Session

from src.config import settings
from src.rdf.export import export_project_nquads
from src.rdf.vocab import GraphKind, graph_iri, project_iri

logger = logging.getLogger(__name__)

_store_lock = threading.Lock()
_store: Optional["RdfStore"] = None


class RdfStore:
    def __init__(self, path: str) -> None:
        from pyoxigraph import Store

        os.makedirs(path, exist_ok=True)
        self._path = path
        self._store = Store(path)

    @property
    def raw(self):
        return self._store

    def close(self) -> None:
        self._store.flush()
        del self._store

    def load_nquads(self, data: str) -> None:
        if not data.strip():
            return
        self._store.load(
            data.encode("utf-8"),
            format="application/n-quads",
            to_graph=None,
        )

    def clear_graph(self, graph: str) -> None:
        self._store.update(
            f"DELETE WHERE {{ GRAPH <{graph}> {{ ?s ?p ?o }} }}".encode("utf-8")
        )

    def clear_project_graphs(self, project_id: uuid.UUID) -> None:
        for kind in GraphKind:
            self.clear_graph(graph_iri(project_id, kind))

    def rebuild_project(self, db: Session, project_id: uuid.UUID) -> None:
        self.clear_project_graphs(project_id)
        nq = export_project_nquads(db, project_id)
        self.load_nquads(nq)

    def query_sparql_json(self, sparql: str) -> str:
        return self._store.query(sparql).to_json()

    def update(self, sparql_update: str) -> None:
        self._store.update(sparql_update.encode("utf-8"))


def default_store_path() -> str:
    path = os.environ.get("RDF_STORE_PATH") or settings.RDF_STORE_PATH
    return path


def get_rdf_store() -> RdfStore:
    global _store
    with _store_lock:
        if _store is None:
            _store = RdfStore(default_store_path())
        return _store


def close_rdf_store() -> None:
    global _store
    with _store_lock:
        if _store is not None:
            _store.close()
            _store = None


def assert_project_in_query(sparql: str, project_id: uuid.UUID) -> None:
    needle = project_iri(project_id)
    if needle not in sparql:
        raise PermissionError("Query must reference the authenticated project's graphs")