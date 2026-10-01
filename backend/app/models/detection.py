"""Detection model (spec §13, §14, §44)."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ._source import SourceType


class Detection(BaseModel):
    """A single sperm-candidate detection in one frame.

    Every detection is tagged with ``source_type`` so the UI can label
    values honestly (spec §44). ``bbox`` uses (x, y, w, h) in pixel
    coordinates — top-left origin.
    """

    model_config = ConfigDict(extra="forbid")

    id: UUID
    frame_index: int = Field(..., ge=0)
    bbox: tuple[int, int, int, int] = Field(
        ...,
        description="(x, y, width, height) in pixels; top-left origin.",
    )
    confidence: float = Field(..., ge=0.0, le=1.0)
    source_type: SourceType = Field(
        default=SourceType.DEMO,
        description="Provenance of this detection.",
    )
    method: str | None = Field(
        default=None,
        description="Human-readable description, e.g. 'demo_cv:adaptive+cc'.",
    )

    @model_validator(mode="after")
    def _bbox_non_negative(self) -> "Detection":
        x, y, w, h = self.bbox
        if x < 0 or y < 0 or w < 0 or h < 0:
            raise ValueError("bbox components must be non-negative")
        return self


class DetectionSummary(BaseModel):
    """Aggregate counts over a list of detections."""

    model_config = ConfigDict(extra="forbid")

    total: int = Field(..., ge=0)
    frames_processed: int = Field(..., ge=0)
    objects_per_frame: float = Field(..., ge=0.0)
    mean_confidence: float = Field(..., ge=0.0, le=1.0)
    min_confidence: float = Field(..., ge=0.0, le=1.0)
    max_confidence: float = Field(..., ge=0.0, le=1.0)
    source_type: SourceType = SourceType.DEMO
