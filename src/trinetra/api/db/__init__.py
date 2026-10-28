"""Domain models — the typed contract for every SemenVision service.

Re-exports every public class so callers can simply
``from trinetra.api.db import *`` (the canonical smoke test in Phase 1 DoD).
"""

from __future__ import annotations

from ._seed import demo_seed
from ._source import (
    AnalysisMode,
    AnalysisStatus,
    MorphologyCategory,
    MotilityClass,
    SourceType,
    StageStatus,
)
from .analysis import Analysis
from .detection import Detection, DetectionSummary
from .evaluation import EvaluationResult, MetricSet
from .frame import FrameSample
from .morphology import MorphologyFeature, MorphologyResult
from .motility import MotilityConfig, MotilityResult
from .pipeline import PipelineStage, PipelineStatus
from .report import Report, ReportSection
from .track import Track, TrackPosition
from .video import VideoMetadata

__all__ = [
    "Analysis",
    "AnalysisMode",
    "AnalysisStatus",
    "Detection",
    "DetectionSummary",
    "EvaluationResult",
    "FrameSample",
    "MetricSet",
    "MorphologyCategory",
    "MorphologyFeature",
    "MorphologyResult",
    "MotilityClass",
    "MotilityConfig",
    "MotilityResult",
    "PipelineStage",
    "PipelineStatus",
    "Report",
    "ReportSection",
    "SourceType",
    "StageStatus",
    "Track",
    "TrackPosition",
    "VideoMetadata",
    "demo_seed",
]
