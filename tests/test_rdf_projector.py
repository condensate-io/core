import uuid

from src.db.models import Assertion, Entity, EpisodicItem
from src.engine.condenser import build_proof_envelope
from src.rdf.projector import ProjectProjector
from src.rdf.vocab import GraphKind, assertion_iri, cdt, entity_iri, graph_iri, project_iri


def test_assertion_fields_polarity_and_proof_signature():
    project_id = uuid.uuid4()
    assertion_id = uuid.uuid4()
    envelope = build_proof_envelope(
        {"subject": "Alice", "predicate": "prefers", "object": "tea"},
        ["abc123"],
    )
    assertion = Assertion(
        id=assertion_id,
        project_id=project_id,
        subject_text="Alice",
        predicate="prefers",
        object_text="tea",
        polarity=-1,
        status="active",
        confidence=0.88,
        provenance=[envelope],
        supersedes_id=None,
    )
    proj = ProjectProjector(project_id)
    proj.project_assertion(assertion)
    joined = "\n".join("\t".join(q[:3]) for q in proj._quads)
    assert cdt("polarity") in joined
    assert "-1" in joined
    assert envelope["signature"] in joined
    assert cdt("proofEnvelope") in joined


def test_supersession_triple_in_provenance_graph():
    project_id = uuid.uuid4()
    old_id = uuid.uuid4()
    new_id = uuid.uuid4()
    assertion = Assertion(
        id=new_id,
        project_id=project_id,
        subject_text="Bob",
        predicate="uses",
        object_text="Redis",
        status="active",
        polarity=1,
        confidence=0.7,
        provenance=[],
        supersedes_id=old_id,
    )
    proj = ProjectProjector(project_id)
    proj.project_assertion(assertion)
    g_prov = graph_iri(project_id, GraphKind.PROVENANCE)
    assert any(
        s == assertion_iri(new_id)
        and p == cdt("supersedes")
        and o == assertion_iri(old_id)
        and graph == g_prov
        for s, p, o, graph in proj._quads
    )


def test_project_isolation_in_export():
    p1 = uuid.uuid4()
    p2 = uuid.uuid4()
    e1 = uuid.uuid4()

    proj1 = ProjectProjector(p1)
    proj1.project_entity(
        Entity(
            id=e1,
            project_id=p1,
            canonical_name="OnlyP1",
            type="concept",
            aliases=[],
            confidence=0.5,
        )
    )
    nq1 = " ".join(" ".join(q) for q in proj1._quads)

    proj2 = ProjectProjector(p2)
    proj2.project_episodic(
        EpisodicItem(id=uuid.uuid4(), project_id=p2, text="p2 only", source="api")
    )
    nq2 = " ".join(" ".join(q) for q in proj2._quads)

    assert project_iri(p2) not in nq1
    assert project_iri(p1) not in nq2
    assert entity_iri(e1) in nq1