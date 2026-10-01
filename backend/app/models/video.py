"""VideoMetadata model (spec §9)."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class VideoMetadata(BaseModel):
    """Metadata extracted from an uploaded microscopy video.

    Sourced from ``cv2.VideoCapture`` properties plus a stat call for
    the file size. Width / height / fps / codec are required to be
    plausible (positive); downstream stages depend on them.
    """

    model_config = ConfigDict(extra="forbid")

    id: UUID
    filename: str = Field(..., min_length=1, max_length=512)
    size_bytes: int = Field(..., ge=0)
    duration_s: float = Field(..., ge=0.0)
    width: int = Field(..., gt=0)
    height: int = Field(..., gt=0)
    fps: float = Field(..., gt=0.0)
    frame_count: int = Field(..., ge=0)
    codec: str = Field(
        default="unknown",
        description="FourCC string, e.g. 'MJPG', 'H264', 'DIVX'.",
    )
