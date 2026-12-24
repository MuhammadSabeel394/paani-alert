from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import admin, analytics, assistant, auth, incidents, tankers
from app.core.config import get_settings
from app.db import database
from app.db.seed import seed_database
from app.services.gemini_service import get_gemini_health

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.upload_path.mkdir(parents=True, exist_ok=True)
    database.init_db()
    db = database.SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="PAANI ALERT API",
    description=(
        "AI-powered civic water reporting, interactive Karachi incident mapping, "
        "and water tanker queue management powered by Google Gemini."
    ),
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.exception_handler(Exception)
async def global_exception_handler(_request: Request, exc: Exception):
    # Avoid leaking internal stack traces to clients
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected server error occurred. Please try again."},
    )


# Uploaded incident photographs (sanitized & EXIF-stripped)
settings.upload_path.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(settings.upload_path)), name="uploads")

# API Routers
app.include_router(auth.router)
app.include_router(incidents.router)
app.include_router(tankers.router)
app.include_router(assistant.router)
app.include_router(admin.router)
app.include_router(analytics.router)


@app.get("/api/health", tags=["System"])
def health_check(probe: bool = False):
    gemini_info = get_gemini_health(force_probe=probe)
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "database_dialect": database.engine.dialect.name,
        "postgis_enabled": database.POSTGIS_AVAILABLE,
        **gemini_info,
        "demo_seeding_enabled": settings.SEED_DEMO_DATA,
    }


# Serve built React frontend in production/single-server mode if present
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if (FRONTEND_DIST / "index.html").exists() and (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/") or full_path.startswith("uploads/"):
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.exists() and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
