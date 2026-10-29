"""Morphology result model (spec §20, §21, §22)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from ._source import MorphologyCategory, SourceType


class MorphologyFeature(BaseModel):
    """Geometric descriptors of a single object's contour."""

    model_config = ConfigDict(extra="forbid")

    area: float = Field(..., ge=0.0)
    perimeter: float = Field(..., ge=0.0)
    bbox_w: int = Field(..., ge=0)
    bbox_h: int = Field(..., ge=0)
    aspect_ratio: float = Field(..., ge=0.0)
    circularity: float = Field(..., ge=0.0, le=1.5)
    convexity: float = Field(..., ge=0.0)
    solidity: float = Field(..., ge=0.0, le=1.0)
    equivalent_diameter: float = Field(..., ge=0.0)


class MorphologyResult(BaseModel):
    """Aggregate morphology distribution over all candidate objects."""

    model_config = ConfigDict(extra="forbid")

    total: int = Field(..., ge=0)

    # Counts per category.
    normal_like: int = Field(default=0, ge=0)
    elongated: int = Field(default=0, ge=0)
    rounded: int = Field(default=0, ge=0)
    irregular: int = Field(default=0, ge=0)
    small: int = Field(default=0, ge=0)
    large: int = Field(default=0, ge=0)
    low_solidity: int = Field(default=0, ge=0)

    # Percent representations (0–100). Note: categories are not mutually
    # exclusive (e.g. SMALL + IRREGULAR); the UI must show this honestly.
    normal_like_percent: float = Field(default=0.0, ge=0.0)
    elongated_percent: float = Field(default=0.0, ge=0.0)
    rounded_percent: float = Field(default=0.0, ge=0.0)
    irregular_percent: float = Field(default=0.0, ge=0.0)
    small_percent: float = Field(default=0.0, ge=0.0)
    large_percent: float = Field(default=0.0, ge=0.0)
    low_solidity_percent: float = Field(default=0.0, ge=0.0)

    # Average features over the analysed objects.
    mean_area: float = Field(default=0.0, ge=0.0)
    mean_aspect_ratio: float = Field(default=0.0, ge=0.0)
    mean_circularity: float = Field(default=0.0, ge=0.0)
    mean_solidity: float = Field(default=0.0, ge=0.0, le=1.0)

    source_type: SourceType = SourceType.DEMO
    method: str | None = Field(
        default=None,
        description="Always non-clinical — geometric heuristic.",
    )

    def category_count(self, category: MorphologyCategory) -> int:
        """Lookup helper for the donut chart and per-class tables."""
        return {
            MorphologyCategory.NORMAL_LIKE: self.normal_like,
            MorphologyCategory.ELONGATED: self.elongated,
            MorphologyCategory.ROUNDED: self.rounded,
            MorphologyCategory.IRREGULAR: self.irregular,
            MorphologyCategory.SMALL: self.small,
            MorphologyCategory.LARGE: self.large,
            MorphologyCategory.LOW_SOLIDITY: self.low_solidity,
        }[category]
