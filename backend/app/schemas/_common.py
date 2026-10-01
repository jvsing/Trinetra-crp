"""Shared HTTP schema utilities (Phase 1)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ErrorResponse(BaseModel):
    """Standardised error body for all 4xx/5xx responses (spec §41)."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(..., description="Machine-readable error code.")
    message: str = Field(..., description="Human-friendly explanation.")
    detail: dict | list | None = Field(default=None)


class HealthResponse(BaseModel):
    """Mirror of /health for typed API clients."""

    model_config = ConfigDict(extra="forbid")

    status: str = Field(default="ok")
