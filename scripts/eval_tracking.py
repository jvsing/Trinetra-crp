"""Score the tracker's motion models against VISEM-Tracking's ground-truth track IDs (docs/final plan.md §8).

Uses what every Kaggle session already exported, so nothing is downloaded: the val and test ground
truth with track IDs (``gt_valtest.json.gz``, every 5th frame = the app's 10 fps sampling) and one
experiment's raw detections. Two inputs per video:

  oracle : the ground-truth boxes themselves, which isolates association from detection errors
  model  : the experiment's boxes at its val-calibrated threshold and NMS (from runs/<ID>/scores.json)

For ``none`` vs ``constant_velocity`` and each ``max_distance`` it reports MOTA, IDF1 and ID
switches (CLEAR MOT and ID measures, boxes matched at IoU >= 0.3 like the detection metric), and
the median VCL and VSL of tracks with at least 5 points, against the same from the GT tracks.

motmetrics 1.4.0 (the latest release) calls ``np.asfarray``, which NumPy 2 removed, so the measures
are computed here; tests check them on hand-worked cases.

Usage: python scripts/eval_tracking.py [--session data/work/S1] [--exp E1] [--out docs/tracking-evaluation.json]
"""

from __future__ import annotations

import argparse
import gzip
import json
import statistics
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment

from trinetra.pipeline.detection import Detection
from trinetra.pipeline.metrics import iou
from trinetra.pipeline.tracking import CentroidTracker, Track, TrackPoint, compute_track_metrics

ROOT = Path(__file__).resolve().parents[1]
STRIDE, SOURCE_FPS = 5, 50.0  # labelled frames are every 5th of ~50 fps video
IOU_MATCH = 0.3
MAX_MISSED = 2  # the app's default
MIN_TRACK = 5  # the motility stage's min_track_length
MODELS = ("none", "constant_velocity")
DISTANCES = (15, 25, 35)


def load(path: Path) -> dict:
    with gzip.open(path, "rt") as fh:
        return json.load(fh)


# ------------------------------------------------------------------ tracking measures
def clear_mot(frames: list[tuple[list, list]], thr: float = IOU_MATCH) -> dict:
    """CLEAR MOT over ``[(gt [(id, box)], hyp [(id, box)]), ...]`` in frame order; boxes are (x, y, w, h).

    A GT object keeps last frame's hypothesis while their IoU stays >= thr; the rest are matched by
    Hungarian assignment on 1 - IoU. An ID switch is a GT object matched to a different hypothesis
    than the last one it was matched to.
    """
    last: dict = {}
    n_gt = fn = fp = switches = 0
    for gts, hyps in frames:
        n_gt += len(gts)
        hyp_box = dict(hyps)
        matched: dict = {}
        for g, gb in gts:
            h = last.get(g)
            if h in hyp_box and h not in matched.values() and iou(gb, hyp_box[h]) >= thr:
                matched[g] = h
        rest_g = [(g, b) for g, b in gts if g not in matched]
        rest_h = [(h, b) for h, b in hyps if h not in matched.values()]
        if rest_g and rest_h:
            cost = np.array([[1 - iou(gb, hb) for _, hb in rest_h] for _, gb in rest_g])
            for i, j in zip(*linear_sum_assignment(cost)):
                if cost[i, j] <= 1 - thr:
                    g, h = rest_g[i][0], rest_h[j][0]
                    switches += g in last and last[g] != h
                    matched[g] = h
        last.update(matched)
        fn += len(gts) - len(matched)
        fp += len(hyps) - len(matched)
    mota = 1 - (fn + fp + switches) / n_gt if n_gt else 0.0
    return {"mota": round(mota, 4), "id_switches": switches, "fn": fn, "fp": fp, "gt": n_gt}


def idf1(frames: list[tuple[list, list]], thr: float = IOU_MATCH) -> float:
    """ID F1: GT and hypothesis trajectories paired one-to-one to maximise frames where they overlap (IoU >= thr)."""
    overlap: dict = defaultdict(int)
    n_gt = n_hyp = 0
    for gts, hyps in frames:
        n_gt, n_hyp = n_gt + len(gts), n_hyp + len(hyps)
        for g, gb in gts:
            for h, hb in hyps:
                if iou(gb, hb) >= thr:
                    overlap[g, h] += 1
    if not overlap:
        return 0.0
    gs, hs = sorted({g for g, _ in overlap}, key=str), sorted({h for _, h in overlap}, key=str)
    m = np.zeros((len(gs), len(hs)))
    for (g, h), n in overlap.items():
        m[gs.index(g), hs.index(h)] = n
    rows, cols = linear_sum_assignment(-m)
    return round(2 * m[rows, cols].sum() / (n_gt + n_hyp), 4)


