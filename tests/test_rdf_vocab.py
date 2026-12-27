import uuid

import pytest

from src.rdf.vocab import (
    GraphKind,
    assertion_iri,
    entity_iri,
    graph_iri,
    parse_assertion_iri,
    parse_entity_iri,
    parse_graph_iri,
    parse_project_iri,
    predicate_iri,
    parse_predicate_iri,
    project_iri,
)


def test_iri_round_trip():
    pid = uuid.uuid4()
    eid = uuid.uuid4()
    aid = uuid.uuid4()
    assert parse_project_iri(project_iri(pid)) == pid
    assert parse_entity_iri(entity_iri(eid)) == eid
    assert parse_assertion_iri(assertion_iri(aid)) == aid
    g = graph_iri(pid, GraphKind.ASSERTIONS)
    parsed_pid, kind = parse_graph_iri(g)
    assert parsed_pid == pid
    assert kind == GraphKind.ASSERTIONS


def test_predicate_iri_encoding():
    pred = "status/is_active"
    iri = predicate_iri(pred)
    assert parse_predicate_iri(iri) == pred


def test_invalid_uuid_raises():
    with pytest.raises(ValueError):
        parse_entity_iri("https://condensate.io/entity/not-a-uuid")