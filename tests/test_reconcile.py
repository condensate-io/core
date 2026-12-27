import uuid
from unittest.mock import MagicMock

from src.rdf import reconcile as reconcile_mod
from src.rdf.reconcile import ReconcileStats, reconcile_project_from_store
from src.rdf.vocab import ASSERTION_NS, ENTITY_NS


def test_reconcile_project_from_store_upserts_from_bindings(monkeypatch):
    project_id = uuid.uuid4()
    entity_id = uuid.uuid4()
    assertion_id = uuid.uuid4()

    def fake_bindings(sparql: str):
        if "cdt:Entity" in sparql:
            return [
                {
                    "e": f"{ENTITY_NS}{entity_id}",
                    "label": "Acme",
                    "type": "org",
                    "conf": "0.9",
                }
            ]
        if "cdt:Assertion" in sparql:
            return [
                {
                    "a": f"{ASSERTION_NS}{assertion_id}",
                    "subj": f"{ENTITY_NS}{entity_id}",
                    "pred": "https://condensate.io/predicate/uses",
                    "obj": "PostgreSQL",
                    "status": "active",
                    "polarity": "1",
                    "confidence": "0.95",
                    "subjectText": "Acme",
                    "objectText": "PostgreSQL",
                }
            ]
        return []

    monkeypatch.setattr(reconcile_mod, "_sparql_bindings", fake_bindings)
    monkeypatch.setattr(reconcile_mod, "bump_generation", lambda _pid: None)

    db = MagicMock()
    db.get.return_value = None

    stats = reconcile_project_from_store(db, project_id)
    assert stats == ReconcileStats(entities=1, assertions=1, relations=0)
    assert db.add.call_count >= 2
    db.commit.assert_called_once()