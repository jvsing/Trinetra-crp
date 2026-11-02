"""Build the landing page's media from real project material (web/assets/).

Everything shown on the landing page comes from here, so it can be regenerated and checked:

  intro.mp4            the opening film (gemini_generated_video_79a29868.mp4 in the project root) up to the
                       doctor's most frustrated moment, watermark removed, fast-start
  outro.mp4            the same film's closing thumbs-up, played after the pipeline panel
  sample_clip.mp4      first 12 s of the bundled VISEM-Tracking video 11 (H.264, greyscale, browser-playable)
  demo_tracks.json     the app's own detector + tracker run on that clip at 10 fps: boxes, scores,
                       track IDs and each track's motility class (same code and settings as the app); both are
                       also copied to static/ for the app's analysis pop-up
  logo.jpg, favicon.png  the microscope mark (docs/brand/microscope.jpg), cropped to the instrument; the app's
                       tab and header icon (static/trinetra_icon.png) comes from the same picture
  report_page.jpg      first page of the PDF report the app generated for the bundled sample
  *.png                pipeline figures the app made for the bundled sample (from docs/report/assets)

Usage: python scripts/build_landing_assets.py   (needs the app environment; ffmpeg via imageio-ffmpeg)
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import cv2

from trinetra.pipeline.detection import OnnxSpermDetector
from trinetra.pipeline.motility import MotilityConfig, classify_track
from trinetra.pipeline.preprocessing import to_gray
from trinetra.pipeline.tracking import CentroidTracker, compute_track_metrics
from trinetra.pipeline.video import iter_sampled_frames, probe_video

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "web" / "assets"
VIDEO = ROOT / "samples" / "visem_tracking_11_first30s.mp4"
REPORT_ASSETS = ROOT / "docs" / "report" / "assets"
CLIP_S = 12.0
BRAND = ROOT / "docs" / "brand" / "microscope.jpg"
BRAND_CROP = (57, 873, 147, 963)  # rows, cols of the 1024 px picture that hold the microscope (a square)


def ffmpeg() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


INTRO = ROOT / "gemini_generated_video_79a29868.mp4"
WATERMARK = "x=1130:y=570:w=60:h=60"  # in the 1280 x 720 source
FPS = 24
FREEZE_FRAME = 420  # 17.5 s: the doctor at his most frustrated, where the pipeline panel comes in
OUTRO_FRAME = 683  # 28.46 s: the scene cut to the closing thumbs-up


def intro() -> None:
    if not INTRO.is_file():
        print(f"{INTRO.name} not found; skipped intro.mp4 and outro.mp4")
        return
    # Two clips around the pipeline panel: the film up to the doctor's most frustrated frame, and only the closing
    # thumbs-up (the monitor close-up between them is unreadable). The generator's sparkle watermark, at the same
    # spot in every shot, is removed from both.
    for name, trim in (("intro.mp4", f"end_frame={FREEZE_FRAME}"), ("outro.mp4", f"start_frame={OUTRO_FRAME}")):
        start = 0 if name == "intro.mp4" else OUTRO_FRAME / FPS
        atrim = f"end={FREEZE_FRAME / FPS}" if name == "intro.mp4" else f"start={start}"
        graph = (f"[0:v]trim={trim},setpts=PTS-STARTPTS,delogo={WATERMARK}[v];"
                 f"[0:a]atrim={atrim},asetpts=PTS-STARTPTS[a]")
        subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-i", str(INTRO), "-filter_complex", graph,
                        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "19", "-preset", "slow",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
                        str(OUT / name)], check=True)
    subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-ss", "0.5", "-i", str(OUT / "intro.mp4"), "-frames:v", "1",
                    "-q:v", "4", str(OUT / "intro_poster.jpg")], check=True)


def clip() -> None:
    subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-i", str(VIDEO), "-t", str(CLIP_S), "-an",
                    "-vf", "hue=s=0", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23", "-movflags", "+faststart",
                    str(OUT / "sample_clip.mp4")], check=True)


def tracks() -> None:
    """Run the app's detector and tracker on the clip, exactly as stage 4-6 do."""
    info = probe_video(VIDEO)
    det = OnnxSpermDetector()
    if not det.available:
        raise SystemExit(det.unavailable_reason)
    frames = list(iter_sampled_frames(VIDEO, info.fps, 10.0, int(CLIP_S * 10)))
    tracker = CentroidTracker(25.0, 2)
    per_frame, flat = [], []
    for f in frames:
        dets = det.detect(to_gray(f.image), f.sample_index)
        start = len(flat)
        flat.extend(dets)
        per_frame.append(dets)
        tracker.update([(start + i, d) for i, d in enumerate(dets)], f.sample_index, f.timestamp_s)
    track_of, cls_of = {}, {}
    cfg = MotilityConfig()
    for t in tracker.finish():
        for p in t.points:
            track_of[p.det] = t.id
        if t.length >= cfg.min_track_length:
            cls_of[t.id] = classify_track(compute_track_metrics(t), cfg)
    out, k = [], 0
    for f, dets in zip(frames, per_frame):
        rows = []
        for d in dets:
            tid = track_of.get(k)
            rows.append([d.x, d.y, d.w, d.h, round(d.score, 2), tid])
            k += 1
        out.append({"t": round(f.timestamp_s, 3), "boxes": rows})
    data = {"source": "VISEM-Tracking video 11 (bundled sample), first 12 s",
            "detector": f"YOLO11s ONNX, conf {det.conf}, NMS IoU {det.iou}", "sampling_fps": 10,
            "tracker": "CentroidTracker(max_distance=25, max_missed=2)", "frame_size": [info.width, info.height],
            "classes": {str(k): v for k, v in cls_of.items()}, "frames": out}
    (OUT / "demo_tracks.json").write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    n = sum(len(f["boxes"]) for f in out)
    print(f"demo_tracks.json: {len(out)} frames, {n} detections, {len(cls_of)} tracks with >= 5 points")


