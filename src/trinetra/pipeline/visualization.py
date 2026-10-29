"""Overlay images and charts rendered to PNG bytes (spec §22, §51, §52)."""

from __future__ import annotations

import io

import cv2
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

CLASS_COLORS_BGR = {"progressive": (80, 200, 60), "non_progressive": (0, 170, 255), "immotile": (60, 60, 230)}
CLASS_COLORS_HEX = {"progressive": "#3cc850", "non_progressive": "#ffaa00", "immotile": "#e63c3c"}


def encode_png(image_bgr: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", image_bgr)
    return buf.tobytes() if ok else b""


def as_bgr(image: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR) if image.ndim == 2 else image.copy()


def detection_overlay(image_bgr: np.ndarray, detections: list, gt_boxes: list | None = None) -> bytes:
    img = as_bgr(image_bgr)
    if gt_boxes:
        for x, y, w, h, *_ in gt_boxes:
            cv2.rectangle(img, (int(x), int(y)), (int(x + w), int(y + h)), (255, 120, 0), 1)
    for d in detections:
        cv2.rectangle(img, (d.x, d.y), (d.x + d.w, d.y + d.h), (0, 255, 255), 1)
    return encode_png(img)


def trajectory_overlay(image_bgr: np.ndarray, tracks: list) -> bytes:
    img = (as_bgr(image_bgr).astype(np.float32) * 0.6).astype(np.uint8)
    for tr in tracks:
        color = CLASS_COLORS_BGR.get(tr.motility_class or "", (200, 200, 200))
        pts = np.array([[p.x, p.y] for p in tr.points], dtype=np.int32)
        if len(pts) >= 2:
            cv2.polylines(img, [pts], False, color, 1, cv2.LINE_AA)
        cv2.circle(img, tuple(int(v) for v in pts[-1]), 2, color, -1)
    return encode_png(img)


def _fig_bytes(fig) -> bytes:
    buf = io.BytesIO()
    fig.tight_layout()
    fig.savefig(buf, format="png", dpi=110)
    plt.close(fig)
    return buf.getvalue()


def bar_chart(labels: list[str], values: list[float], title: str, ylabel: str, colors=None) -> bytes:
    fig, ax = plt.subplots(figsize=(5, 3))
    ax.bar(labels, values, color=colors or "#2a7fba")
    ax.set_title(title, fontsize=10)
    ax.set_ylabel(ylabel)
    ax.tick_params(axis="x", labelrotation=20, labelsize=8)
    return _fig_bytes(fig)


def histogram(values: list[float], title: str, xlabel: str, bins: int = 20) -> bytes:
    fig, ax = plt.subplots(figsize=(5, 3))
    if values:
        ax.hist(values, bins=bins, color="#2a7fba", edgecolor="white")
    else:
        ax.text(0.5, 0.5, "no data", ha="center", va="center", transform=ax.transAxes)
    ax.set_title(title, fontsize=10)
    ax.set_xlabel(xlabel)
    ax.set_ylabel("count")
    return _fig_bytes(fig)


def line_chart(xs: list[float], ys: list[float], title: str, xlabel: str, ylabel: str, ys2: list[float] | None = None,
               label1: str = "", label2: str = "") -> bytes:
    fig, ax = plt.subplots(figsize=(5, 3))
    ax.plot(xs, ys, label=label1 or None, color="#2a7fba")
    if ys2 is not None:
        ax.plot(xs, ys2, label=label2 or None, color="#ff7a00")
    if label1 or label2:
        ax.legend(fontsize=8)
    ax.set_title(title, fontsize=10)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    return _fig_bytes(fig)


def pr_curve_chart(curve: list[tuple[float, float]], ap: float | None, iou_thr: float) -> bytes:
    fig, ax = plt.subplots(figsize=(4.5, 3.2))
    if curve:
        ax.plot([c[0] for c in curve], [c[1] for c in curve], color="#2a7fba")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1.02)
    ax.set_xlabel("recall")
    ax.set_ylabel("precision")
    ax.set_title(f"Precision–recall vs. ground truth (IoU≥{iou_thr}, AP={ap:.3f})" if ap is not None else "Precision–recall", fontsize=9)
    return _fig_bytes(fig)
