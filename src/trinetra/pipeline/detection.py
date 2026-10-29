"""Sperm-head detection (spec §13).

``ClassicalCVDetector`` is a real, image-derived detector: in phase-contrast
VISEM footage sperm heads appear as small bright blobs, so a white top-hat
filter isolates them from the background, a threshold binarises the response
and connected components become candidate detections. Its outputs are genuine
measurements of the image, but it is a heuristic — not a trained model — and
its ``score`` is a contrast score, not a calibrated probability.

``OnnxSpermDetector`` is the trained model: YOLO11s fine-tuned on a subset of
VISEM-Tracking (see ``training/`` and ``weights/MODEL_CARD.md``), run with
onnxruntime. If the weights or onnxruntime are missing it reports
``available == False`` with a reason instead of pretending to run (spec §59).
"""

from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from pathlib import Path

import cv2
import numpy as np

from ..config import ROOT_DIR
from .preprocessing import gaussian_blur, to_gray

DEFAULT_WEIGHTS = ROOT_DIR / "weights" / "sperm_yolo11s.onnx"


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


def letterbox(bgr: np.ndarray, in_h: int, in_w: int) -> tuple[np.ndarray, float, int, int]:
    """Fit a BGR frame into an (in_h, in_w) network input; returns (NCHW RGB blob 0–1, scale, left, top).

    All vertical padding goes above the frame. With the v7 model and a 640×640 input, centring a
    640×480 frame found sperm within 20 px of the bottom edge 33 % of the time; flush with the
    bottom it found 98 % (error analysis, docs/final plan.md §3 P0.1). A native-shape export needs
    no padding at all. Horizontal padding (none for VISEM frames) stays centred.
    """
    h, w = bgr.shape[:2]
    r = min(in_h / h, in_w / w)
    nw, nh = round(w * r), round(h * r)
    resized = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_LINEAR) if (nw, nh) != (w, h) else bgr
    top, left = in_h - nh, (in_w - nw) // 2
    canvas = cv2.copyMakeBorder(resized, top, 0, left, in_w - nw - left, cv2.BORDER_CONSTANT, value=(114, 114, 114))
    blob = canvas[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255.0
    return np.ascontiguousarray(blob), r, left, top


def load_sidecar(weights_path: Path) -> dict:
    """Settings shipped next to the weights (``<name>.json``: conf, iou, …); empty if absent."""
    path = weights_path.with_suffix(".json")
    return json.loads(path.read_text()) if path.is_file() else {}


class OnnxSpermDetector(SpermDetector):
    """Trained YOLO11s sperm detector (VISEM-Tracking subset, see weights/MODEL_CARD.md), run with onnxruntime.

    The ONNX session is created once and reused for every frame. ``score`` is the model's
    confidence. ``conf`` and ``iou`` come from the arguments, else the weights' sidecar JSON, else
    0.25 / 0.5. Each box also gets head-contour features (top-hat + Otsu inside the box) so the
    morphology stage works the same way it does for the classical detector.
    """

    name = "yolo"
    source_type = "real"

    def __init__(self, weights_path: str | Path | None = None, conf: float | None = None,
                 iou: float | None = None) -> None:
        self.weights_path = Path(weights_path or os.environ.get("SPERM_WEIGHTS", DEFAULT_WEIGHTS))
        self.settings = load_sidecar(self.weights_path)
        self.conf = float(conf if conf is not None else self.settings.get("conf", 0.25))
        self.iou = float(iou if iou is not None else self.settings.get("iou", 0.5))
        self._session = None
        if not self.weights_path.is_file():
            self.available = False
            self.unavailable_reason = f"Trained weights not found at {self.weights_path.as_posix()}."
            return
        try:
            import onnxruntime as ort
        except ImportError:
            self.available = False
            self.unavailable_reason = "The 'onnxruntime' package is not installed."
            return
        self._session = ort.InferenceSession(str(self.weights_path), providers=["CPUExecutionProvider"])
        self._input = self._session.get_inputs()[0]
        h, w = self._input.shape[2:4]
        if not (isinstance(h, int) and isinstance(w, int)):  # dynamic export: use the sidecar, else VISEM's shape
            h, w = self.settings.get("input_hw", (480, 640))
        self.in_h, self.in_w = int(h), int(w)
        self._tophat_se = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))

    def _head_features(self, gray: np.ndarray, x: int, y: int, w: int, h: int) -> dict:
        crop = gray[y : y + h, x : x + w]
        if crop.size == 0:
            return {}
        resp = cv2.morphologyEx(gaussian_blur(crop, 3), cv2.MORPH_TOPHAT, self._tophat_se)
        _, mask = cv2.threshold(resp, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        if not contours:
            return {}
        centre = (w / 2.0, h / 2.0)
        best = min(contours, key=lambda c: cv2.pointPolygonTest(c, centre, True) * -1.0)
        return contour_features(best)

    def detect(self, image: np.ndarray, frame_index: int) -> list[Detection]:
        if not self.available:
            raise RuntimeError(self.unavailable_reason or "Trained detector unavailable.")
        gray = to_gray(image)
        bgr = image if image.ndim == 3 else cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
        blob, r, left, top = letterbox(bgr, self.in_h, self.in_w)
        pred = self._session.run(None, {self._input.name: blob})[0][0].T  # (anchors, 4 + classes)
        scores = pred[:, 4:].max(axis=1)
        keep = scores >= self.conf
        pred, scores = pred[keep], scores[keep]
        if not len(pred):
            return []
        cx, cy, bw, bh = ((pred[:, i] - (left if i == 0 else top if i == 1 else 0)) / r for i in range(4))
        boxes = np.stack([cx - bw / 2, cy - bh / 2, bw, bh], axis=1)
        idx = cv2.dnn.NMSBoxes(boxes.tolist(), scores.tolist(), self.conf, self.iou)
        img_h, img_w = gray.shape[:2]
        out = []
        for i in np.array(idx).reshape(-1):
            x0, y0 = max(0, int(round(boxes[i, 0]))), max(0, int(round(boxes[i, 1])))
            x1 = min(img_w, int(round(boxes[i, 0] + boxes[i, 2])))
            y1 = min(img_h, int(round(boxes[i, 1] + boxes[i, 3])))
            if x1 <= x0 or y1 <= y0:
                continue
            features = self._head_features(gray, x0, y0, x1 - x0, y1 - y0)
            out.append(Detection(
                frame_index=frame_index, x=x0, y=y0, w=x1 - x0, h=y1 - y0,
                cx=(x0 + x1) / 2.0, cy=(y0 + y1) / 2.0,
                area=float(features.get("area") or (x1 - x0) * (y1 - y0)),
                score=round(float(scores[i]), 4), features=features,
            ))
        return out


def get_detector(name: str = "yolo", params: DetectorParams | None = None) -> SpermDetector:
    if name == "classical_cv":
        return ClassicalCVDetector(params)
    if name == "yolo":
        return OnnxSpermDetector()
    raise ValueError(f"Unknown detector '{name}'.")
