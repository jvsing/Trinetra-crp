"""FrameSample model (spec §42)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class FrameSample(BaseModel):
    """A single frame extracted from a video at a known timestamp.

    Frames are written to disk under ``data/frames/{analysis_id}/`` as
    JPEG quality 90. ``preprocessing_applied`` is a free-form list of
    operation names so the UI can show what was done to the image
    before detection.
    """

    model_config = ConfigDict(extra="forbid")

    index: int = Field(..., ge=0, description="0-based sample index.")
    timestamp_s: float = Field(..., ge=0.0)
    path: str = Field(..., description="Filesystem path to the JPEG.")
    width: int = Field(..., gt=0)
    height: int = Field(..., gt=0)
    preprocessing_applied: list[str] = Field(
        default_factory=list,
        description="Names of preprocessing ops applied, in order.",
    )
