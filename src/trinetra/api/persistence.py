"""SQLite persistence via SQLModel (Phase 2, spec §39–§40).

Tables mirror the Pydantic domain models in ``trinetra.api.db`` but live
separately so the HTTP contract stays a pure Pydantic v2 library
(``from trinetra.api.db import *`` is unaffected). Nested results that later
phases will compute (frames, detections, tracks, …) are stored as JSON
blobs and start empty.

The SQLite file lives at ``data/cache/semenvision.db`` (overridable via
``DB_PATH``). Schema is created with ``SQLModel.metadata.create_all`` on
startup — no Alembic yet; that remains out of scope for the prototype.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from pydantic import NaiveDatetime
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Field, Session, SQLModel, create_engine, select

from trinetra.config import get_settings
from trinetra.api.db.analysis import Analysis
from trinetra.api.db.pipeline import PipelineStage, PipelineStatus
from trinetra.api.db.report import Report, ReportSection
from trinetra.api.db.video import VideoMetadata
from trinetra.api.db._source import AnalysisMode, AnalysisStatus, StageStatus


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def utcnow() -> datetime:
    """Naive UTC timestamp (SQLite DateTime has no timezone).

    Columns are annotated ``NaiveDatetime`` so newer SQLModel versions, which
    otherwise require timezone-aware values, accept them.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _as_str(value: UUID | str) -> str:
    return str(value)


def dumps(payload: Any) -> str:
    return json.dumps(payload, default=str)


def loads(raw: str | None, default: Any = None) -> Any:
    if not raw:
        return default
    return json.loads(raw)


# ---------------------------------------------------------------------------
# Table models
# ---------------------------------------------------------------------------


class VideoRecord(SQLModel, table=True):
    """Uploaded microscopy video + stub/real metadata."""

    __tablename__ = "videos"

    id: str = Field(primary_key=True)
    filename: str
    stored_path: str
    size_bytes: int = 0
    duration_s: float = 0.0
    width: int = 640
    height: int = 480
    fps: float = 50.0
    frame_count: int = 0
    codec: str = "unknown"
    created_at: NaiveDatetime = Field(default_factory=utcnow)


class AnalysisRecord(SQLModel, table=True):
    """One end-to-end analysis run."""

    __tablename__ = "analyses"

    id: str = Field(primary_key=True)
    video_id: str = Field(foreign_key="videos.id", index=True)
    mode: str = Field(default=AnalysisMode.RESEARCH_DEMONSTRATION.value)
    status: str = Field(default=AnalysisStatus.QUEUED.value, index=True)
    sampling_fps: int = 5
    max_frames: int = 500
    enable_morphology: bool = True
    enable_llm_interpretation: bool = False
    detection_threshold: float = 0.5
    tracking_distance_px: float = 60.0
    min_track_length: int = 3
    created_at: NaiveDatetime = Field(default_factory=utcnow)
    finished_at: NaiveDatetime | None = None
    error_message: str | None = None
    # JSON blobs filled by later phases; Phase 2 leaves them null.
    frames_json: str | None = None
    detections_json: str | None = None
    tracks_json: str | None = None
    motility_json: str | None = None
    morphology_json: str | None = None
    metrics_json: str | None = None


class PipelineStageRecord(SQLModel, table=True):
    """One of the 11 pipeline stages for an analysis (spec §10)."""

    __tablename__ = "pipeline_stages"

    id: int | None = Field(default=None, primary_key=True)
    analysis_id: str = Field(foreign_key="analyses.id", index=True)
    name: str
    ordinal: int
    status: str = Field(default=StageStatus.QUEUED.value)
    progress: float = 0.0
    message: str | None = None
    started_at: NaiveDatetime | None = None
    finished_at: NaiveDatetime | None = None


class ReportRecord(SQLModel, table=True):
    """Generated report for one analysis (sections + PDF/CSV exports)."""

    __tablename__ = "reports"

    id: str = Field(primary_key=True)
    analysis_id: str = Field(foreign_key="analyses.id", index=True, unique=True)
    sections_json: str = Field(default="[]")
    generated_at: NaiveDatetime = Field(default_factory=utcnow)
    llm_interpretation: str | None = None
    llm_error: str | None = None
    report_json: str | None = None
    report_csv: str | None = None
    report_pdf: bytes | None = None
    prototype_disclaimer: str = (
        "RESEARCH PROTOTYPE — outputs are produced by a deterministic "
        "demonstration engine and are NOT clinically validated."
    )


# ---------------------------------------------------------------------------
# Engine / session
# ---------------------------------------------------------------------------


