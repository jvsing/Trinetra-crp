"""Application configuration loaded from environment / .env.

Centralised Pydantic-Settings object so every service can pull paths,
LLM keys, and tunable defaults from one place. Never expose raw secrets
to the frontend — only booleans like `llm_configured`.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


# Project root (folder that contains `src/`, `data/`, `samples/`, etc.): src/trinetra/config.py -> parents[2].
ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Runtime configuration for the SemenVision AI backend.

    All values are loaded from environment variables (or a local `.env`).
    The frontend never sees the secrets — only `llm_configured`.
    """

    # --- Paths -----------------------------------------------------------
    # Env names: DATA_DIR, DB_PATH, UPLOADS_DIR, FRAMES_DIR (see .env.example).
    data_dir: Path = Field(default=ROOT_DIR / "data")
    db_path: Path = Field(default=ROOT_DIR / "data" / "cache" / "semenvision.db")
    uploads_dir: Path = Field(default=ROOT_DIR / "data" / "uploads")
    frames_dir: Path = Field(default=ROOT_DIR / "data" / "frames")

    # --- LLM (Groq) ------------------------------------------------------
    # Empty by default; presence toggles the LLM feature on the backend.
    # The frontend never sees the key — only the boolean via /api/config.
    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    # llama-3.1-70b-versatile was retired by Groq; openai/gpt-oss-20b is a current
    # production model (console.groq.com/docs/models, checked 2026-09-19).
    groq_model: str = Field(default="openai/gpt-oss-20b", alias="GROQ_MODEL")
    groq_endpoint: str = Field(default="https://api.groq.com/openai/v1/chat/completions", alias="GROQ_ENDPOINT")

    # --- Defaults (overridable via the API) ------------------------------
    default_sampling_fps: int = Field(default=5, alias="DEFAULT_SAMPLING_FPS")
    default_max_frames: int = Field(default=500, alias="DEFAULT_MAX_FRAMES")

    # --- Pipeline -------------------------------------------------------
    # When True, POST /api/analysis runs the real pipeline as a background
    # task. Tests that need to observe the initial `queued` snapshot set
    # RUN_PIPELINE_ON_CREATE=false.
    run_pipeline_on_create: bool = Field(default=True, alias="RUN_PIPELINE_ON_CREATE")

    # --- CORS (local frontend) -------------------------------------------
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",  # Vite default
            "http://127.0.0.1:5173",
            "http://localhost:3000",
        ]
    )

    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Derived helpers -------------------------------------------------
    @property
    def llm_configured(self) -> bool:
        """True iff a non-empty Groq API key is present.

        Surfaced to the frontend as a boolean only — the key itself is
        never sent over the wire.
        """
        return bool(self.groq_api_key and self.groq_api_key.strip())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached settings accessor.

    LRU-cached so the .env file is read once per process.
    """
    return Settings()


def ensure_data_dirs() -> None:
    """Make sure the data/ subdirectories exist. Called at app startup."""
    s = get_settings()
    for path in (s.data_dir, s.uploads_dir, s.frames_dir, s.db_path.parent):
        path.mkdir(parents=True, exist_ok=True)
