"""End-to-end UI smoke test: render the Streamlit app, run the bundled sample, check results render.

Runs headless via ``streamlit.testing`` (no browser). Forces the LLM to the
no-key path so the test never calls the network or needs a secret.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

# Allow running from a clean `pip install -r requirements.txt` env (no editable install).
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402


@pytest.fixture()
def no_llm_key(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    from app.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_app_runs_bundled_sample_end_to_end(no_llm_key):
    at = AppTest.from_file("../streamlit_app.py", default_timeout=300)
    at.run()
    assert not at.exception, at.exception
    assert any(m.label == "Resolution" and m.value == "640×480" for m in at.metric)

    at.button[0].click().run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]
    labels = {m.label: m.value for m in at.metric}
    assert int(labels["Frames analysed"]) == 300
    assert float(labels["Detection F1 vs GT"]) > 0.6
    # LLM without a key must degrade to the labelled template, never pretend to be an LLM.
    assert any("template" in w.value for w in at.warning)
    assert os.environ.get("GROQ_API_KEY", "") == ""