_engine: Engine | None = None


def sqlite_url(path: Path) -> str:
    """Build a SQLAlchemy SQLite URL that works on Windows absolute paths."""
    if str(path) == ":memory:" or path.name == ":memory:":
        return "sqlite://"
    return "sqlite:///" + path.resolve().as_posix()


def get_engine() -> Engine:
    """Process-wide engine. Created lazily against ``settings.db_path``."""
    global _engine
    if _engine is None:
        settings = get_settings()
        settings.db_path.parent.mkdir(parents=True, exist_ok=True)
        connect_args: dict[str, Any] = {"check_same_thread": False}
        kwargs: dict[str, Any] = {"connect_args": connect_args}
        # ``:memory:`` needs a static pool so all sessions share one DB.
        if settings.db_path.name == ":memory:" or str(settings.db_path) == ":memory:":
            kwargs["poolclass"] = StaticPool
        _engine = create_engine(sqlite_url(settings.db_path), **kwargs)
    return _engine


def reset_engine() -> None:
    """Dispose the process-wide engine. Used by tests to isolate DBs."""
    global _engine
    if _engine is not None:
        _engine.dispose()
        _engine = None


def init_db() -> None:
    """Create tables if they do not exist. Called at app startup."""
    engine = get_engine()
    SQLModel.metadata.create_all(engine)


def get_session() -> Iterator[Session]:
    """FastAPI dependency: one Session per request."""
    with Session(get_engine()) as session:
        yield session


# ---------------------------------------------------------------------------
# Domain mappers
# ---------------------------------------------------------------------------


def video_to_metadata(row: VideoRecord) -> VideoMetadata:
    return VideoMetadata(
        id=UUID(row.id),
        filename=row.filename,
        size_bytes=row.size_bytes,
        duration_s=row.duration_s,
        width=row.width,
        height=row.height,
        fps=row.fps,
        frame_count=row.frame_count,
        codec=row.codec,
    )


def analysis_to_model(row: AnalysisRecord) -> Analysis:
    return Analysis(
        id=UUID(row.id),
        video_id=UUID(row.video_id),
        mode=AnalysisMode(row.mode),
        status=AnalysisStatus(row.status),
        sampling_fps=row.sampling_fps,
        max_frames=row.max_frames,
        created_at=row.created_at,
        finished_at=row.finished_at,
        error_message=row.error_message,
    )


def stage_to_model(row: PipelineStageRecord) -> PipelineStage:
    return PipelineStage(
        name=row.name,
        status=StageStatus(row.status),
        progress=row.progress,
        message=row.message,
        started_at=row.started_at,
        finished_at=row.finished_at,
    )


def pipeline_status_for(session: Session, analysis_id: UUID | str) -> PipelineStatus:
    aid = _as_str(analysis_id)
    rows = list_stages(session, aid)
    stages = [stage_to_model(r) for r in rows]
    overall = (
        sum(s.progress for s in stages) / len(stages) if stages else 0.0
    )
    return PipelineStatus(
        analysis_id=UUID(aid),
        stages=stages,
        overall_progress=round(overall, 4),
    )


def report_to_model(row: ReportRecord) -> Report:
    raw_sections = loads(row.sections_json, default=[])
    sections = [ReportSection.model_validate(s) for s in raw_sections]
    return Report(
        id=UUID(row.id),
        analysis_id=UUID(row.analysis_id),
        sections=sections,
        generated_at=row.generated_at,
        llm_interpretation=row.llm_interpretation,
        llm_error=row.llm_error,
        prototype_disclaimer=row.prototype_disclaimer,
    )


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------


