"""Compare the app's motility and morphology output with VISEM's laboratory semen analysis.

Runs the full pipeline (default settings: trained detector, 10 fps, 300 frames, LLM off) on each of
the 20 VISEM-Tracking videos and puts its percentages next to the lab's for the same participant
(``semen_analysis_data_Train.csv`` from the VISEM-Tracking release; the lab measured the whole
sample by WHO manual methods, the app sees one 30-second clip).

  motility  : app progressive / non-progressive / immotile %  vs  lab, per participant
  morphology: app ``normal_like`` %                           vs  lab "Normal spermatozoa (%)"

For the six videos whose ground-truth tracks were exported (``--gt``), the same motility rules are
also applied to the annotated tracks. That separates errors of the rules from errors of detection
and tracking.

The detector trained on 17 of these 20 videos (all but 11, 14 and 38); motility and morphology
rules were never fitted to them, but detection is better here than on unseen video.

Usage: python scripts/validate_clinical.py --videos data/raw/visem_videos
           --lab data/raw/visem_clinical/semen_analysis_data_Train.csv [--gt data/work/S1/gt_valtest.json.gz]
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

from trinetra.pipeline.motility import MotilityConfig, classify_track, summarize_motility
from trinetra.pipeline.runner import AnalysisConfig, run_analysis
from trinetra.pipeline.tracking import Track, TrackPoint, compute_track_metrics

ROOT = Path(__file__).resolve().parents[1]
UNSEEN_BY_DETECTOR = {"11", "14", "38"}
LAB_COLUMNS = {
    "progressive": "Progressive motility (%)",
    "non_progressive": "Non progressive sperm motility (%)",
    "immotile": "Immotile sperm (%)",
    "normal": "Normal spermatozoa (%)",
    "head_defects": "Head defects (%)",
}
STRIDE, SOURCE_FPS = 5, 50.0


def load_lab(path: Path) -> dict[str, dict]:
    with path.open(encoding="utf-8") as fh:
        return {row["ID"]: {k: float(row[c]) for k, c in LAB_COLUMNS.items()} for row in csv.DictReader(fh)}


def pearson(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 3:
        return None
    mx, my = statistics.mean(xs), statistics.mean(ys)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sx, sy = math.sqrt(sum((x - mx) ** 2 for x in xs)), math.sqrt(sum((y - my) ** 2 for y in ys))
    return round(sxy / (sx * sy), 3) if sx and sy else None


def ranks(vs: list[float]) -> list[float]:
    order = sorted(range(len(vs)), key=lambda i: vs[i])
    out = [0.0] * len(vs)
    i = 0
    while i < len(order):  # ties share the mean rank
        j = i
        while j + 1 < len(order) and vs[order[j + 1]] == vs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            out[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return out


def spearman(xs: list[float], ys: list[float]) -> float | None:
    return pearson(ranks(xs), ranks(ys)) if len(xs) >= 3 else None


def agreement(app: list[float], lab: list[float]) -> dict:
    diffs = [a - b for a, b in zip(app, lab)]
    return {"n": len(app), "pearson_r": pearson(app, lab), "spearman_rho": spearman(app, lab),
            "mean_abs_diff_pp": round(statistics.mean(abs(d) for d in diffs), 2),
            "mean_diff_pp": round(statistics.mean(diffs), 2)}


def gt_motility(gt: dict, video: str, cfg: MotilityConfig) -> dict:
    """The motility rules applied to the annotated tracks (every 5th frame, as the app samples)."""
    by_id: dict = defaultdict(list)
    for f, boxes in sorted(gt["videos"][video].items(), key=lambda kv: int(kv[0])):
        for x, y, w, h, _c, tid in boxes:
            by_id[tid].append(TrackPoint(int(f) // STRIDE, int(f) / SOURCE_FPS, x + w / 2, y + h / 2, -1))
    tracks = [Track(i, pts) for i, pts in enumerate(by_id.values()) if len(pts) >= cfg.min_track_length]
    metrics = [compute_track_metrics(t) for t in tracks]
    return summarize_motility([classify_track(m, cfg) for m in metrics], metrics)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--videos", default="data/raw/visem_videos")
    ap.add_argument("--lab", default="data/raw/visem_clinical/semen_analysis_data_Train.csv")
    ap.add_argument("--gt", default="data/work/S1/gt_valtest.json.gz")
    ap.add_argument("--out", default=str(ROOT / "docs" / "clinical-validation.json"))
    ap.add_argument("--tracks-out", default="data/work/clinical_tracks.json.gz",
                    help="per-track VCL, VSL and straightness of every video, for calibrate_motility.py")
    args = ap.parse_args()
    lab = load_lab(Path(args.lab))
    gt = None
    if Path(args.gt).is_file():
        with gzip.open(args.gt, "rt") as fh:
            gt = json.load(fh)
    cfg = AnalysisConfig(enable_llm=False)
    rows, track_metrics = [], {}
    for video in sorted(lab, key=int):
        path = Path(args.videos) / f"{video}.mp4"
        if not path.is_file():
            print(f"video {video}: missing {path}, skipped")
            continue
        res = run_analysis(path, config=cfg).result
        mot, mor = res["motility"], res["morphology"]
        track_metrics[video] = [{k: t[k] for k in ("vcl", "vsl", "straightness")} for t in res["tracks"]]
        row = {"video": video, "detector_saw_video_in_training": video not in UNSEEN_BY_DETECTOR,
               "detector": res["detection"].get("detector"), "valid_tracks": res["tracking"]["valid_tracks"],
               "app": {"progressive": mot["progressive_percent"], "non_progressive": mot["non_progressive_percent"],
                       "immotile": mot["immotile_percent"], "normal_like": mor["percent"]["normal_like"] if mor else None,
                       "morphology_percent": mor["percent"] if mor else None},
               "lab": lab[video]}
        if gt and video in gt["videos"]:
            g = gt_motility(gt, video, cfg.motility)
            row["gt_tracks"] = {"tracks": g["total"], "progressive": g["progressive_percent"],
                                "non_progressive": g["non_progressive_percent"], "immotile": g["immotile_percent"]}
        rows.append(row)
        a = row["app"]
        print(f"video {video}: app P/NP/IM {a['progressive']:.0f}/{a['non_progressive']:.0f}/{a['immotile']:.0f}  "
              f"lab {lab[video]['progressive']:.0f}/{lab[video]['non_progressive']:.0f}/{lab[video]['immotile']:.0f}  "
              f"normal app {a['normal_like']} lab {lab[video]['normal']}  tracks {row['valid_tracks']}", flush=True)

    summary = {k: agreement([r["app"][k] for r in rows], [r["lab"][k] for r in rows])
               for k in ("progressive", "non_progressive", "immotile")}
    summary["motile"] = agreement([100 - r["app"]["immotile"] for r in rows], [100 - r["lab"]["immotile"] for r in rows])
    summary["normal_morphology"] = agreement([r["app"]["normal_like"] for r in rows], [r["lab"]["normal"] for r in rows])
    with_gt = [r for r in rows if "gt_tracks" in r]
    if with_gt:
        summary["gt_tracks_vs_lab"] = {
            k: agreement([r["gt_tracks"][k] for r in with_gt], [r["lab"][k] for r in with_gt])
            for k in ("progressive", "non_progressive", "immotile")}
        summary["app_vs_gt_tracks"] = {
            k: agreement([r["app"][k] for r in with_gt], [r["gt_tracks"][k] for r in with_gt])
            for k in ("progressive", "non_progressive", "immotile")}
    report = {"settings": {"sampling_fps": cfg.sampling_fps, "max_frames": cfg.max_frames,
                           "motility": cfg.motility.to_dict(), "morphology": cfg.morphology.to_dict()},
              "lab_source": Path(args.lab).name, "summary": summary, "videos": rows}
    Path(args.out).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    Path(args.tracks_out).parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(args.tracks_out, "wt") as fh:
        json.dump({"lab": lab, "tracks": track_metrics}, fh)
    print(f"wrote {args.out} and {args.tracks_out}")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
