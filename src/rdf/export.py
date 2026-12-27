"""N-Quads export helpers."""

from __future__ import annotations

import uuid
from typing import Union

from sqlalchemy.orm import Session

from src.rdf.projector import ProjectProjector

Identifier = Union[uuid.UUID, str]


def export_project_nquads(db: Session, project_id: Identifier) -> str:
    pid = project_id if isinstance(project_id, uuid.UUID) else uuid.UUID(str(project_id))
    return ProjectProjector(pid).project_all(db)