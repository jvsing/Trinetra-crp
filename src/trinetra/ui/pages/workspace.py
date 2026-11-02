"""Workspace page: choose a microscopy video, review the settings, run the analysis pipeline."""

from __future__ import annotations

import html
import json
import uuid

import streamlit as st
from trinetra.config import get_settings
from trinetra.pipeline.detection import OnnxSpermDetector
from trinetra.pipeline.llm import ReportInterpreter
from trinetra.pipeline.runner import GroundTruth, run_analysis
from trinetra.pipeline.video import VideoValidationError, probe_video

from trinetra.ui import components as ui
from trinetra.ui import state as S
from trinetra.ui.present import fmt_bytes, fmt_seconds, fmt_timestamp, short_id

LOADER_HTML = ui.ASSETS_DIR / "loader.html"
# The loader's picture: the bundled sample with the app's own detections and tracks (scripts/build_landing_assets.py).
LOADER_CLIP_URL = "app/static/sample_clip.mp4"  # static/ is served because enableStaticServing is on
LOADER_TRACKS_URL = "app/static/demo_tracks.json"
SOURCE_LABELS = {S.SOURCE_SAMPLE: "Bundled test videos", S.SOURCE_UPLOAD: "Upload a video"}
ENGINE_LABELS = {S.ENGINE_YOLO: "Trained model (YOLO11s)", S.ENGINE_CLASSICAL: "Classical baseline (heuristic)"}

settings = get_settings()


@st.cache_resource
def load_ground_truth(sample: str) -> GroundTruth:
    s = S.SAMPLES[sample]
    return GroundTruth.load(s.gt, max_frame=s.gt_max_frame)


def render_sample(running: bool) -> dict | None:
    """Pick one of the bundled test videos, see it, and read plainly how much its accuracy can be trusted."""
    st.session_state.setdefault("sample_choice", S.DEFAULT_SAMPLE)
    st.segmented_control("Test video", list(S.SAMPLES), key="sample_choice", disabled=running, required=True,
                         format_func=lambda k: f"Video {k}" + (" · held out" if not S.SAMPLES[k].seen_in_training else ""))
    sample = S.SAMPLES[st.session_state["sample_choice"] or S.DEFAULT_SAMPLE]
    try:
        info = probe(str(sample.video), sample.video.name, sample.video.stat().st_mtime)
    except (VideoValidationError, OSError) as exc:
        ui.callout("error", f"{sample.title} can't be read", str(getattr(exc, "message", exc)))
        return None
    preview, facts = st.columns([1, 1], gap="medium")
    with preview:
        st.video(str(sample.video), muted=True)
    with facts:
        st.html(f'<div class="tn-file">{ui.icon("film")}<div><strong>{html.escape(sample.video.name)}</strong>'
                f"<span>{html.escape(sample.title)} · {html.escape(sample.annotation)}</span></div></div>")
        ui.meta_list(video_facts(info))
    if sample.seen_in_training:
        ui.callout("warning", "Seen in training", sample.note)
    else:
        ui.callout("success", "Held out from training", sample.note)
    return info


@st.cache_resource
def yolo_status() -> tuple[bool, str | None]:
    detector = OnnxSpermDetector()
    return detector.available, detector.unavailable_reason


@st.cache_data(show_spinner=False)
def probe(path: str, name: str, _mtime: float) -> dict:
    """Video metadata; raises VideoValidationError (not cached) for unreadable files."""
    return probe_video(path, name).to_dict()


def video_facts(info: dict) -> list[tuple[str, str]]:
    fps = f"{info['fps']:g} frames/s" + (" (assumed)" if info.get("fps_assumed") else "")
    return [("Resolution", f"{info['width']} × {info['height']} px"), ("Frame rate", fps),
            ("Duration", fmt_seconds(info["duration_s"])), ("Frames", f"{info['frame_count']:,}"),
            ("Codec", str(info["codec"])), ("File size", fmt_bytes(info["size_bytes"]))]


