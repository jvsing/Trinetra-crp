"""End-to-end UI tests: render the three-page Streamlit app headless, run the bundled sample, check every page.

Runs via ``streamlit.testing`` (no browser). Forces the LLM to the no-key path so the tests never call the
network or need a secret. Uploads can't be driven by AppTest; their validation is unit-tested in test_ui_logic.py.
"""

from __future__ import annotations

import os

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = "../streamlit_app.py"
WORKSPACE = "src/trinetra/ui/pages/workspace.py"
RESULTS = "src/trinetra/ui/pages/results.py"
REPORTS = "src/trinetra/ui/pages/reports.py"


@pytest.fixture()
def no_llm_key(monkeypatch, tmp_path):
    monkeypatch.setenv("GROQ_API_KEY", "")
    from trinetra.ui import state

    monkeypatch.setattr(state, "HISTORY_DIR", tmp_path / "history")  # start empty; never touch the real saved history
    from trinetra.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def html_text(at: AppTest) -> str:
    """All st.html bodies on the page (headings, callouts, empty states, badges)."""
    return "\n".join(el.proto.body for el in at.get("html"))


def fresh_app() -> AppTest:
    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    assert not at.exception, at.exception
    return at


def run_sample(at: AppTest) -> AppTest:
    at.button(key="analyse").click().run()
    assert not at.exception, at.exception
    return at


def test_pages_show_empty_states_before_any_analysis(no_llm_key):
    at = fresh_app()
    assert "Video analysis" in html_text(at)
    assert "640 × 480 px" in html_text(at)  # bundled sample metadata
    assert not at.button(key="analyse").disabled

    at.switch_page(RESULTS).run()
    assert not at.exception, at.exception
    assert "No analysis yet" in html_text(at)

    at.switch_page(REPORTS).run()
    assert not at.exception, at.exception
    assert "No reports yet" in html_text(at)


def test_unknown_analysis_id_shows_recoverable_error(no_llm_key):
    at = fresh_app()
    at.query_params["analysis"] = "00000000-dead-beef-0000-000000000000"
    at.switch_page(RESULTS).run()
    assert not at.exception, at.exception
    body = html_text(at)
    assert "This analysis isn&#x27;t available" in body or "This analysis isn't available" in body
    assert "00000000" in body


def test_workspace_runs_sample_and_every_page_renders_real_results(no_llm_key):
    at = run_sample(fresh_app())
    assert not at.error, [e.value for e in at.error]
    from trinetra.ui import state

    history = state.load_history()  # saved to disk (the fixture's empty folder), so it survives reloads
    assert len(history) == 1
    entry = history[0]
    assert entry.result["status"] in ("completed", "warning")
    assert entry.output.report_pdf.startswith(b"%PDF") and entry.output.report_json and entry.output.report_csv
    assert "View results" in str([el.proto for el in at.get("page_link")])

    at.switch_page(RESULTS).run()
    assert not at.exception, at.exception
    metrics = {m.label: m.value for m in at.metric}
    assert int(metrics["Frames analysed"]) == 300
    assert float(metrics["Detection F1"]) > 0.6
    assert metrics["Motile"].endswith("%")
    shown = at.query_params["analysis"]  # a list in Streamlit 1.64, a plain string in newer releases
    assert (shown[0] if isinstance(shown, list) else shown) == entry.analysis_id
    body = html_text(at)
    # LLM without a key must degrade to the labelled template, never pretend to be an LLM.
    assert "template" in body and "Research prototype, not clinically validated." in body
    labels = [d.label for d in at.get("download_button")]
    assert {"PDF report", "JSON report", "CSV report", "Download detections (CSV)"} <= set(labels)
    assert os.environ.get("GROQ_API_KEY", "") == ""

    at.switch_page(REPORTS).run()
    assert not at.exception, at.exception
    assert "visem_tracking_11_first30s.mp4" in html_text(at)
    assert at.button(key=f"preview_rep_{entry.analysis_id[:8]}") is not None


def test_settings_persist_across_pages_and_reset(no_llm_key):
    at = fresh_app()
    at.slider(key="cfg_max_frames").set_value(320).run()
    assert "1 setting changed" in str([c.value for c in at.caption])

    at.switch_page(REPORTS).run()
    at.switch_page(WORKSPACE).run()
    assert not at.exception, at.exception
    assert at.slider(key="cfg_max_frames").value == 320

    at.button(key="reset_settings").click().run()
    assert at.slider(key="cfg_max_frames").value == 300
    assert "All settings are at their defaults." in str([c.value for c in at.caption])


def test_start_time_beyond_the_video_blocks_analysis(no_llm_key):
    at = fresh_app()
    at.number_input(key="cfg_start_s").set_value(45.0).run()
    assert at.button(key="analyse").disabled
    assert "beyond the end of the video" in html_text(at)


def test_disabled_morphology_is_explained_not_hidden(no_llm_key):
    at = fresh_app()
    at.toggle(key="cfg_morphology").set_value(False).run()
    at.slider(key="cfg_max_frames").set_value(100).run()
    run_sample(at)
    at.switch_page(RESULTS).run()
    assert not at.exception, at.exception
    assert "Morphology analysis was turned off" in html_text(at)


def test_switching_source_never_analyses_a_missing_upload(no_llm_key):
    at = fresh_app()
    at.radio(key="input_source").set_value("upload").run()
    assert not at.exception, at.exception
    assert at.button(key="analyse").disabled
    assert "Upload a supported video" in html_text(at)
    at.radio(key="input_source").set_value("sample").run()
    assert not at.button(key="analyse").disabled
