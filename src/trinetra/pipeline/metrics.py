"""Metric formulas (spec §26, §29, §30) and detection-vs-ground-truth evaluation.

All functions are division-safe: an undefined ratio returns ``None`` rather than
a misleading 0 or a crash.
"""

from __future__ import annotations

import math
from collections.abc import Sequence


def safe_div(num: float, den: float) -> float | None:
    return None if den == 0 else num / den


def precision(tp: int, fp: int) -> float | None:
    return safe_div(tp, tp + fp)


def recall(tp: int, fn: int) -> float | None:
    return safe_div(tp, tp + fn)


sensitivity = recall


def specificity(tn: int, fp: int) -> float | None:
    return safe_div(tn, tn + fp)


def f1_score(p: float | None, r: float | None) -> float | None:
    if p is None or r is None or (p + r) == 0:
        return None
    return 2 * p * r / (p + r)


def accuracy(tp: int, tn: int, fp: int, fn: int) -> float | None:
    return safe_div(tp + tn, tp + tn + fp + fn)


def iou(a: Sequence[float], b: Sequence[float]) -> float:
    """IoU of two (x, y, w, h) boxes."""
    ax0, ay0, aw, ah = a
    bx0, by0, bw, bh = b
    ix = max(0.0, min(ax0 + aw, bx0 + bw) - max(ax0, bx0))
    iy = max(0.0, min(ay0 + ah, by0 + bh) - max(ay0, by0))
    inter = ix * iy
    union = aw * ah + bw * bh - inter
    return inter / union if union > 0 else 0.0


def mae(y_true: Sequence[float], y_pred: Sequence[float]) -> float | None:
    if not y_true:
        return None
    return sum(abs(t - p) for t, p in zip(y_true, y_pred)) / len(y_true)


def rmse(y_true: Sequence[float], y_pred: Sequence[float]) -> float | None:
    if not y_true:
        return None
    return math.sqrt(sum((t - p) ** 2 for t, p in zip(y_true, y_pred)) / len(y_true))


def r2(y_true: Sequence[float], y_pred: Sequence[float]) -> float | None:
    if len(y_true) < 2:
        return None
    mean = sum(y_true) / len(y_true)
    ss_tot = sum((t - mean) ** 2 for t in y_true)
    ss_res = sum((t - p) ** 2 for t, p in zip(y_true, y_pred))
    return None if ss_tot == 0 else 1 - ss_res / ss_tot


def _match_indices(
    preds: list[tuple[Sequence[float], float]],
    gts: list[Sequence[float]],
    iou_threshold: float,
) -> list[tuple[Sequence[float], float, int, float]]:
    """Greedy one-to-one matching by descending score: ``[(box, score, gt_index or -1, best_iou), ...]``."""
    used: set[int] = set()
    out: list[tuple[Sequence[float], float, int, float]] = []
    for box, score in sorted(preds, key=lambda p: -p[1]):
        best, best_j = 0.0, -1
        for j, g in enumerate(gts):
            if j in used:
                continue
            v = iou(box, g)
            if v > best:
                best, best_j = v, j
        if best_j >= 0 and best >= iou_threshold:
            used.add(best_j)
            out.append((box, score, best_j, best))
        else:
            out.append((box, score, -1, best))
    return out


def match_boxes(
    preds: list[tuple[Sequence[float], float]],
    gts: list[Sequence[float]],
    iou_threshold: float,
) -> tuple[list[tuple[float, bool, float]], int]:
    """Greedy one-to-one matching by descending prediction score.

    Returns ``([(score, is_tp, iou), ...], n_gt)``.
    """
    return [(s, j >= 0, v) for _, s, j, v in _match_indices(preds, gts, iou_threshold)], len(gts)


def near_border(box: Sequence[float], margin: float, image_hw: tuple[int, int]) -> bool:
    """True if the centre of an (x, y, w, h) box lies within ``margin`` px of the image edge."""
    cx, cy = box[0] + box[2] / 2, box[1] + box[3] / 2
    h, w = image_hw
    return cx < margin or cy < margin or cx > w - margin or cy > h - margin


