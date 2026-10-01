"""Grid-search ClassicalCVDetector parameters on a tuning split, report on a held-out split.

Tuning split : VISEM-Tracking video 11, source frames 0–699, every 5th frame.
Held-out     : source frames 700–1399, every 5th frame (never used for tuning).
Frames >= 1400 are excluded because MP4 frame alignment was only verified up to 1400.

Usage: python scripts/tune_detector.py
"""

from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.detection import ClassicalCVDetector, DetectorParams  # noqa: E402
from app.services.metrics import evaluate_detections  # noqa: E402

VIDEO = ROOT / "samples" / "visem_tracking_11_first30s.mp4"
GT = json.loads((ROOT / "samples" / "visem_tracking_11_gt.json").read_text())["frames"]
TUNE = set(range(0, 700, 5))
HOLD = set(range(700, 1400, 5))


def load_frames(indices: set[int]) -> dict[int, "cv2.Mat"]:
    cap = cv2.VideoCapture(str(VIDEO))
    out, i = {}, 0
    while i <= max(indices):
        ok, f = cap.read()
        if not ok:
            break
        if i in indices:
            out[i] = f
        i += 1
    return out


def score(params: DetectorParams, frames: dict) -> dict:
    det = ClassicalCVDetector(params)
    preds = {i: [(d.bbox, d.score) for d in det.detect(img, i)] for i, img in frames.items()}
    gts = {i: [b[:4] for b in GT[str(i)]] for i in frames}
    return evaluate_detections(preds, gts, iou_threshold=0.3)


def main() -> None:
    frames = load_frames(TUNE | HOLD)
    tune = {i: frames[i] for i in TUNE}
    hold = {i: frames[i] for i in HOLD}
    best = None
    grid = itertools.product([7, 9, 11], [45, 60, 75, 90], [4], [5, 7, 9])
    for k, thr, min_area, pad in grid:
        p = DetectorParams(tophat_kernel=k, threshold=thr, min_area=min_area, box_pad=pad)
        r = score(p, tune)
        if best is None or (r["f1"] or 0) > (best[1]["f1"] or 0):
            best = (p, r)
    p, r = best
    print("best params:", p)
    print(f"tuning  F1={r['f1']:.3f} P={r['precision']:.3f} R={r['recall']:.3f} mIoU={r['mean_iou_matched']:.3f}")
    h = score(p, hold)
    print(f"held-out F1={h['f1']:.3f} P={h['precision']:.3f} R={h['recall']:.3f} mIoU={h['mean_iou_matched']:.3f} AP@0.3={h['average_precision']:.3f}")


if __name__ == "__main__":
    main()
