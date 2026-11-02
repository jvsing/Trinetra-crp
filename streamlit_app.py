"""Trinetra — Streamlit entry point: shared setup, application shell and routing.

Run locally:   streamlit run streamlit_app.py
Pages:         /          src/trinetra/ui/pages/workspace.py  choose a video, configure, analyse
               /results   src/trinetra/ui/pages/results.py    one analysis (?analysis=<id>)
               /reports   src/trinetra/ui/pages/reports.py    this session's analyses and report exports
Secrets:       GROQ_API_KEY (and optionally GROQ_MODEL) via environment, `.env`,
               or Streamlit Secrets — never hard-coded or displayed.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import streamlit as st

# Streamlit Cloud runs this file without pip-installing the project, so make `src/` importable.
SRC = str(Path(__file__).resolve().parent / "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

ICON = Path(__file__).resolve().parent / "static" / "trinetra_icon.png"  # the microscope mark (scripts/build_landing_assets.py)
st.set_page_config(page_title="Trinetra", page_icon=str(ICON) if ICON.is_file() else "🔬", layout="wide")


def _bridge_secrets() -> None:
    """Expose Streamlit Secrets as env vars for the settings loader. Values are never displayed."""
    try:
        for key in ("GROQ_API_KEY", "GROQ_MODEL"):
            if key in st.secrets and not os.environ.get(key):
                os.environ[key] = str(st.secrets[key])
    except Exception:  # noqa: BLE001 — no secrets file configured is fine
        pass


_bridge_secrets()

from trinetra.ui import state  # noqa: E402
from trinetra.ui.components import PAGES, app_header, inject_theme  # noqa: E402

pages = {
    "workspace": st.Page(PAGES["workspace"][0], title="Video analysis · Trinetra", default=True),
    "results": st.Page(PAGES["results"][0], title="Analysis results · Trinetra", url_path="results"),
    "reports": st.Page(PAGES["reports"][0], title="Reports · Trinetra", url_path="reports"),
}
current = st.navigation(list(pages.values()), position="hidden")

inject_theme()
latest = state.history()[0].analysis_id if state.history() else None
app_header(next(name for name, page in pages.items() if page.url_path == current.url_path),
           results_query={"analysis": latest} if latest else None,
           busy=bool(st.session_state.get("run_requested")))  # set by the Analyse button, consumed by the page
current.run()
