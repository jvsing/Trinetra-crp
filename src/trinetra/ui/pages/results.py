"""Results page: one saved analysis, rendered from its real pipeline output.

Layout: a summary row of metric tiles, then tabs; inside every tab each figure, table or group of numbers sits in
its own titled panel (components.panel), two panels per row where they belong together.
"""

from __future__ import annotations

from html import escape
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import streamlit as st
from trinetra.pipeline.reporting import ATTRIBUTION, DISCLAIMER, limitations

from trinetra.ui import components as ui
from trinetra.ui import result_video
from trinetra.ui import state as S
from trinetra.ui.present import (
    STATUS_LABELS,
    Metric,
    export_filename,
    fmt_number,
    fmt_seconds,
    fmt_timestamp,
    interpretation_source,
    motility_measured,
    notable_stages,
    short_id,
    stage_rows,
    summary_metrics,
)

BROWSER_PLAYABLE = {".mp4", ".mov", ".webm"}
WORKSPACE, REPORTS = ui.PAGES["workspace"][0], ui.PAGES["reports"][0]


@st.cache_data(show_spinner=False, max_entries=64)
def read_frame(path: str, source_index: int, _mtime: float) -> np.ndarray | None:
    cap = cv2.VideoCapture(path)
    try:
        cap.set(cv2.CAP_PROP_POS_FRAMES, source_index)
        ok, frame = cap.read()
    finally:
        cap.release()
    return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB) if ok else None


@st.cache_data(show_spinner="Rendering the result video…", max_entries=8)
def result_mp4(analysis_id: str, path: str, _mtime: float, _result: dict, _detections) -> bytes | None:
    return result_video.render(path, _result, _detections)


@st.cache_resource(max_entries=S.HISTORY_LIMIT)
def detections_by_frame(analysis_id: str, _detections) -> dict[int, list]:
    grouped: dict[int, list] = {}
    for d in _detections:
        grouped.setdefault(d.frame_index, []).append(d)
    return grouped


def stage_table(r: dict) -> None:
    """Every pipeline step, with no internal scrolling (35 px rows + header)."""
    rows = stage_rows(r.get("stages") or [])
    st.dataframe(pd.DataFrame(rows), hide_index=True, height=36 * (len(rows) + 1) + 2)


def figure(figures: dict, prefix: str) -> tuple[str, bytes] | None:
    return next(((name, png) for name, png in figures.items() if name.startswith(prefix)), None)


def show_figure(figures: dict, prefix: str, alt: str) -> bool:
    """The figure fills its panel; the panel's title names it, so there is no caption."""
    found = figure(figures, prefix)
    if found:
        st.image(found[1], width="stretch")
    else:
        ui.callout("neutral", f"{alt} unavailable", "The pipeline did not produce this figure for this analysis.")
    return bool(found)


def actions(entry: S.HistoryEntry) -> None:
    r, out = entry.result, entry.output
    with st.container(horizontal=True, gap="small", horizontal_alignment="right"):
        ui.page_action(WORKSPACE, "New analysis", key="new_analysis", primary=False, icon_name=":material/add:", icon_right=False)
        if r.get("report"):
            with st.popover("Export report", icon=":material/download:"):
                st.caption("The 14-section report produced by this analysis.")
                for label, data, ext, mime in (("PDF report", out.report_pdf, "pdf", "application/pdf"),
                                               ("JSON report", out.report_json, "json", "application/json"),
                                               ("CSV report", out.report_csv, "csv", "text/csv")):
                    st.download_button(label, data, export_filename(entry.video_name, entry.analysis_id, ext), mime,
                                       key=f"dl_{ext}", on_click="ignore", icon=":material/description:", width="stretch")
        else:
            st.caption("No report: the analysis stopped before report generation.")


def pair():
    return st.columns(2, gap="medium")


# ------------------------------------------------------------------ tabs

