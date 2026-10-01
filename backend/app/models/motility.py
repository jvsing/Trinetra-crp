"""Motility result model (spec §16, §17, §19)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ._source import SourceType


class MotilityConfig(BaseModel):
    """Thresholds used to classify tracks.

    Surfaced via the UI panel so the user can see *exactly* what cutoffs
    were applied (spec §19).
    """

    model_config = ConfigDict(extra="forbid")

    prog_displacement_px: float = Field(default=20.0, ge=0.0)
    prog_straightness: float = Field(default=0.8, ge=0.0, le=1.0)
    min_displacement_px: float = Field(default=2.0, ge=0.0)
    min_track_len: int = Field(default=3, ge=1)


class MotilityResult(BaseModel):
    """Aggregate motility counts and percentages over all tracks."""

    model_config = ConfigDict(extra="forbid")

    total: int = Field(..., ge=0)
    progressive: int = Field(..., ge=0)
    non_progressive: int = Field(..., ge=0)
    immotile: int = Field(..., ge=0)

    # Both ``value`` (fraction) and ``percent`` (0–100) representations
    # are kept so the UI can switch between the two without recomputing.
    motile: float = Field(..., ge=0.0)
    motile_percent: float = Field(..., ge=0.0, le=100.0)
    progressive_value: float = Field(..., ge=0.0)
    progressive_percent: float = Field(..., ge=0.0, le=100.0)
    non_progressive_value: float = Field(..., ge=0.0)
    non_progressive_percent: float = Field(..., ge=0.0, le=100.0)
    immotility_value: float = Field(..., ge=0.0)
    immotility_percent: float = Field(..., ge=0.0, le=100.0)

    mean_velocity_pixels_per_s: float = Field(default=0.0, ge=0.0)
    mean_straightness: float = Field(default=0.0, ge=0.0, le=1.0)
    source_type: SourceType = SourceType.DEMO
    method: str | None = Field(
        default=None,
        description="Description of the computation, e.g. 'centroid_displacement'.",
    )
    config: MotilityConfig = Field(default_factory=MotilityConfig)

    @model_validator(mode="after")
    def _percent_sum_invariant(self) -> "MotilityResult":
        """prog% + non_prog% + immotile% must sum to ~100 (allow ±0.5)."""
        total = self.progressive_percent + self.non_progressive_percent + self.immotility_percent
        if self.total == 0:
            if total != 0:
                raise ValueError("percentages must be 0 when there are no tracks")
        elif abs(total - 100.0) > 0.5:
            raise ValueError(f"motility percentages must sum to 100 ± 0.5 (got {total:.2f})")
        return self
