"""Background job runner for the FastAPI backend.

``run_pipeline_job`` executes the real 11-stage pipeline
(``trinetra.pipeline.runner.run_analysis``) for a persisted analysis, mirrors
each stage's live status into the ``pipeline_stages`` table, and stores the
results and report exports on the analysis row. Stage statuses are exactly
what the pipeline reports — nothing is marked ``completed`` unless it ran.
"""

from __future__ import annotations

import json
from typing import Literal
from uuid import UUID

from sqlmodel import Session

from trinetra.config import get_settings
from trinetra.api.db._source import AnalysisStatus
from trinetra.api.persistence import (
    get_analysis,
    get_engine,
    get_video,
    list_stages,
    save_analysis,
    seed_pipeline_stages,
    upsert_report_payload,
    utcnow,
)
from trinetra.pipeline.runner import STAGES

JobState = Literal["queued", "running", "completed", "failed"]

PIPELINE_STAGES: list[tuple[str, str]] = list(STAGES)
PIPELINE_STAGE_NAMES: list[str] = [slug for slug, _ in PIPELINE_STAGES]
STAGE_TITLES: dict[str, str] = dict(PIPELINE_STAGES)

_jobs: dict[str, JobState] = {}


def job_state(analysis_id: UUID | str) -> JobState | None:
    return _jobs.get(str(analysis_id))


def seed_job(session: Session, analysis_id: UUID | str) -> None:
    """Persist 11 queued stages and mark the in-memory job as queued."""
    aid = str(analysis_id)
    seed_pipeline_stages(session, aid, PIPELINE_STAGE_NAMES)
    _jobs[aid] = "queued"


def run_pipeline_job(analysis_id: UUID | str) -> None:
    """Background task: run the real pipeline and persist per-stage status + results."""
    from trinetra.pipeline.detection import DetectorParams
    from trinetra.pipeline.llm import ReportInterpreter
    from trinetra.pipeline.motility import MotilityConfig
    from trinetra.pipeline.runner import AnalysisConfig, run_analysis

    aid = str(analysis_id)
    _jobs[aid] = "running"
    settings = get_settings()
    with Session(get_engine()) as session:
        analysis = get_analysis(session, aid)
        video = get_video(session, analysis.video_id) if analysis else None
        if analysis is None or video is None:
            _jobs[aid] = "failed"
            return
        analysis.status = AnalysisStatus.PROCESSING.value
        save_analysis(session, analysis)
        stage_rows = {row.name: row for row in list_stages(session, aid)}

        def on_progress(stages) -> None:
            for s in stages:
                row = stage_rows.get(s.name)
                if row is None or row.status == s.status and row.message == s.message:
                    continue
                row.status = s.status
                row.message = s.message or None
                row.progress = 1.0 if s.status in ("completed", "warning", "failed", "skipped") else 0.0
                if s.status == "processing" and row.started_at is None:
                    row.started_at = utcnow()
                if s.status in ("completed", "warning", "failed", "skipped"):
                    row.finished_at = utcnow()
                session.add(row)
            session.commit()

        cfg = AnalysisConfig(
            sampling_fps=float(analysis.sampling_fps),
            max_frames=int(analysis.max_frames),
            detector_params=DetectorParams(),
            tracking_max_distance=float(analysis.tracking_distance_px),
            motility=MotilityConfig(min_track_length=int(analysis.min_track_length)),
            enable_morphology=bool(analysis.enable_morphology),
            enable_llm=bool(analysis.enable_llm_interpretation),
        )
        interpreter = ReportInterpreter(settings.groq_api_key, settings.groq_model, settings.groq_endpoint)
        output = run_analysis(video.stored_path, video.filename, cfg, None, interpreter, on_progress, analysis_id=aid)
        r = output.result

        analysis.frames_json = json.dumps(r.get("frames"))
        analysis.detections_json = json.dumps({"summary": r.get("detection"),
                                               "items": [d.to_dict() for d in output.detections]})
        analysis.tracks_json = json.dumps(r.get("tracks") or [])
        analysis.motility_json = json.dumps(r.get("motility"))
        analysis.morphology_json = json.dumps(r.get("morphology"))
        analysis.metrics_json = json.dumps({"evaluation": r.get("evaluation"), "aggregation": r.get("aggregation")})
        analysis.status = {"completed": AnalysisStatus.COMPLETED, "warning": AnalysisStatus.WARNING}.get(
            r["status"], AnalysisStatus.FAILED).value
        analysis.error_message = (r.get("error") or {}).get("message")
        analysis.finished_at = utcnow()
        save_analysis(session, analysis)
        if r.get("report"):
            upsert_report_payload(session, aid, r["report"], output.report_pdf, output.report_csv,
                                  (r.get("interpretation") or {}))
        _jobs[aid] = "completed" if r["status"] != "failed" else "failed"