def tab_overview(entry: S.HistoryEntry) -> None:
    r, figs = entry.result, entry.output.figures
    path = Path(entry.video_path)
    left, right = pair()
    with left, ui.panel("ov_video", "Source video", "The original recording, without overlays."):
        if not path.exists():
            ui.callout("warning", "Source video no longer available",
                       "The file was removed from the server's temporary storage, so playback and the frame viewer are off.")
        elif path.suffix.lower() in BROWSER_PLAYABLE:
            st.video(str(path))
        else:
            ui.callout("neutral", "No browser preview for this format",
                       f"Browsers can't play {path.suffix.upper().lstrip('.')} files. Use the frame viewer below.")
    with right, ui.panel("ov_result", "Result video", "The same window with this analysis's detections (yellow) and swim "
                         "paths: green progressive, orange non-progressive, red immotile."):
        clip = result_mp4(entry.analysis_id, str(path), path.stat().st_mtime, r, entry.output.detections) if path.exists() else None
        if clip:
            st.video(clip, format="video/mp4", muted=True)
        else:
            ui.callout("neutral", "Result video unavailable",
                       "The source video is no longer on the server, so the result can't be replayed. The still below is kept.")
        with st.expander("Still frame" + (" with expert boxes (blue)" if entry.result.get("evaluation", {}).get("detection") else "")):
            show_figure(figs, "Detection overlay", "Detection overlay")

    frames = r.get("frames") or {}
    sources = frames.get("source_indices") or []
    if sources and path.exists():
        with ui.panel("ov_frames", "Frame viewer", "Step through the sampled frames; the right image redraws this "
                      "analysis's detections on the decoded frame."):
            n = st.slider("Sampled frame", 1, len(sources), 1, key=f"frame_{entry.analysis_id}")
            grouped = detections_by_frame(entry.analysis_id, entry.output.detections)
            dets = grouped.get(n - 1, [])
            image = read_frame(str(path), int(sources[n - 1]), path.stat().st_mtime)
            if image is None:
                ui.callout("warning", "Frame could not be decoded",
                           f"Source frame {sources[n - 1]} could not be read from the video.")
            else:
                overlay = image.copy()
                for d in dets:
                    cv2.rectangle(overlay, (d.x, d.y), (d.x + d.w, d.y + d.h), (250, 204, 21), 1)
                a, b = pair()
                ts = frames.get("start_s", 0) + (n - 1) / frames["sampling_fps"] if frames.get("sampling_fps") else None
                when = f" (≈ {ts:.1f} s)" if ts is not None else ""
                a.image(image, caption=f"Source frame {sources[n - 1]:,}{when}", width="stretch")
                b.image(overlay, caption=f"{len(dets)} detections (yellow boxes)", width="stretch")

    chart, notes = st.columns([3, 2], gap="medium")
    with chart, ui.panel("ov_count", "Detections over time", "Heads found in each sampled frame."):
        show_figure(figs, "Detections per frame", "Detections-per-frame chart")
    with notes, ui.panel("ov_numbers", "Detection numbers", "Frame-level detections are not unique cells."):
        det = r.get("detection") or {}
        if det:
            ui.meta_list([("Total detections", f"{det['total']:,}"), ("Per frame (min)", str(det["min_per_frame"])),
                          ("Per frame (mean)", str(det["mean_per_frame"])), ("Per frame (max)", str(det["max_per_frame"]))])
        agg = r.get("aggregation") or {}
        not_measured = [f"{k.capitalize()}: {v['status']}" for k, v in agg.items() if isinstance(v, dict) and "status" in v]
        if not_measured:
            ui.callout("neutral", "Not measured by this prototype", items=not_measured)


