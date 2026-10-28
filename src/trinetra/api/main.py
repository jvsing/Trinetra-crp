"""FastAPI application entrypoint.

Wires the spec §40 routers, SQLite persistence and the real background
analysis pipeline (``trinetra.pipeline.runner``). The Streamlit app
(``streamlit_app.py``) calls the same pipeline in-process.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from trinetra.config import ensure_data_dirs, get_settings

from .errors import ApiError, api_error_handler
from .persistence import init_db
from .routes.analysis import router as analysis_router
from .routes.reports import router as reports_router
from .routes.videos import router as videos_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Create data dirs + SQLite tables on boot."""
    ensure_data_dirs()
    init_db()
    yield


def create_app() -> FastAPI:
    """Application factory.

    Keeping construction in a function makes pytest fixture setup
    trivial (override dependencies, build a fresh app per test).
    """
    settings = get_settings()

    app = FastAPI(
        title="SemenVision AI",
        version="0.1.0",
        description=(
            "Research prototype — automated semen analysis and "
            "clinical-report generation. **Not clinically validated.**"
        ),
        lifespan=lifespan,
    )

    # CORS — open to the local frontend on common dev ports.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.add_exception_handler(ApiError, api_error_handler)

    # --- /health --------------------------------------------------------
    @app.get("/health", tags=["meta"])
    def health() -> dict[str, str]:
        """Liveness probe. Used by the frontend and by Phase 0 verification."""
        return {"status": "ok"}

    # --- / (root metadata) ---------------------------------------------
    @app.get("/", tags=["meta"])
    def root() -> dict[str, str | bool]:
        """Tiny metadata block. Mirrors the prototype-status banner."""
        return {
            "name": "SemenVision AI",
            "version": app.version,
            "status": "research_prototype",
            "validated": False,
            "llm_configured": settings.llm_configured,
        }

    # --- /api/config ----------------------------------------------------
    @app.get("/api/config", tags=["meta"])
    def public_config() -> dict[str, object]:
        """Public, *non-secret* view of configuration for the frontend.

        Note: the API key itself is never returned — only the boolean
        `llm_configured` flag.
        """
        return {
            "default_sampling_fps": settings.default_sampling_fps,
            "default_max_frames": settings.default_max_frames,
            "llm_configured": settings.llm_configured,
            "prototype_status": "research_prototype",
            "validation_status": "not_clinically_validated",
        }

    # Spec §40 routers.
    app.include_router(videos_router, prefix="/api")
    app.include_router(analysis_router, prefix="/api")
    app.include_router(reports_router, prefix="/api")

    return app


# Module-level instance so `uvicorn trinetra.api.main:app` works as documented.
app = create_app()
