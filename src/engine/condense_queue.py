"""Per-project coalescing for short-write condensation."""

from __future__ import annotations

import asyncio
import logging
import threading
import uuid
from typing import Dict

from sqlalchemy import select

from src.config import settings
from src.db.models import EpisodicItem
from src.db.session import SessionLocal

logger = logging.getLogger("CondenseCoalescer")


class CondenseCoalescer:
    """Debounce condensation per project; one distill per flush window."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._timers: Dict[str, threading.Timer] = {}
        self._pending_counts: Dict[str, int] = {}

    def enqueue(self, project_id: uuid.UUID) -> None:
        key = str(project_id)
        with self._lock:
            self._pending_counts[key] = self._pending_counts.get(key, 0) + 1
            count = self._pending_counts[key]
            if count >= settings.CONDENSE_BATCH_SIZE:
                self._cancel_timer_locked(key)
                self._pending_counts[key] = 0
                threading.Thread(
                    target=self._flush_sync, args=(project_id,), daemon=True
                ).start()
                return
            self._schedule_timer_locked(key, project_id)

    def flush_now(self, project_id: uuid.UUID) -> None:
        """Run condensation immediately for all uncondensed items."""
        key = str(project_id)
        with self._lock:
            self._cancel_timer_locked(key)
            self._pending_counts[key] = 0
        self._flush_sync(project_id)

    def _schedule_timer_locked(self, key: str, project_id: uuid.UUID) -> None:
        self._cancel_timer_locked(key)
        delay = settings.CONDENSE_COALESCE_MS / 1000.0
        timer = threading.Timer(delay, self._timer_fire, args=(key, project_id))
        timer.daemon = True
        self._timers[key] = timer
        timer.start()

    def _cancel_timer_locked(self, key: str) -> None:
        existing = self._timers.pop(key, None)
        if existing is not None:
            existing.cancel()

    def _timer_fire(self, key: str, project_id: uuid.UUID) -> None:
        with self._lock:
            self._cancel_timer_locked(key)
            self._pending_counts[key] = 0
        self._flush_sync(project_id)

    def _flush_sync(self, project_id: uuid.UUID) -> None:
        try:
            asyncio.run(self._flush_async(project_id))
        except Exception:
            logger.exception("Coalesced condensation failed for project %s", project_id)

    async def _flush_async(self, project_id: uuid.UUID) -> None:
        from src.engine.condenser import Condenser

        db = SessionLocal()
        try:
            stmt = select(EpisodicItem).where(
                EpisodicItem.project_id == project_id,
                EpisodicItem.condensed_at.is_(None),
            )
            items = list(db.execute(stmt).scalars().all())
            if not items:
                return
            condenser = Condenser(db)
            await condenser.distill(project_id, items)
        finally:
            db.close()


coalescer = CondenseCoalescer()