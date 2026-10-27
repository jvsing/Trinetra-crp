"""Build the landing site's film: a looping opening video plus scroll-scrub frames.

Opening video (plays on its own, loops; media/hero.mp4 + media/hero_poster.webp):

    shot_0.mp4       a technician analyses a sample by hand (the problem)
    shot_bridge.mp4  up to frame 70: a scientist slides the sample into the Trinetra reader

Scroll film (one segment per page chapter; frames/desktop, frames/mobile, frames/manifest.json):

    1. shot_bridge.mp4  from frame 71: the screen boots, scans and detects; TRINETRA (the answer)
    2. shot_2.mp4       3D studio: the microscope image splits into glass layers
    3-5. shot_3/4/5.mp4 3D studio: detect and track, measure, rebuild into the report tablet

Live action stays in natural colour (the page shows it in a soft-edged window on the right); the
studio shots are regraded from their black void onto paper white (--theme dark keeps the black).
Joins are dissolves, hard cuts inside a clip become short dissolves, and the step from live action
to the studio dips through white (the two are photographic negatives, so a direct blend turns grey).

Re-run after replacing any clip:  python scripts/build_story_frames.py
"""
from __future__ import annotations

import argparse
import json
import time
from itertools import pairwise
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SITE_DIR = ROOT / "frontend" / "advanced_frontend"

# Live-action clips (source frame numbers at 24 fps).
# shot_0: frames before 67 are an old lens and an empty test-tube shot; the clip is left at 196,
# on the technician watching the monitor, before its own dive into the screen.
# shot_bridge has hard cuts at 35, 71, 107, 154 and 201; the cut at 71 (slide in -> screen boots)
# is where the opening video hands over to the scroll film.
LAB = (SITE_DIR / "shot_0.mp4", 67, 196)
HERO_BRIDGE = (SITE_DIR / "shot_bridge.mp4", 0, 70)
HERO_BRIDGE_CUTS = (35,)
BRIDGE = (SITE_DIR / "shot_bridge.mp4", 71, None)
BRIDGE_CUTS = (107 - 71, 154 - 71, 201 - 71)
CUT_DISSOLVE = 6                       # frames dissolved at each hard cut inside a clip
LAB_TO_BRIDGE = 12                     # dissolve from the technician to the scientist
DIP_FRAMES = 10                        # bridge fades to paper white over its last frames...
WHITE_HOLD = 10                        # ...holds white, and the first studio shot fades in from it
WINDOW_SCALE = 0.74                    # matches the 26% empty strip the page crops off every studio shot

# Opening video. HERO_SLOW stretches it to readable length with motion-compensated in-between
# frames; LOOP_BLEND frames of the ending dissolve into the opening so the loop has no seam.
# HERO_BEATS marks where each caption on the page begins, as (lab or bridge, source frame).
HERO_SIZE = (1280, 720)
HERO_SLOW = 1.65
LOOP_BLEND = 12
HERO_BEATS = (("lab", 67), ("lab", 130), ("bridge", 0))
MEDIA_DIR = SITE_DIR / "media"

# Studio segments after the live action: (clip, first frame, last frame).
# shot_1.mp4 (a lens opening with glossy 3D sperm) is deliberately unused: on the white grade its
# highlights invert into copper smudges. shot_2 is entered at frame 76, after its own 3D-sperm opening.
STUDIO = [
    (SITE_DIR / "shot_2.mp4", 76, None),
    (SITE_DIR / "shot_3.mp4", 0, None),
    (SITE_DIR / "shot_4.mp4", 0, None),
    (SITE_DIR / "shot_5.mp4", 0, None),
]
# Dissolve length where each scroll segment joins the one before: white -> layers, then shot joins.
OVERLAPS = [WHITE_HOLD, 6, 6, 6]

# name -> (width, keep every Nth frame, WebP quality)
VARIANTS = {
    "desktop": (1600, 1, 74),
    "mobile": (960, 2, 68),
}


