"""Reconcile Oxigraph project graphs with Postgres (system of record)."""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from src.rdf.store import get_rdf_store


def reconcile_project_from_postgres(db: Session, project_id: uuid.UUID) -> None:
    """Rebuild the in-process RDF dataset from authoritative Postgres rows."""
    get_rdf_store().rebuild_project(db, project_id)