"""Pipeline stage model (spec §10, §54)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ._source import StageStatus


class PipelineStage(BaseModel):
    """One step in the 11-stage analysis pipeline.

    Progress is 0..1 inclusive. ``message`` is a free-form human-readable
    description that the UI can render when the stage is in
    ``PROCESSING`` or in a failure state.
    """

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    status: StageStatus = StageStatus.QUEUED
    progress: float = Field(default=0.0, ge=0.0, le=1.0)
    message: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None


class PipelineStatus(BaseModel):
    """A point-in-time snapshot of the full pipeline for one analysis."""

    model_config = ConfigDict(extra="forbid")

    analysis_id: UUID
    stages: list[PipelineStage] = Field(default_factory=list)
    overall_progress: float = Field(default=0.0, ge=0.0, le=1.0)
