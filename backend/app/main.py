"""FastAPI entry point for the single-user AXIOM workspace."""
import logging
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from time import monotonic

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.v1 import router
from app.api.v1.settings_api import load_preferences
from app.core.config import settings
from app.core.hosted import hosted_boundary
from app.core.database import engine, init_db
from app.rag.vectorstores.qdrant_store import qdrant_store
from app.workers.queue import drain, recover_jobs


@asynccontextmanager
async def lifespan(app):
    logging.basicConfig(level=settings.log_level)
    if settings.axiom_hosted and not (Path(settings.frontend_dist) / "index.html").is_file():
        raise RuntimeError("The hosted frontend build is missing.")
    Path(settings.upload_dir).mkdir(parents=True, exist_ok=True, mode=0o700)
    Path(settings.qdrant_path).mkdir(parents=True, exist_ok=True, mode=0o700)
    if engine.url.get_backend_name() == "sqlite" and engine.url.database != ":memory:":
        Path(engine.url.database).parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    await init_db()
    await load_preferences()
    await recover_jobs()
    yield
    await drain()
    await qdrant_store.run(qdrant_store.close)
    await engine.dispose()


app = FastAPI(title="AXIOM API", version=settings.app_version, lifespan=lifespan,
              description="Single-user workspace for document retrieval and evidence-backed answers.",
              docs_url="/api/docs", redoc_url="/api/redoc", openapi_url="/api/openapi.json")
trusted_hosts = [settings.render_external_hostname] if settings.axiom_hosted else ["127.0.0.1", "localhost", "[::1]", "testserver"]
app.add_middleware(TrustedHostMiddleware, allowed_hosts=trusted_hosts)
app.add_middleware(CORSMiddleware, allow_origins=[] if settings.axiom_hosted else settings.allowed_origins,
                   allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Content-Type"])
requests = defaultdict(deque)
EXPENSIVE_PATHS = ("/chat/", "/evaluations", "/retrieval/", "/chunking/", "/indexes", "/documents")


@app.middleware("http")
async def workspace_boundary(request: Request, call_next):
    if settings.axiom_hosted:
        failure = hosted_boundary(request, settings)
        if failure is not None:
            return failure
    origin = request.headers.get("origin")
    if not settings.axiom_hosted and origin and origin not in settings.allowed_origins:
        own = f"{request.url.scheme}://{request.headers.get('host')}"
        if origin != own:
            return JSONResponse({"detail": "Origin is outside the local workspace."}, 403)
    if request.method == "POST" and request.url.path.startswith(tuple("/api/v1" + p for p in EXPENSIVE_PATHS)):
        category = "chat" if "/chat/" in request.url.path else "write"
        bucket = requests[category]
        now = monotonic()
        while bucket and bucket[0] < now - 60:
            bucket.popleft()
        if len(bucket) >= (30 if category == "chat" else 100):
            return JSONResponse({"detail": "Local request limit reached. Try again shortly."}, 429,
                                headers={"Retry-After": "60"})
        bucket.append(now)
        size = request.headers.get("content-length")
        cap = (settings.max_upload_size_mb * 1024**2 + 8192 if request.url.path == "/api/v1/documents" else 2_000_000)
        if size:
            if not size.isdecimal() or int(size) > cap:
                return JSONResponse({"detail": "Request body exceeds the workspace limit."}, 413)
        elif request.url.path == "/api/v1/documents":
            return JSONResponse({"detail": "Upload requires a content length."}, 411)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


app.include_router(router, prefix="/api/v1")


@app.get("/api/v1/health", tags=["System"])
async def health():
    return {"status": "ok", "version": settings.app_version, "app": settings.app_name}


@app.get("/api/v1/ready", tags=["System"])
async def ready():
    from sqlalchemy import text
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        await qdrant_store.run(qdrant_store.list_collections)
    except Exception:
        return JSONResponse({"status": "unavailable"}, 503)
    return {"status": "ready", "embedding_provider": settings.embedding_provider, "llm_provider": settings.llm_provider}



if settings.frontend_dist:
    static_root = Path(settings.frontend_dist)
    app.mount("/assets", StaticFiles(directory=static_root / "assets"), name="frontend-assets")

    @app.get("/axiom.svg", include_in_schema=False)
    async def frontend_icon():
        return FileResponse(static_root / "axiom.svg", media_type="image/svg+xml")

    @app.get("/", include_in_schema=False)
    @app.get("/workspace", include_in_schema=False)
    @app.get("/workspace/{path:path}", include_in_schema=False)
    async def frontend():
        return FileResponse(static_root / "index.html", media_type="text/html")
