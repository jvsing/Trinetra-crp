"""Rule-based motility classification (spec §16, §19).

Heuristic CASA-style rules on pixel-unit kinematics. The thresholds are
explicit, configurable and shown in the UI; they are NOT WHO-validated and the
velocities are uncalibrated (px/s).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

PROGRESSIVE = "progressive"
NON_PROGRESSIVE = "non_progressive"
IMMOTILE = "immotile"
CLASSES = (PROGRESSIVE, NON_PROGRESSIVE, IMMOTILE)


@dataclass
class MotilityConfig:
    min_track_length: int = 5  # frames; shorter tracks are excluded from motility statistics
    immotile_max_vsl: float = 4.0  # px/s — below this net speed a cell counts as immotile
    immotile_max_vcl: float = 12.0  # px/s — …and it must also barely move along its path
    progressive_min_vsl: float = 20.0  # px/s
    progressive_min_straightness: float = 0.5

    def to_dict(self) -> dict:
        return asdict(self)


def classify_track(metrics: dict, cfg: MotilityConfig) -> str:
    if metrics["vsl"] < cfg.immotile_max_vsl and metrics["vcl"] < cfg.immotile_max_vcl:
        return IMMOTILE
    if metrics["vsl"] >= cfg.progressive_min_vsl and metrics["straightness"] >= cfg.progressive_min_straightness:
        return PROGRESSIVE
    return NON_PROGRESSIVE


def summarize_motility(classes: list[str], metrics: list[dict]) -> dict:
    """Counts and percentages. Percentages sum to 100 (±rounding) when total > 0; all zero when total == 0."""
    total = len(classes)
    counts = {c: classes.count(c) for c in CLASSES}

    def pct(n: int) -> float:
        return round(100.0 * n / total, 2) if total else 0.0

    motile = counts[PROGRESSIVE] + counts[NON_PROGRESSIVE]
    return {
        "total": total,
        "progressive": counts[PROGRESSIVE],
        "non_progressive": counts[NON_PROGRESSIVE],
        "immotile": counts[IMMOTILE],
        "motile": motile,
        "motile_percent": pct(motile),
        "progressive_percent": pct(counts[PROGRESSIVE]),
        "non_progressive_percent": pct(counts[NON_PROGRESSIVE]),
        "immotile_percent": pct(counts[IMMOTILE]),
        "mean_vcl_px_s": round(sum(m["vcl"] for m in metrics) / total, 3) if total else 0.0,
        "mean_vsl_px_s": round(sum(m["vsl"] for m in metrics) / total, 3) if total else 0.0,
        "mean_straightness": round(sum(m["straightness"] for m in metrics) / total, 4) if total else 0.0,
    }
