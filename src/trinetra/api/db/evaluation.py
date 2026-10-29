"""Evaluation / metrics model (spec §26–§30)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from ._source import SourceType


class MetricSet(BaseModel):
    """All metrics computed for an analysis run.

    Fields are optional because some metrics only make sense when
    ground-truth annotations are supplied. In demo mode they are
    labelled ``illustrative`` and never reported as "validated".
    """

    model_config = ConfigDict(extra="forbid")

    accuracy: float | None = None
    precision: float | None = None
    recall: float | None = None
    f1: float | None = None
    specificity: float | None = None
    sensitivity: float | None = None
    iou: float | None = None
    map_: float | None = Field(default=None, alias="map")
    mae: float | None = None
    rmse: float | None = None
    r2: float | None = None
    recall_at_1: float | None = None

    source_type: SourceType = SourceType.DEMO


class EvaluationResult(BaseModel):
    """Bundle of all evaluation metrics plus their honest-mode label.

    ``mode`` is ALWAYS one of:

    * ``"demonstration_metrics"`` — no GT supplied, values are
      illustrative placeholders only.
    * ``"experimental_evaluation"`` — GT supplied, values are real.

    Never ``"validated"`` or anything stronger (spec §60).
    """

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    mode: str = Field(
        default="demonstration_metrics",
        description="Either 'demonstration_metrics' or 'experimental_evaluation'.",
    )
    experimental_available: bool = Field(default=False)
    metrics: MetricSet = Field(default_factory=MetricSet)
    confusion_matrix: list[list[int]] | None = Field(
        default=None,
        description="3x3 matrix (prog / non_prog / immotile); row-normalised for display.",
    )
    confusion_matrix_label: str | None = Field(
        default=None,
        description="e.g. 'Illustrative' or 'Computed from 247 ground-truth tracks'.",
    )
    pr_curve_points: list[tuple[float, float]] | None = Field(
        default=None,
        description="[(precision, recall), ...] from real GT; None if no GT.",
    )
    pr_curve_unavailable_reason: str | None = Field(
        default=None,
        description="Shown to the UI when PR curve is intentionally absent.",
    )
