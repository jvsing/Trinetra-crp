"""Build the bundled demo sample + ground truth from VISEM-Tracking video 11.

Reproducible recipe (run once, outputs are committed under ``samples/``):

1. Raw video: ``11_09.01.23_JMA.avi`` from the VISEM dataset (the local
   ``data/raw/11_09.01.23_JMA.avi.zip``). VISEM-Tracking video ``11`` is the first 30 s
   (frames 0–1469) of this recording.
2. Annotations: ``data/json_per_video/11.json`` from the Hugging Face mirror
   of VISEM-Tracking (``sperm-net/VISEM-Tracking``, CC BY 4.0).
3. This script cuts the first ``--seconds`` of the raw video, re-encodes it as
   H.264 MP4 (small enough to ship) and writes a compact ground-truth JSON with
   pixel ``[x, y, w, h, class_id, track_id]`` boxes per source frame index.

Usage::

    python scripts/prepare_visem_tracking_sample.py \
        --video data/work/11_09.01.23_JMA.avi --labels data/work/11.json --seconds 30
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "samples"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--labels", required=True)
    ap.add_argument("--seconds", type=float, default=30.0)
    ap.add_argument("--crf", type=int, default=23)
    args = ap.parse_args()

    OUT_DIR.mkdir(exist_ok=True)
    cap = cv2.VideoCapture(args.video)
    fps = cap.get(cv2.CAP_PROP_FPS)
    cap.release()
    n_frames = int(round(args.seconds * fps))

    import imageio_ffmpeg

    out_video = OUT_DIR / "visem_tracking_11_first30s.mp4"
    subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
            "-i", args.video, "-frames:v", str(n_frames),
            "-c:v", "libx264", "-preset", "medium", "-crf", str(args.crf),
            "-pix_fmt", "yuv420p", "-fps_mode", "passthrough", "-an", str(out_video),
        ],
        check=True,
    )

    raw = json.loads(Path(args.labels).read_text())
    frames: dict[str, list] = {}
    track_ids: dict[str, int] = {}
    for f in raw["frames"]:
        idx = int(re.search(r"_frame_(\d+)", f["frame_id"]).group(1))
        if idx >= n_frames:
            continue
        objs = f["objects"]
        boxes = []
        for (x, y, w, h), cat, fid in zip(objs["coco_bbox"], objs["categories"], objs["feature_ids"]):
            tid = track_ids.setdefault(fid, len(track_ids))
            boxes.append([round(x, 1), round(y, 1), round(w, 1), round(h, 1), int(cat), tid])
        frames[str(idx)] = boxes

    gt = {
        "source": "VISEM-Tracking video 11 (Thambawita et al., Scientific Data 2023), CC BY 4.0",
        "source_url": "https://huggingface.co/datasets/sperm-net/VISEM-Tracking",
        "raw_video": "VISEM 11_09.01.23_JMA.avi (Haugen et al., MMSys 2019), CC BY-NC 4.0",
        "fps": fps,
        "frames_covered": n_frames,
        "classes": {"0": "sperm", "1": "sperm cluster", "2": "small or pinhead sperm"},
        "box_format": "[x, y, w, h, class_id, track_id] in source-frame pixels",
        "frames": frames,
    }
    (OUT_DIR / "visem_tracking_11_gt.json").write_text(json.dumps(gt, separators=(",", ":")))
    print(f"wrote {out_video} ({out_video.stat().st_size / 1e6:.1f} MB), {len(frames)} GT frames, {len(track_ids)} GT tracks")


if __name__ == "__main__":
    main()