# ------------------------------------------------------------------ upload handling

def clear_upload() -> None:
    st.session_state["upload"] = None
    st.session_state["replacing_upload"] = False
    st.session_state["uploader_nonce"] = st.session_state.get("uploader_nonce", 0) + 1


def accept_upload(file) -> None:
    """Validate and store a newly selected file. Errors are kept in state so they stay visible."""
    if (st.session_state.get("upload") or {}).get("file_id") == file.file_id:
        return  # already processed this exact selection
    record = {"file_id": file.file_id, "name": file.name, "size": file.size}
    error = S.validate_upload(file.name, file.size)
    if not error:
        try:
            path = S.save_upload(file.name, file.getbuffer())
            record.update(path=str(path), info=probe(str(path), file.name, path.stat().st_mtime))
        except VideoValidationError as exc:
            error = f"{exc.message} (code: {exc.code})"
        except OSError as exc:
            error = f"The upload could not be saved on the server: {exc.strerror or exc}."
    if error:
        record["error"] = error
    st.session_state["upload"] = record
    st.session_state["replacing_upload"] = bool(error)
    st.rerun()


def render_upload(running: bool) -> None:
    upload = st.session_state.get("upload")
    show_picker = not upload or upload.get("error") or st.session_state.get("replacing_upload")
    if upload and upload.get("error"):
        ui.callout("error", "This file can't be used", upload["error"])
    elif upload:
        info = upload["info"]
        st.html(f'<div class="tn-file">{ui.icon("film")}<div><strong>{html.escape(upload["name"])}</strong>'
                f'<span>{fmt_bytes(upload["size"])} · {info["width"]} × {info["height"]} px · '
                f'{fmt_seconds(info["duration_s"])} · Ready to analyse</span></div></div>')
        ui.meta_list(video_facts(info))
        with st.container(horizontal=True, gap="small"):
            if not st.session_state.get("replacing_upload"):
                st.button("Replace file", key="replace_upload", disabled=running, icon=":material/swap_horiz:",
                          on_click=lambda: st.session_state.update(replacing_upload=True))
            else:
                st.button("Keep current file", key="cancel_replace", disabled=running,
                          on_click=lambda: st.session_state.update(replacing_upload=False))
            st.button("Remove", key="remove_upload", disabled=running, icon=":material/delete:", on_click=clear_upload)
    if show_picker:
        file = st.file_uploader(
            "Microscopy video", type=list(S.ALLOWED_EXTENSIONS), key=f"uploader_{st.session_state.get('uploader_nonce', 0)}",
            disabled=running, max_upload_size=S.MAX_UPLOAD_MB,
            help=f"Drag a file onto the area or use Browse files. AVI, MP4 or MOV, up to {S.MAX_UPLOAD_MB} MB.")
        st.caption("Uploaded videos have no expert annotations, so detection accuracy is reported as not measured.")
        if file is not None:
            accept_upload(file)


# ------------------------------------------------------------------ settings

def settings_summary(values: dict, yolo_ok: bool) -> list[tuple[str, str, bool]]:
    changed = {s.key for s in S.changed_settings(values)}
    provider = f"Groq {settings.groq_model}" if settings.llm_configured else "template fallback"
    llm = f"on, {provider}" if values["cfg_llm"] else "off"
    engine = values["cfg_engine"] if yolo_ok else S.ENGINE_CLASSICAL
    detail_keys = {"cfg_threshold", "cfg_tophat", "cfg_max_dist", "cfg_min_len", "cfg_imm_vsl", "cfg_imm_vcl",
                   "cfg_prog_vsl", "cfg_prog_str"}
    return [
        ("Sampling", f"{values['cfg_sampling_fps']} frames/s", "cfg_sampling_fps" in changed),
        ("Frames", f"up to {values['cfg_max_frames']}", "cfg_max_frames" in changed),
        ("Start", f"{values['cfg_start_s']:g} s", "cfg_start_s" in changed),
        ("Detector", "Trained YOLO11s" if engine == S.ENGINE_YOLO else "Classical baseline", "cfg_engine" in changed),
        ("Thresholds", "custom" if changed & detail_keys else "default", bool(changed & detail_keys)),
        ("Morphology", "on" if values["cfg_morphology"] else "off", "cfg_morphology" in changed),
        ("Interpretation", llm, "cfg_llm" in changed),
    ]


