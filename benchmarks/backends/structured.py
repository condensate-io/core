"""Structured causal memory backend powered by Condensate's embedded SQLite engine."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, Optional

from benchmarks.metrics.tokens import count_tokens

_PY_SDK_ROOT = Path(__file__).resolve().parents[2] / "sdks" / "python"
if str(_PY_SDK_ROOT) not in sys.path:
    sys.path.insert(0, str(_PY_SDK_ROOT))

from condensate.embedded import EmbeddedCondensateStore  # noqa: E402


class StructuredMemoryBackend:
    """Ingests untagged sequential messages into Condensate's causal graph with supersession & SHA-256 provenance."""

    def __init__(self) -> None:
        self._stores: Dict[str, EmbeddedCondensateStore] = {}
        self._last_results: Dict[str, Dict[str, Any]] = {}

    def reset(self, session_id: str) -> None:
        prev = self._stores.pop(session_id, None)
        if prev is not None:
            prev.close()
        self._stores[session_id] = EmbeddedCondensateStore(db_path=":memory:")
        self._last_results.pop(session_id, None)

    def add(self, session_id: str, messages: list[dict]) -> None:
        store = self._stores.get(session_id)
        if store is None:
            self.reset(session_id)
            store = self._stores[session_id]

        for msg in messages:
            if msg.get("status") == "superseded":
                continue
            content = msg.get("content", "")
            if not content:
                continue
            source = str(msg.get("source") or msg.get("role") or "benchmark")
            store.add_episodic_item(text=content, source=source, project_id=session_id)

    def search(self, session_id: str, query: str) -> str:
        store = self._stores.get(session_id)
        if store is None:
            return ""
        res = store.retrieve(query=query, project_id=session_id, limit=25)
        self._last_results[session_id] = res
        return res.get("answer", "")

    def last_result(self, session_id: str) -> Optional[Dict[str, Any]]:
        return self._last_results.get(session_id)

    def last_proof_envelope(self, session_id: str) -> Dict[str, Any]:
        res = self._last_results.get(session_id) or {}
        return res.get("proof_envelope", {})

    def token_count(self, text: str) -> int:
        return count_tokens(text)
