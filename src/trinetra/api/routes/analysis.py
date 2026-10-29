"""Analysis endpoints (spec §40). Sub-resources return real pipeline output once the run finishes."""

from __future__ import annotations

import json
from uuid import UUID, uuid5

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlmodel import Session

from trinetra.api.errors import not_found
from trinetra.config import get_settings
from trinetra.api.db._source import MotilityClass, SourceType
from trinetra.api.db.detection import Detection, DetectionSummary
from trinetra.api.db.evaluation import EvaluationResult, MetricSet
from trinetra.api.db.frame import FrameSample
from trinetra.api.db.morphology import MorphologyResult
from trinetra.api.db.motility import MotilityConfig, MotilityResult
from trinetra.api.db.track import Track
from trinetra.api.schemas.analysis import (
    AnalysisCreateRequest,
    AnalysisCreateResponse,
    AnalysisListItem,
    AnalysisReadResponse,
    AnalysisStatusResponse,
    DetectionsResponse,
    FramesResponse,
    MetricsResponse,
    MorphologyResponse,
    MotilityResponse,
    TracksResponse,
)
from trinetra.api import persistence
from trinetra.api.jobs import run_pipeline_job, seed_job

router = APIRouter(prefix="/analysis", tags=["analysis"])

PENDING = "pending — analysis has not finished"


def _require_analysis(session: Session, analysis_id: UUID):
    row = persistence.get_analysis(session, analysis_id)
    if row is None:
        raise not_found("Analysis", analysis_id)
    return row


def _load(raw: str | None):
    return json.loads(raw) if raw else None


@router.get("", response_model=list[AnalysisListItem], summary="Analysis history (newest first)")
def list_analyses(session: Session = Depends(persistence.get_session)) -> list[AnalysisListItem]:
    return [
        AnalysisListItem(analysis_id=UUID(a.id), video_filename=v.filename, status=a.status, created_at=a.created_at)
        for a, v in persistence.list_analyses(session)
    ]


@router.post("", response_model=AnalysisCreateResponse, summary="Create an analysis and run the pipeline in the background")
@router.post("/", response_model=AnalysisCreateResponse, include_in_schema=False)
def create_analysis(
    payload: AnalysisCreateRequest,
    background_tasks: BackgroundTasks,
    session: Session = Depends(persistence.get_session),
) -> AnalysisCreateResponse:
    video = persistence.get_video(session, payload.video_id)
    if video is None:
        raise not_found("Video", payload.video_id)
    row = persistence.create_analysis(
        session,
        video_id=payload.video_id,
        sampling_fps=payload.sampling_fps,
        max_frames=payload.max_frames,
        enable_morphology=payload.enable_morphology,
        enable_llm_interpretation=payload.enable_llm_interpretation,
        detection_threshold=payload.detection_threshold,
        tracking_distance_px=payload.tracking_distance_px,
        min_track_length=payload.min_track_length,
    )
    seed_job(session, row.id)
    if get_settings().run_pipeline_on_create:
        background_tasks.add_task(run_pipeline_job, row.id)
    return AnalysisCreateResponse(analysis_id=UUID(row.id), status="queued")


@router.get("/{analysis_id}", response_model=AnalysisReadResponse, summary="Fetch an analysis aggregate")
def get_analysis(analysis_id: UUID, session: Session = Depends(persistence.get_session)) -> AnalysisReadResponse:
    return AnalysisReadResponse(analysis=persistence.analysis_to_model(_require_analysis(session, analysis_id)))


@router.get("/{analysis_id}/status", response_model=AnalysisStatusResponse, summary="Pipeline stage snapshot (polling)")
def get_analysis_status(analysis_id: UUID, session: Session = Depends(persistence.get_session)) -> AnalysisStatusResponse:
    _require_analysis(session, analysis_id)
    return AnalysisStatusResponse(pipeline=persistence.pipeline_status_for(session, analysis_id))


@router.get("/{analysis_id}/frames", response_model=FramesResponse, summary="Sampled frame index (frames are not stored on disk)")
def get_analysis_frames(analysis_id: UUID, session: Session = Depends(persistence.get_session)) -> FramesResponse:
    row = _require_analysis(session, analysis_id)
    frames = _load(row.frames_json) or {}
    video = persistence.get_video(session, row.video_id)
    fps = video.fps if video else 1.0
    return FramesResponse(frames=[
        FrameSample(index=i, timestamp_s=src / fps, path=f"{video.stored_path}#frame={src}" if video else "",
                    width=video.width if video else 1, height=video.height if video else 1,
                    preprocessing_applied=["grayscale", "gaussian_blur", "white_tophat"])
        for i, src in enumerate(frames.get("source_indices", []))
    ])


@router.get("/{analysis_id}/detections", response_model=DetectionsResponse, summary="Detections (trained model, or the classical fallback)")
def get_analysis_detections(analysis_id: UUID, session: Session = Depends(persistence.get_session)) -> DetectionsResponse:
    row = _require_analysis(session, analysis_id)
    data = _load(row.detections_json)
    if not data:
        return DetectionsResponse(detections=[], summary=None)
    items = data["items"]
    method = (data.get("summary") or {}).get("method")
    dets = [Detection(id=uuid5(UUID(row.id), f"det-{i}"), frame_index=d["frame_index"], bbox=(d["x"], d["y"], d["w"], d["h"]),
                      confidence=d["score"], source_type=SourceType.REAL, method=method) for i, d in enumerate(items)]
    s = data["summary"]
    scores = [d["score"] for d in items]
    summary = DetectionSummary(total=s["total"], frames_processed=len(s["per_frame"]), objects_per_frame=s["mean_per_frame"],
                               mean_confidence=s["score_mean"] or 0.0, min_confidence=min(scores, default=0.0),
                               max_confidence=max(scores, default=0.0), source_type=SourceType.REAL)
    return DetectionsResponse(detections=dets, summary=summary)