def create_video(
    session: Session,
    *,
    video_id: UUID | str,
    filename: str,
    stored_path: str,
    size_bytes: int,
    duration_s: float = 0.0,
    width: int = 640,
    height: int = 480,
    fps: float = 50.0,
    frame_count: int = 0,
    codec: str = "unknown",
) -> VideoRecord:
    row = VideoRecord(
        id=_as_str(video_id),
        filename=filename,
        stored_path=stored_path,
        size_bytes=size_bytes,
        duration_s=duration_s,
        width=width,
        height=height,
        fps=fps,
        frame_count=frame_count,
        codec=codec,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def get_video(session: Session, video_id: UUID | str) -> VideoRecord | None:
    return session.get(VideoRecord, _as_str(video_id))


def create_analysis(
    session: Session,
    *,
    video_id: UUID | str,
    sampling_fps: int = 5,
    max_frames: int = 500,
    enable_morphology: bool = True,
    enable_llm_interpretation: bool = False,
    detection_threshold: float = 0.5,
    tracking_distance_px: float = 60.0,
    min_track_length: int = 3,
    analysis_id: UUID | str | None = None,
) -> AnalysisRecord:
    row = AnalysisRecord(
        id=_as_str(analysis_id or uuid4()),
        video_id=_as_str(video_id),
        sampling_fps=sampling_fps,
        max_frames=max_frames,
        enable_morphology=enable_morphology,
        enable_llm_interpretation=enable_llm_interpretation,
        detection_threshold=detection_threshold,
        tracking_distance_px=tracking_distance_px,
        min_track_length=min_track_length,
        status=AnalysisStatus.QUEUED.value,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def get_analysis(session: Session, analysis_id: UUID | str) -> AnalysisRecord | None:
    return session.get(AnalysisRecord, _as_str(analysis_id))


def save_analysis(session: Session, row: AnalysisRecord) -> AnalysisRecord:
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def seed_pipeline_stages(
    session: Session,
    analysis_id: UUID | str,
    stage_names: list[str],
) -> list[PipelineStageRecord]:
    """Insert all stages as ``queued`` (Phase 2 DoD)."""
    aid = _as_str(analysis_id)
    rows: list[PipelineStageRecord] = []
    for ordinal, name in enumerate(stage_names, start=1):
        row = PipelineStageRecord(
            analysis_id=aid,
            name=name,
            ordinal=ordinal,
            status=StageStatus.QUEUED.value,
            progress=0.0,
        )
        session.add(row)
        rows.append(row)
    session.commit()
    for row in rows:
        session.refresh(row)
    return rows


def list_stages(session: Session, analysis_id: UUID | str) -> list[PipelineStageRecord]:
    stmt = (
        select(PipelineStageRecord)
        .where(PipelineStageRecord.analysis_id == _as_str(analysis_id))
        .order_by(PipelineStageRecord.ordinal)
    )
    return list(session.exec(stmt).all())


def upsert_report(
    session: Session,
    *,
    analysis_id: UUID | str,
    sections: list[ReportSection],
    report_id: UUID | str | None = None,
) -> ReportRecord:
    aid = _as_str(analysis_id)
    existing = get_report_by_analysis(session, aid)
    payload = dumps([s.model_dump() for s in sections])
    if existing is not None:
        existing.sections_json = payload
        existing.generated_at = utcnow()
        session.add(existing)
        session.commit()
        session.refresh(existing)
        return existing
    row = ReportRecord(
        id=_as_str(report_id or uuid4()),
        analysis_id=aid,
        sections_json=payload,
        generated_at=utcnow(),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def get_report_by_analysis(
    session: Session, analysis_id: UUID | str
) -> ReportRecord | None:
    stmt = select(ReportRecord).where(
        ReportRecord.analysis_id == _as_str(analysis_id)
    )
    return session.exec(stmt).first()


def get_report(session: Session, report_id: UUID | str) -> ReportRecord | None:
    """Look up by report id, falling back to analysis id (spec §40 uses {id})."""
    rid = _as_str(report_id)
    row = session.get(ReportRecord, rid)
    if row is not None:
        return row
    return get_report_by_analysis(session, rid)


def save_report(session: Session, row: ReportRecord) -> ReportRecord:
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def upsert_report_payload(
    session: Session,
    analysis_id: UUID | str,
    report: dict,
    pdf: bytes,
    csv_text: str,
    interpretation: dict,
) -> ReportRecord:
    """Store a pipeline-generated report (spec §31) with its exports and LLM output."""
    sections = [
        ReportSection(title=s["title"], tables=[{"rows": s["rows"]}]) for s in report["sections"]
    ]
    row = upsert_report(session, analysis_id=analysis_id, sections=sections)
    row.report_json = dumps(report)
    row.report_csv = csv_text
    row.report_pdf = pdf
    if interpretation.get("source") == "groq":
        row.llm_interpretation, row.llm_error = interpretation.get("text"), None
    else:
        row.llm_interpretation = None
        row.llm_error = interpretation.get("reason") or interpretation.get("text")
    return save_report(session, row)


def list_analyses(session: Session, limit: int = 50) -> list[tuple[AnalysisRecord, VideoRecord]]:
    stmt = (
        select(AnalysisRecord, VideoRecord)
        .where(AnalysisRecord.video_id == VideoRecord.id)
        .order_by(AnalysisRecord.created_at.desc())
        .limit(limit)
    )
    return list(session.exec(stmt).all())
