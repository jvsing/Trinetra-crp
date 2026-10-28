"""Shared enums for Phase 1 domain models.

Spec §44: every emitted measurement must carry a ``source_type`` field
indicating whether the value came from a real detector (``REAL``),
the deterministic demo engine (``DEMO``), or an external reference
dataset such as VISEM (``REFERENCE``).

A small ``source_type`` is preferred to a free-form string so the API
can validate it and the UI can render consistent labels.
"""

from __future__ import annotations

from enum import Enum


class SourceType(str, Enum):
    """Provenance tag attached to every emitted measurement.

    * ``REAL``       — produced by a real CV/ML component (e.g. YOLO).
    * ``DEMO``       — synthesised by the deterministic demo engine.
    * ``REFERENCE``  — loaded from an external dataset (e.g. VISEM).
    """

    REAL = "real"
    DEMO = "demo"
    REFERENCE = "reference"


class AnalysisStatus(str, Enum):
    """Pipeline status of an analysis run."""

    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    WARNING = "warning"
    FAILED = "failed"


class AnalysisMode(str, Enum):
    """Mode of an analysis.

    * ``RESEARCH_DEMONSTRATION`` — defaults to the demo engine; no
      clinical-validity claims may be made.
    * ``EXPERIMENTAL``           — user-supplied ground-truth is
      expected and experimental metrics will be computed honestly.
    """

    RESEARCH_DEMONSTRATION = "research_demonstration"
    EXPERIMENTAL = "experimental"


class MotilityClass(str, Enum):
    """WHO-style motility bucket (heuristic, image-derived)."""

    PROGRESSIVE = "progressive"
    NON_PROGRESSIVE = "non_progressive"
    IMMOTILE = "immotile"


class MorphologyCategory(str, Enum):
    """Image-derived morphology bucket (NOT a clinical classification)."""

    NORMAL_LIKE = "normal_like"
    ELONGATED = "elongated"
    ROUNDED = "rounded"
    IRREGULAR = "irregular"
    SMALL = "small"
    LARGE = "large"
    LOW_SOLIDITY = "low_solidity"


class StageStatus(str, Enum):
    """Per-stage status inside the pipeline."""

    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    WARNING = "warning"
    FAILED = "failed"
    SKIPPED = "skipped"
