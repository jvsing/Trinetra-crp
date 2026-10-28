"""Sperm-head detection (spec §13).

``ClassicalCVDetector`` is a real, image-derived detector: in phase-contrast
VISEM footage sperm heads appear as small bright blobs, so a white top-hat
filter isolates them from the background, a threshold binarises the response
and connected components become candidate detections. Its outputs are genuine
measurements of the image, but it is a heuristic — not a trained model — and
its ``score`` is a contrast score, not a calibrated probability.

``YOLODetector`` is the plug-in slot for trained weights. No weights ship
with this project, so it reports ``available == False`` with a reason
instead of pretending to run (spec §59).
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from pathlib import Path

import cv2
import numpy as np

from .preprocessing import gaussian_blur, to_gray


@dataclass
class Detection:
    frame_index: int  # sample index within the analysis
    x: int
    y: int
    w: int
    h: int
    cx: float
    cy: float
    area: float  # blob area in px²
    score: float  # 0–1 contrast score (NOT a calibrated probability)
    features: dict = field(default_factory=dict)  # contour morphology features

    @property
    def bbox(self) -> tuple[int, int, int, int]:
        return (self.x, self.y, self.w, self.h)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class DetectorParams:
    # Defaults chosen by scripts/tune_heuristic.py on VISEM-Tracking video 11 frames 0–699;
    # held-out frames 700–1399: F1 0.712, precision 0.679, recall 0.749 (IoU ≥ 0.3).
    tophat_kernel: int = 11
    threshold: int = 75  # on the top-hat response (0–255)
    min_area: int = 4
    max_area: int = 220
    box_pad: int = 7  # pad the blob bbox so it covers head + halo like the reference annotations
    open_kernel: int = 2


class SpermDetector(ABC):
    name: str = "base"
    source_type: str = "real"
    available: bool = True
    unavailable_reason: str | None = None

    @abstractmethod
    def detect(self, image: np.ndarray, frame_index: int) -> list[Detection]:
        ...


def contour_features(contour: np.ndarray) -> dict:
    """Geometric descriptors of one contour (spec §20). Zero-safe for degenerate contours."""
    area = float(cv2.contourArea(contour))
    perimeter = float(cv2.arcLength(contour, True))
    x, y, w, h = cv2.boundingRect(contour)
    if len(contour) >= 5:
        (_, _), (ma, mi), _ = cv2.minAreaRect(contour)
        major, minor = max(ma, mi), min(ma, mi)
    else:
        major, minor = float(max(w, h)), float(min(w, h))
    hull = cv2.convexHull(contour)
    hull_area = float(cv2.contourArea(hull))
    hull_perimeter = float(cv2.arcLength(hull, True))
    return {
        "area": area,
        "perimeter": perimeter,
        "bbox_w": int(w),
        "bbox_h": int(h),
        "aspect_ratio": (major / minor) if minor > 0 else 0.0,
        "circularity": (4 * np.pi * area / perimeter**2) if perimeter > 0 else 0.0,
        "convexity": (hull_perimeter / perimeter) if perimeter > 0 else 0.0,
        "solidity": (area / hull_area) if hull_area > 0 else 0.0,
        "equivalent_diameter": float(np.sqrt(4 * area / np.pi)) if area > 0 else 0.0,
    }


class ClassicalCVDetector(SpermDetector):
    name = "classical_cv"
    source_type = "real"

    def __init__(self, params: DetectorParams | None = None) -> None:
        self.params = params or DetectorParams()
        k = self.params.tophat_kernel
        self._tophat_se = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
        ok = max(1, self.params.open_kernel)
        self._open_se = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ok, ok))

    def response(self, image: np.ndarray) -> np.ndarray:
        """White top-hat response of the blurred grayscale frame."""
        gray = gaussian_blur(to_gray(image), 3)
        return cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, self._tophat_se)

    def detect(self, image: np.ndarray, frame_index: int) -> list[Detection]:
        p = self.params
        resp = self.response(image)
        _, mask = cv2.threshold(resp, p.threshold, 255, cv2.THRESH_BINARY)
        if p.open_kernel > 1:
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, self._open_se)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        img_h, img_w = mask.shape[:2]
        detections: list[Detection] = []
        for contour in contours:
            area = float(cv2.contourArea(contour))
            pixel_area = float(len(contour)) if area == 0 else area
            if pixel_area < p.min_area or pixel_area > p.max_area:
                continue
            bx, by, bw, bh = cv2.boundingRect(contour)
            m = cv2.moments(contour)
            if m["m00"] > 0:
                cx, cy = m["m10"] / m["m00"], m["m01"] / m["m00"]
            else:
                cx, cy = bx + bw / 2.0, by + bh / 2.0
            peak = float(resp[by : by + bh, bx : bx + bw].max())
            score = float(np.clip((peak - p.threshold) / (255.0 - p.threshold), 0.0, 1.0))
            x0 = max(0, bx - p.box_pad)
            y0 = max(0, by - p.box_pad)
            x1 = min(img_w, bx + bw + p.box_pad)
            y1 = min(img_h, by + bh + p.box_pad)
            detections.append(
                Detection(
                    frame_index=frame_index,
                    x=int(x0),
                    y=int(y0),
                    w=int(x1 - x0),
                    h=int(y1 - y0),
                    cx=float(cx),
                    cy=float(cy),
                    area=pixel_area,
                    score=round(score, 4),
                    features=contour_features(contour),
                )
            )
        return detections


class YOLODetector(SpermDetector):
    """Slot for a trained YOLO model. Reports unavailability honestly when no weights exist."""

    name = "yolo"
    source_type = "real"

    def __init__(self, weights_path: str | Path | None = None) -> None:
        self.weights_path = Path(weights_path or os.environ.get("YOLO_WEIGHTS", "data/models/yolo.pt"))
        if not self.weights_path.is_file():
            self.available = False
            self.unavailable_reason = f"No trained weights configured (expected at {self.weights_path.as_posix()})."
        else:
            try:
                from ultralytics import YOLO  # noqa: F401  (optional dependency)
            except ImportError:
                self.available = False
                self.unavailable_reason = "Weights found but the optional 'ultralytics' package is not installed."
            else:
                self.available = True

    def detect(self, image: np.ndarray, frame_index: int) -> list[Detection]:
        if not self.available:
            raise RuntimeError(self.unavailable_reason or "YOLO detector unavailable.")
        from ultralytics import YOLO

        model = YOLO(str(self.weights_path))
        result = model(image, verbose=False)[0]
        out = []
        for (x0, y0, x1, y1), conf in zip(result.boxes.xyxy.tolist(), result.boxes.conf.tolist()):
            out.append(
                Detection(
                    frame_index=frame_index,
                    x=int(x0), y=int(y0), w=int(x1 - x0), h=int(y1 - y0),
                    cx=(x0 + x1) / 2, cy=(y0 + y1) / 2,
                    area=float((x1 - x0) * (y1 - y0)), score=float(conf),
                )
            )
        return out


def get_detector(name: str = "classical_cv", params: DetectorParams | None = None) -> SpermDetector:
    if name == "classical_cv":
        return ClassicalCVDetector(params)
    if name == "yolo":
        return YOLODetector()
    raise ValueError(f"Unknown detector '{name}'.")