def read_shot(path: Path, size: tuple[int, int], first: int = 0, last: int | None = None) -> list[np.ndarray]:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise SystemExit(f"Could not open {path}")
    frames = []
    index = 0
    while last is None or index <= last:
        ok, frame = cap.read()
        if not ok:
            break
        if index >= first:
            frames.append(cv2.resize(frame, size, interpolation=cv2.INTER_AREA))
        index += 1
    cap.release()
    if not frames:
        raise SystemExit(f"No frames decoded from {path}")
    return frames


def join_shots(shots: list[list[np.ndarray]], overlaps: list[int]) -> tuple[list[np.ndarray], list[list[int]]]:
    """Concatenate shots, cross-fading overlaps[i - 1] frames where shot i joins the one before.

    Returns the frames and, per shot, the [first, last] index it occupies in the
    joined sequence (a join's blended frames count toward the later shot).
    """
    out: list[np.ndarray] = []
    ranges: list[list[int]] = []
    for i, shot in enumerate(shots):
        overlap = overlaps[i - 1] if i else 0
        if overlap == 0:
            start = len(out)
            out.extend(shot)
        else:
            tail = out[-overlap:]
            del out[-overlap:]
            ranges[-1][1] = len(out) - 1
            start = len(out)
            for k in range(overlap):
                t = smoothstep((k + 1) / (overlap + 1))
                out.append(cv2.addWeighted(tail[k], 1 - t, shot[k], t, 0))
            out.extend(shot[overlap:])
        ranges.append([start, len(out) - 1])
    return out, ranges


def smoothstep(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


# Light theme: the studio clips are lit on a black void. Crushing the near-black, inverting, and
# rotating hue by 180 degrees keeps teal teal and amber amber while turning the void into flat paper
# white, so the film reads as a white studio render. Multiplying by PAPER sets the exact page colour.
PAPER_BGR = np.array([250, 248, 247], np.float32)  # #f7f8fa
_CRUSH = np.clip((np.arange(256) - 12) * 255.0 / (255 - 12), 0, 255).astype(np.uint8)


def to_light(frame: np.ndarray) -> np.ndarray:
    inv = 255 - cv2.LUT(frame, _CRUSH)
    hsv = cv2.cvtColor(inv, cv2.COLOR_BGR2HSV)
    hsv[..., 0] = ((hsv[..., 0].astype(np.int16) + 90) % 180).astype(np.uint8)
    # Bright glows invert into heavy dark blobs; compress the darkest tones (255 -> ~148) and
    # ease saturation so the film stays airy on white.
    dark = 255.0 - hsv[..., 2].astype(np.float32)
    hsv[..., 2] = (255.0 - dark * (1 - 0.42 * dark / 255.0)).clip(0, 255).astype(np.uint8)
    hsv[..., 1] = (hsv[..., 1].astype(np.float32) * 0.9).astype(np.uint8)
    out = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR).astype(np.float32) * (PAPER_BGR / 255)
    return out.round().clip(0, 255).astype(np.uint8)


def window_mask(w: int, h: int, feather: int) -> np.ndarray:
    """Alpha mask that fades the left, top and bottom edges; the right edge meets the screen edge."""
    x = np.minimum(np.arange(w) / feather, 1.0)
    y = np.minimum(np.minimum(np.arange(h), np.arange(h)[::-1]) / feather, 1.0)
    return np.outer(smoothstep_arr(y), smoothstep_arr(x))[..., None].astype(np.float32)


def smoothstep_arr(t: np.ndarray) -> np.ndarray:
    return t * t * (3 - 2 * t)