def render_advanced(running: bool, yolo_ok: bool, yolo_reason: str | None) -> None:
    common = {"disabled": running, "persist_state": "session"}
    with st.expander("Advanced settings", icon=":material/tune:"):
        left, right = st.columns(2, gap="large")
        with left:
            st.markdown("**Sampling**")
            st.select_slider("Sampling rate (frames/s)", options=S.SAMPLING_OPTIONS, key="cfg_sampling_fps",
                             help="Frames per second taken from a contiguous window. Tracking needs frames close in time.",
                             **common)
            st.slider("Maximum frames analysed", 50, 600, step=10, key="cfg_max_frames",
                      help="Upper limit on sampled frames. The window covers frames ÷ sampling rate seconds.", **common)
            st.number_input("Start time (s)", min_value=0.0, step=1.0, key="cfg_start_s",
                            help="Where in the video the sampled window begins.", **common)
            st.markdown("**Detector**")
            st.radio("Detection engine", [S.ENGINE_YOLO, S.ENGINE_CLASSICAL], format_func=ENGINE_LABELS.get,
                     key="cfg_engine", help="The trained model is YOLO11s fine-tuned on VISEM-Tracking. The classical "
                     "baseline is the untrained top-hat detector, kept for comparison.", **common)
            if st.session_state["cfg_engine"] == S.ENGINE_YOLO and not yolo_ok:
                ui.callout("warning", "The trained model is not available",
                           f"{yolo_reason} The classical baseline will be used instead.")
            st.slider("Top-hat threshold", 20, 150, key="cfg_threshold",
                      help="Classical baseline only. Minimum brightness of the top-hat response for a pixel to count as a sperm head.", **common)
            st.select_slider("Top-hat kernel (px)", options=S.TOPHAT_OPTIONS, key="cfg_tophat",
                             help="Classical baseline only. Size of the structuring element; roughly the largest head diameter kept.", **common)
        with right:
            st.markdown("**Tracking and motility**")
            st.slider("Maximum link distance (px/frame)", 5, 60, key="cfg_max_dist",
                      help="How far a head may move between sampled frames and still be linked to the same track.", **common)
            st.slider("Minimum track length (frames)", 3, 30, key="cfg_min_len",
                      help="Shorter tracks are excluded from motility and morphology.", **common)
            st.number_input("Immotile: VSL below (px/s)", min_value=0.0, step=0.5, format="%.1f", key="cfg_imm_vsl",
                            help="Straight-line velocity under which a cell can count as immotile.", **common)
            st.number_input("Immotile: VCL below (px/s)", min_value=0.0, step=0.5, format="%.1f", key="cfg_imm_vcl",
                            help="…and its curvilinear velocity must also be under this.", **common)
            st.number_input("Progressive: VSL from (px/s)", min_value=0.0, step=0.5, format="%.1f", key="cfg_prog_vsl",
                            help="Straight-line velocity at or above which a cell can count as progressive.", **common)
            st.slider("Progressive: straightness from", 0.0, 1.0, step=0.05, key="cfg_prog_str",
                      help="VSL ÷ VCL. 1 means a perfectly straight path.", **common)
            st.caption("Velocities are in uncalibrated pixels per second; thresholds are heuristic, not WHO-validated.")
            st.markdown("**Optional steps**")
            st.toggle("Morphology analysis", key="cfg_morphology",
                      help="Geometric descriptors of each tracked head (area, elongation, outline).", **common)
            st.toggle("AI interpretation", key="cfg_llm",
                      help="A plain-language summary written from aggregated metrics only.", **common)
            st.caption(f"Language model: {settings.groq_model}, API key configured." if settings.llm_configured
                       else "No language-model API key is configured, so a clearly labelled template summary is used.")


