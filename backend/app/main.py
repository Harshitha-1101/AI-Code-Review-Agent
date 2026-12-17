"""CodeMind FastAPI application entry point."""

import asyncio
from contextlib import asynccontextmanager
import logging
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from app.config import BASE_DIR, get_settings
from app.database import init_db
from app.routes import dashboard, feedback, memory, review, standards
from app.services.semgrep_service import run_semgrep_analysis

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    # Warm Semgrep host capability check in the background so first review isn't delayed
    asyncio.create_task(run_semgrep_analysis("x = 1\n", timeout_seconds=8.0))
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="CodeMind API",
        description="Self-learning AI code review agent powered by Groq and Hindsight persistent memory.",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def add_security_headers(request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    app.include_router(dashboard.router)
    app.include_router(review.router)
    app.include_router(feedback.router)
    app.include_router(memory.router)
    app.include_router(standards.router)

    # Serve built React production bundle when frontend/dist is present
    index_html = FRONTEND_DIST / "index.html"
    assets_dir = FRONTEND_DIST / "assets"
    if index_html.exists():
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/", include_in_schema=False)
        def serve_root():
            return FileResponse(str(index_html))

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            if full_path.startswith("api/") or full_path == "api":
                raise HTTPException(status_code=404, detail="API endpoint not found.")
            dist_root = FRONTEND_DIST.resolve()
            candidate = (dist_root / full_path).resolve()
            if candidate.is_file() and candidate.is_relative_to(dist_root):
                return FileResponse(str(candidate))
            return FileResponse(str(index_html))

    return app


app = create_app()
