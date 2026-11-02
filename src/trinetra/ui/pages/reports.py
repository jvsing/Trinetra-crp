"""Reports page: every saved analysis, a preview of each 14-section report, and its exports."""

from __future__ import annotations

from html import escape

import pandas as pd
import streamlit as st

from trinetra.ui import components as ui
from trinetra.ui import state as S
from trinetra.ui.present import export_filename, fmt_timestamp, short_id

WORKSPACE, RESULTS = ui.PAGES["workspace"][0], ui.PAGES["results"][0]
EXPORTS = (("PDF", "pdf", "application/pdf"), ("JSON", "json", "application/json"), ("CSV", "csv", "text/csv"))


@st.dialog("Report preview", width="large")
def preview(entry: S.HistoryEntry) -> None:
    rep = entry.result["report"]
    st.caption(f"{entry.video_name} · analysis {short_id(entry.analysis_id)} · {rep['analysis_type']} · "
               f"{rep['validation_status']}")
    for i, section in enumerate(rep["sections"]):
        with st.expander(section["title"], expanded=i == 0):
            st.dataframe(pd.DataFrame(section["rows"]).rename(columns=str.capitalize).astype(str), hide_index=True,
                         width="stretch")


def export_menu(entry: S.HistoryEntry, key: str) -> None:
    out = entry.output
    data = {"pdf": out.report_pdf, "json": out.report_json, "csv": out.report_csv}
    with st.popover("Export", icon=":material/download:"):
        for label, ext, mime in EXPORTS:
            st.download_button(f"{label} report", data[ext], export_filename(entry.video_name, entry.analysis_id, ext), mime,
                               key=f"{key}_{ext}", on_click="ignore", icon=":material/description:", width="stretch")


def report_row(entry: S.HistoryEntry) -> None:
    """One analysis as a bordered row of four cells: video, status, created, output and actions."""
    r = entry.result
    key = f"rep_{short_id(entry.analysis_id)}"
    has_report = bool(r.get("report"))
    if has_report:
        output_note = "14-section report · PDF, JSON, CSV"
    else:
        err = (r.get("error") or {}).get("stage")
        stage = next((s["title"] for s in r.get("stages") or [] if s["name"] == err), err or "an earlier step")
        output_note = f"No report: the analysis stopped at {stage}"
    with st.container(border=True, key=f"tn_panel_{key}"):
        video, status, created, rest = st.columns([2.3, 1.6, 1.6, 3.0], vertical_alignment="center", gap="small")
        video.html(f'<div class="tn-cell"><span class="tn-cell-label">Video</span><strong>{escape(entry.video_name)}</strong>'
                   f'Analysis <code>{short_id(entry.analysis_id)}</code></div>')
        status.html(f'<div class="tn-cell"><span class="tn-cell-label">Status</span>{ui.badge(r["status"])}</div>')
        created.html(f'<div class="tn-cell"><span class="tn-cell-label">Created</span>{escape(fmt_timestamp(r.get("created_at")))}'
                     f'<br>{escape(output_note)}</div>')
        with rest:
            with st.container(horizontal=True, horizontal_alignment="right", gap="small"):
                ui.page_action(RESULTS, "Open results", key=f"open_{key}", primary=False,
                               query={"analysis": entry.analysis_id})
                if has_report:
                    if st.button("Preview", key=f"preview_{key}", icon=":material/visibility:"):
                        preview(entry)
                    export_menu(entry, key)


history = S.history()
ui.page_header("Reports", "Every analysis you have run, with its name, date and 14-section report, ready to preview or "
               "export as PDF, JSON or CSV.", disclaimer=False)

if not history:
    ui.empty_state("No reports yet",
                   "Reports are created when an analysis finishes. Run one from the workspace and it will be listed here.")
    with st.container(horizontal=True, horizontal_alignment="center", key="tn_empty_action"):
        ui.page_action(WORKSPACE, "Start an analysis", key="start", icon_name=":material/arrow_forward:")
    st.stop()

with st.container(horizontal=True, vertical_alignment="center", gap="small"):
    st.caption(f"{len(history)} saved {'analysis' if len(history) == 1 else 'analyses'}, newest first. They stay here across "
               f"reloads and restarts (saved on this computer; the newest {S.HISTORY_LIMIT} are listed).")
    ui.page_action(WORKSPACE, "New analysis", key="new", icon_name=":material/add:", icon_right=False)

st.html('<div class="tn-table-head" aria-hidden="true"><span>Video</span><span>Status</span><span>Created · output</span>'
        '<span style="text-align:right">Actions</span></div>')
for item in history:
    report_row(item)