# ------------------------------------------------------------------ page

for key, setting in S.SETTINGS.items():
    st.session_state.setdefault(key, setting.default)
st.session_state.setdefault("input_source", S.SOURCE_SAMPLE)
if finished_id := S.take_results_request():  # the run's pop-up has closed: show what it produced
    st.switch_page(ui.PAGES["results"][0], query_params={"analysis": finished_id})
running = S.take_run_request()
yolo_ok, yolo_reason = yolo_status()

ui.page_header("Video analysis", "Choose a microscopy video, review the settings, then run the 11-step analysis pipeline.")
stepper_slot = st.empty()

# Two columns: what goes in (input, configuration) on the left; running it, and its latest result, on the right.
main, side = st.columns([2, 1], gap="medium")
info: dict | None = None
with main:
    with ui.panel("input", "Input", "Use the annotated sample, or upload your own phase-contrast recording.", step=1):
        with st.container(key="tn_source"):
            source = st.radio(
                "Video source", [S.SOURCE_SAMPLE, S.SOURCE_UPLOAD], format_func=SOURCE_LABELS.get, key="input_source",
                captions=["VISEM-Tracking test videos 11, 60 and 82 with expert annotations, so detection accuracy "
                          "is measured.",
                          f"AVI, MP4 or MOV up to {S.MAX_UPLOAD_MB} MB. Drag and drop or browse."],
                horizontal=True, label_visibility="collapsed", disabled=running, persist_state="session", width="stretch")
        with st.container(key="tn_input_detail"):
            if source == S.SOURCE_SAMPLE:
                info = render_sample(running)
            else:
                render_upload(running)
                upload = st.session_state.get("upload")
                info = upload.get("info") if upload and not upload.get("error") else None

    selection = S.resolve_input(source, st.session_state.get("upload"),
                                st.session_state.get("sample_choice") or S.DEFAULT_SAMPLE)

    with ui.panel("config", "Configuration", "The defaults reproduce the measured results. Adjust them under Advanced settings.",
                  step=2):
        values = S.settings_values(st.session_state)
        changed = S.changed_settings(values)
        ui.chips(settings_summary(values, yolo_ok), "Current analysis settings")
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            st.caption(f"{len(changed)} setting{'s' if len(changed) != 1 else ''} changed from the defaults." if changed
                       else "All settings are at their defaults.")
            if changed:
                st.button("Reset to defaults", key="reset_settings", type="tertiary", on_click=S.reset_settings,
                          disabled=running, icon=":material/restart_alt:")
        render_advanced(running, yolo_ok, yolo_reason)

problems = []
if selection is None:
    problems.append("Upload a supported video, or choose the bundled sample." if source == S.SOURCE_UPLOAD
                    else "The bundled test video is unavailable.")
elif info and (err := S.validate_start(float(values["cfg_start_s"]), info.get("duration_s"))):
    problems.append(err + " Lower it under Advanced settings.")

history = S.history()
latest = history[0] if history else None


def render_stepper(is_running: bool) -> None:
    has_result = bool(latest and selection and latest.input_key == selection.key)
    if selection is None:
        steps = [("Input", "current"), ("Configure", "upcoming"), ("Analyse", "upcoming"), ("Results", "upcoming")]
    elif is_running:
        steps = [("Input", "done"), ("Configure", "done"), ("Analyse", "current"), ("Results", "upcoming")]
    elif has_result:
        steps = [("Input", "done"), ("Configure", "done"), ("Analyse", "done"), ("Results", "current")]
    else:
        steps = [("Input", "done"), ("Configure", "current"), ("Analyse", "upcoming"), ("Results", "upcoming")]
    ui.stepper(steps, container=stepper_slot)


start = running and not problems
render_stepper(start)