# ------------------------------------------------------------------ inputs
def gt_frames(gt: dict, video: str) -> list[tuple[int, list]]:
    """``[(source frame, [(track id, (x, y, w, h)), ...]), ...]`` in frame order."""
    return sorted((int(f), [(str(b[5]), tuple(b[:4])) for b in boxes]) for f, boxes in gt["videos"][video].items())


def model_boxes(preds: dict, gt: dict, video: str, conf: float, nms_iou: float) -> dict[int, list]:
    import importlib.util

    spec = importlib.util.spec_from_file_location("score_runs", ROOT / "training" / "score_runs.py")
    sr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sr)
    boxes = sr.video_boxes(preds, gt, video, nms_iou)
    return {int(f): [b for b, s, _ in bs if s >= conf] for f, bs in boxes.items()}


def run_tracker(boxes_by_frame: dict[int, list], model: str, max_distance: float) -> list[Track]:
    tracker = CentroidTracker(max_distance, MAX_MISSED, motion_model=model)
    flat = 0
    for f in sorted(boxes_by_frame):
        dets = []
        for x, y, w, h in boxes_by_frame[f]:
            dets.append((flat, Detection(f // STRIDE, int(x), int(y), int(w), int(h), x + w / 2, y + h / 2, w * h, 1.0)))
            flat += 1
        tracker.update(dets, f // STRIDE, f / SOURCE_FPS)
    return tracker.finish()


def hyp_frames(tracks: list[Track], boxes_by_frame: dict[int, list]) -> dict[int, list]:
    """Tracker output as ``{source frame: [(track id, box), ...]}``; each point's box is its detection's."""
    flat_box = [b for f in sorted(boxes_by_frame) for b in boxes_by_frame[f]]
    out: dict = defaultdict(list)
    for tr in tracks:
        for p in tr.points:
            out[p.frame_index * STRIDE].append((tr.id, tuple(flat_box[p.det])))
    return out


def motion_summary(tracks: list[Track]) -> dict:
    valid = [compute_track_metrics(t) for t in tracks if t.length >= MIN_TRACK]
    med = lambda k: round(statistics.median(m[k] for m in valid), 2) if valid else None  # noqa: E731
    return {"tracks": len(tracks), "tracks_min5": len(valid), "median_vcl": med("vcl"), "median_vsl": med("vsl")}


def gt_tracks(frames: list[tuple[int, list]]) -> list[Track]:
    by_id: dict = defaultdict(list)
    for f, objs in frames:
        for tid, (x, y, w, h) in objs:
            by_id[tid].append(TrackPoint(f // STRIDE, f / SOURCE_FPS, x + w / 2, y + h / 2, -1))
    return [Track(i, pts) for i, pts in enumerate(by_id.values())]


def evaluate_video(gt: dict, video: str, inputs: dict[str, dict[int, list]]) -> dict:
    gframes = gt_frames(gt, video)
    out = {"gt": motion_summary(gt_tracks(gframes))}
    for source, boxes in inputs.items():
        for model in MODELS:
            for dist in DISTANCES:
                tracks = run_tracker(boxes, model, dist)
                hyps = hyp_frames(tracks, boxes)
                pairs = [(objs, hyps.get(f, [])) for f, objs in gframes]
                out[f"{source}/{model}/{dist}"] = {**clear_mot(pairs), "idf1": idf1(pairs), **motion_summary(tracks)}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", default="data/work/S1")
    ap.add_argument("--exp", default="E1")
    ap.add_argument("--out", default=str(ROOT / "docs" / "tracking-evaluation.json"))
    args = ap.parse_args()
    session = Path(args.session)
    gt = load(session / "gt_valtest.json.gz")
    preds = load(session / args.exp / "preds_valtest.json.gz")
    sc = json.loads((ROOT / "training" / "runs" / args.exp / "scores.json").read_text())
    conf, nms_iou = sc["conf"], sc["nms_iou"]
    report = {"detections": f"{args.exp} at conf {conf}, NMS {nms_iou}", "iou_match": IOU_MATCH,
              "max_missed": MAX_MISSED, "frames": "every 5th (10 fps)", "videos": {}}
    for video in sorted(gt["videos"], key=int):
        oracle = {f: [b for _, b in objs] for f, objs in gt_frames(gt, video)}
        report["videos"][video] = evaluate_video(gt, video, {
            "oracle": oracle, "model": model_boxes(preds, gt, video, conf, nms_iou)})
        print(f"video {video} done", flush=True)
    Path(args.out).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    for source in ("oracle", "model"):
        print(f"\n{source}: MOTA / IDF1 / ID switches per video")
        for model in MODELS:
            for dist in DISTANCES:
                row = [report["videos"][v][f"{source}/{model}/{dist}"] for v in report["videos"]]
                cells = "  ".join(f"{r['mota']:.3f}/{r['idf1']:.3f}/{r['id_switches']:>3}" for r in row)
                print(f"  {model:17s} d={dist:<3} {cells}")


if __name__ == "__main__":
    main()