def tab_motility(entry: S.HistoryEntry) -> None:
    r, figs = entry.result, entry.output.figures
    trk, mot = r.get("tracking") or {}, r.get("motility") or {}
    if not trk:
        ui.callout("warning", "Tracking did not run", "An earlier step stopped the analysis.")
        return
    tracks_line = (f"{trk['total_tracks']:,} tracks formed; {trk['valid_tracks']:,} reached at least "
                   f"{trk['min_track_length']} frames and were classified.")
    if not motility_measured(r):
        ui.callout("warning", "No tracks to classify",
                   f"{tracks_line} No track reached {trk['min_track_length']} frames, so motility percentages and velocities "
                   "are unavailable. Lower the minimum track length or raise the maximum link distance under Advanced settings.")
        return
    left, right = pair()
    with left, ui.panel("mo_paths", "Trajectories", tracks_line):
        show_figure(figs, "Trajectories", "Trajectory plot")
    with right, ui.panel("mo_dist", "Motility distribution", "Share of classified tracks in each class."):
        show_figure(figs, "Motility distribution", "Motility chart")

    left, right = pair()
    c = mot["config"]
    with left, ui.panel("mo_classes", "Classes", "Tracks per motility class."):
        st.dataframe(pd.DataFrame({
            "Motility class": ["Progressive", "Non-progressive", "Immotile"],
            "Tracks": [mot["progressive"], mot["non_progressive"], mot["immotile"]],
            "Share of tracks (%)": [mot["progressive_percent"], mot["non_progressive_percent"], mot["immotile_percent"]],
        }), hide_index=True, width="stretch")
        ui.callout("info", "How tracks are classified", items=[
            f"Immotile: VSL below {c['immotile_max_vsl']} px/s and VCL below {c['immotile_max_vcl']} px/s.",
            f"Progressive: VSL at least {c['progressive_min_vsl']} px/s and straightness at least "
            f"{c['progressive_min_straightness']}.",
            "Everything else is non-progressive. Thresholds are heuristic and velocities are uncalibrated.",
        ])
    with right, ui.panel("mo_speed", "Velocity", "Curvilinear velocity (VCL) of every classified track."):
        show_figure(figs, "Curvilinear velocity", "VCL histogram")
        ui.meta_list([("Mean VCL", f"{mot['mean_vcl_px_s']:.1f} px/s"), ("Mean VSL", f"{mot['mean_vsl_px_s']:.1f} px/s"),
                      ("Mean straightness", f"{mot['mean_straightness']:.3f}"),
                      ("Mean track length", f"{trk['mean_track_length']} frames")])
    with st.expander(f"All classified tracks ({len(r.get('tracks') or [])})"):
        st.dataframe(pd.DataFrame(r.get("tracks") or []), hide_index=True)


def tab_morphology(entry: S.HistoryEntry) -> None:
    r, figs = entry.result, entry.output.figures
    mor = r.get("morphology")
    stage = next((s for s in r.get("stages") or [] if s["name"] == "morphology"), {})
    if mor is None:
        if stage.get("status") == "skipped" and stage.get("message") == "Disabled in configuration.":
            ui.callout("neutral", "Morphology analysis was turned off",
                       "Turn it on under Advanced settings in the workspace to include it in a new analysis.")
        else:
            ui.callout("warning", "Morphology did not run", stage.get("message") or "An earlier step stopped the analysis.")
        return
    if not mor.get("total"):
        ui.callout("warning", "No heads to characterise", "No classified track was available, so morphology is unavailable.")
        return
    ui.callout("warning", "Image-derived geometry, not a clinical morphology assessment",
               "Categories describe ~10–60 px² head blobs. They are not a WHO or Kruger assessment.")
    left, right = st.columns([2, 3], gap="medium")
    with left, ui.panel("mf_chart", "Head categories", "Share of analysed heads in each shape category."):
        show_figure(figs, "Morphology categories", "Morphology chart")
    with right, ui.panel("mf_table", "Breakdown", f"{mor['total']:,} heads, one per classified track."):
        st.dataframe(pd.DataFrame([{"Category": c.replace("_", " "), "Heads": mor["counts"][c], "Share (%)": mor["percent"][c]}
                                   for c in mor["counts"]]), hide_index=True, width="stretch")
        ui.meta_list([("Mean area", f"{mor['mean_area']:.1f} px²"), ("Mean aspect ratio", f"{mor['mean_aspect_ratio']:.2f}"),
                      ("Mean circularity", f"{mor['mean_circularity']:.2f}"), ("Mean solidity", f"{mor['mean_solidity']:.2f}")])
    with st.expander(f"Per-head measurements ({len(mor['objects'])})"):
        st.dataframe(pd.DataFrame([{"Track": o["track_id"], "Category": o["category"], **o["features"]}
                                   for o in mor["objects"]]), hide_index=True)