def run_facts() -> list[tuple[str, str]]:
    engine = values["cfg_engine"] if yolo_ok else S.ENGINE_CLASSICAL
    return [("Video", selection.name if selection else "None selected"),
            ("Frames", f"up to {values['cfg_max_frames']} at {values['cfg_sampling_fps']}/s"),
            ("Detector", "YOLO11s" if engine == S.ENGINE_YOLO else "Classical"),
            ("Accuracy", "measured" if selection and selection.has_ground_truth else "not measured")]


with side:
    with ui.panel("run", "Run analysis", "Validation to report and summary, all 11 steps on this server.", step=3):
        ui.meta_list(run_facts())
        st.button("Analyse video", type="primary", key="analyse", icon=":material/play_arrow:",
                  on_click=S.request_run, disabled=bool(problems) or running, width="stretch")
        for problem in problems:
            ui.callout("neutral", "Not ready to analyse", problem)
        if run_error := st.session_state.pop("run_error", None):  # set below; shown once the pop-up has closed
            ui.callout("error", "The analysis could not run", run_error)

        if start:
            cfg = S.build_config(values, yolo_ok)
            run_id = uuid.uuid4().hex
            loader = (LOADER_HTML.read_text(encoding="utf-8").replace("{{RUN_ID}}", run_id)
                      .replace("{{FILE_NAME}}", html.escape(selection.name))
                      .replace("{{CLIP_URL}}", LOADER_CLIP_URL).replace("{{TRACKS_URL}}", LOADER_TRACKS_URL))
            st.html(loader, unsafe_allow_javascript=True)
            feed = st.empty()

            def on_progress(stages) -> None:
                payload = [{"key": s.name, "status": s.status, "msg": s.message, "dur": s.duration_s} for s in stages]
                feed.html(f'<div id="tn-feed" hidden data-run="{run_id}" data-state="{html.escape(json.dumps(payload))}"></div>')

            interpreter = ReportInterpreter(settings.groq_api_key, settings.groq_model, settings.groq_endpoint)
            finished_id = None
            try:
                output = run_analysis(selection.path, selection.name, cfg,
                                      load_ground_truth(selection.sample) if selection.has_ground_truth else None, interpreter, on_progress)
            except Exception as exc:  # noqa: BLE001 — stage failures are handled inside run_analysis; this is anything else
                st.session_state["run_error"] = (f"{type(exc).__name__}: {exc}. Your input and settings are kept; "
                                                 "try again, and if it persists check the server log.")
                feed.html(f'<div id="tn-feed" hidden data-run="{run_id}" data-error="1"></div>')  # lets the pop-up close
            else:
                S.record(S.HistoryEntry(output, selection.name, str(selection.path), selection.source, selection.key))
                latest = S.history()[0]
                render_stepper(False)
                if latest.result["status"] != "failed":
                    finished_id = latest.analysis_id
            # Widgets drawn during this run are disabled until the script runs again. The loader presses this button
            # once its last card has been read (it is hidden while the pop-up is open); without JavaScript the user
            # presses it. A finished run then opens its results; a failed one stays here with the error.
            with st.container(key="tn_after_film"):
                st.button("Continue", key="after_film", icon=":material/check:",
                          on_click=S.request_results if finished_id else None, args=(finished_id,) if finished_id else None)

    if latest:
        r = latest.result
        heading = "Latest analysis" if selection and latest.input_key == selection.key else "Previous analysis"
        with st.container(key="tn_after_run"):
            with ui.panel("latest", heading, latest.video_name, aside=ui.badge(r["status"])):
                ui.meta_list([("Analysis", short_id(latest.analysis_id)), ("Created", fmt_timestamp(r.get("created_at")))])
                with st.container(horizontal=True, gap="small"):
                    ui.page_action(ui.PAGES["results"][0], "View results", key="view_results",
                                   query={"analysis": latest.analysis_id}, icon_name=":material/arrow_forward:")
                    ui.page_action(ui.PAGES["reports"][0], "All reports", key="reports", primary=False)
