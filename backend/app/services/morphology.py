"""Image-derived head morphology categories (spec §20–§22).

Features come from the real detected blob contour (see ``detection.contour_features``).
Heads are only ~10–60 px² at 640×480, so shape descriptors are coarse; categories
are geometric heuristics, NOT a WHO/Kruger morphology assessment.

Each object gets exactly one category (first matching rule, in this order), so
the distribution sums to 100 %.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

CATEGORIES = ("small", "large", "low_solidity", "elongated", "rounded", "irregular", "normal_like")


@dataclass
class MorphologyConfig:
    small_max_area: float = 10.0  # px²
    large_min_area: float = 120.0  # px²
    low_solidity: float = 0.75
    elongated_min_ar: float = 2.2
    rounded_max_ar: float = 1.4
    rounded_min_circularity: float = 0.7
    irregular_max_circularity: float = 0.5

    def to_dict(self) -> dict:
        return asdict(self)


def classify(features: dict, cfg: MorphologyConfig) -> str:
    if not features or features.get("area", 0) <= 0:
        return "small"
    if features["area"] < cfg.small_max_area:
        return "small"
    if features["area"] > cfg.large_min_area:
        return "large"
    if features["solidity"] < cfg.low_solidity:
        return "low_solidity"
    if features["aspect_ratio"] > cfg.elongated_min_ar:
        return "elongated"
    if features["aspect_ratio"] <= cfg.rounded_max_ar and features["circularity"] >= cfg.rounded_min_circularity:
        return "rounded"
    if features["circularity"] < cfg.irregular_max_circularity:
        return "irregular"
    return "normal_like"


def summarize_morphology(objects: list[dict]) -> dict:
    """``objects`` = [{"category": str, "features": {...}}, ...]."""
    total = len(objects)
    counts = {c: sum(1 for o in objects if o["category"] == c) for c in CATEGORIES}

    def mean(key: str) -> float:
        vals = [o["features"].get(key, 0.0) for o in objects]
        return round(sum(vals) / len(vals), 4) if vals else 0.0

    return {
        "total": total,
        "counts": counts,
        "percent": {c: (round(100.0 * n / total, 2) if total else 0.0) for c, n in counts.items()},
        "mean_area": mean("area"),
        "mean_aspect_ratio": mean("aspect_ratio"),
        "mean_circularity": mean("circularity"),
        "mean_solidity": mean("solidity"),
    }
