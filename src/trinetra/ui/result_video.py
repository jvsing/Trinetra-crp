"""Result video: the analysed window replayed with this analysis's detections and motility-coloured paths.

Detections are stored per sampled frame without track IDs, so the analysis's tracker is replayed on them with the
analysis's own settings. The tracker is deterministic, so this gives the same tracks and IDs as the run, and each
path takes the motility class the run gave that track (result["tracks"]). Frames are read from the source video
in order (no seeking) and encoded as H.264 for the browser.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import cv2
import numpy as np

from trinetra.pipeline.tracking import CentroidTracker

# BGR, matching the trajectory figure: green progressive, orange non-progressive, red immotile.
CLASS_BGR = {"progressive": (90, 200, 60), "non_progressive": (30, 165, 255), "immotile": (60, 60, 230)}
BOX_BGR = (21, 204, 250)  # yellow, as in the detection overlay
TRAIL = 30  # sampled frames of path behind each head (3 s at 10 frames/s)


def _tracks(result: dict, detections: list) -> dict[int, list[tuple[int, float, float]]]:
    """Track id -> [(sample index, x, y)], replayed exactly as the run linked them."""
    cfg = result.get("config") or {}
    tracker = CentroidTracker(float(cfg.get("tracking_max_distance", 25.0)), int(cfg.get("tracking_max_missed", 2)))
    n = len((result.get("frames") or {}).get("source_indices") or [])
    fps = float((result.get("frames") or {}).get("sampling_fps") or 10.0)
    by_frame: dict[int, list] = {}
    for i, d in enumerate(detections):
        by_frame.setdefault(d.frame_index, []).append((i, d))
    for k in range(n):
        tracker.update(by_frame.get(k, []), k, k / fps)
    return {t.id: [(p.frame_index, p.x, p.y) for p in t.points] for t in tracker.finish()}


def render(video_path: str, result: dict, detections: list) -> bytes | None:
    """The annotated MP4 as bytes, or None when the source video or sampled frames are unavailable."""
    import imageio_ffmpeg

    frames = result.get("frames") or {}
    sources = frames.get("source_indices") or []
    if not sources or not Path(video_path).exists():
        return None
    fps = float(frames.get("sampling_fps") or 10.0)
    classes = {int(t["id"]): t.get("motility_class") for t in result.get("tracks") or []}
    paths = _tracks(result, detections)
    by_frame: dict[int, list] = {}
    for d in detections:
        by_frame.setdefault(d.frame_index, []).append(d)
    wanted = {src: k for k, src in enumerate(sources)}

    cap = cv2.VideoCapture(video_path)
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fd, name = tempfile.mkstemp(suffix=".mp4")
    os.close(fd)  # ffmpeg writes the file; an open handle would block deleting it on Windows
    out = Path(name)
    writer = imageio_ffmpeg.write_frames(str(out), (w, h), fps=fps, codec="libx264", quality=None, macro_block_size=8,
                                         output_params=["-crf", "23", "-movflags", "+faststart"], ffmpeg_log_level="error")
    writer.send(None)
    try:
        src, last = 0, max(sources)
        while src <= last:
            ok, img = cap.read()
            if not ok:
                break
            k = wanted.get(src)
            src += 1
            if k is None:
                continue
            for tid, pts in paths.items():  # paths first, so boxes stay on top
                cls = classes.get(tid)
                seg = [(round(x), round(y)) for i, x, y in pts if k - TRAIL < i <= k]
                if cls is None or len(seg) < 2 or pts[0][0] > k:
                    continue
                color = CLASS_BGR.get(cls, (200, 200, 200))
                line = np.array(seg, np.int32).reshape(-1, 1, 2)
                cv2.polylines(img, [line], False, color, 1, cv2.LINE_AA)
                cv2.circle(img, seg[-1], 2, color, -1, cv2.LINE_AA)
            dets = by_frame.get(k, [])
            for d in dets:
                cv2.rectangle(img, (d.x, d.y), (d.x + d.w, d.y + d.h), BOX_BGR, 1, cv2.LINE_AA)
            label = f"frame {k + 1}/{len(sources)}  {frames.get('start_s', 0) + k / fps:4.1f} s  {len(dets)} heads"
            cv2.rectangle(img, (6, 6), (14 + 8 * len(label), 28), (20, 20, 20), -1)
            cv2.putText(img, label, (12, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (240, 240, 240), 1, cv2.LINE_AA)
            writer.send(np.ascontiguousarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)))
    finally:
        cap.release()
        writer.close()
    data = out.read_bytes()
    out.unlink(missing_ok=True)
    return data or None
