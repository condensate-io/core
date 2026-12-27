"""SPARQL Graph Store HTTP API (RFC 0004)."""

from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from src.db.models import ApiKey
from src.rdf.sparql_scope import assert_query_scoped_to_project
from src.rdf.store import get_rdf_store
from src.rdf.vocab import parse_graph_iri
from src.server.admin import get_api_key, verify_admin

router = APIRouter(prefix="/rdf/graph-store", tags=["graph-store"])


@router.get("")
def get_graph(
    graph: str = Query(..., description="Named graph IRI"),
    api_key: ApiKey = Depends(get_api_key),
):
    try:
        project_id, _kind = parse_graph_iri(graph)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    if project_id != api_key.project_id:
        raise HTTPException(status_code=403, detail="Graph not in API key project")
    store = get_rdf_store()
    sparql = f"CONSTRUCT {{ ?s ?p ?o }} WHERE {{ GRAPH <{graph}> {{ ?s ?p ?o }} }}"
    try:
        data = store.raw.query(sparql).serialize()
        if isinstance(data, bytes):
            data = data.decode("utf-8", errors="replace")
        return PlainTextResponse(data or "", media_type="text/turtle")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.put("")
async def put_graph(
    request: Request,
    graph: str = Query(...),
    _admin: str = Depends(verify_admin),
):
    body = (await request.body()).decode("utf-8")
    store = get_rdf_store()
    try:
        store.clear_project_graphs(parse_graph_iri(graph)[0])
        store.load_nquads(body)
        return PlainTextResponse("OK")
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.post("")
async def post_graph(
    request: Request,
    graph: str = Query(...),
    _admin: str = Depends(verify_admin),
):
    body = (await request.body()).decode("utf-8")
    store = get_rdf_store()
    try:
        store.load_nquads(body)
        return PlainTextResponse("OK")
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.delete("")
def delete_graph(
    graph: str = Query(...),
    _admin: str = Depends(verify_admin),
):
    try:
        project_id, _ = parse_graph_iri(graph)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    get_rdf_store().clear_project_graphs(project_id)
    return PlainTextResponse("OK")