"""Per-project RDF graph generation counters (analytics cache invalidation)."""

from __future__ import annotations

import threading
import uuid

_lock = threading.Lock()
_generations: dict[str, int] = {}


def bump_generation(project_id: uuid.UUID) -> int:
    key = str(project_id)
    with _lock:
        _generations[key] = _generations.get(key, 0) + 1
        return _generations[key]


def current_generation(project_id: uuid.UUID) -> int:
    with _lock:
        return _generations.get(str(project_id), 0)