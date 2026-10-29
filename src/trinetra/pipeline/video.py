"""Video validation, metadata extraction and streaming frame sampling (spec §9, §11, §42).

Frames are pulled one at a time from ``cv2.VideoCapture``; skipped frames are
``grab()``-ed without decoding, so the full video is never held in memory.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np

ALLOWED_EXTENSIONS = {".avi", ".mp4", ".mov"}

# Used only when the container does not report a usable FPS (spec §57 "missing FPS").
FALLBACK_FPS = 50.0


class VideoValidationError(Exception):
    """Raised for unreadable, corrupt or unsupported videos. ``code`` is machine-readable."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass
class VideoInfo:
    filename: str
    size_bytes: int
    width: int
    height: int
    fps: float
    fps_assumed: bool
    frame_count: int
    duration_s: float
    codec: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SampledFrame:
    sample_index: int
    source_index: int
    timestamp_s: float
    image: np.ndarray  # BGR


def _fourcc_to_str(value: float) -> str:
    code = int(value)
    if code <= 0:
        return "unknown"
    chars = "".join(chr((code >> (8 * i)) & 0xFF) for i in range(4))
    return chars.strip("\x00 ") if chars.isprintable() else "unknown"


def probe_video(path: str | Path, filename: str | None = None) -> VideoInfo:
    """Validate that ``path`` is a decodable video and return its real metadata."""
    path = Path(path)
    name = filename or path.name
    if Path(name).suffix.lower() not in ALLOWED_EXTENSIONS:
        raise VideoValidationError(
            "unsupported_format",
            f"Unsupported file type '{Path(name).suffix}'. Upload an AVI, MP4 or MOV video.",
        )
    if not path.is_file() or path.stat().st_size == 0:
        raise VideoValidationError("empty_file", "The uploaded file is empty.")

    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            raise VideoValidationError(
                "unreadable_video",
                "The file could not be opened as a video (corrupt file or unsupported codec).",
            )
        ok, frame = cap.read()
        if not ok or frame is None:
            raise VideoValidationError(
                "no_decodable_frames",
                "The video container opened but no frame could be decoded (corrupt or unsupported codec).",
            )
        height, width = frame.shape[:2]
        fps = cap.get(cv2.CAP_PROP_FPS)
        fps_assumed = not (isinstance(fps, float) and math.isfinite(fps) and 0 < fps < 1000)
        if fps_assumed:
            fps = FALLBACK_FPS
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        frame_count = max(frame_count, 0)
        codec = _fourcc_to_str(cap.get(cv2.CAP_PROP_FOURCC))
    finally:
        cap.release()

    return VideoInfo(
        filename=name,
        size_bytes=path.stat().st_size,
        width=int(width),
        height=int(height),
        fps=round(float(fps), 3),
        fps_assumed=fps_assumed,
        frame_count=frame_count,
        duration_s=round(frame_count / fps, 3) if frame_count else 0.0,
        codec=codec,
    )


def iter_sampled_frames(
    path: str | Path,
    source_fps: float,
    sampling_fps: float,
    max_frames: int,
    start_s: float = 0.0,
) -> Iterator[SampledFrame]:
    """Yield frames at ~``sampling_fps`` starting at ``start_s``, streaming from disk.

    Sampling is contiguous (not spread over the whole video) so that consecutive
    samples are close in time — required for tracking and velocity (spec §17).
    """
    sampling_fps = min(float(sampling_fps), float(source_fps))
    step = source_fps / sampling_fps
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise VideoValidationError("unreadable_video", "The video could not be reopened for frame extraction.")
    try:
        start_index = int(round(start_s * source_fps))
        if start_index > 0:
            cap.set(cv2.CAP_PROP_POS_FRAMES, start_index)
        source_index = start_index
        next_pick = float(start_index)
        emitted = 0
        while emitted < max_frames:
            if not cap.grab():
                break
            if source_index >= round(next_pick):
                ok, image = cap.retrieve()
                if not ok or image is None:
                    break
                yield SampledFrame(
                    sample_index=emitted,
                    source_index=source_index,
                    timestamp_s=source_index / source_fps,
                    image=image,
                )
                emitted += 1
                next_pick += step
            source_index += 1
    finally:
        cap.release()
