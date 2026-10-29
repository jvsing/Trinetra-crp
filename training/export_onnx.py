"""Export a trained checkpoint to ONNX at the frame's native shape, so the app feeds frames unpadded.

Runs on CPU in any environment with Ultralytics installed (the app's own environment does not need
it). VISEM frames are 640×480, so the default input is (height 480, width 640); both sides are
multiples of the model stride (32).

Usage: python training/export_onnx.py data/work/v7/sperm_yolo11s.pt --out weights/sperm_yolo11s.onnx [--hw 480 640]
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from ultralytics import YOLO


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("checkpoint")
    ap.add_argument("--out", required=True)
    ap.add_argument("--hw", type=int, nargs=2, default=(480, 640), metavar=("H", "W"))
    args = ap.parse_args()
    if any(v % 32 for v in args.hw):
        raise SystemExit(f"--hw {args.hw}: both sides must be multiples of 32")
    onnx = YOLO(args.checkpoint).export(format="onnx", imgsz=list(args.hw), opset=12, simplify=True,
                                       dynamic=False, device="cpu")
    shutil.copy(onnx, args.out)
    print(f"wrote {args.out} (input 1x3x{args.hw[0]}x{args.hw[1]})")


if __name__ == "__main__":
    main()
