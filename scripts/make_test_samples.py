"""Bundle VISEM-Tracking test videos 60 and 82 with their expert boxes, in the app's sample format.

The improvement study's test split is videos 11, 60 and 82. Video 11 is already bundled (samples/visem_tracking_11_*).
This copies 60 and 82 from data/raw/visem_videos/ and converts their annotations from data/work/S1/gt_valtest.json.gz
(boxes on every 5th frame, string track IDs) to samples/visem_tracking_<id>_gt.json: {"source", "frames_covered",
"frames": {source_frame: [[x, y, w, h, class, track_id], ...]}} with integer track IDs, which runner.GroundTruth reads.

Usage: python scripts/make_test_samples.py
"""

from __future__ import annotations

import gzip
import json
import shutil
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
VIDEOS = ROOT / "data" / "raw" / "visem_videos"
GT = ROOT / "data" / "work" / "S1" / "gt_valtest.json.gz"
OUT = ROOT / "samples"


def main() -> None:
    gt = json.load(gzip.open(GT, "rt", encoding="utf-8"))
    for vid in ("60", "82"):
        src = VIDEOS / f"{vid}.mp4"
        dst = OUT / f"visem_tracking_{vid}.mp4"
        shutil.copyfile(src, dst)
        cap = cv2.VideoCapture(str(dst))
        n_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        cap.release()
        ids: dict[str, int] = {}
        frames = {}
        for frame, boxes in gt["videos"][vid].items():
            frames[str(int(frame))] = [[*b[:5], ids.setdefault(b[5], len(ids) + 1)] for b in boxes]
        data = {"source": f"VISEM-Tracking video {vid} expert annotations (every 5th frame), CC BY 4.0",
                "frames_covered": n_frames, "frames": frames}
        (OUT / f"visem_tracking_{vid}_gt.json").write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
        print(f"video {vid}: {n_frames} frames, {len(frames)} annotated frames, {len(ids)} tracks")


if __name__ == "__main__":
    main()