def tab_evaluation(entry: S.HistoryEntry) -> None:
    r, figs = entry.result, entry.output.figures
    ev = r.get("evaluation") or {}
    d = ev.get("detection")
    if not d:
        ui.callout("neutral", "Accuracy not measured",
                   f"{ev.get('reason') or 'Ground-truth annotations were not supplied for this video.'} "
                   "No precision, recall or F1 values are shown without them.")
        return
    with ui.panel("ev_scores", "Detection accuracy", ev.get("source"), aside=ui.badge("completed", "Measured")):
        ui.metric_grid([
            _m("Precision", d["precision"]), _m("Recall", d["recall"]), _m("F1", d["f1"]),
            _m("Mean IoU (matched)", d["mean_iou_matched"]), _m("Average precision", d["average_precision"]),
        ], columns=5, name="evaluation")
        st.caption(f"{d['frames_evaluated']} frames, IoU ≥ {d['iou_threshold']}, greedy one-to-one matching. "
                   f"TP {d['tp']:,}, FP {d['fp']:,}, FN {d['fn']:,}. Per-frame count MAE {fmt_number(d['count_mae'])}, "
                   f"RMSE {fmt_number(d['count_rmse'])}. Specificity and accuracy are not defined for object detection.")
        st.caption("Detector parameters were tuned on frames 0–699 of this clip; held-out frames 700–1399 alone give "
                   "F1 0.712, precision 0.679, recall 0.749 (scripts/tune_heuristic.py).")
    left, right = pair()
    with left, ui.panel("ev_pr", "Precision–recall curve", "Detector confidence swept against the expert boxes."):
        show_figure(figs, "Precision–recall curve", "Precision–recall curve")
    mc = ev.get("motility_comparison")
    if mc:
        with right, ui.panel("ev_motility", "Motility against annotated tracks",
                             f"Same thresholds on the expert tracks; mean absolute difference {mc['mae_pp']} percentage points."):
            st.dataframe(pd.DataFrame({
                "Class": ["Progressive (%)", "Non-progressive (%)", "Immotile (%)"],
                "Expert tracks": [mc["gt"]["progressive_percent"], mc["gt"]["non_progressive_percent"],
                                  mc["gt"]["immotile_percent"]],
                "Pipeline": [mc["pipeline"]["progressive_percent"], mc["pipeline"]["non_progressive_percent"],
                             mc["pipeline"]["immotile_percent"]],
                "Abs. difference (pp)": list(mc["abs_diff_pp"].values()),
            }), hide_index=True, width="stretch")


def _m(label: str, value) -> Metric:
    return Metric(label, fmt_number(value, 3), f"{label} of the detector against expert boxes.", value is not None)


def tab_interpretation(entry: S.HistoryEntry) -> None:
    interp = entry.result.get("interpretation") or {}
    tone, sentence = interpretation_source(interp)
    with ui.panel("in_text", "Plain-language summary",
                  "An interpretation of the measurements above, not a diagnosis or an established finding."):
        ui.callout(tone, "Source of this text", sentence)
        if interp.get("source") in ("groq", "fallback") and interp.get("text"):
            with st.container(key="tn_interpretation"):
                st.markdown(interp["text"])


def tab_technical(entry: S.HistoryEntry) -> None:
    r, out = entry.result, entry.output
    with ui.panel("te_steps", "Pipeline steps", "Status, duration and message of each of the 11 steps."):
        stage_table(r)
    left, right = pair()
    with left, ui.panel("te_video", "Video and sampled window"):
        v = r.get("video") or {}
        if v.get("width"):
            ui.meta_list([("File", v["filename"]), ("Resolution", f"{v['width']} × {v['height']} px"),
                          ("Frame rate", f"{v['fps']:g} frames/s" + (" (assumed)" if v.get("fps_assumed") else "")),
                          ("Duration", fmt_seconds(v["duration_s"])), ("Codec", str(v["codec"]))])
        frames = r.get("frames") or {}
        if frames:
            ui.meta_list([("Frames", f"{frames['sampled']:,}"), ("Rate", f"{frames['sampling_fps']:g} frames/s"),
                          ("Starts at", f"{frames['start_s']:g} s"), ("Covers", f"{frames['window_s']:g} s")])
    with right, ui.panel("te_detector", "Detector and preprocessing"):
        det = r.get("detection") or {}
        if det:
            st.caption(det["method"])
            ui.meta_list([(k.replace("_", " ").capitalize(), str(v)) for k, v in det["params"].items()])
        pre = r.get("preprocessing") or {}
        if pre:
            st.caption("Preprocessing: " + " → ".join(pre.get("detector_ops", [])))
    with ui.panel("te_config", "Configuration and raw data"):
        with st.expander("Configuration used (JSON)"):
            st.json(r.get("config") or {}, expanded=False)
        if out.detections:
            det_df = pd.DataFrame([{k: v for k, v in d.to_dict().items() if k != "features"} for d in out.detections])
            st.download_button("Download detections (CSV)", det_df.to_csv(index=False),
                               export_filename(entry.video_name, entry.analysis_id, "detections.csv"), "text/csv",
                               key="dl_detections", on_click="ignore", icon=":material/table:")


