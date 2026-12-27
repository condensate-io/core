"""SPARQL Query (API key) and Update (admin only)."""

from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel
from pyoxigraph import QueryResultsFormat

from src.db.models import ApiKey
from src.rdf.sparql_guard import assert_read_only_sparql
from src.rdf.sparql_scope import assert_query_scoped_to_project
from src.rdf.store import get_rdf_store
from src.server.admin import get_api_key, verify_admin

router = APIRouter(prefix="/sparql", tags=["sparql"])


class SparqlBody(BaseModel):
    query: str


def _run_scoped_query(query: str, project_id) -> JSONResponse:
    assert_read_only_sparql(query)
    assert_query_scoped_to_project(query, project_id)
    store = get_rdf_store()
    raw = store.raw.query(query).serialize(format=QueryResultsFormat.JSON)
    return JSONResponse(content=json.loads(raw))


@router.get("")
def sparql_query_get(
    query: str = Query(..., alias="query"),
    api_key: ApiKey = Depends(get_api_key),
):
    try:
        return _run_scoped_query(query, api_key.project_id)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.post("")
def sparql_query_post(
    body: SparqlBody,
    api_key: ApiKey = Depends(get_api_key),
):
    try:
        return _run_scoped_query(body.query, api_key.project_id)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.post("/update")
def sparql_update(
    body: SparqlBody,
    _admin: str = Depends(verify_admin),
):
    try:
        get_rdf_store().update(body.query)
        return PlainTextResponse("OK")
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e)) from e