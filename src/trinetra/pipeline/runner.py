"""End-to-end analysis orchestrator (spec §10).

Runs the 11 stages in order and records an honest status per stage:

* ``completed`` — the stage ran and produced output
* ``warning``   — it ran but produced a degraded result (e.g. zero detections, LLM fallback)
* ``skipped``   — disabled by config, or not run because an upstream stage failed
* ``failed``    — it raised; later stages are marked ``skipped`` and the analysis is ``failed``
"""

from __future__ import annotations

import json
import statistics
import time
import traceback
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path

from . import visualization as viz
from .detection import Detection, DetectorParams, get_detector
from .llm import Interpretation, ReportInterpreter
from .metrics import evaluate_detections
from .morphology import MorphologyConfig, classify as classify_morphology, summarize_morphology
from .motility import MotilityConfig, classify_track, summarize_motility
from .preprocessing import clahe, to_gray
from .reporting import build_report, report_to_csv, report_to_json, report_to_pdf
from .tracking import CentroidTracker, Track, TrackPoint, compute_track_metrics
from .video import VideoInfo, iter_sampled_frames, probe_video

STAGES: list[tuple[str, str]] = [
    ("ingestion", "Video ingestion & validation"),
    ("frame_extraction", "Frame extraction"),
    ("preprocessing", "Preprocessing"),
    ("detection", "Sperm detection"),
    ("tracking", "Object tracking"),
    ("motility", "Motility analysis"),
    ("morphology", "Morphology analysis"),
    ("statistical_aggregation", "Statistical aggregation & evaluation"),
    ("visualization", "Visualization"),
    ("report_generation", "Report generation"),
    ("llm_interpretation", "LLM interpretation"),
]


@dataclass
class AnalysisConfig:
    sampling_fps: float = 10.0
    max_frames: int = 300
    start_s: float = 0.0
    detector: str = "yolo"  # trained model; falls back to "classical_cv" when its weights are missing
    detector_params: DetectorParams = field(default_factory=DetectorParams)
    tracking_max_distance: float = 25.0
    tracking_max_missed: int = 2
    motility: MotilityConfig = field(default_factory=MotilityConfig)
    morphology: MorphologyConfig = field(default_factory=MorphologyConfig)
    enable_morphology: bool = True
    enable_llm: bool = True

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class StageRecord:
    name: str
    title: str
    status: str = "queued"
    message: str = ""
    started_at: float | None = None
    duration_s: float | None = None


@dataclass
class GroundTruth:
    """Per-source-frame reference boxes ``[x, y, w, h, class, track_id]``."""

    source: str
    frames: dict[int, list[list[float]]]
    max_frame: int  # frames >= this index are not scored

    @classmethod
    def load(cls, path: str | Path, max_frame: int | None = None) -> "GroundTruth":
        raw = json.loads(Path(path).read_text())
        frames = {int(k): v for k, v in raw["frames"].items()}
        limit = max_frame if max_frame is not None else raw.get("frames_covered", max(frames) + 1)
        return cls(source=raw.get("source", str(path)), frames=frames, max_frame=limit)


@dataclass
class AnalysisOutput:
    result: dict
    figures: dict[str, bytes]
    detections: list[Detection]
    report_json: str = ""
    report_csv: str = ""
    report_pdf: bytes = b""


ProgressFn = Callable[[list[StageRecord]], None]


class StageFailed(Exception):
    pass


