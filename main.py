import os
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from src.db.session import init_db
from src.engine.scheduler import start_scheduler
from src.server.admin import router as admin_router
from src.server.health import router as health_router
from src.server.ingest_api import router as ingest_router
from src.server.mcp import mcp_router
from src.server.observability import register_observability
from src.server.review_api import router as review_router
from src.server.router_api import router as memory_router
from src.server.graph_store_api import router as graph_store_router
from src.server.sparql_api import router as sparql_router
from src.server.v1_api import router as v1_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    from src.config import settings

    settings.validate_startup()
    init_db()
    start_scheduler()

    # Init Qdrant Collections
    from qdrant_client import QdrantClient

    from src.db.qdrant import init_qdrant
    from src.db.session import QDRANT_API_KEY, QDRANT_URL

    try:
        q_client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY)
        init_qdrant(q_client)
        q_client.close()
    except Exception as e:
        import logging

        logging.getLogger("Main").error(f"Failed to init Qdrant: {e}")

    # Bootstrap Stop Words corpus (fetch ISO list + cache to disk)
    from src.engine.stopwords import bootstrap_stop_words

    bootstrap_stop_words()

    # Bootstrap LLM
    import asyncio

    from src.llm.bootstrap import bootstrap_llm

    asyncio.create_task(bootstrap_llm())  # Run in background so app starts quickly

    # Warm up NER model — downloads weights and loads into memory before first request
    async def _warmup_ner():
        import asyncio
        import logging

        log = logging.getLogger("NERWarmup")
        try:
            log.info("Warming up ModernBERT NER model...")
            from src.engine.ner import get_ner_engine

            loop = asyncio.get_event_loop()
            # Run blocking model load in a thread so the event loop stays free
            engine = await loop.run_in_executor(None, get_ner_engine)
            # Run a tiny inference to JIT-compile any lazy ops
            await loop.run_in_executor(
                None, engine.extract_entities, "Warmup: Alice works at Acme Corp."
            )
            log.info("ModernBERT NER model ready.")
        except Exception as e:
            log.error(f"NER warmup failed (non-fatal): {e}")

    asyncio.create_task(_warmup_ner())

    from src.rdf.store import close_rdf_store, get_rdf_store

    try:
        get_rdf_store()
    except Exception as e:
        import logging

        logging.getLogger("Main").warning("RDF store not opened: %s", e)

    yield

    close_rdf_store()


# Initialize App
app = FastAPI(title="Condensate Memory System", lifespan=lifespan)
register_observability(app)

# Include Routers
app.include_router(health_router)
app.include_router(admin_router, prefix="/api/admin", tags=["admin"])
app.include_router(mcp_router, prefix="/mcp", tags=["mcp"])
app.include_router(memory_router, prefix="/api/v1", tags=["memory"])
app.include_router(
    v1_router, prefix="/api"
)  # Mounting /v1 router under /api -> /api/v1
app.include_router(ingest_router)
app.include_router(review_router)
app.include_router(sparql_router)
app.include_router(graph_store_router)

# Serve Frontend
# Check if frontend build exists
FRONTEND_DIR = os.path.join(os.getcwd(), "frontend", "dist")
if os.path.exists(FRONTEND_DIR):
    app.mount(
        "/assets",
        StaticFiles(directory=os.path.join(FRONTEND_DIR, "assets")),
        name="assets",
    )

    @app.get("/")
    async def serve_index():
        return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))

    # Catch-all for React Router
    @app.exception_handler(404)
    async def not_found(request: Request, exc):
        if request.url.path.startswith("/api"):
            return {"error": "Not found"}, 404
        return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))


if __name__ == "__main__":
    import sys
    import uuid

    if len(sys.argv) >= 2 and sys.argv[1] == "export-nq":
        from src.db.session import SessionLocal
        from src.rdf.export import export_project_nquads

        if len(sys.argv) < 4:
            print("Usage: python main.py export-nq <project-uuid> <output.nq>", file=sys.stderr)
            sys.exit(2)
        pid = uuid.UUID(sys.argv[2])
        out_path = sys.argv[3]
        db = SessionLocal()
        try:
            body = export_project_nquads(db, pid)
        finally:
            db.close()
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(body)
        print(f"Wrote {out_path}")
        sys.exit(0)

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
