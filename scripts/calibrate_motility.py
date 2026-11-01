"""Fit the motility thresholds to VISEM's laboratory motility, scored by leave-one-participant-out.

Reads the per-track VCL, VSL and straightness that ``validate_clinical.py`` saved for the 20
VISEM-Tracking videos, with the lab's progressive / non-progressive / immotile percentages. For each
participant, the grid point with the lowest mean absolute error (over the three classes) on the other
19 is chosen and then scored on that participant, so no participant's score uses thresholds fitted to
it. The same search on all 20 gives the thresholds to ship, and the leave-one-out error is the honest
estimate of how far they land from the lab on a new participant.

Usage: python scripts/calibrate_motility.py [--tracks data/work/clinical_tracks.json.gz]
           [--out docs/motility-calibration.json]
"""

from __future__ import annotations

import argparse
import gzip
import itertools
import json
import statistics
from pathlib import Path

from trinetra.pipeline.motility import MotilityConfig, classify_track, summarize_motility

ROOT = Path(__file__).resolve().parents[1]
CLASSES = ("progressive", "non_progressive", "immotile")
GRID = {  # a wider grid (12 and 16 / 48 / 5 and 10 / 0.9 added) fits better in sample but scores worse left-out: 11.27 pp
    "immotile_max_vsl": (2.0, 3.0, 4.0, 6.0, 8.0),
    "immotile_max_vcl": (8.0, 12.0, 16.0, 24.0, 32.0),
    "progressive_min_vsl": (15.0, 20.0, 25.0, 30.0, 40.0, 50.0, 60.0),
    "progressive_min_straightness": (0.4, 0.5, 0.6, 0.7, 0.8),
}


def percentages(tracks: list[dict], cfg: MotilityConfig) -> dict[str, float]:
    s = summarize_motility([classify_track(t, cfg) for t in tracks], tracks)
    return {c: s[f"{c}_percent"] for c in CLASSES}


def error(app: dict, lab: dict) -> float:
    """Mean absolute difference over the three classes, in percentage points."""
    return sum(abs(app[c] - lab[c]) for c in CLASSES) / len(CLASSES)


def grid() -> list[MotilityConfig]:
    keys = list(GRID)
    return [MotilityConfig(**dict(zip(keys, vals))) for vals in itertools.product(*GRID.values())]


def best(configs: list[MotilityConfig], table: dict, videos: list[str]) -> tuple[MotilityConfig, float]:
    """``table[i][video]`` = error of configs[i] on that video; the config with the lowest mean over ``videos``."""
    scores = [statistics.mean(table[i][v] for v in videos) for i in range(len(configs))]
    i = min(range(len(configs)), key=scores.__getitem__)
    return configs[i], scores[i]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tracks", default="data/work/clinical_tracks.json.gz")
    ap.add_argument("--out", default=str(ROOT / "docs" / "motility-calibration.json"))
    args = ap.parse_args()
    with gzip.open(args.tracks, "rt") as fh:
        data = json.load(fh)
    lab, tracks = data["lab"], data["tracks"]
    videos = sorted(tracks, key=int)
    configs = grid()
    table = [{v: error(percentages(tracks[v], cfg), lab[v]) for v in videos} for cfg in configs]
    default = MotilityConfig()
    default_err = {v: error(percentages(tracks[v], default), lab[v]) for v in videos}

    loo = {}
    for v in videos:
        cfg, _ = best(configs, table, [w for w in videos if w != v])
        loo[v] = {"thresholds": {k: getattr(cfg, k) for k in GRID}, "error_pp": round(error(percentages(tracks[v], cfg), lab[v]), 2)}
    final, fit_err = best(configs, table, videos)
    per_class = {}
    for name, cfg in (("default", default), ("fitted", final)):
        apps = {v: percentages(tracks[v], cfg) for v in videos}
        per_class[name] = {c: round(statistics.mean(abs(apps[v][c] - lab[v][c]) for v in videos), 2) for c in CLASSES}
    report = {
        "grid": {k: list(v) for k, v in GRID.items()}, "participants": len(videos),
        "default_thresholds": {k: getattr(default, k) for k in GRID},
        "fitted_thresholds": {k: getattr(final, k) for k in GRID},
        "mean_error_pp": {"default": round(statistics.mean(default_err.values()), 2),
                          "fitted_in_sample": round(fit_err, 2),
                          "fitted_leave_one_out": round(statistics.mean(r["error_pp"] for r in loo.values()), 2)},
        "per_class_abs_diff_pp_in_sample": per_class,
        "leave_one_out": loo,
        "default_error_pp": {v: round(e, 2) for v, e in default_err.items()},
    }
    Path(args.out).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("default_thresholds", "fitted_thresholds", "mean_error_pp",
                                              "per_class_abs_diff_pp_in_sample")}, indent=2))
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
