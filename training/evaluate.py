"""Score the trained detector against the classical baseline on the bundled VISEM-Tracking video 11.

Both detectors see exactly what the pipeline gives them (grayscale frames from the bundled MP4)
and are scored with the pipeline's own ``evaluate_detections`` (IoU >= 0.3, one-to-one matching),
both over the full frame and with a 20 px border band ignored (``interior_20px``; annotators mostly
skipped half-visible objects at the edge, see docs/final plan.md §4.5).

Splits (video 11 was never used to train the model):
  held_out : source frames 700-1399, every 5th  (the README's headline split)
  early    : source frames 0-699, every 5th     (tunes the classical detector and, with
             --calibrate, the trained model's confidence threshold)

The trained model is run once at conf 0.05; any higher threshold is applied afterwards, which gives
the same boxes as running at that threshold (NMS only lets a box be suppressed by a higher-scored
one). AP is computed from all predictions at conf >= 0.05, so it does not depend on the threshold.

Usage:
  python training/evaluate.py [--weights W.onnx] [--out evaluation.json]
                              [--conf C | --calibrate [--write-sidecar]] [--diagnostics]
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import cv2

from trinetra.pipeline.detection import ClassicalCVDetector, OnnxSpermDetector
from trinetra.pipeline.metrics import evaluate_detections
from trinetra.pipeline.preprocessing import to_gray

ROOT = Path(__file__).resolve().parents[1]
VIDEO = ROOT / "samples" / "visem_tracking_11_first30s.mp4"
GT = json.loads((ROOT / "samples" / "visem_tracking_11_gt.json").read_text())["frames"]
SPLITS = {"held_out": range(700, 1400, 5), "early": range(0, 700, 5)}
KEYS = ("precision", "recall", "f1", "mean_iou_matched", "count_mae", "count_r2",
        "mean_gt_per_frame", "mean_pred_per_frame", "tp", "fp", "fn")
RAW_CONF = 0.05
BORDER = 20
SWEEP = [round(0.05 + 0.025 * i, 3) for i in range(31)]  # 0.05 … 0.80


def load_frames(indices: set[int]) -> dict:
    cap = cv2.VideoCapture(str(VIDEO))
    out, i = {}, 0
    while i <= max(indices):
        ok, frame = cap.read()
        if not ok:
            break
        if i in indices:
            out[i] = to_gray(frame)
        i += 1
    cap.release()
    return out


def predict(detector, frames: dict) -> tuple[dict, float]:
    t0 = time.perf_counter()
    preds = {i: [(d.bbox, d.score) for d in detector.detect(img, i)] for i, img in frames.items()}
    return preds, 1000 * (time.perf_counter() - t0) / len(frames)


def at_conf(preds: dict, conf: float) -> dict:
    return {i: [p for p in ps if p[1] >= conf] for i, ps in preds.items()}


def gts_for(frames) -> dict:
    return {i: [b[:4] for b in GT[str(i)]] for i in frames}


def score(preds: dict, gts: dict, image_hw, margin: float = 0, ap_preds: dict | None = None) -> dict:
    kw = {"iou_threshold": 0.3, "border_margin": margin, "image_hw": image_hw}
    result = evaluate_detections(preds, gts, **kw)
    row = {k: (round(result[k], 4) if isinstance(result.get(k), float) else result.get(k)) for k in KEYS}
    ap = evaluate_detections(ap_preds if ap_preds is not None else preds, gts, **kw)["average_precision"]
    row["average_precision"] = round(ap, 4) if ap is not None else None
    return row


def calibrate(raw: dict, gts: dict) -> tuple[float, list[dict]]:
    """Highest full-frame F1 on the calibration frames; within 0.003, the lower count MAE wins."""
    table = []
    for c in SWEEP:
        r = evaluate_detections(at_conf(raw, c), gts, iou_threshold=0.3)
        table.append({"conf": c, "f1": round(r["f1"] or 0.0, 4), "count_mae": round(r["count_mae"], 3)})
    top = max(t["f1"] for t in table)
    best = min((t for t in table if t["f1"] >= top - 0.003), key=lambda t: t["count_mae"])
    return best["conf"], table


def edge_recall(preds: dict, gts: dict, image_hw) -> dict:
    """Recall of GT objects centred within 20 px of each side (catches letterbox-placement regressions)."""
    h, w = image_hw
    sides = {"top": lambda cx, cy: cy < BORDER, "bottom": lambda cx, cy: cy > h - BORDER,
             "left": lambda cx, cy: cx < BORDER, "right": lambda cx, cy: cx > w - BORDER}
    out = {}
    for side, test in sides.items():
        sub = {i: [g for g in gs if test(g[0] + g[2] / 2, g[1] + g[3] / 2)] for i, gs in gts.items()}
        r = evaluate_detections(preds, sub, iou_threshold=0.3)
        out[side] = {"gt": r["gt_objects"], "recall": round(r["recall"], 3) if r["recall"] is not None else None}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default=str(ROOT / "weights" / "sperm_yolo11s.onnx"))
    ap.add_argument("--out", default=str(ROOT / "weights" / "evaluation.json"))
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--conf", type=float, help="confidence threshold (default: the weights' sidecar, else 0.25)")
    group.add_argument("--calibrate", action="store_true", help="choose conf on the early frames")
    ap.add_argument("--write-sidecar", action="store_true", help="with --calibrate: save conf next to the weights")
    ap.add_argument("--diagnostics", action="store_true", help="print recall near each image edge")
    args = ap.parse_args()

    frames = load_frames(set().union(*SPLITS.values()))
    image_hw = next(iter(frames.values())).shape[:2]
    yolo = OnnxSpermDetector(args.weights, conf=RAW_CONF)
    if not yolo.available:
        raise SystemExit(yolo.unavailable_reason)
    raw = {}
    for idx in SPLITS.values():
        raw.update(predict(yolo, {i: frames[i] for i in idx if i in frames})[0])

    calibration = None
    if args.calibrate:
        conf, calibration = calibrate({i: raw[i] for i in SPLITS["early"]}, gts_for(SPLITS["early"]))
    else:
        conf = args.conf if args.conf is not None else OnnxSpermDetector(args.weights).conf
    held = {i: frames[i] for i in SPLITS["held_out"] if i in frames}
    ms_yolo = predict(OnnxSpermDetector(args.weights, conf=conf), held)[1]  # timing at the operating point
    classical = ClassicalCVDetector()
    cls_preds, ms_cls = {}, None
    for split, idx in SPLITS.items():
        p, ms = predict(classical, {i: frames[i] for i in idx if i in frames})
        cls_preds.update(p)
        ms_cls = ms if split == "held_out" else ms_cls

    report: dict = {
        "video": "VISEM-Tracking video 11 (bundled sample, never seen in training)",
        "weights": Path(args.weights).name, "input_hw": [yolo.in_h, yolo.in_w],
        "iou_threshold": 0.3, "confidence_threshold": conf,
        "calibrated_on": "early frames 0-695 (same video, not the held-out frames)" if args.calibrate else None,
        "ap_note": f"AP uses every prediction at conf >= {RAW_CONF} (trained model)",
        "border_margin_px": BORDER, "splits": {},
    }
    for split, idx in SPLITS.items():
        ids = [i for i in idx if i in frames]
        gts = gts_for(ids)
        y_raw = {i: raw[i] for i in ids}
        y_op, c_op = at_conf(y_raw, conf), {i: cls_preds[i] for i in ids}
        block = {"frames": len(ids)}
        for name, margin in (("full_frame", 0), (f"interior_{BORDER}px", BORDER)):
            block[name] = {"trained_yolo11s": score(y_op, gts, image_hw, margin, ap_preds=y_raw),
                           "classical_baseline": score(c_op, gts, image_hw, margin)}
        block["full_frame"]["trained_yolo11s"]["ms_per_frame"] = round(ms_yolo, 1) if split == "held_out" else None
        block["full_frame"]["classical_baseline"]["ms_per_frame"] = round(ms_cls, 1) if split == "held_out" else None
        report["splits"][split] = block
    held_ids = [i for i in SPLITS["held_out"] if i in frames]
    report["edge_recall_held_out"] = {
        "trained_yolo11s": edge_recall(at_conf({i: raw[i] for i in held_ids}, conf), gts_for(held_ids), image_hw),
        "classical_baseline": edge_recall({i: cls_preds[i] for i in held_ids}, gts_for(held_ids), image_hw)}
    if calibration:
        report["calibration_sweep_early"] = calibration
    Path(args.out).write_text(json.dumps(report, indent=2))

    if args.write_sidecar:
        if not args.calibrate:
            raise SystemExit("--write-sidecar needs --calibrate")
        sidecar = Path(args.weights).with_suffix(".json")
        settings = {**yolo.settings, "conf": conf, "iou": yolo.iou, "input_hw": [yolo.in_h, yolo.in_w],
                    "classes": ["sperm"], "temporal_offset_s": None, "border_margin_px": BORDER,
                    "calibrated_on": "video 11 frames 0-695"}
        sidecar.write_text(json.dumps(settings, indent=2) + "\n")
        print(f"wrote {sidecar}")

    print(f"input {yolo.in_h}x{yolo.in_w}, conf {conf}" + (" (calibrated on early frames)" if args.calibrate else ""))
    for split, rows in report["splits"].items():
        print(f"\n{split} ({rows['frames']} frames)")
        for block in ("full_frame", f"interior_{BORDER}px"):
            for name, r in rows[block].items():
                print(f"  {block:13s} {name:19s} P={r['precision']:.3f} R={r['recall']:.3f} F1={r['f1']:.3f} "
                      f"AP={r['average_precision']:.3f} countMAE={r['count_mae']:.2f}"
                      + (f" {r['ms_per_frame']} ms/frame" if r.get("ms_per_frame") else ""))
    if args.diagnostics:
        print("\nrecall within 20 px of each edge (held-out):")
        for name, sides in report["edge_recall_held_out"].items():
            print(f"  {name:19s} " + "  ".join(f"{s}={v['recall']} (n={v['gt']})" for s, v in sides.items()))
    print(f"\nwrote {args.out}")


if __name__ == "__main__":
    main()
