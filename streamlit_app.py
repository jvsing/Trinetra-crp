"""Trinetra — Streamlit front end for the end-to-end sperm-video analysis pipeline.

Run locally:   streamlit run streamlit_app.py
Secrets:       GROQ_API_KEY (and optionally GROQ_MODEL) via environment, `.env`,
               or Streamlit Secrets — never hard-coded.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))

st.set_page_config(page_title="Trinetra — Semen Analysis Prototype", page_icon="🔬", layout="wide")


def _bridge_secrets() -> None:
    """Expose Streamlit Secrets as env vars for the settings loader. Values are never displayed."""
    try:
        for key in ("GROQ_API_KEY", "GROQ_MODEL"):
            if key in st.secrets and not os.environ.get(key):
                os.environ[key] = str(st.secrets[key])
    except Exception:  # noqa: BLE001 — no secrets file configured is fine
        pass


_bridge_secrets()

from app.config import get_settings  # noqa: E402
from app.services.detection import DetectorParams, YOLODetector  # noqa: E402
from app.services.llm import ReportInterpreter  # noqa: E402
from app.services.morphology import MorphologyConfig  # noqa: E402
from app.services.motility import MotilityConfig  # noqa: E402
from app.services.pipeline import AnalysisConfig, GroundTruth, run_analysis  # noqa: E402
from app.services.video import VideoValidationError, probe_video  # noqa: E402

SAMPLE_VIDEO = ROOT / "samples" / "visem_tracking_11_first30s.mp4"
SAMPLE_GT = ROOT / "samples" / "visem_tracking_11_gt.json"
GT_VERIFIED_FRAMES = 1400  # MP4 ↔ annotation frame alignment verified for source frames 0–1399
MAX_UPLOAD_MB = 200
STATUS_ICON = {"queued": "⏳", "processing": "🔄", "completed": "✅", "warning": "⚠️", "failed": "❌", "skipped": "⏭️"}

settings = get_settings()


@st.cache_resource
def load_ground_truth() -> GroundTruth:
    return GroundTruth.load(SAMPLE_GT, max_frame=GT_VERIFIED_FRAMES)


def fmt(v, nd=2):
    if v is None:
        return "—"
    return f"{v:.{nd}f}" if isinstance(v, float) else str(v)


# ------------------------------------------------------------------ header
st.title("🔬 Trinetra — Computational Semen Analysis")
st.caption(
    "**Research prototype · Research Demonstration · Not clinically validated.** "
    "Detection is a heuristic image-processing detector (not a trained model); velocities are in uncalibrated pixels/second."
)

# ------------------------------------------------------------------ sidebar config
with st.sidebar:
    st.header("Analysis configuration")
    sampling_fps = st.select_slider("Sampling rate (frames/s)", options=[5, 10, 15, 25], value=10,
                                    help="Contiguous sampling; tracking needs consecutive frames close in time.")
    max_frames = st.slider("Max frames analysed", 50, 600, 300, 10)
    start_s = st.number_input("Start time (s)", min_value=0.0, value=0.0, step=1.0)
    with st.expander("Detector"):
        yolo = YOLODetector()
        det_choice = st.radio("Engine", ["Classical CV (heuristic)", "YOLO (trained weights)"], index=0,
                              disabled=False, help="YOLO is only selectable when weights are configured.")
        if det_choice.startswith("YOLO") and not yolo.available:
            st.warning(f"YOLO unavailable — {yolo.unavailable_reason} Using Classical CV instead.")
        d = DetectorParams()
        threshold = st.slider("Top-hat threshold", 20, 150, d.threshold)
        tophat = st.select_slider("Top-hat kernel (px)", options=[7, 9, 11, 13, 15], value=d.tophat_kernel)
    with st.expander("Tracking & motility thresholds"):
        m = MotilityConfig()
        max_dist = st.slider("Max link distance (px/frame)", 5, 60, 25)
        min_len = st.slider("Min track length (frames)", 3, 30, m.min_track_length)
        imm_vsl = st.number_input("Immotile if VSL < (px/s)", value=m.immotile_max_vsl)
        imm_vcl = st.number_input("…and VCL < (px/s)", value=m.immotile_max_vcl)
        prog_vsl = st.number_input("Progressive if VSL ≥ (px/s)", value=m.progressive_min_vsl)
        prog_str = st.slider("…and straightness ≥", 0.0, 1.0, m.progressive_min_straightness, 0.05)
    enable_morph = st.checkbox("Morphology analysis", value=True)
    enable_llm = st.checkbox("LLM interpretation (Groq)", value=True)
    st.caption(f"LLM: {'configured' if settings.llm_configured else 'not configured — template fallback will be used'} "
               f"· model `{settings.groq_model}`")

cfg = AnalysisConfig(
    sampling_fps=float(sampling_fps),
    max_frames=int(max_frames),
    start_s=float(start_s),
    detector="yolo" if det_choice.startswith("YOLO") and yolo.available else "classical_cv",
    detector_params=DetectorParams(threshold=int(threshold), tophat_kernel=int(tophat)),
    tracking_max_distance=float(max_dist),
    motility=MotilityConfig(min_track_length=int(min_len), immotile_max_vsl=float(imm_vsl),
                            immotile_max_vcl=float(imm_vcl), progressive_min_vsl=float(prog_vsl),
                            progressive_min_straightness=float(prog_str)),
    morphology=MorphologyConfig(),
    enable_morphology=enable_morph,
    enable_llm=enable_llm,
)

# ------------------------------------------------------------------ input
st.subheader("1 · Input video")
source = st.radio(
    "Choose input",
    ["Bundled sample — VISEM-Tracking video 11 (30 s, with expert annotations)", "Upload a video (AVI / MP4 / MOV)"],
    horizontal=False,
)
video_path: Path | None = None
display_name = None
ground_truth = None
if source.startswith("Bundled"):
    video_path, display_name = SAMPLE_VIDEO, SAMPLE_VIDEO.name
    ground_truth = load_ground_truth()
    st.caption("Expert bounding-box annotations are available for this clip, so detection accuracy is measured for real.")
else:
    up = st.file_uploader(f"Upload a microscopy video (≤ {MAX_UPLOAD_MB} MB)", type=["avi", "mp4", "mov"])
    if up is not None:
        if up.size > MAX_UPLOAD_MB * 1024 * 1024:
            st.error(f"File is {up.size / 1e6:.0f} MB; the limit is {MAX_UPLOAD_MB} MB.")
        else:
            key = f"{up.name}:{up.size}"
            if st.session_state.get("upload_key") != key:
                tmp_dir = Path(tempfile.gettempdir()) / "trinetra_uploads"
                tmp_dir.mkdir(exist_ok=True)
                dest = tmp_dir / f"{abs(hash(key))}{Path(up.name).suffix.lower()}"
                with dest.open("wb") as fh:
                    fh.write(up.getbuffer())
                st.session_state.update(upload_key=key, upload_path=str(dest))
            video_path, display_name = Path(st.session_state["upload_path"]), up.name
            st.caption("No ground-truth annotations for uploaded videos — accuracy metrics will be reported as unavailable.")

if video_path is not None:
    try:
        info = probe_video(video_path, display_name)
    except VideoValidationError as exc:
        st.error(f"**Video rejected ({exc.code}).** {exc.message}")
        video_path = None
    else:
        cols = st.columns(6)
        cols[0].metric("Resolution", f"{info.width}×{info.height}")
        cols[1].metric("Frame rate", f"{info.fps:g} fps" + (" (assumed)" if info.fps_assumed else ""))
        cols[2].metric("Duration", f"{info.duration_s:.1f} s")
        cols[3].metric("Frames", f"{info.frame_count:,}")
        cols[4].metric("Codec", info.codec)
        cols[5].metric("Size", f"{info.size_bytes / 1e6:.1f} MB")
        if start_s >= info.duration_s > 0:
            st.warning("Start time is beyond the end of the video.")

# ------------------------------------------------------------------ run
st.subheader("2 · Run pipeline")
run = st.button("▶ Run analysis", type="primary", disabled=video_path is None)
if run and video_path is not None:
    progress = st.progress(0.0, text="Starting…")
    table = st.empty()

    def on_progress(stages) -> None:
        done = sum(s.status in ("completed", "warning", "skipped", "failed") for s in stages)
        current = next((s.title for s in stages if s.status == "processing"), None)
        progress.progress(done / len(stages), text=f"Running: {current}" if current else f"{done}/{len(stages)} stages finished")
        table.dataframe(pd.DataFrame([{"": STATUS_ICON.get(s.status, ""), "stage": s.title, "status": s.status,
                                        "time (s)": s.duration_s, "details": s.message} for s in stages]),
                        hide_index=True, use_container_width=True)

    interpreter = ReportInterpreter(settings.groq_api_key, settings.groq_model, settings.groq_endpoint)
    with st.spinner("Analysing…"):
        output = run_analysis(video_path, display_name, cfg, ground_truth, interpreter, on_progress)
    st.session_state["output"] = output
    st.session_state.setdefault("history", []).insert(0, {
        "analysis": output.result["analysis_id"][:8], "video": display_name, "status": output.result["status"],
        "tracks": (output.result.get("motility") or {}).get("total"),
        "motile %": (output.result.get("motility") or {}).get("motile_percent"),
    })

output = st.session_state.get("output")
if output is None:
    st.info("Select an input and press **Run analysis**.")
    st.stop()

r = output.result
status = r["status"]
if status == "failed":
    err = r.get("error", {})
    st.error(f"**Analysis failed at stage '{err.get('stage')}':** {err.get('message')}")
elif status == "warning":
    st.warning("Analysis finished with warnings — see the stage table for details.")
else:
    st.success("Analysis completed.")

with st.expander("Pipeline stages", expanded=status != "completed"):
    st.dataframe(pd.DataFrame([{"": STATUS_ICON.get(s["status"], ""), "stage": s["title"], "status": s["status"],
                                "time (s)": s["duration_s"], "details": s["message"]} for s in r["stages"]]),
                 hide_index=True, use_container_width=True)

if status == "failed":
    st.stop()

fig = output.figures
mot, det, trk = r["motility"], r["detection"], r["tracking"]
mor, ev = r.get("morphology"), r.get("evaluation") or {}

st.subheader("3 · Results")
k = st.columns(6)
k[0].metric("Frames analysed", r["frames"]["sampled"], help=f"{r['frames']['window_s']} s window")
k[1].metric("Detections / frame", fmt(det["mean_per_frame"]))
k[2].metric("Tracks analysed", mot["total"])
k[3].metric("Motile", f"{mot['motile_percent']}%")
k[4].metric("Progressive", f"{mot['progressive_percent']}%")
k[5].metric("Detection F1 vs GT", fmt((ev.get("detection") or {}).get("f1"), 3) if ev.get("detection") else "n/a")

tabs = st.tabs(["Detection", "Tracking & motility", "Morphology", "Evaluation", "Report", "AI interpretation", "About & limitations"])

with tabs[0]:
    st.caption(det["method"] + " — the score is a contrast score, not a probability.")
    c1, c2 = st.columns([3, 2])
    for name, png in fig.items():
        if name.startswith("Detection overlay"):
            c1.image(png, caption=name, use_container_width=True)
        if name.startswith("Preprocessing"):
            c2.image(png, caption=name, use_container_width=True)
    if "Detections per frame" in fig:
        c2.image(fig["Detections per frame"], use_container_width=True)
    st.write(f"Total detections: **{det['total']:,}** · per frame min/mean/max: "
             f"**{det['min_per_frame']} / {det['mean_per_frame']} / {det['max_per_frame']}** · "
             "frame-level detections are not unique cells.")
    det_df = pd.DataFrame([{k2: v for k2, v in dd.to_dict().items() if k2 != "features"} for dd in output.detections])
    st.download_button("Download detections (CSV)", det_df.to_csv(index=False), "detections.csv", "text/csv")

with tabs[1]:
    c1, c2 = st.columns(2)
    for name, png in fig.items():
        if name.startswith("Trajectories"):
            c1.image(png, caption=name, use_container_width=True)
    if "Motility distribution" in fig:
        c2.image(fig["Motility distribution"], use_container_width=True)
    if "Curvilinear velocity (VCL) distribution" in fig:
        c2.image(fig["Curvilinear velocity (VCL) distribution"], use_container_width=True)
    st.write(f"{trk['total_tracks']} tracks formed; **{trk['valid_tracks']}** reached ≥ {trk['min_track_length']} frames and were classified. "
             f"Mean VCL {mot['mean_vcl_px_s']} px/s · mean VSL {mot['mean_vsl_px_s']} px/s · mean straightness {mot['mean_straightness']}.")
    st.info("Motility % = (progressive + non-progressive) / tracks × 100. Thresholds (heuristic, uncalibrated): "
            f"immotile if VSL < {mot['config']['immotile_max_vsl']} px/s and VCL < {mot['config']['immotile_max_vcl']} px/s; "
            f"progressive if VSL ≥ {mot['config']['progressive_min_vsl']} px/s and straightness ≥ {mot['config']['progressive_min_straightness']}; "
            "otherwise non-progressive.")
    st.dataframe(pd.DataFrame(r["tracks"]), hide_index=True, use_container_width=True)

with tabs[2]:
    if not mor:
        st.info("Morphology analysis was disabled.")
    else:
        st.warning("Image-derived geometric categories of ~10–60 px² head blobs — **not** a WHO/Kruger morphology assessment.")
        c1, c2 = st.columns([2, 3])
        if "Morphology categories" in fig:
            c1.image(fig["Morphology categories"], use_container_width=True)
        c2.dataframe(pd.DataFrame([{"category": c, "count": mor["counts"][c], "%": mor["percent"][c]} for c in mor["counts"]]),
                     hide_index=True)
        c2.write(f"Mean area {mor['mean_area']} px² · aspect ratio {mor['mean_aspect_ratio']} · circularity "
                 f"{mor['mean_circularity']} · solidity {mor['mean_solidity']}")
        st.dataframe(pd.DataFrame([{"track": o["track_id"], "category": o["category"], **o["features"]} for o in mor["objects"]]),
                     hide_index=True, use_container_width=True)

with tabs[3]:
    d = ev.get("detection")
    if not d:
        st.info(f"**Experimental evaluation unavailable.** {ev.get('reason')} "
                "Evaluation curve unavailable: ground-truth annotations not supplied. No accuracy numbers are shown.")
    else:
        st.success(f"Measured against expert annotations — {ev['source']}.")
        c = st.columns(5)
        c[0].metric("Precision", fmt(d["precision"], 3))
        c[1].metric("Recall", fmt(d["recall"], 3))
        c[2].metric("F1", fmt(d["f1"], 3))
        c[3].metric("Mean IoU (matched)", fmt(d["mean_iou_matched"], 3))
        c[4].metric("AP", fmt(d["average_precision"], 3))
        st.write(f"{d['frames_evaluated']} frames · IoU ≥ {d['iou_threshold']} · TP {d['tp']:,} · FP {d['fp']:,} · FN {d['fn']:,} · "
                 f"per-frame count MAE {fmt(d['count_mae'])}, RMSE {fmt(d['count_rmse'])}, R² {fmt(d['count_r2'])} "
                 "(R² is negative because annotated counts barely vary between frames).")
        st.caption("Detector parameters were tuned on frames 0–699 of this clip; frames 700–1399 alone give "
                   "F1 0.712 / precision 0.679 / recall 0.749 (see scripts/tune_detector.py).")
        if "Precision–recall curve vs. ground truth" in fig:
            st.image(fig["Precision–recall curve vs. ground truth"], width=480)
        mc = ev.get("motility_comparison")
        if mc:
            st.markdown("**Motility vs. annotated tracks** (same thresholds applied to the expert tracks):")
            st.dataframe(pd.DataFrame({
                "class": ["progressive %", "non-progressive %", "immotile %"],
                "expert tracks": [mc["gt"]["progressive_percent"], mc["gt"]["non_progressive_percent"], mc["gt"]["immotile_percent"]],
                "pipeline": [mc["pipeline"]["progressive_percent"], mc["pipeline"]["non_progressive_percent"], mc["pipeline"]["immotile_percent"]],
                "abs. diff (pp)": list(mc["abs_diff_pp"].values()),
            }), hide_index=True)
            st.caption(f"Mean absolute difference: {mc['mae_pp']} percentage points. Specificity/accuracy are not defined "
                       "for object detection (no true-negative class), so they are not reported.")

with tabs[4]:
    rep = r["report"]
    st.caption(f"{rep['analysis_type']} · {rep['validation_status']}")
    c = st.columns(3)
    c[0].download_button("⬇ PDF report", output.report_pdf, "trinetra_report.pdf", "application/pdf")
    c[1].download_button("⬇ JSON report", output.report_json, "trinetra_report.json", "application/json")
    c[2].download_button("⬇ CSV report", output.report_csv, "trinetra_report.csv", "text/csv")
    for s in rep["sections"]:
        with st.expander(s["title"], expanded=s["title"].startswith(("1.", "6.", "10."))):
            st.dataframe(pd.DataFrame(s["rows"]).astype(str), hide_index=True, use_container_width=True)

with tabs[5]:
    interp = r.get("interpretation") or {}
    src = interp.get("source")
    if src == "groq":
        st.success(f"Generated by Groq model `{interp.get('model')}` from aggregated metrics only.")
    elif src == "fallback":
        st.warning(f"LLM unavailable — deterministic template shown instead. Reason: {interp.get('reason')}")
    else:
        st.info("LLM interpretation disabled.")
    st.markdown(interp.get("text") or "")

with tabs[6]:
    from app.services.reporting import ATTRIBUTION, DISCLAIMER, LIMITATIONS

    st.markdown("**Pipeline:** video validation → streaming frame sampling → preprocessing → heuristic head detection → "
                "centroid tracking → CASA-style kinematics (VCL/VSL/straightness) → rule-based motility → "
                "contour morphology → aggregation & ground-truth evaluation → figures → Groq interpretation → 14-section report.")
    st.markdown("**Limitations**\n" + "\n".join(f"- {t}" for t in LIMITATIONS))
    st.markdown(f"**{DISCLAIMER}**")
    st.caption(ATTRIBUTION)
    if st.session_state.get("history"):
        st.markdown("**This session's analyses**")
        st.dataframe(pd.DataFrame(st.session_state["history"]), hide_index=True)
