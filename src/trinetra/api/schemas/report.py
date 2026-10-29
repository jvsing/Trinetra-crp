"""HTTP DTOs for /api/reports endpoints (spec §37, §40)."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from trinetra.api.db.report import Report


class ReportGenerateResponse(BaseModel):
    """Response body for ``POST /api/reports/{id}/generate``."""

    model_config = ConfigDict(extra="forbid")

    report: Report


class ReportInterpretRequest(BaseModel):
    """Request body for ``POST /api/reports/{id}/interpret``.

    Force-regenerate even if an interpretation already exists.
    """

    model_config = ConfigDict(extra="forbid")

    force: bool = Field(default=False)


class ReportInterpretResponse(BaseModel):
    """Response body for ``POST /api/reports/{id}/interpret``.

    When no GROQ_API_KEY is configured, ``interpretation`` is null and
    ``reason`` carries an explanation the UI can render.
    """

    model_config = ConfigDict(extra="forbid")

    interpretation: str | None = None
    reason: str | None = None


class ReportReadResponse(BaseModel):
    """Response body for ``GET /api/reports/{id}``."""

    model_config = ConfigDict(extra="forbid")

    report: Report


class ReportDeleteResponse(BaseModel):
    """Response body for ``DELETE /api/reports/{id}``."""

    model_config = ConfigDict(extra="forbid")

    report_id: UUID
    deleted: bool
