"""Image preprocessing primitives (spec §12).

Every op is a pure function on a BGR or grayscale ``uint8`` image except
background subtraction, which is stateful across frames (MOG2).
"""

from __future__ import annotations

import cv2
import numpy as np

AVAILABLE_OPS = ("grayscale", "gaussian_blur", "median_blur", "clahe", "normalize", "background_subtraction")


def to_gray(image: np.ndarray) -> np.ndarray:
    return image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def gaussian_blur(image: np.ndarray, ksize: int = 3) -> np.ndarray:
    ksize = max(1, ksize | 1)  # kernel must be odd
    return cv2.GaussianBlur(image, (ksize, ksize), 0)


def median_blur(image: np.ndarray, ksize: int = 3) -> np.ndarray:
    return cv2.medianBlur(image, max(1, ksize | 1))


def clahe(image: np.ndarray, clip_limit: float = 2.0, tile: int = 8) -> np.ndarray:
    return cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=(tile, tile)).apply(to_gray(image))


def normalize(image: np.ndarray) -> np.ndarray:
    return cv2.normalize(image, None, 0, 255, cv2.NORM_MINMAX)


def stack_temporal(prev: np.ndarray, cur: np.ndarray, nxt: np.ndarray) -> np.ndarray:
    """Three frames as one BGR image: B = t-k, G = t, R = t+k, each in grey.

    This is the input of a temporal detector, built exactly as ``training/kaggle_train.py`` builds
    its training images (a test keeps the two identical).
    """
    return np.dstack((to_gray(prev), to_gray(cur), to_gray(nxt)))


class BackgroundSubtractor:
    """Stateful MOG2 wrapper; returns the foreground mask for each frame fed in order."""

    def __init__(self, history: int = 100, var_threshold: float = 16.0) -> None:
        self._mog = cv2.createBackgroundSubtractorMOG2(history=history, varThreshold=var_threshold, detectShadows=False)

    def apply(self, image: np.ndarray) -> np.ndarray:
        return self._mog.apply(image)


def apply_ops(image: np.ndarray, ops: list[str], subtractor: BackgroundSubtractor | None = None) -> np.ndarray:
    """Apply ``ops`` in order. Unknown op names raise ``ValueError``."""
    out = image
    for op in ops:
        if op == "grayscale":
            out = to_gray(out)
        elif op == "gaussian_blur":
            out = gaussian_blur(out)
        elif op == "median_blur":
            out = median_blur(out)
        elif op == "clahe":
            out = clahe(out)
        elif op == "normalize":
            out = normalize(out)
        elif op == "background_subtraction":
            out = (subtractor or BackgroundSubtractor()).apply(out)
        else:
            raise ValueError(f"Unknown preprocessing op: {op}")
    return out
