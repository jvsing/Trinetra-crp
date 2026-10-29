"""HTTP DTOs for the /api/videos endpoints (spec §40)."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from trinetra.api.db.video import VideoMetadata


class VideoUploadResponse(BaseModel):
    """Response body for ``POST /api/videos/upload``."""

    model_config = ConfigDict(extra="forbid")

    video_id: UUID
    metadata: VideoMetadata


class VideoReadResponse(BaseModel):
    """Response body for ``GET /api/videos/{id}``."""

    model_config = ConfigDict(extra="forbid")

    video: VideoMetadata
    file_path: str = Field(..., description="Server-side path to the uploaded file.")