def brand() -> None:
    """The microscope mark: a square logo for the page, and rounded icons with transparent corners for browser tabs."""
    import numpy as np

    y0, y1, x0, x1 = BRAND_CROP
    mark = cv2.imread(str(BRAND))[y0:y1, x0:x1]
    cv2.imwrite(str(OUT / "logo.jpg"), cv2.resize(mark, (256, 256), interpolation=cv2.INTER_AREA),
                [cv2.IMWRITE_JPEG_QUALITY, 90])

    def rounded(size: int) -> np.ndarray:
        big = cv2.resize(mark, (size * 4, size * 4), interpolation=cv2.INTER_AREA)
        alpha = np.zeros(big.shape[:2], np.uint8)
        r = int(size * 4 * 0.22)
        cv2.rectangle(alpha, (r, 0), (size * 4 - r, size * 4), 255, -1)
        cv2.rectangle(alpha, (0, r), (size * 4, size * 4 - r), 255, -1)
        for cx, cy in ((r, r), (size * 4 - r - 1, r), (r, size * 4 - r - 1), (size * 4 - r - 1, size * 4 - r - 1)):
            cv2.circle(alpha, (cx, cy), r, 255, -1, lineType=cv2.LINE_AA)
        rgba = np.dstack([big, alpha])
        return cv2.resize(rgba, (size, size), interpolation=cv2.INTER_AREA)

    cv2.imwrite(str(OUT / "favicon.png"), rounded(64))
    cv2.imwrite(str(ROOT / "static" / "trinetra_icon.png"), rounded(128))


def report_page() -> None:
    pdf = ROOT / "data" / "work" / "report" / "report.pdf"
    if not pdf.is_file():
        print("report.pdf not found (run scripts/report/run_results.py); skipped report_page.jpg")
        return
    import pymupdf

    pix = pymupdf.open(pdf)[0].get_pixmap(dpi=110)
    pix.save(str(OUT / "report_page.png"))
    img = cv2.imread(str(OUT / "report_page.png"))
    cv2.imwrite(str(OUT / "report_page.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 86])
    (OUT / "report_page.png").unlink()


def figures() -> None:
    for name in ("pipe_01.png", "pipe_02.png", "pipe_05.png", "kinematics.png"):
        shutil.copyfile(REPORT_ASSETS / name, OUT / name)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    brand()
    intro()
    clip()
    tracks()
    report_page()
    figures()
    for name in ("sample_clip.mp4", "demo_tracks.json"):  # the app's analysis pop-up uses them too
        shutil.copyfile(OUT / name, ROOT / "static" / name)
    print(f"assets written to {OUT}")
