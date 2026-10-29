"""Score one Kaggle experiment on the val videos and seal its test scores (docs/final plan.md §4).

Reads ``<session>/gt_valtest.json.gz`` and ``<session>/<ID>/preds_valtest.json.gz`` (written by
``kaggle_train.py``) and scores them with the app's own metric (``evaluate_detections``, IoU >= 0.3;
boxes rounded and clipped as ``OnnxSpermDetector`` does):

1. Calibrates class-agnostic NMS IoU {0.5, 0.6, 0.7} and conf 0.05-0.80 (step 0.025) on the val
   videos: highest macro interior F1, and within 0.003 the lower count MAE. ``--fixed CONF NMS``
   skips this.
2. Writes ``training/runs/<ID>/scores.json``: val per video and macro, full frame and interior,
   threshold-free AP, an error breakdown, recall by sperm speed, and per-class recall for 3-class
   models. The same for the test videos goes to ``test_scores_sealed.json``, which is not printed.
3. With ``--ref``, applies the decision rule of §4.6 and appends a row to ``training/runs/EXPERIMENTS.md``.

Usage: python training/score_runs.py --session data/work/S1 --exp E3 [--ref E1] [--costly] [--fixed 0.4 0.5]
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import shutil
from pathlib import Path

import cv2
import numpy as np

from trinetra.pipeline.metrics import evaluate_detections, iou, match_indices, near_border

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "training" / "runs"
NMS_GRID = (0.5, 0.6, 0.7)
CONF_GRID = [round(0.05 + 0.025 * i, 3) for i in range(31)]
TIE = 0.003


def load(path: Path) -> dict:
    with gzip.open(path, "rt") as fh:
        return json.load(fh)


# ------------------------------------------------------------------ predictions -> app boxes
def app_boxes(raw: list, nms_iou: float, image_hw) -> list[tuple]:
    """Raw ``[x1, y1, x2, y2, conf, cls]`` -> class-agnostic NMS, then round and clip like the app.

    Returns ``[((x, y, w, h), score, cls), ...]``.
    """
    if not raw:
        return []
    xywh = [[b[0], b[1], b[2] - b[0], b[3] - b[1]] for b in raw]
    idx = np.array(cv2.dnn.NMSBoxes(xywh, [b[4] for b in raw], 0.0, nms_iou)).reshape(-1)
    h, w = image_hw
    out = []
    for i in idx:
        x1, y1, x2, y2, s, c = raw[i]
        x0, y0 = max(0, int(round(x1))), max(0, int(round(y1)))
        xe, ye = min(w, int(round(x2))), min(h, int(round(y2)))
        if xe > x0 and ye > y0:
            out.append(((x0, y0, xe - x0, ye - y0), float(s), int(c)))
    return out


def video_boxes(preds: dict, gt: dict, video: str, nms_iou: float) -> dict:
    hw = gt["image_hw"][video]
    return {f: app_boxes(preds.get(video, {}).get(f, []), nms_iou, hw) for f in gt["videos"][video]}


# ------------------------------------------------------------------ fast threshold sweep
def outcome_table(boxes: dict, gts: dict, image_hw, margin: float) -> dict:
    """One greedy match per frame at the lowest threshold. Matching in score order means any higher
    threshold keeps a prefix of the same decisions, so every threshold is scored from this table."""
    s, kind, inner, frame, n_gt = [], [], [], [], []
    for fi, (f, gt_rows) in enumerate(gts.items()):
        g = [r[:4] for r in gt_rows]
        border = {j for j, b in enumerate(g) if margin and near_border(b, margin, image_hw)}
        for box, score, j, _ in match_indices([(b, sc) for b, sc, _ in boxes[f]], g, 0.3):
            ignored = margin and (j in border or (j < 0 and near_border(box, margin, image_hw)))
            s.append(score)
            kind.append(0 if ignored else 1 if j >= 0 else 2)  # 0 ignored, 1 TP, 2 FP
            inner.append(not (margin and near_border(box, margin, image_hw)))
            frame.append(fi)
        n_gt.append(len(g) - len(border))
    return {"s": np.array(s), "kind": np.array(kind, int), "inner": np.array(inner, bool),
            "frame": np.array(frame, int), "n_gt": np.array(n_gt, float)}


def at_threshold(t: dict, conf: float) -> dict:
    keep = t["s"] >= conf
    tp, fp = int(((t["kind"] == 1) & keep).sum()), int(((t["kind"] == 2) & keep).sum())
    fn = int(t["n_gt"].sum()) - tp
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f1 = 2 * p * r / (p + r) if p and r else 0.0
    counts = np.bincount(t["frame"][keep & t["inner"]], minlength=len(t["n_gt"]))
    return {"f1": f1, "count_mae": float(np.abs(counts - t["n_gt"]).mean()) if len(t["n_gt"]) else 0.0}


def calibrate(preds: dict, gt: dict, margin: float) -> tuple[float, float, list[dict]]:
    sweep = []
    for nms_iou in NMS_GRID:
        tables = {v: outcome_table(video_boxes(preds, gt, v, nms_iou), gt["videos"][v], gt["image_hw"][v], margin)
                  for v in gt["val"] if v in gt["videos"]}
        for conf in CONF_GRID:
            rows = [at_threshold(t, conf) for t in tables.values()]
            sweep.append({"nms": nms_iou, "conf": conf, "macro_f1": round(float(np.mean([r["f1"] for r in rows])), 4),
                          "count_mae": round(float(np.mean([r["count_mae"] for r in rows])), 3)})
    top = max(r["macro_f1"] for r in sweep)
    best = min((r for r in sweep if r["macro_f1"] >= top - TIE), key=lambda r: r["count_mae"])
    return best["conf"], best["nms"], sweep


# ------------------------------------------------------------------ full scoring at the operating point
KEYS = ("precision", "recall", "f1", "average_precision", "count_mae", "mean_gt_per_frame", "mean_pred_per_frame",
        "tp", "fp", "fn")


def score_video(boxes: dict, gts: dict, image_hw, conf: float, margin: float) -> dict:
    out = {}
    for name, m in (("full", 0), ("interior", margin)):
        kw = {"iou_threshold": 0.3, "border_margin": m, "image_hw": image_hw}
        op = {f: [(b, s) for b, s, _ in bs if s >= conf] for f, bs in boxes.items()}
        r = evaluate_detections(op, {f: [g[:4] for g in rows] for f, rows in gts.items()}, **kw)
        ap = evaluate_detections({f: [(b, s) for b, s, _ in bs] for f, bs in boxes.items()},
                                 {f: [g[:4] for g in rows] for f, rows in gts.items()}, **kw)["average_precision"]
        row = {k: r[k] for k in KEYS if k != "average_precision"}
        row["average_precision"] = ap
        out[name] = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in row.items()}
    return out


def track_speeds(gts: dict) -> dict:
    """Centre displacement (px per labelled-frame step) of each GT box, from its track id; None if unknown."""
    pos = {}
    for f, rows in gts.items():
        for g in rows:
            if g[5] is not None:
                pos.setdefault(g[5], {})[int(f)] = (g[0] + g[2] / 2, g[1] + g[3] / 2)
    frames = sorted(int(f) for f in gts)
    step = min((b - a for a, b in zip(frames, frames[1:])), default=1)
    speed = {}
    for f, rows in gts.items():
        for j, g in enumerate(rows):
            track = pos.get(g[5], {}) if g[5] is not None else {}
            other = track.get(int(f) + step) or track.get(int(f) - step)
            here = track.get(int(f))
            speed[(f, j)] = math.hypot(other[0] - here[0], other[1] - here[1]) if other and here else None
    return speed


def diagnostics(per_video: dict, conf: float, margin: float, three_class: bool) -> dict:
    """Error breakdown (full frame), per-class recall (3-class models) and recall by speed (interior GT)."""
    fp_types, fn_types, cls_hits, speed_rows = {}, {}, {}, []
    for v, (boxes, gts, hw) in per_video.items():
        speeds = track_speeds(gts)
        for f, rows in gts.items():
            g = [r[:4] for r in rows]
            op = [(b, s) for b, s, _ in boxes[f] if s >= conf]
            res = match_indices(op, g, 0.3)
            hit = {j for _, _, j, _ in res if j >= 0}
            for box, _, j, best in res:
                if j >= 0:
                    continue
                cx, cy = box[0] + box[2] / 2, box[1] + box[3] / 2
                inside_cluster = any(r[4] == 1 and r[0] <= cx <= r[0] + r[2] and r[1] <= cy <= r[1] + r[3] for r in rows)
                ious = [iou(box, b) for b in g]
                kind = ("border" if near_border(box, margin, hw) else "inside cluster box" if inside_cluster
                        else "duplicate (GT already matched)" if any(x >= 0.3 for x in ious)
                        else "poor localisation (0.1-0.3 IoU)" if best >= 0.1 else "background (IoU < 0.1)")
                fp_types[kind] = fp_types.get(kind, 0) + 1
            low = [b for b, s, _ in boxes[f] if s < conf]
            for j, r in enumerate(rows):
                if j in hit:
                    continue
                kind = ("border" if near_border(r[:4], margin, hw) else "cluster GT" if r[4] == 1
                        else "near miss (a box with 0.1-0.3 IoU)" if any(iou(b, r[:4]) >= 0.1 for b, _ in op)
                        else "below threshold" if any(iou(b, r[:4]) >= 0.3 for b in low) else "no candidate")
                fn_types[kind] = fn_types.get(kind, 0) + 1
            for j, r in enumerate(rows):
                if not near_border(r[:4], margin, hw) and speeds.get((f, j)) is not None:
                    speed_rows.append((speeds[(f, j)], j in hit))
            if three_class:  # class-aware matching
                for k in (0, 1, 2):
                    gk = [r[:4] for r in rows if r[4] == k]
                    pk = [(b, s) for b, s, c in boxes[f] if s >= conf and c == k]
                    m = sum(1 for _, _, j, _ in match_indices(pk, gk, 0.3) if j >= 0)
                    tot = cls_hits.setdefault(str(k), [0, 0])
                    tot[0], tot[1] = tot[0] + m, tot[1] + len(gk)
    out = {"fp_types": dict(sorted(fp_types.items(), key=lambda kv: -kv[1])),
           "fn_types": dict(sorted(fn_types.items(), key=lambda kv: -kv[1]))}
    if cls_hits:
        out["class_recall"] = {k: {"recall": round(m / n, 4) if n else None, "gt": n} for k, (m, n) in cls_hits.items()}
    if len(speed_rows) >= 3:
        # Thirds by rank, not by value: most labelled heads do not move between labelled frames, so
        # value cut points would all be 0 and leave the slow third empty.
        rows = sorted(speed_rows, key=lambda r: r[0])
        thirds = np.array_split(np.arange(len(rows)), 3)
        out["recall_by_speed"] = {
            name: {"recall": round(float(np.mean([rows[i][1] for i in idx])), 4), "gt": len(idx),
                   "px_per_step": [round(rows[idx[0]][0], 2), round(rows[idx[-1]][0], 2)]}
            for name, idx in zip(("slow", "medium", "fast"), thirds)}
    return out


def score_split(preds: dict, gt: dict, videos, conf: float, nms_iou: float, margin: float,
                three_class: bool = False) -> dict:
    per, data = {}, {}
    for v in videos:
        if v not in gt["videos"]:
            continue
        boxes = video_boxes(preds, gt, v, nms_iou)
        per[v] = score_video(boxes, gt["videos"][v], gt["image_hw"][v], conf, margin)
        data[v] = (boxes, gt["videos"][v], gt["image_hw"][v])

    def macro(block, key):
        vals = [p[block][key] for p in per.values() if p[block][key] is not None]
        return round(float(np.mean(vals)), 4) if vals else None

    return {"per_video": per,
            "macro": {f"{k}_{b}": macro(b, k) for b in ("interior", "full") for k in ("f1", "average_precision", "count_mae")},
            "diagnostics": diagnostics(data, conf, margin, three_class)}


# ------------------------------------------------------------------ decision rule (plan §4.6)
def seed_noise() -> float | None:
    a, b = RUNS / "E1" / "scores.json", RUNS / "E2" / "scores.json"
    if not (a.is_file() and b.is_file()):
        return None
    f = lambda p: json.loads(p.read_text())["val"]["macro"]["f1_interior"]  # noqa: E731
    return abs(f(a) - f(b))


def decide(cand: dict, ref: dict, costly: bool) -> dict:
    delta_seed = seed_noise()
    g = max(0.02 if costly else 0.01, 2 * delta_seed if delta_seed is not None else 0.0)
    d = cand["macro"]["f1_interior"] - ref["macro"]["f1_interior"]
    per = {v: round(cand["per_video"][v]["interior"]["f1"] - ref["per_video"][v]["interior"]["f1"], 4)
           for v in cand["per_video"] if v in ref["per_video"]}
    need = max(1, round(2 * len(per) / 3))
    improved = sum(1 for x in per.values() if x > 0)
    keep = d >= g and improved >= need and min(per.values(), default=0) >= -g
    return {"delta_macro_f1_interior": round(d, 4), "per_video_delta": per, "g": round(g, 4),
            "delta_seed": delta_seed, "improved_videos": f"{improved}/{len(per)}", "keep": keep}


def append_row(exp: str, note: str, val: dict, conf: float, nms_iou: float, verdict: dict | None) -> None:
    table = RUNS / "EXPERIMENTS.md"
    if not table.is_file():
        table.write_text("# Experiments\n\nVal videos only; test scores stay sealed until the final session "
                         "(docs/final plan.md §4). F1 at IoU 0.3, interior = objects centred >= 20 px from the edge.\n\n"
                         "| ID | Change | Val macro F1 (interior) | Full frame | Per video (interior) | conf / NMS | Δ vs ref | Verdict |\n"
                         "|---|---|---|---|---|---|---|---|\n", encoding="utf-8")
    per = ", ".join(f"{v}: {p['interior']['f1']:.3f}" for v, p in val["per_video"].items())
    delta = f"{verdict['delta_macro_f1_interior']:+.4f} (g {verdict['g']:.3f}, {verdict['improved_videos']} better)" if verdict else "—"
    keep = ("keep" if verdict["keep"] else "drop") if verdict else "reference"
    with table.open("a", encoding="utf-8") as fh:
        fh.write(f"| {exp} | {note} | {val['macro']['f1_interior']:.4f} | {val['macro']['f1_full']:.4f} | {per} | "
                 f"{conf} / {nms_iou} | {delta} | {keep} |\n")


def main() -> None:
    global RUNS
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", required=True, help="folder holding gt_valtest.json.gz and <ID>/preds_valtest.json.gz")
    ap.add_argument("--exp", required=True)
    ap.add_argument("--ref", help="experiment ID to compare against (its scores.json must exist)")
    ap.add_argument("--costly", action="store_true", help="the change costs CPU time or complexity in the app (gate 0.02)")
    ap.add_argument("--fixed", type=float, nargs=2, metavar=("CONF", "NMS"), help="skip calibration")
    ap.add_argument("--note", default=None)
    ap.add_argument("--no-table", action="store_true", help="do not append to EXPERIMENTS.md")
    ap.add_argument("--runs-dir", default=str(RUNS), help="where run folders and EXPERIMENTS.md live")
    args = ap.parse_args()
    RUNS = Path(args.runs_dir)

    session = Path(args.session)
    gt, preds = load(session / "gt_valtest.json.gz"), load(session / args.exp / "preds_valtest.json.gz")
    margin = gt.get("border_margin", 20)
    record = session / "session.json"
    entries = json.loads(record.read_text())["experiments"] if record.is_file() else []
    entry = next((e for e in entries if e["id"] == args.exp), {})
    three_class = entry.get("labels") == "three" or any(
        b[5] for frames in preds.values() for boxes in frames.values() for b in boxes)
    sweep = None
    if args.fixed:
        conf, nms_iou = args.fixed
    else:
        conf, nms_iou, sweep = calibrate(preds, gt, margin)
    val = score_split(preds, gt, gt["val"], conf, nms_iou, margin, three_class)
    test = score_split(preds, gt, gt["test"], conf, nms_iou, margin, three_class)

    out = RUNS / args.exp
    out.mkdir(parents=True, exist_ok=True)
    for name in ("results.csv", "args.yaml", "pseudo_stats.json"):
        if (session / args.exp / name).is_file():
            shutil.copy(session / args.exp / name, out / name)
    note = args.note if args.note is not None else entry.get("note")
    verdict = None
    if args.ref:
        verdict = decide(val, json.loads((RUNS / args.ref / "scores.json").read_text())["val"], args.costly)
    (out / "scores.json").write_text(json.dumps(
        {"exp": args.exp, "note": note, "conf": conf, "nms_iou": nms_iou, "border_margin": margin,
         "calibrated": sweep is not None, "val": val, "verdict": verdict, "calibration_sweep": sweep}, indent=2))
    (out / "test_scores_sealed.json").write_text(json.dumps({"exp": args.exp, "conf": conf, "nms_iou": nms_iou,
                                                             "test": test}, indent=2))
    if not args.no_table:
        append_row(args.exp, note or "", val, conf, nms_iou, verdict)

    print(f"{args.exp}: conf {conf}, NMS {nms_iou}" + (" (calibrated on val)" if sweep else " (fixed)"))
    for v, p in val["per_video"].items():
        print(f"  val {v}: interior F1 {p['interior']['f1']}  full F1 {p['full']['f1']}  "
              f"count MAE {p['interior']['count_mae']}")
    print(f"  macro interior F1 {val['macro']['f1_interior']}  full {val['macro']['f1_full']}")
    print(f"  diagnostics: {json.dumps(val['diagnostics'])}")
    if verdict:
        print(f"  vs {args.ref}: {json.dumps(verdict)}")
    print(f"wrote {out / 'scores.json'} (test scores sealed in {out / 'test_scores_sealed.json'})")


if __name__ == "__main__":
    main()