def _match_ignoring_border(
    preds: list[tuple[Sequence[float], float]],
    gts: list[Sequence[float]],
    iou_threshold: float,
    margin: float,
    image_hw: tuple[int, int],
) -> tuple[list[tuple[float, bool, float]], int, int]:
    """Match against all GT first, then drop what the border band makes unscorable.

    A GT box centred in the band counts as neither TP nor FN, and a prediction matched to it is
    ignored; an unmatched prediction centred in the band is ignored rather than counted as an FP.
    Returns ``(results, n_interior_gt, n_interior_pred)``.
    """
    border = {j for j, g in enumerate(gts) if near_border(g, margin, image_hw)}
    results = []
    for box, score, j, v in _match_indices(preds, gts, iou_threshold):
        if j in border or (j < 0 and near_border(box, margin, image_hw)):
            continue
        results.append((score, j >= 0, v))
    n_pred = sum(1 for box, _ in preds if not near_border(box, margin, image_hw))
    return results, len(gts) - len(border), n_pred


def average_precision(recalls: list[float], precisions: list[float]) -> float:
    """All-point interpolated AP (PASCAL VOC 2010+)."""
    mrec = [0.0, *recalls, 1.0]
    mpre = [0.0, *precisions, 0.0]
    for i in range(len(mpre) - 2, -1, -1):
        mpre[i] = max(mpre[i], mpre[i + 1])
    return sum((mrec[i + 1] - mrec[i]) * mpre[i + 1] for i in range(len(mrec) - 1))


def evaluate_detections(
    pred_by_frame: dict[int, list[tuple[Sequence[float], float]]],
    gt_by_frame: dict[int, list[Sequence[float]]],
    iou_threshold: float = 0.3,
    border_margin: float = 0,
    image_hw: tuple[int, int] | None = None,
) -> dict:
    """Frame-level detection evaluation against ground-truth boxes.

    Only frames present in ``gt_by_frame`` are scored. Produces TP/FP/FN,
    precision / recall / F1, mean IoU of matched pairs, a precision-recall
    curve over detection scores and AP at the given IoU threshold, plus
    per-frame count errors (MAE / RMSE / R²).

    With ``border_margin > 0`` (needs ``image_hw``), objects centred within that many px of the
    edge are left out of the score: VISEM-Tracking annotators mostly skipped half-visible
    objects, so there neither a miss nor an extra detection can be judged. Counts then compare
    interior objects only.
    """
    if border_margin > 0 and image_hw is None:
        raise ValueError("border_margin needs image_hw")
    all_results: list[tuple[float, bool, float]] = []
    n_gt_total = 0
    count_true: list[float] = []
    count_pred: list[float] = []
    for frame, gts in gt_by_frame.items():
        preds = pred_by_frame.get(frame, [])
        if border_margin > 0:
            res, n_gt, n_pred = _match_ignoring_border(preds, gts, iou_threshold, border_margin, image_hw)
        else:
            (res, n_gt), n_pred = match_boxes(preds, gts, iou_threshold), len(preds)
        all_results.extend(res)
        n_gt_total += n_gt
        count_true.append(float(n_gt))
        count_pred.append(float(n_pred))

    tp = sum(1 for _, ok, _ in all_results if ok)
    fp = len(all_results) - tp
    fn = n_gt_total - tp
    p, r = precision(tp, fp), recall(tp, fn)
    matched_ious = [v for _, ok, v in all_results if ok]

    curve: list[tuple[float, float]] = []
    ap = None
    if n_gt_total > 0 and all_results:
        ctp = cfp = 0
        recs, precs = [], []
        for _, ok, _ in sorted(all_results, key=lambda t: -t[0]):
            ctp += ok
            cfp += not ok
            recs.append(ctp / n_gt_total)
            precs.append(ctp / (ctp + cfp))
        ap = average_precision(recs, precs)
        stride = max(1, len(recs) // 60)
        curve = [(round(recs[i], 4), round(precs[i], 4)) for i in range(0, len(recs), stride)]

    return {
        "frames_evaluated": len(gt_by_frame),
        "iou_threshold": iou_threshold,
        "border_margin": border_margin,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": p,
        "recall": r,
        "f1": f1_score(p, r),
        "mean_iou_matched": (sum(matched_ious) / len(matched_ious)) if matched_ious else None,
        "average_precision": ap,
        "pr_curve": curve,  # [(recall, precision), ...]
        "count_mae": mae(count_true, count_pred),
        "count_rmse": rmse(count_true, count_pred),
        "count_r2": r2(count_true, count_pred),
        "gt_objects": n_gt_total,
        "mean_gt_per_frame": (n_gt_total / len(gt_by_frame)) if gt_by_frame else None,
        "mean_pred_per_frame": (sum(count_pred) / len(count_pred)) if count_pred else None,
    }
