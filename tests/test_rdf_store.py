import tempfile
import uuid

from src.db.models import Entity
from src.rdf.export import export_project_nquads
from src.rdf.store import RdfStore
from src.rdf.vocab import GraphKind, entity_iri, graph_iri


def test_store_load_and_query_round_trip():
    project_id = uuid.uuid4()
    ent = Entity(
        id=uuid.uuid4(),
        project_id=project_id,
        canonical_name="Widget",
        type="concept",
        aliases=[],
        confidence=0.9,
    )

    class _FakeDb:
        def execute(self, stmt):
            class _R:
                def scalars(self_inner):
                    class _S:
                        def all(self_s):
                            table = getattr(stmt, "column_descriptions", None)
                            return []

                    return _S()

            return _R()

    from src.rdf.projector import ProjectProjector

    proj = ProjectProjector(project_id)
    proj.project_entity(ent)
    from src.rdf import nquads

    nq = nquads.serialize_quads(proj._quads)

    with tempfile.TemporaryDirectory() as tmp:
        store = RdfStore(tmp)
        store.load_nquads(nq)
        g = graph_iri(project_id, GraphKind.ENTITIES)
        sparql = f"""
        PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
        SELECT ?label WHERE {{
          GRAPH <{g}> {{
            <{entity_iri(ent.id)}> rdfs:label ?label .
          }}
        }}
        """
        from pyoxigraph import QueryResultsFormat

        raw = store.raw.query(sparql).serialize(format=QueryResultsFormat.JSON)
        assert b"Widget" in raw
        store.close()