"""HTTP DTOs for /api/analysis endpoints (spec §40)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from trinetra.api.db.analysis import Analysis
from trinetra.api.db.detection import Detection, DetectionSummary
from trinetra.api.db.evaluation import EvaluationResult
from trinetra.api.db.frame import FrameSample
from trinetra.api.db.morphology import MorphologyResult
from trinetra.api.db.motility import MotilityConfig, MotilityResult
from trinetra.api.db.pipeline import PipelineStatus
from trinetra.api.db.track import Track


class AnalysisCreateRequest(BaseModel):
    """Request body for ``POST /api/analysis``.

    ``sampling_fps`` and ``max_frames`` mirror the Phase 0 config
    defaults but the user can override per-run from the UI.
    """

    model_config = ConfigDict(extra="forbid")

    video_id: UUID
    sampling_fps: int = Field(default=5, ge=1, le=60)
    max_frames: int = Field(default=500, ge=1, le=10_000)
    enable_morphology: bool = Field(default=True)
    enable_llm_interpretation: bool = Field(default=False)
    detection_threshold: float = Field(default=0.5, ge=0.0, le=1.0)
    tracking_distance_px: float = Field(default=60.0, gt=0.0)
    min_track_length: int = Field(default=3, ge=1)


class AnalysisCreateResponse(BaseModel):
    """Response body for ``POST /api/analysis``."""

    model_config = ConfigDict(extra="forbid")

    analysis_id: UUID
    status: str = "queued"


class AnalysisReadResponse(BaseModel):
    """Response body for ``GET /api/analysis/{id}``."""

    model_config = ConfigDict(extra="forbid")

    analysis: Analysis


class AnalysisStatusResponse(BaseModel):
    """Response body for ``GET /api/analysis/{id}/status``."""

    model_config = ConfigDict(extra="forbid")

    pipeline: PipelineStatus


class FramesResponse(BaseModel):
    """Response body for ``GET /api/analysis/{id}/frames``."""

    model_config = ConfigDict(extra="forbid")

    frames: list[FrameSample]


class DetectionsResponse(BaseModel):
    """Response body for ``GET /api/analysis/{id}/detections``."""

    model_config = ConfigDict(extra="forbid")

    detections: list[Detection]
    summary: DetectionSummary | None = None


class TracksResponse(BaseModel):
    """Response body for ``GET /api/analysis/{id}/tracks``."""

    model_config = ConfigDict(extra="forbid")

    tracks: list[Track]


class MotilityResponse(BaseModel):
    """Response body for ``GET /api/analysis/{id}/motility``."""

    model_config = ConfigDict(extra="forbid")

    motility: MotilityResult
    config: MotilityConfig


class MorphologyResponse(BaseModel):
    """Response body for ``GET /api/analysis/{id}/morphology``."""

    model_config = ConfigDict(extra="forbid")

    morphology: MorphologyResult


class MetricsResponse(BaseModel):
    """Response body for ``GET /api/analysis/{id}/metrics``."""

    model_config = ConfigDict(extra="forbid")

    evaluation: EvaluationResult


class AnalysisListItem(BaseModel):
    """Compact summary used in the history list (Phase 22 endpoint)."""

    model_config = ConfigDict(extra="forbid")

    analysis_id: UUID
    video_filename: str
    status: str
    created_at: datetime
