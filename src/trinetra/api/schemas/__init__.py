"""HTTP request/response DTOs (Phase 1).

These schemas are HTTP-shaped (separate request and response objects,
no ``source_type`` plumbing — the model layer owns that) and are what
the FastAPI routers in Phase 2 will type-annotate.
"""

from __future__ import annotations

from ._common import ErrorResponse, HealthResponse
from .analysis import (
    AnalysisCreateRequest,
    AnalysisCreateResponse,
    AnalysisListItem,
    AnalysisReadResponse,
    AnalysisStatusResponse,
    DetectionsResponse,
    FramesResponse,
    MetricsResponse,
    MorphologyResponse,
    MotilityResponse,
    TracksResponse,
)
from .report import (
    ReportDeleteResponse,
    ReportGenerateResponse,
    ReportInterpretRequest,
    ReportInterpretResponse,
    ReportReadResponse,
)
from .video import VideoReadResponse, VideoUploadResponse

__all__ = [
    "AnalysisCreateRequest",
    "AnalysisCreateResponse",
    "AnalysisListItem",
    "AnalysisReadResponse",
    "AnalysisStatusResponse",
    "DetectionsResponse",
    "ErrorResponse",
    "FramesResponse",
    "HealthResponse",
    "MetricsResponse",
    "MorphologyResponse",
    "MotilityResponse",
    "ReportDeleteResponse",
    "ReportGenerateResponse",
    "ReportInterpretRequest",
    "ReportInterpretResponse",
    "ReportReadResponse",
    "TracksResponse",
    "VideoReadResponse",
    "VideoUploadResponse",
]
