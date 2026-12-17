"""DependenX API: FastAPI application entry point."""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .api import analyses, blueprint, misc, projects
from .config import BACKEND_DIR, get_settings
from .db import SessionLocal, init_db

settings = get_settings()
logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("dependenx")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    if settings.seed_sample:
        from .services.projects import ensure_sample_project

        db = SessionLocal()
        try:
            ensure_sample_project(db)
        except Exception:  # noqa: BLE001 - the API still works without the sample
            log.exception("Could not create the sample project")
        finally:
            db.close()
    log.info("DependenX ready (database: %s)", settings.db_url.split(":", 1)[0])
    yield


app = FastAPI(
    title="DependenX API",
    version="1.0.0",
    description="Intelligent Microservice Change Impact Analyzer. Know what your code change can break, before you merge.",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
                   allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


app.include_router(misc.router)
app.include_router(projects.router)
app.include_router(analyses.router)
app.include_router(blueprint.router)

# Serve the built frontend (frontend/dist) when present, so one process can run the whole app.
DIST = Path(os.environ.get("DEPENDENX_STATIC_DIR") or BACKEND_DIR.parent / "frontend" / "dist")
if DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        candidate = (DIST / full_path).resolve()
        if full_path and candidate.is_file() and candidate.is_relative_to(DIST.resolve()):
            return FileResponse(candidate)
        return FileResponse(DIST / "index.html")
