"""Track model (spec §15, §18)."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ._source import MotilityClass, SourceType


class TrackPosition(BaseModel):
    """A single (frame, x, y) centroid sample on a track."""

    model_config = ConfigDict(extra="forbid")

    frame_index: int = Field(..., ge=0)
    x: float
    y: float


class Track(BaseModel):
    """A multi-frame track linking detections across time.

    ``mean_speed`` / ``max_speed`` are in **pixels per second** unless
    the analysis has a calibration source — µm/s is never claimed.
    ``straightness`` is clamped to [0, 1].
    """

    model_config = ConfigDict(extra="forbid")

    id: UUID
    start_frame: int = Field(..., ge=0)
    end_frame: int = Field(..., ge=0)
    length: int = Field(..., ge=1, description="Number of frames.")
    positions: list[TrackPosition] = Field(default_factory=list)
    mean_speed: float = Field(
        default=0.0,
        ge=0.0,
        description="Mean velocity in pixels/second.",
    )
    max_speed: float = Field(default=0.0, ge=0.0)
    path_length: float = Field(default=0.0, ge=0.0)
    displacement: float = Field(default=0.0, ge=0.0)
    straightness: float = Field(default=0.0, ge=0.0, le=1.0)
    motility_class: MotilityClass = MotilityClass.IMMOTILE
    source_type: SourceType = SourceType.DEMO
