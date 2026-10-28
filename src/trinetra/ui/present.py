"""Turn pipeline results into display values. Pure functions only (no Streamlit), unit-tested.

Rule: a value that could not be measured is shown as unavailable with a reason, never as zero.
The pipeline reports 0.0 for motility percentages and means when no track was long enough to
classify (see ``summarize_motility``), so those zeros are translated here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

UNAVAILABLE = "Unavailable"

STATUS_LABELS = {
    "completed": "Completed",
    "warning": "Completed with notes",
    "failed": "Failed",
    "processing": "Running",
    "queued": "Queued",
    "skipped": "Skipped",
}
# Semantic tone per status; the badge always shows the text label too, never colour alone.
STATUS_TONES = {"completed": "success", "warning": "warning", "failed": "error",
                "processing": "info", "queued": "neutral", "skipped": "neutral"}


def fmt_number(value, digits: int = 2) -> str:
    if value is None:
        return UNAVAILABLE
    if isinstance(value, float):
        return f"{value:,.{digits}f}"
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


def fmt_bytes(n: int | None) -> str:
    if not n:
        return UNAVAILABLE
    if n >= 1e9:
        return f"{n / 1e9:.2f} GB"
    if n >= 1e6:
        return f"{n / 1e6:.1f} MB"
    return f"{n / 1e3:.0f} KB"


def fmt_seconds(s: float | None) -> str:
    if s is None:
        return UNAVAILABLE
    if s < 60:
        return f"{s:.1f} s"
    return f"{int(s // 60)} min {s % 60:04.1f} s"


def fmt_timestamp(iso: str | None) -> str:
    """'2026-10-21T05:12:09+00:00' → '21 Oct 2026, 05:12 UTC'."""
    if not iso:
        return UNAVAILABLE
    try:
        dt = datetime.fromisoformat(iso)
    except ValueError:
        return iso
    return dt.strftime("%d %b %Y, %H:%M UTC").lstrip("0")


def short_id(analysis_id: str) -> str:
    return analysis_id[:8]


def export_filename(video_name: str, analysis_id: str, ext: str) -> str:
    """'visem_tracking_11_first30s.mp4', 'ab12…', 'pdf' → 'trinetra_visem-tracking-11-first30s_ab12cd34.pdf'."""
    stem = re.sub(r"[^a-z0-9]+", "-", Path(video_name).stem.lower()).strip("-")[:48] or "video"
    return f"trinetra_{stem}_{short_id(analysis_id)}.{ext}"


@dataclass(frozen=True)
class Metric:
    label: str
    value: str
    help: str
    available: bool = True


def motility_measured(result: dict) -> bool:
    """Motility statistics exist only when at least one track was long enough to classify."""
    return bool((result.get("motility") or {}).get("total"))


def summary_metrics(result: dict) -> list[Metric]:
    """Headline measurements for the results summary. Only values the pipeline actually produced."""
    frames = result.get("frames") or {}
    det = result.get("detection") or {}
    trk = result.get("tracking") or {}
    mot = result.get("motility") or {}
    ev = (result.get("evaluation") or {}).get("detection")
    no_tracks = f"No track reached {trk.get('min_track_length', 'the minimum')} frames, so nothing could be classified."
    measured = motility_measured(result)

    metrics = [
        Metric("Frames analysed", fmt_number(frames.get("sampled")),
               f"Sampled at {frames.get('sampling_fps')} frames/s over a {frames.get('window_s')} s window."
               if frames else "Frame extraction did not complete.", bool(frames)),
        Metric("Detections per frame", fmt_number(det.get("mean_per_frame")) if det else UNAVAILABLE,
               "Mean sperm-head detections per sampled frame. Frame-level detections are not unique cells.", bool(det)),
        Metric("Tracks analysed", fmt_number(mot.get("total")) if mot else UNAVAILABLE,
               f"Tracks at least {trk.get('min_track_length')} frames long; shorter tracks are excluded."
               if trk else "Tracking did not complete.", bool(mot)),
        Metric("Motile", f"{mot['motile_percent']:.1f}%" if measured else UNAVAILABLE,
               "Progressive plus non-progressive tracks, as a share of tracks analysed. Heuristic thresholds."
               if measured else no_tracks, measured),
        Metric("Progressive", f"{mot['progressive_percent']:.1f}%" if measured else UNAVAILABLE,
               "Tracks meeting the progressive VSL and straightness thresholds." if measured else no_tracks, measured),
        Metric("Mean VCL", f"{mot['mean_vcl_px_s']:.1f} px/s" if measured else UNAVAILABLE,
               "Mean curvilinear velocity of analysed tracks, in uncalibrated pixels per second."
               if measured else no_tracks, measured),
    ]
    if ev:
        metrics.append(Metric("Detection F1", f"{ev['f1']:.3f}",
                              f"Against expert annotations on {ev['frames_evaluated']} frames (IoU ≥ {ev['iou_threshold']}).",
                              True))
    else:
        metrics.append(Metric("Detection F1", "Not measured",
                              "No ground-truth annotations exist for this video, so accuracy cannot be measured.", False))
    return metrics


def stage_rows(stages: list[dict]) -> list[dict]:
    return [{"Stage": s["title"], "Status": STATUS_LABELS.get(s["status"], s["status"]),
             "Time (s)": s.get("duration_s"), "Details": s.get("message") or ""} for s in stages]


def notable_stages(result: dict) -> list[dict]:
    """Stages that finished with a warning or were skipped, for the results notice."""
    return [s for s in result.get("stages") or [] if s["status"] in ("warning", "skipped")]


def interpretation_source(interp: dict | None) -> tuple[str, str]:
    """(tone, sentence) describing where the interpretation text came from."""
    interp = interp or {}
    src = interp.get("source")
    if src == "groq":
        return "info", f"Generated by the language model {interp.get('model')} from aggregated metrics only."
    if src == "fallback":
        return "warning", f"Language model unavailable, so a fixed template is shown instead. Reason: {interp.get('reason')}"
    return "neutral", "AI interpretation was turned off for this analysis."