def in_window(frames: list[np.ndarray], paper: np.ndarray) -> list[np.ndarray]:
    """Place live-action frames, in natural colour, in a soft-edged window on the right of the page."""
    h, w = frames[0].shape[:2]
    ww, wh = round(w * WINDOW_SCALE), round(h * WINDOW_SCALE)
    x0, y0 = w - ww, (h - wh) // 2
    alpha = window_mask(ww, wh, round(w * 0.05))
    canvas = np.empty((h, w, 3), np.float32)
    out = []
    for frame in frames:
        win = cv2.resize(frame, (ww, wh), interpolation=cv2.INTER_AREA).astype(np.float32)
        canvas[:] = paper
        canvas[y0:y0 + wh, x0:x0 + ww] = win * alpha + paper * (1 - alpha)
        out.append(canvas.round().clip(0, 255).astype(np.uint8))
    return out


def dip_to_white(frames: list[np.ndarray], paper: np.ndarray) -> list[np.ndarray]:
    """Fade the last DIP_FRAMES to paper white, then hold white for WHITE_HOLD frames."""
    white = np.broadcast_to(paper.round().astype(np.uint8), frames[0].shape).copy()
    out = frames[:-DIP_FRAMES]
    for k, frame in enumerate(frames[-DIP_FRAMES:]):
        t = smoothstep((k + 1) / DIP_FRAMES)
        out.append(cv2.addWeighted(frame, 1 - t, white, t, 0))
    return out + [white] * WHITE_HOLD


def split_at(frames: list[np.ndarray], cuts: tuple[int, ...]) -> list[list[np.ndarray]]:
    edges = [0, *cuts, len(frames)]
    return [frames[a:b] for a, b in pairwise(edges) if b > a]