@router.get("/{analysis_id}/tracks", response_model=TracksResponse, summary="Tracks with kinematics (px/s)")
def get_analysis_tracks(analysis_id: UUID, session: Session = Depends(persistence.get_session)) -> TracksResponse:
    row = _require_analysis(session, analysis_id)
    tracks = _load(row.tracks_json) or []
    return TracksResponse(tracks=[
        Track(id=uuid5(UUID(row.id), f"track-{t['id']}"), start_frame=t["start_frame"], end_frame=t["end_frame"], length=t["length"],
              positions=[], mean_speed=t["vcl"], max_speed=t["max_speed"],
              path_length=t["path_length"], displacement=t["displacement"], straightness=t["straightness"],
              motility_class=MotilityClass(t["motility_class"]), source_type=SourceType.REAL)
        for t in tracks
    ])


@router.get("/{analysis_id}/motility", response_model=MotilityResponse, summary="Motility (heuristic classes, px/s)")
def get_analysis_motility(analysis_id: UUID, session: Session = Depends(persistence.get_session)) -> MotilityResponse:
    row = _require_analysis(session, analysis_id)
    m = _load(row.motility_json)
    cfg = MotilityConfig(min_track_len=row.min_track_length)
    if not m:
        zero = dict(motile=0.0, motile_percent=0.0, progressive_value=0.0, progressive_percent=0.0, non_progressive_value=0.0,
                    non_progressive_percent=0.0, immotility_value=0.0, immotility_percent=0.0)
        return MotilityResponse(motility=MotilityResult(total=0, progressive=0, non_progressive=0, immotile=0, method=PENDING, **zero),
                                config=cfg)
    result = MotilityResult(
        total=m["total"], progressive=m["progressive"], non_progressive=m["non_progressive"], immotile=m["immotile"],
        motile=m["motile_percent"] / 100, motile_percent=m["motile_percent"],
        progressive_value=m["progressive_percent"] / 100, progressive_percent=m["progressive_percent"],
        non_progressive_value=m["non_progressive_percent"] / 100, non_progressive_percent=m["non_progressive_percent"],
        immotility_value=m["immotile_percent"] / 100, immotility_percent=m["immotile_percent"],
        mean_velocity_pixels_per_s=m["mean_vcl_px_s"], mean_straightness=m["mean_straightness"], source_type=SourceType.REAL,
        method="CASA-style heuristic thresholds on VSL/VCL/straightness: " + json.dumps(m["config"]),
    )
    return MotilityResponse(motility=result, config=cfg)


@router.get("/{analysis_id}/morphology", response_model=MorphologyResponse, summary="Image-derived head categories")
def get_analysis_morphology(analysis_id: UUID, session: Session = Depends(persistence.get_session)) -> MorphologyResponse:
    row = _require_analysis(session, analysis_id)
    m = _load(row.morphology_json)
    if not m:
        return MorphologyResponse(morphology=MorphologyResult(total=0, method=PENDING if row.status in ("queued", "processing")
                                                              else "morphology disabled or no objects"))
    c, p = m["counts"], m["percent"]
    return MorphologyResponse(morphology=MorphologyResult(
        total=m["total"], **{k: c[k] for k in c}, **{f"{k}_percent": p[k] for k in p},
        mean_area=m["mean_area"], mean_aspect_ratio=m["mean_aspect_ratio"], mean_circularity=m["mean_circularity"],
        mean_solidity=min(1.0, m["mean_solidity"]), source_type=SourceType.REAL,
        method="Contour geometry of detected head blobs; geometric heuristic, not WHO morphology",
    ))


@router.get("/{analysis_id}/metrics", response_model=MetricsResponse, summary="Evaluation metrics (only with ground truth)")
def get_analysis_metrics(analysis_id: UUID, session: Session = Depends(persistence.get_session)) -> MetricsResponse:
    row = _require_analysis(session, analysis_id)
    data = _load(row.metrics_json) or {}
    ev = data.get("evaluation") or {}
    d = ev.get("detection")
    if not d:
        return MetricsResponse(evaluation=EvaluationResult(
            mode="demonstration_metrics", experimental_available=False,
            pr_curve_unavailable_reason="Evaluation curve unavailable: ground-truth annotations not supplied."))
    return MetricsResponse(evaluation=EvaluationResult(
        mode="experimental_evaluation", experimental_available=True,
        metrics=MetricSet(precision=d["precision"], recall=d["recall"], f1=d["f1"], sensitivity=d["recall"],
                          iou=d["mean_iou_matched"], map=d["average_precision"], mae=d["count_mae"], rmse=d["count_rmse"],
                          r2=d["count_r2"], source_type=SourceType.REFERENCE),
        pr_curve_points=[(p, r) for r, p in d["pr_curve"]],
    ))
