"""Incremental condensation: coalescer and condensed_at semantics."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.db.models import EpisodicItem
from src.engine.condense_queue import CondenseCoalescer


@pytest.fixture
def mock_db():
    return MagicMock()


@pytest.mark.asyncio
async def test_distill_skips_already_condensed(mock_db):
    from src.engine.condenser import Condenser

    with patch("src.engine.condenser.get_ner_engine"), patch(
        "src.engine.condenser.get_thread_shard"
    ):
        condenser = Condenser(mock_db)
        done_at = datetime.now(timezone.utc)
        items = [
            EpisodicItem(
                id=uuid.uuid4(),
                text="already done",
                source="api",
                condensed_at=done_at,
            )
        ]
        await condenser.distill(uuid.uuid4(), items)
        mock_db.commit.assert_not_called()


@pytest.mark.asyncio
async def test_coalescer_flush_only_uncondensed():
    project_id = uuid.uuid4()
    pending = EpisodicItem(id=uuid.uuid4(), text="new", source="api")

    mock_session = MagicMock()
    mock_session.execute.return_value.scalars.return_value.all.return_value = [pending]

    mock_condenser = MagicMock()
    mock_condenser.distill = AsyncMock()

    with patch(
        "src.engine.condense_queue.SessionLocal", return_value=mock_session
    ), patch("src.engine.condenser.Condenser", return_value=mock_condenser):
        c = CondenseCoalescer()
        await c._flush_async(project_id)

    mock_condenser.distill.assert_awaited_once_with(project_id, [pending])
    mock_session.close.assert_called_once()


def test_coalescer_batch_flush_threshold(monkeypatch):
    c = CondenseCoalescer()
    monkeypatch.setattr("src.config.settings.CONDENSE_BATCH_SIZE", 2)
    monkeypatch.setattr("src.config.settings.CONDENSE_COALESCE_MS", 60_000)

    flushed: list[uuid.UUID] = []

    def capture_flush(pid: uuid.UUID) -> None:
        flushed.append(pid)

    monkeypatch.setattr(c, "_flush_sync", capture_flush)

    pid = uuid.uuid4()
    c.enqueue(pid)
    assert flushed == []
    c.enqueue(pid)
    assert flushed == [pid]


@pytest.mark.asyncio
async def test_second_distill_on_fully_condensed_is_noop(mock_db):
    from src.engine.condenser import Condenser

    with patch("src.engine.condenser.get_ner_engine"), patch(
        "src.engine.condenser.get_thread_shard"
    ):
        condenser = Condenser(mock_db)
        item = EpisodicItem(
            id=uuid.uuid4(),
            text="x",
            source="api",
            condensed_at=datetime.now(timezone.utc),
        )
        await condenser.distill(uuid.uuid4(), [item])
        assert mock_db.commit.call_count == 0