# ------------------------------------------------------------------ page

history = S.history()
requested = st.query_params.get("analysis")
entry = S.find_entry(history, requested) if requested else (history[0] if history else None)

if entry is None:
    ui.page_header("Analysis results", "Measurements, figures and the report for one analysis.")
    if requested:
        ui.empty_state("This analysis isn't available",
                       f"No saved analysis {short_id(requested)} was found. The latest {S.HISTORY_LIMIT} analyses are "
                       "listed under Reports.", tone="error")
    else:
        ui.empty_state("No analysis yet", "Run an analysis from the workspace and its results will appear here.")
    with st.container(horizontal=True, horizontal_alignment="center", gap="small", key="tn_empty_action"):
        ui.page_action(WORKSPACE, "Start an analysis", key="start", icon_name=":material/arrow_forward:")
        if history:
            ui.page_action(REPORTS, "Open reports", key="open_reports", primary=False)
    st.stop()

if not requested:
    st.query_params["analysis"] = entry.analysis_id  # make the URL point at what is shown

r = entry.result
status = r["status"]
frames = r.get("frames") or {}
meta = [ui.badge(status), f"Analysis <code>{short_id(entry.analysis_id)}</code>", escape(fmt_timestamp(r.get("created_at")))]
if frames:
    meta.append(escape(f"{frames['sampled']:,} frames at {frames['sampling_fps']:g} frames/s from {frames['start_s']:g} s"))
head, act = st.columns([3, 2], vertical_alignment="bottom")
with head:
    ui.page_header("Analysis results", entry.video_name, meta=meta)
with act:
    actions(entry)

if status == "failed":
    err = r.get("error") or {}
    stage = next((s["title"] for s in r.get("stages") or [] if s["name"] == err.get("stage")), err.get("stage"))
    ui.callout("error", f"The analysis stopped at “{stage}”",
               f"{err.get('message') or 'No error message was recorded.'} Your input and settings are still selected "
               "in the workspace, so you can adjust them and run again.")
    with ui.panel("failed_steps", "Pipeline steps"):
        stage_table(r)
    st.stop()

notes = notable_stages(r)
if notes:
    ui.callout("warning", STATUS_LABELS["warning"] if status == "warning" else "Some steps were skipped",
               items=[f"{s['title']}: {s['message']}" for s in notes])

st.html('<p class="tn-section-label">Summary</p>')
ui.metric_grid(summary_metrics(r), columns=4)

st.html('<p class="tn-section-label">Details</p>')
tabs = st.tabs(["Overview", "Tracking and motility", "Morphology", "Evaluation", "Interpretation", "Technical details"])
with tabs[0]:
    tab_overview(entry)
with tabs[1]:
    tab_motility(entry)
with tabs[2]:
    tab_morphology(entry)
with tabs[3]:
    tab_evaluation(entry)
with tabs[4]:
    tab_interpretation(entry)
with tabs[5]:
    tab_technical(entry)

with st.expander("Limitations and research disclaimer", icon=":material/info:"):
    st.markdown("\n".join(f"- {t}" for t in limitations((r.get("detection") or {}).get("detector"))))
    st.markdown(f"**{DISCLAIMER}**")
    st.caption(ATTRIBUTION)
