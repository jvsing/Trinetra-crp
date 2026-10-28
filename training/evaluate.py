"""Score the trained detector against the classical baseline on the bundled VISEM-Tracking video 11.

Both detectors see exactly what the pipeline gives them (grayscale frames from the bundled MP4)
and are scored with the pipeline's own ``evaluate_detections`` (IoU >= 0.3, one-to-one matching).

Splits (video 11 was never used to train the model):
  held-out : source frames 700-1399, every 5th  (the README's headline split)
  early    : source frames 0-699, every 5th     (used to tune the classical detector)

Usage: python training/evaluate.py [--weights weights/sperm_yolo11s.onnx] [--out weights/evaluation.json]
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
KEYS = ("precision", "recall", "f1", "mean_iou_matched", "average_precision", "count_mae", "count_r2",
        "mean_gt_per_frame", "mean_pred_per_frame", "tp", "fp", "fn")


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


def score(detector, frames: dict) -> dict:
    t0 = time.perf_counter()
    preds = {i: [(d.bbox, d.score) for d in detector.detect(img, i)] for i, img in frames.items()}
    ms = 1000 * (time.perf_counter() - t0) / len(frames)
    gts = {i: [b[:4] for b in GT[str(i)]] for i in frames}
    result = evaluate_detections(preds, gts, iou_threshold=0.3)
    row = {k: (round(result[k], 4) if isinstance(result.get(k), float) else result.get(k)) for k in KEYS if k in result}
    row["ms_per_frame"] = round(ms, 1)
    return row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default=str(ROOT / "weights" / "sperm_yolo11s.onnx"))
    ap.add_argument("--out", default=str(ROOT / "weights" / "evaluation.json"))
    args = ap.parse_args()

    frames = load_frames(set().union(*SPLITS.values()))
    detectors = {"trained_yolo11s": OnnxSpermDetector(args.weights), "classical_baseline": ClassicalCVDetector()}
    report: dict = {"video": "VISEM-Tracking video 11 (bundled sample, never seen in training)",
                    "iou_threshold": 0.3, "confidence_threshold": detectors["trained_yolo11s"].conf, "splits": {}}
    for split, idx in SPLITS.items():
        subset = {i: frames[i] for i in idx if i in frames}
        report["splits"][split] = {"frames": len(subset), **{n: score(d, subset) for n, d in detectors.items()}}
    Path(args.out).write_text(json.dumps(report, indent=2))
    for split, rows in report["splits"].items():
        print(f"\n{split} ({rows['frames']} frames)")
        for name in detectors:
            r = rows[name]
            print(f"  {name:20s} P={r['precision']:.3f} R={r['recall']:.3f} F1={r['f1']:.3f} "
                  f"mIoU={r['mean_iou_matched']:.3f} AP={r['average_precision']:.3f} {r['ms_per_frame']} ms/frame")
    print(f"\nwrote {args.out}")


if __name__ == "__main__":
    main()