def background_colour(frame: np.ndarray) -> str:
    h, w = frame.shape[:2]
    p = max(4, min(h, w) // 40)
    corners = np.concatenate(
        [frame[:p, :p], frame[:p, -p:], frame[-p:, :p], frame[-p:, -p:]]
    ).reshape(-1, 3)
    b, g, r = np.median(corners, axis=0).astype(int)
    return f"#{r:02x}{g:02x}{b:02x}"


def read_with_dissolves(clip: tuple[Path, int, int | None], cuts: tuple[int, ...], size) -> list[np.ndarray]:
    parts = split_at(read_shot(clip[0], size, clip[1], clip[2]), cuts)
    frames, _ = join_shots(parts, [CUT_DISSOLVE] * (len(parts) - 1))
    return frames


def build_film(size: tuple[int, int], grade, paper: np.ndarray) -> tuple[list[np.ndarray], list[list[int]]]:
    bridge = dip_to_white(in_window(read_with_dissolves(BRIDGE, BRIDGE_CUTS, size), paper), paper)
    studio = [[grade(f) for f in read_shot(p, size, a, b)] for p, a, b in STUDIO]
    return join_shots([bridge, *studio], OVERLAPS)


def build_hero() -> dict:
    """Encode the looping opening video and its poster; return the timing the page needs."""
    import imageio_ffmpeg  # build-time only (pip install imageio-ffmpeg; it is in the dev extras)

    lab = read_shot(LAB[0], HERO_SIZE, LAB[1], LAB[2])
    bridge = read_with_dissolves(HERO_BRIDGE, HERO_BRIDGE_CUTS, HERO_SIZE)
    frames, ranges = join_shots([lab, bridge], [LAB_TO_BRIDGE])
    starts = {"lab": ranges[0][0] - LAB[1], "bridge": ranges[1][0]}

    # Seamless loop: dissolve the last LOOP_BLEND frames into the first ones, then start after them.
    tail = frames[-LOOP_BLEND:]
    looped = frames[LOOP_BLEND:-LOOP_BLEND] + [
        cv2.addWeighted(tail[k], 1 - smoothstep((k + 1) / (LOOP_BLEND + 1)), frames[k], smoothstep((k + 1) / (LOOP_BLEND + 1)), 0)
        for k in range(LOOP_BLEND)
    ]
    fps = 24.0
    beats = [round(max(0, starts[clip] + src - LOOP_BLEND) * HERO_SLOW / fps, 3) for clip, src in HERO_BEATS]
    beats[0] = 0.0

    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    video = MEDIA_DIR / "hero.mp4"
    writer = imageio_ffmpeg.write_frames(
        str(video), HERO_SIZE, fps=fps, codec="libx264", pix_fmt_out="yuv420p", macro_block_size=8,
        output_params=[
            "-vf", f"setpts={HERO_SLOW}*PTS,minterpolate=fps={fps:g}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1",
            "-preset", "slow", "-crf", "24", "-movflags", "+faststart", "-an",
        ],
    )
    writer.send(None)
    for f in looped:
        writer.send(cv2.cvtColor(f, cv2.COLOR_BGR2RGB).tobytes())
    writer.close()
    cv2.imwrite(str(MEDIA_DIR / "hero_poster.webp"), looped[0], [cv2.IMWRITE_WEBP_QUALITY, 80])

    duration = round(len(looped) * HERO_SLOW / fps, 3)
    print(f"[hero] {video.name}: {duration} s, {video.stat().st_size / 1e6:.1f} MB, beats at {beats} s")
    return {"src": "media/hero.mp4", "poster": "media/hero_poster.webp", "duration": duration,
            "beats": beats, "window": WINDOW_SCALE}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--theme", choices=["light", "dark"], default="light", help="light = white background")
    args = ap.parse_args()
    grade = to_light if args.theme == "light" else (lambda f: f)
    paper = PAPER_BGR if args.theme == "light" else np.zeros(3, np.float32)

    clips = [LAB[0], BRIDGE[0], *(p for p, _, _ in STUDIO)]
    missing = [p.name for p in clips if not p.exists()]
    if missing:
        raise SystemExit(f"Missing clips in {SITE_DIR}: {', '.join(missing)}")

    fps = cv2.VideoCapture(str(STUDIO[0][0])).get(cv2.CAP_PROP_FPS) or 24.0
    out_root = SITE_DIR / "frames"
    # `version` changes on every build so browsers never show cached frames from an older build.
    manifest: dict = {
        "version": int(time.time()), "fps": round(fps, 3), "overlaps": OVERLAPS,
        "theme": args.theme, "hero": build_hero(), "variants": {},
    }

    for name, (width, step, quality) in VARIANTS.items():
        height = round(width * 9 / 16 / 2) * 2
        print(f"[{name}] decoding at {width}x{height}")
        frames, ranges = build_film((width, height), grade, paper)

        keep = list(range(0, len(frames), step))
        if keep[-1] != len(frames) - 1:
            keep.append(len(frames) - 1)  # always end on the finished tablet

        # Clear old frames but keep the folder: OneDrive or a running server may hold it open on Windows.
        out_dir = out_root / name
        out_dir.mkdir(parents=True, exist_ok=True)
        for old in out_dir.glob("f_*.webp"):
            old.unlink()

        total_bytes = 0
        for n, idx in enumerate(keep):
            path = out_dir / f"f_{n:04d}.webp"
            cv2.imwrite(str(path), frames[idx], [cv2.IMWRITE_WEBP_QUALITY, quality])
            total_bytes += path.stat().st_size

        # Map each segment's source range onto the subsampled indices.
        def to_kept(src: int, keep: list[int] = keep) -> int:
            return min(range(len(keep)), key=lambda j: abs(keep[j] - src))

        manifest["variants"][name] = {
            "path": f"frames/{name}/f_{{i}}.webp",
            "count": len(keep),
            "width": width,
            "height": height,
            "shots": [[to_kept(a), to_kept(b)] for a, b in ranges],
        }
        manifest["background"] = background_colour(frames[-1])
        print(f"[{name}] {len(keep)} frames, {total_bytes / 1e6:.1f} MB, shots {manifest['variants'][name]['shots']}")

    (out_root / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Wrote {out_root / 'manifest.json'}")


if __name__ == "__main__":
    main()
