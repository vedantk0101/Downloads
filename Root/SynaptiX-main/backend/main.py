"""SENTINEL Backend FastAPI Entrypoint."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.config import settings
from backend.routes import (
    ai_routes,
    files_routes,
    management_routes,
    system_routes,
    windows_routes,
    harness_routes,
    brain_routes,
)

app = FastAPI(
    title="SENTINEL Backend",
    description="Cloud-AI-powered Windows Assistant Orchestrator (Groq via Groq API)",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Sentinel-Token"],
)


@app.middleware("http")
async def record_api_activity(request: Request, call_next):
    """Record API method/path/status/latency without storing request bodies or secrets."""
    import time
    started = time.perf_counter()
    response = None
    try:
        response = await call_next(request)
        return response
    finally:
        path = request.url.path
        if path.startswith("/api/") and path != "/api/brain/events":
            try:
                from backend.services.storage_db import storage_db
                status_code = response.status_code if response is not None else 500
                elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
                storage_db.log_activity(
                    action_type="api_request",
                    source="api",
                    status="completed" if status_code < 400 else "failed",
                    summary=f"{request.method} {path} → HTTP {status_code}",
                    data={"method": request.method, "path": path, "status_code": status_code, "duration_ms": elapsed_ms},
                )
            except Exception:
                # Telemetry must never break the request it is observing.
                pass


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


# Register routers
app.include_router(system_routes.router)
app.include_router(ai_routes.router)
app.include_router(windows_routes.router)
app.include_router(files_routes.router)
app.include_router(management_routes.router)
app.include_router(harness_routes.router)
app.include_router(brain_routes.router)

# OpenTelemetry spans are exported to the local console by default.
try:
    from backend.execution_harness.observability import configure_tracing
    configure_tracing()
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    FastAPIInstrumentor.instrument_app(app)
except ImportError:
    pass

# Serve built production frontend if available
_DIST_DIR = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if _DIST_DIR.exists():
    app.mount("/assets", StaticFiles(directory=_DIST_DIR / "assets"), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            return {"detail": "Not found"}
        dist_root = _DIST_DIR.resolve()
        candidate = (_DIST_DIR / full_path).resolve()
        try:
            candidate.relative_to(dist_root)
        except ValueError:
            return FileResponse(_DIST_DIR / "index.html")
        if candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_DIST_DIR / "index.html")
