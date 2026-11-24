"""Zero-config embedded causal memory quickstart & provenance tests."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import patch

SDK_ROOT = Path(__file__).resolve().parents[1]
if str(SDK_ROOT) not in sys.path:
    sys.path.insert(0, str(SDK_ROOT))

from condensate import CondensateClient  # noqa: E402


def test_zero_config_defaults_to_embedded_mode(tmp_path):
    db_file = tmp_path / "default_memory.db"
    with patch.dict(os.environ, {"CONDENSATE_DB_PATH": str(db_file)}, clear=False):
        os.environ.pop("CONDENSATE_URL", None)
        client = CondensateClient()
        try:
            assert client.embedded is True
            assert db_file.exists()
        finally:
            client.close()


def test_quickstart_contradiction_resolution_and_provenance():
    client = CondensateClient(embedded=True, db_path=":memory:")
    try:
        client.store_memory("API rate limit is 100 req/min", source="spec-v1.md")
        client.store_memory("API rate limit increased to 500 req/min", source="PR #412")
        # Distractor that must not poison the query
        client.store_memory("Database pool size is 30", source="ops.md")

        result = client.retrieve("What is the API rate limit?")

        assert "500 req/min" in result["answer"]
        assert "100 req/min" not in result["answer"]
        assert len(result["active_assertions"]) == 1
        assert result["active_assertions"][0]["source"] == "PR #412"

        assert len(result["superseded_assertions"]) == 1
        assert result["superseded_assertions"][0]["object"] == "100 req/min"
        assert result["superseded_assertions"][0]["status"] == "superseded"

        proof = result["proof_envelope"]
        assert proof["verified"] is True
        assert proof["algorithm"] == "sha256-merkle-chain"
        assert len(proof["superseded_chain"]) == 1
        assert proof["superseded_chain"][0]["parent_hash"] == result["superseded_assertions"][0]["provenance_hash"]
    finally:
        client.close()


def test_structured_assert_fact_supersession_chain():
    client = CondensateClient(db_path=":memory:")
    try:
        first = client.assert_fact("Wire limit", "is", "$10,000", source="policy-2025.pdf")
        second = client.assert_fact("Wire limit", "is", "$25,000", source="board-resolution-14")
        third = client.assert_fact("Wire limit", "is", "$50,000", source="cfo-signoff-99")

        assert second["parent_hash"] == first["provenance_hash"]
        assert third["parent_hash"] == second["provenance_hash"]

        result = client.retrieve("What is the current Wire limit?")
        assert result["answer"].endswith("$50,000")
        assert len(result["superseded_assertions"]) == 2
        assert result["proof_envelope"]["verified"] is True
    finally:
        client.close()
