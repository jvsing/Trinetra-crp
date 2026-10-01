"""Analysis aggregate model (spec §39)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ._source import AnalysisMode, AnalysisStatus


class Analysis(BaseModel):
    """Top-level handle for a single end-to-end run.

    Created the moment the user presses "Start Analysis" on the upload
    page; lives until the user deletes it. All sub-resources (frames,
    detections, tracks, report) reference it by ``analysis_id``.
    """

    model_config = ConfigDict(extra="forbid", frozen=False)

    id: UUID = Field(..., description="Stable identifier for the run.")
    video_id: UUID = Field(..., description="Reference to the uploaded video.")
    mode: AnalysisMode = Field(
        default=AnalysisMode.RESEARCH_DEMONSTRATION,
        description="Research demonstration vs experimental with GT.",
    )
    status: AnalysisStatus = Field(
        default=AnalysisStatus.QUEUED,
        description="Coarse pipeline status.",
    )
    sampling_fps: int = Field(default=5, ge=1, le=60)
    max_frames: int = Field(default=500, ge=1, le=10_000)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    finished_at: datetime | None = Field(default=None)
    error_message: str | None = Field(
        default=None,
        description="Populated when status == FAILED.",
    )
