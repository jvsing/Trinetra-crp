"""Reports page: this session's analyses, a preview of each 14-section report, and its exports."""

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
    r = entry.result
    key = f"rep_{short_id(entry.analysis_id)}"
    has_report = bool(r.get("report"))
    if has_report:
        output_note = "14-section report · PDF, JSON, CSV"
    else:
        err = (r.get("error") or {}).get("stage")
        stage = next((s["title"] for s in r.get("stages") or [] if s["name"] == err), err or "an earlier step")
        output_note = f"No report: the analysis stopped at {stage}"
    with st.container(border=True, key=f"tn_{key}"):
        info, buttons = st.columns([3, 2], vertical_alignment="center")
        info.html(f'<div class="tn-report-title"><strong>{escape(entry.video_name)}</strong>{ui.badge(r["status"])}</div>'
                  f'<div class="tn-report-meta">Analysis <code>{short_id(entry.analysis_id)}</code> · '
                  f'{escape(fmt_timestamp(r.get("created_at")))} · {escape(output_note)}</div>')
        with buttons:
            with st.container(horizontal=True, horizontal_alignment="right", gap="small"):
                ui.page_action(RESULTS, "Open results", key=f"open_{key}", primary=False,
                               query={"analysis": entry.analysis_id})
                if has_report:
                    if st.button("Preview", key=f"preview_{key}", icon=":material/visibility:"):
                        preview(entry)
                    export_menu(entry, key)


history = S.history()
ui.page_header("Reports", "Every analysis from this browser session, with its 14-section report ready to preview or "
               "export as PDF, JSON or CSV.", disclaimer=False)

if not history:
    ui.empty_state("No reports yet",
                   "Reports are created when an analysis finishes. Run one from the workspace and it will be listed here.")
    with st.container(horizontal=True, horizontal_alignment="center", key="tn_empty_action"):
        ui.page_action(WORKSPACE, "Start an analysis", key="start", icon_name=":material/arrow_forward:")
    st.stop()

with st.container(horizontal=True, vertical_alignment="center", gap="small"):
    st.caption(f"{len(history)} of up to {S.HISTORY_LIMIT} analyses kept for this session, newest first. "
               "Reloading or closing the tab clears them, so export anything you need to keep.")
    ui.page_action(WORKSPACE, "New analysis", key="new", icon_name=":material/add:", icon_right=False)

for item in history:
    report_row(item)
