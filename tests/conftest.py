"""Shared pytest fixtures for the SemenVision AI backend.

Settings are overridden via env to a session-scoped temp directory so
tests never touch the developer's real ``data/`` or ``.env``.
"""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient


# Ensure any test run sees a clean, isolated config *before* the
# application modules import their settings cache.
os.environ["GROQ_API_KEY"] = ""  # never call the real LLM from tests
os.environ.setdefault("RUN_PIPELINE_ON_CREATE", "true")


@pytest.fixture(scope="session")
def app(tmp_path_factory):
    """Build the FastAPI app once per test session against a temp data dir."""
    data_root = tmp_path_factory.mktemp("svdata")
    (data_root / "cache").mkdir()
    (data_root / "uploads").mkdir()
    (data_root / "frames").mkdir()

    os.environ["DATA_DIR"] = str(data_root)
    os.environ["DB_PATH"] = str(data_root / "cache" / "semenvision.db")
    os.environ["UPLOADS_DIR"] = str(data_root / "uploads")
    os.environ["FRAMES_DIR"] = str(data_root / "frames")

    from trinetra.config import get_settings

    get_settings.cache_clear()

    from trinetra.api.persistence import reset_engine

    reset_engine()

    from trinetra.api.main import create_app

    return create_app()


@pytest.fixture()
def client(app) -> Iterator[TestClient]:
    """Per-test FastAPI test client (triggers lifespan → create_all)."""
    with TestClient(app) as c:
        yield c