def run_analysis(
    video_path: str | Path,
    filename: str | None = None,
    config: AnalysisConfig | None = None,
    ground_truth: GroundTruth | None = None,
    interpreter: ReportInterpreter | None = None,
    on_progress: ProgressFn | None = None,
    analysis_id: str | None = None,
) -> AnalysisOutput:
    cfg = config or AnalysisConfig()
    stages = [StageRecord(n, t) for n, t in STAGES]
    by_name = {s.name: s for s in stages}
    result: dict = {
        "analysis_id": analysis_id or str(uuid.uuid4()),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "config": cfg.to_dict(),
        "status": "processing",
        "video": {"filename": filename or Path(video_path).name},
    }
    figures: dict[str, bytes] = {}
    out = AnalysisOutput(result=result, figures=figures, detections=[])

    def emit() -> None:
        result["stages"] = [asdict(s) for s in stages]
        if on_progress:
            on_progress(stages)

    def begin(name: str) -> StageRecord:
        s = by_name[name]
        s.status, s.started_at = "processing", time.time()
        emit()
        return s

    def end(s: StageRecord, status: str, message: str) -> None:
        s.status, s.message = status, message
        s.duration_s = round(time.time() - (s.started_at or time.time()), 3)
        emit()

    def skip(name: str, message: str) -> None:
        s = by_name[name]
        s.status, s.message = "skipped", message
        emit()

    emit()
    current = None
    try:
        # 1. Ingestion — real validation + metadata.
        current = begin("ingestion")
        info: VideoInfo = probe_video(video_path, filename)
        result["video"] = info.to_dict()
        end(current, "warning" if info.fps_assumed else "completed",
            f"{info.width}×{info.height}, {info.fps} fps{' (assumed — container reported none)' if info.fps_assumed else ''}, "
            f"{info.duration_s:.1f} s, codec {info.codec}")

        # 2. Frame extraction — streaming, contiguous window.
        current = begin("frame_extraction")
        # Keep grayscale only: ~0.3 MB per 640×480 frame instead of ~0.9 MB for BGR.
        frames = [replace(f, image=to_gray(f.image))
                  for f in iter_sampled_frames(video_path, info.fps, cfg.sampling_fps, cfg.max_frames, cfg.start_s)]
        if not frames:
            raise StageFailed("No frames could be extracted from the requested window.")
        eff_fps = min(cfg.sampling_fps, info.fps)
        window = frames[-1].timestamp_s - frames[0].timestamp_s
        result["frames"] = {
            "sampled": len(frames),
            "sampling_fps": round(eff_fps, 3),
            "start_s": round(frames[0].timestamp_s, 3),
            "window_s": round(window, 3),
            "source_indices": [f.source_index for f in frames],
        }
        end(current, "completed", f"{len(frames)} frames at {eff_fps:g} fps covering {window:.1f} s")

        # 3. Preprocessing — the detector does its own input preparation; here we record
        #    those steps and a CLAHE-enhanced preview of a representative frame for display.
        current = begin("preprocessing")
        detector = get_detector(cfg.detector, cfg.detector_params)
        fallback_reason = None
        if not detector.available and detector.name != "classical_cv":
            fallback_reason = f"{detector.unavailable_reason} Used the classical detector instead."
            detector = get_detector("classical_cv", cfg.detector_params)
        mid = frames[len(frames) // 2]
        figures["Preprocessing preview (grayscale + CLAHE)"] = viz.encode_png(clahe(to_gray(mid.image)))
        if detector.name == "classical_cv":
            ops = ["grayscale", "gaussian_blur(3)", f"white_tophat(ellipse {cfg.detector_params.tophat_kernel}px)",
                   f"threshold({cfg.detector_params.threshold})", f"morph_open({cfg.detector_params.open_kernel}px)"]
        else:
            ops = ["grayscale → 3 channels", f"letterbox({detector.in_w}×{detector.in_h}px, grey 114 above)", "scale to 0–1"]
        result["preprocessing"] = {"detector_ops": ops, "preview_ops": ["grayscale", "clahe"]}
        end(current, "completed", " → ".join(ops))

        # 4. Detection — real, image-derived.
        current = begin("detection")
        if not detector.available:
            raise StageFailed(detector.unavailable_reason or "Detector unavailable.")
        per_frame: list[list[tuple[int, Detection]]] = []
        for f in frames:
            dets = detector.detect(f.image, f.sample_index)
            start = len(out.detections)
            out.detections.extend(dets)
            per_frame.append([(start + i, d) for i, d in enumerate(dets)])
        counts = [len(p) for p in per_frame]
        scores = [d.score for d in out.detections]
        result["detection"] = {
            "detector": detector.name,
            "source_type": detector.source_type,
            "method": "Classical CV: white top-hat + threshold + connected components (heuristic, untrained)"
            if detector.name == "classical_cv"
            else "Trained YOLO11s (VISEM-Tracking subset, ONNX); score = model confidence",
            "params": asdict(cfg.detector_params) if detector.name == "classical_cv"
            else {"confidence": detector.conf, "nms_iou": detector.iou, "input_hw": [detector.in_h, detector.in_w]},
            "fallback_reason": fallback_reason,
            "total": len(out.detections),
            "per_frame": counts,
            "mean_per_frame": round(statistics.mean(counts), 2),
            "min_per_frame": min(counts),
            "max_per_frame": max(counts),
            "score_mean": round(statistics.mean(scores), 4) if scores else None,
        }
        end(current, "completed" if out.detections and not fallback_reason else "warning",
            (f"{len(out.detections)} detections (~{result['detection']['mean_per_frame']}/frame)" if out.detections
             else "No objects detected — downstream stages will report empty results.")
            + (f" {fallback_reason}" if fallback_reason else ""))

        # 5. Tracking.
        current = begin("tracking")
        tracker = CentroidTracker(cfg.tracking_max_distance, cfg.tracking_max_missed)
        for f, dets in zip(frames, per_frame):
            tracker.update(dets, f.sample_index, f.timestamp_s)
        all_tracks = tracker.finish()
        valid = [t for t in all_tracks if t.length >= cfg.motility.min_track_length]
        for t in valid:
            t.metrics = compute_track_metrics(t)
        result["tracking"] = {
            "total_tracks": len(all_tracks),
            "valid_tracks": len(valid),
            "min_track_length": cfg.motility.min_track_length,
            "max_distance_px": cfg.tracking_max_distance,
            "mean_track_length": round(statistics.mean(t.length for t in valid), 2) if valid else 0.0,
        }
        end(current, "completed" if valid else "warning",
            f"{len(all_tracks)} tracks, {len(valid)} with ≥ {cfg.motility.min_track_length} frames" if valid
            else f"No tracks reached {cfg.motility.min_track_length} frames.")

        # 6. Motility.
        current = begin("motility")
        for t in valid:
            t.motility_class = classify_track(t.metrics, cfg.motility)
        mot = summarize_motility([t.motility_class for t in valid], [t.metrics for t in valid])
        mot["config"] = cfg.motility.to_dict()
        result["motility"] = mot
        result["tracks"] = [
            {"id": t.id, "start_frame": t.points[0].frame_index, "end_frame": t.points[-1].frame_index,
             "length": t.length, "motility_class": t.motility_class, **t.metrics}
            for t in valid
        ]
        end(current, "completed" if valid else "warning",
            f"{mot['motile_percent']}% motile ({mot['progressive_percent']}% progressive)" if valid else "No tracks to classify.")

        # 7. Morphology — features from the real blob contour at each track's highest-score detection.
        current = begin("morphology")
        if not cfg.enable_morphology:
            end(current, "skipped", "Disabled in configuration.")
            result["morphology"] = None
        else:
            objects = []
            for t in valid:
                best = max((out.detections[p.det] for p in t.points), key=lambda d: d.score)
                objects.append({"track_id": t.id, "category": classify_morphology(best.features, cfg.morphology),
                                "features": {k: round(v, 4) if isinstance(v, float) else v for k, v in best.features.items()}})
            mor = summarize_morphology(objects)
            mor["config"] = cfg.morphology.to_dict()
            mor["objects"] = objects
            result["morphology"] = mor
            end(current, "completed" if objects else "warning",
                f"{len(objects)} heads characterised" if objects else "No tracked objects to characterise.")

        # 8. Aggregation + evaluation.
        current = begin("statistical_aggregation")
        result["aggregation"] = {
            "count": {"mean": round(statistics.mean(counts), 3), "std": round(statistics.pstdev(counts), 3),
                      "note": "Detections per frame; frame-level counts are not unique cells."},
            "concentration": {"status": "Not estimated — requires chamber depth and microscope calibration.", "value": None},
            "viability": {"status": "Not directly estimated from the current video modality.", "value": None},
        }
        result["evaluation"] = _evaluate(frames, per_frame, ground_truth, cfg, valid)
        eval_msg = (f"GT F1={result['evaluation']['detection']['f1']:.3f} on {result['evaluation']['detection']['frames_evaluated']} frames"
                    if result["evaluation"].get("detection") else "no ground truth for this video — evaluation not computed")
        end(current, "completed", f"count statistics computed; {eval_msg}")

        # 9. Visualization.
        current = begin("visualization")
        _render_figures(result, figures, frames, per_frame, valid, ground_truth)
        end(current, "completed", f"{len(figures)} figures rendered")

        # 10. LLM interpretation runs before the report so the report can include it.
        llm_stage = by_name["llm_interpretation"]
        if not cfg.enable_llm or interpreter is None:
            result["interpretation"] = Interpretation("LLM interpretation disabled.", "disabled").to_dict()
            skip("llm_interpretation", "Disabled in configuration.")
        else:
            current = begin("llm_interpretation")
            interp = interpreter.generate(result)
            result["interpretation"] = interp.to_dict()
            end(llm_stage, "completed" if interp.source == "groq" else "warning",
                f"Generated by {interp.model}" if interp.source == "groq" else f"Template fallback used — {interp.reason}")

        # 11. Report.
        current = begin("report_generation")
        report = build_report(result)
        result["report"] = report
        out.report_json = report_to_json(report)
        out.report_csv = report_to_csv(report)
        out.report_pdf = report_to_pdf(report, {k: v for k, v in figures.items() if not k.startswith("Preprocessing")})
        end(current, "completed", "14-section report; JSON, CSV and PDF exports ready")
        current = None
    except Exception as exc:  # noqa: BLE001 — every stage failure is surfaced, never swallowed
        if current is not None:
            end(current, "failed", getattr(exc, "message", None) or str(exc) or type(exc).__name__)
            result["error"] = {"stage": current.name, "type": type(exc).__name__, "message": current.message,
                               "code": getattr(exc, "code", None), "trace": traceback.format_exc(limit=3)}
        for s in stages:
            if s.status in ("queued", "processing"):
                s.status, s.message = "skipped", "Not run — an earlier stage failed."
        result["status"] = "failed"
        emit()
        return out

    statuses = {s.status for s in stages}
    result["status"] = "warning" if "warning" in statuses else "completed"
    emit()
    return out


def _evaluate(frames, per_frame, gt: GroundTruth | None, cfg: AnalysisConfig, valid_tracks: list[Track]) -> dict:
    if gt is None:
        return {"mode": "not_available", "reason": "Ground-truth annotations were not supplied for this video.",
                "detection": None}
    pred_by_frame, gt_by_frame, sample_for_source = {}, {}, {}
    for f, dets in zip(frames, per_frame):
        if f.source_index < gt.max_frame and f.source_index in gt.frames:
            gt_by_frame[f.source_index] = [b[:4] for b in gt.frames[f.source_index]]
            pred_by_frame[f.source_index] = [(d.bbox, d.score) for _, d in dets]
            sample_for_source[f.source_index] = f
    if not gt_by_frame:
        return {"mode": "not_available", "reason": "The analysed window does not overlap the annotated frames.",
                "detection": None, "source": gt.source}
    det_eval = evaluate_detections(pred_by_frame, gt_by_frame, iou_threshold=0.3)

    # Motility from the annotated tracks, classified with the SAME rules on the SAME frames.
    gt_tracks: dict[int, Track] = {}
    for src in sorted(gt_by_frame):
        f = sample_for_source[src]
        for x, y, w, h, _cls, tid in gt.frames[src]:
            gt_tracks.setdefault(int(tid), Track(id=int(tid))).points.append(
                TrackPoint(f.sample_index, f.timestamp_s, x + w / 2, y + h / 2, -1))
    gt_valid = [t for t in gt_tracks.values() if t.length >= cfg.motility.min_track_length]
    gt_metrics = [compute_track_metrics(t) for t in gt_valid]
    gt_mot = summarize_motility([classify_track(m, cfg.motility) for m in gt_metrics], gt_metrics)
    ours = summarize_motility([t.motility_class for t in valid_tracks], [t.metrics for t in valid_tracks])
    keys = ("progressive_percent", "non_progressive_percent", "immotile_percent")
    comparison = None
    if gt_mot["total"] and ours["total"]:
        diffs = {k: round(abs(gt_mot[k] - ours[k]), 2) for k in keys}
        comparison = {"gt": gt_mot, "pipeline": {k: ours[k] for k in keys}, "abs_diff_pp": diffs,
                      "mae_pp": round(sum(diffs.values()) / 3, 2)}
    return {"mode": "experimental_evaluation", "source": gt.source, "detection": det_eval,
            "motility_comparison": comparison}


def _render_figures(result, figures, frames, per_frame, valid, gt: GroundTruth | None) -> None:
    mid_i = len(frames) // 2
    mid = frames[mid_i]
    gt_boxes = gt.frames.get(mid.source_index) if gt and mid.source_index < gt.max_frame else None
    figures["Detection overlay (yellow = detector" + (", blue = expert annotation" if gt_boxes else "") + ")"] = \
        viz.detection_overlay(mid.image, [d for _, d in per_frame[mid_i]], gt_boxes)
    figures["Trajectories (green = progressive, orange = non-progressive, red = immotile)"] = \
        viz.trajectory_overlay(frames[-1].image, valid)
    mot = result["motility"]
    figures["Motility distribution"] = viz.bar_chart(
        ["progressive", "non-progressive", "immotile"],
        [mot["progressive_percent"], mot["non_progressive_percent"], mot["immotile_percent"]],
        "Motility classes (heuristic)", "% of tracks",
        [viz.CLASS_COLORS_HEX["progressive"], viz.CLASS_COLORS_HEX["non_progressive"], viz.CLASS_COLORS_HEX["immotile"]])
    figures["Curvilinear velocity (VCL) distribution"] = viz.histogram(
        [t.metrics["vcl"] for t in valid], "VCL per track", "px / s (uncalibrated)")
    if result.get("morphology"):
        pct = result["morphology"]["percent"]
        figures["Morphology categories"] = viz.bar_chart(
            [k.replace("_", " ") for k in pct], list(pct.values()), "Image-derived head categories", "% of heads")
    ts = [f.timestamp_s for f in frames]
    gt_counts = None
    if gt:
        gt_counts = [float(len(gt.frames[f.source_index])) if f.source_index < gt.max_frame and f.source_index in gt.frames
                     else float("nan") for f in frames]
    figures["Detections per frame"] = viz.line_chart(
        ts, [float(len(p)) for p in per_frame], "Objects per frame", "time (s)", "count",
        gt_counts, "detector", "expert annotation" if gt_counts else "")
    det_eval = (result.get("evaluation") or {}).get("detection")
    if det_eval and det_eval.get("pr_curve"):
        figures["Precision–recall curve vs. ground truth"] = viz.pr_curve_chart(
            [tuple(p) for p in det_eval["pr_curve"]], det_eval.get("average_precision"), det_eval["iou_threshold"])
