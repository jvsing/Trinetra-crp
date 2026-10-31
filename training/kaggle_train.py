"""Run one session of sperm-detector experiments on a Kaggle GPU (docs/final plan.md §5).

A session is a list of experiments that share one dataset download; pick it with ``SESSION``
before pushing the script. Each experiment trains YOLO on VISEM-Tracking with the plan's common
recipe (fixed schedule, no early stopping, the last checkpoint is kept) and exports what the repo
needs to score it locally with ``training/score_runs.py``:

  export/env.json                     CPUs, RAM, disk and GPUs of the session
  export/session.json                 experiments run, skipped or failed, and the hours each took
  export/data_summary.json            per video: frames, boxes per class, grey-level stats; brightness check
  export/gt_valtest.json.gz           val + test ground truth {video: {frame: [[x, y, w, h, cls, track], ...]}}
  export/<ID>/last.pt                 checkpoint after the fixed schedule
  export/<ID>/<ID>.onnx               ONNX at the frame's native shape (480×640 for imgsz 640)
  export/<ID>/preds_valtest.json.gz   raw boxes {video: {frame: [[x1, y1, x2, y2, conf, cls], ...]}},
                                      conf >= 0.05, class-agnostic NMS at IoU 0.7
  export/<ID>/results.csv, args.yaml  Ultralytics' per-epoch log and settings

Data: VISEM-Tracking (Zenodo record 7293726, CC BY 4.0). It is used from /kaggle/input when
attached and downloaded otherwise (about 30 min). Kaggle grants GPU and internet only to
phone-verified accounts; without a GPU the run stops at once.

Smoke test on a laptop (CPU, tiny model, 1 epoch): set TRINETRA_SESSION=smoke, TRINETRA_SMOKE to a
folder laid out like VISEM-Tracking (``<id>/images``, ``<id>/labels[_ftid]``, optional
``visem-extracted-30s*/*.mp4`` clips), and TRINETRA_WORK / TRINETRA_TMP to scratch folders.
"""

from __future__ import annotations

import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import time
import traceback
import urllib.request
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath

import cv2
import numpy as np

SESSION = os.environ.get("TRINETRA_SESSION", "S4b")
ULTRALYTICS_VERSION = "8.4.191"  # the version v7 was trained with
ZENODO_URL = "https://zenodo.org/records/7293726/files/VISEM-Tracking.zip?download=1"  # official, CC BY 4.0
STRIDE = 5  # 49.8 fps -> ~10 fps; neighbouring frames are near-duplicates
TEMPORAL_OFFSET = 5  # temporal input = frames t-5, t, t+5 (the app samples 50 fps video at 10 fps)
VAL_VIDEOS = ("13", "22", "52")  # model selection and threshold calibration (plan §4.1)
TEST_VIDEOS = ("11", "60", "82")  # locked until the final session
BORDER = 20  # px; objects centred closer to the edge are mostly unlabelled (plan §4.5)
RAW_CONF, RAW_NMS = 0.05, 0.7  # exported predictions; score_runs.py applies stricter NMS and the threshold
SESSION_HOURS = 5.0  # an experiment that would end past this budget is skipped
SMOKE = os.environ.get("TRINETRA_SMOKE")
WORK = Path(os.environ.get("TRINETRA_WORK", "/kaggle/working"))
TMP = Path(os.environ.get("TRINETRA_TMP", "/tmp"))
EXPORT = WORK / "export"

RECIPE = dict(  # plan §5, common recipe
    model="yolo11s.pt", imgsz=640, epochs=60, patience=0, close_mosaic=10,
    optimizer="MuSGD", lr0=0.01, lrf=0.01, momentum=0.9, warmup_bias_lr=0.0,  # what "auto" chose for v7, made explicit
    batch=32, seed=0, cache="ram", workers=4,
    fliplr=0.5, flipud=0.5, hsv_h=0.0, hsv_s=0.2, hsv_v=0.3, scale=0.3, mosaic=1.0,
)
META = ("id", "note", "labels", "input", "est_h", "pseudo")  # experiment keys that are not Ultralytics arguments

SESSIONS = {
    "S1": [
        dict(id="E1", note="baseline: v7 recipe, fixed 60 epochs, new split", labels="merged", est_h=0.60),
        dict(id="E2", note="E1 with seed 1 (run-to-run noise)", labels="merged", seed=1, est_h=0.60),
        dict(id="E3", note="original 3 classes", labels="three", est_h=0.60),
        dict(id="E4", note="wider scale and brightness jitter", labels="merged", scale=0.5, hsv_v="auto", est_h=0.60),
    ],
    # S1 kept nothing, so R1 = E1 and E1 is S2's control (plan §5: E5 is skipped). Est. hours scaled by the
    # measured S1 rate (0.65 h per s@640 run). E7 first, so an out-of-memory E6 cannot cost it.
    "S2": [
        dict(id="E7", note="YOLO11n (3.5x cheaper)", labels="merged", model="yolo11n.pt", est_h=0.40),
        dict(id="E6", note="train and infer at 1024 (768x1024 ONNX)", labels="merged", imgsz=1024,
             cache="disk", est_h=1.65),  # RAM cache at 1024 needs ~2x 9.7 GB per DDP rank (plan §6.4)
    ],
    # S2's E6 trained but failed at prediction (the disk cache's .npy files were read as images); rerun alone.
    "S2b": [
        dict(id="E6", note="train and infer at 1024 (768x1024 ONNX)", labels="merged", imgsz=1024,
             cache="disk", est_h=1.65),
    ],
    # S2 kept nothing (R2 = E1, s@640), so E10 (P2) is skipped and S3 tests the temporal input alone.
    "S3": [
        dict(id="E9", note="temporal input: grey frames t-5, t, t+5 as B, G, R", labels="merged", input="temporal",
             est_h=0.75),
    ],
    # S3 kept nothing (R3 = E1). A teacher from an earlier session cannot be loaded (no datasets in API sessions),
    # so S4 retrains R3 as the teacher, then trains the student on human + pseudo labels. The teacher threshold is
    # 0.4, not E1's calibrated 0.1: E1's F1 is flat from 0.1 to 0.3, and pseudo-labels need precision (tau_hi 0.55).
    # The student caches to disk: ~9,600 images in RAM need ~2x 8.8 GB per DDP rank, more than the session has.
    "S4": [
        dict(id="E11T", note="teacher: R3 (= E1) retrained in this session", labels="merged", est_h=0.70),
        dict(id="E11", note="student: human labels + pseudo-labels from ~5,500 unlabelled clip frames", labels="merged",
             cache="disk", est_h=2.0,
             pseudo=dict(teacher="E11T", conf=0.4, clips=None, frames_per_clip=12, max_ambiguous=0.2, radius=10)),
    ],
    # S4 dropped 56 % of the pseudo images as ambiguous (plan §5 step 4: rerun at 0.3 if more than half go).
    # Training is deterministic for a fixed seed (E11T reproduced E1 exactly), so the retrained teacher is the
    # same model and the filter is the only change.
    "S4b": [
        dict(id="E11T", note="teacher: R3 (= E1) retrained in this session", labels="merged", est_h=0.70),
        dict(id="E11b", note="student: E11 with the looser ambiguity filter (max_ambiguous 0.3)", labels="merged",
             cache="disk", est_h=2.2,
             pseudo=dict(teacher="E11T", conf=0.4, clips=None, frames_per_clip=12, max_ambiguous=0.3, radius=10)),
    ],
    # S5 is written after S4's gate (plan §5).
    # A self-training experiment adds pseudo=dict(teacher=<experiment ID in this session, or a .pt path>,
    # conf=<the teacher's val-calibrated threshold>, clips=None, frames_per_clip=12, max_ambiguous=0.2, radius=10).
    "smoke": [
        dict(id="smoke_rgb", labels="merged", model="yolo11n.pt", imgsz=256, epochs=1, batch=4, cache=False,
             workers=0, est_h=0.0),
        dict(id="smoke_temporal", labels="three", input="temporal", model="yolo11n.pt", imgsz=256, epochs=1,
             batch=4, cache=False, workers=0, est_h=0.0,
             pseudo=dict(teacher=os.environ.get("TRINETRA_SMOKE_TEACHER", "smoke_rgb"), conf=0.4, clips=1,
                         frames_per_clip=3, max_ambiguous=0.3)),
    ],
}


def log(msg: str) -> None:
    print(msg, flush=True)


# ------------------------------------------------------------------ data
def frame_of(name: str) -> int | None:
    m = re.search(r"_frame_(\d+)", name)
    return int(m.group(1)) if m else None


def video_root_under(base: str | Path) -> Path | None:
    """The folder holding one sub-folder per video (``<id>/images``, ``<id>/labels``) below ``base``."""
    candidates = []
    for top, dirs, _ in os.walk(base, followlinks=True):
        if "images" in dirs and "labels" in dirs:  # top is one video folder; its parent is the root
            candidates.append(Path(top).parent)
            dirs[:] = []
        elif len(Path(top).relative_to(base).parts) >= 8:
            dirs[:] = []
    return next((c for c in candidates if "VISEM_Tracking_Train_v4" in c.as_posix()), candidates[0] if candidates else None)


def clip_files(base: str | Path) -> list[Path]:
    """Unlabelled 30 s clips shipped with VISEM-Tracking (``visem-extracted-30s*`` folders)."""
    return sorted(p for p in Path(base).rglob("*.mp4") if any(s.startswith("visem-extracted-30s") for s in p.parts))


def clip_patient(name: str) -> str:
    return name.split("_", 1)[0]  # "16_0_30.mp4" -> participant 16


def fetch_from_zenodo(clips: bool) -> Path:
    """Download the official zip; extract every STRIDE-th labelled frame, and the unlabelled clips if asked."""
    zpath, dest = TMP / "VISEM-Tracking.zip", TMP / "visem_raw"
    t = time.time()
    with urllib.request.urlopen(ZENODO_URL, timeout=60) as resp, zpath.open("wb") as fh:
        shutil.copyfileobj(resp, fh, length=16 << 20)
    log(f"downloaded {zpath.stat().st_size / 1e9:.2f} GB in {time.time() - t:.0f} s")
    with zipfile.ZipFile(zpath) as zf:
        for name in zf.namelist():
            p = PurePosixPath(name)
            frame = frame_of(p.name)
            labelled = p.parent.name in ("images", "labels", "labels_ftid") and frame is not None and frame % STRIDE == 0
            if labelled or (clips and p.suffix == ".mp4" and p.parts[0].startswith("visem-extracted-30s")):
                zf.extract(name, dest)
    zpath.unlink()
    return dest


def find_data(clips: bool) -> tuple[Path, Path]:
    """(labelled video root, folder to search for unlabelled clips). Downloads only if nothing usable is attached."""
    base = Path(SMOKE) if SMOKE else Path("/kaggle/input")
    root = video_root_under(base) if base.is_dir() else None
    if root is None or (clips and not clip_files(base)):
        base = fetch_from_zenodo(clips)
        root = video_root_under(base)
    if root is None:
        raise FileNotFoundError("No VISEM-Tracking video folders (<id>/images, <id>/labels) found")
    log(f"dataset root: {root}")
    return root, base


def videos(root: Path) -> list[str]:
    return sorted(p.name for p in root.iterdir() if (p / "images").is_dir())


def split_of(video: str) -> str:
    return "test" if video in TEST_VIDEOS else "val" if video in VAL_VIDEOS else "train"


def video_frames(root: Path, video: str) -> dict[int, Path]:
    frames = {frame_of(p.stem): p for p in (root / video / "images").glob("*.jpg")}
    return {f: frames[f] for f in sorted(k for k in frames if k is not None and k % STRIDE == 0)}


def label_path(root: Path, video: str, stem: str) -> Path:
    ftid = root / video / "labels_ftid" / f"{stem}_with_ftid.txt"
    return ftid if ftid.is_file() else root / video / "labels" / f"{stem}.txt"


def read_labels(path: Path) -> list[tuple]:
    """Rows (cls, cx, cy, w, h, track) from a YOLO label file; ``labels_ftid`` lines start with a track id."""
    rows = []
    if not path.is_file():
        return rows
    for line in path.read_text().split("\n"):
        parts = line.split()
        if len(parts) == 6:
            track, parts = parts[0], parts[1:]
        elif len(parts) == 5:
            track = None
        else:
            continue
        cls = int(float(parts[0]))
        cx, cy, w, h = (min(max(float(v), 0.0), 1.0) for v in parts[1:5])
        if w > 0 and h > 0:
            rows.append((cls, cx, cy, w, h, track))
    return rows


def stack_temporal(prev: np.ndarray, cur: np.ndarray, nxt: np.ndarray) -> np.ndarray:
    """Three grey frames as one BGR image: B = t-k, G = t, R = t+k.

    Mirrors ``trinetra.pipeline.preprocessing.stack_temporal``; a test keeps the two identical.
    """
    return np.dstack((prev, cur, nxt))


def link(src: Path, dst: Path) -> None:
    try:
        os.symlink(src, dst)
    except OSError:  # Windows without symlink rights (smoke test)
        shutil.copy(src, dst)


def build_dataset(root: Path, labels: str, kind: str) -> Path:
    """YOLO dataset for one label mode ("merged" or "three") and input ("rgb" or "temporal"); returns data.yaml."""
    out = TMP / f"visem_{labels}_{kind}"
    if (out / "data.yaml").is_file():
        return out / "data.yaml"
    t = time.time()
    for video in videos(root):
        split = split_of(video)
        img_dir, lbl_dir = out / split / "images", out / split / "labels"
        img_dir.mkdir(parents=True, exist_ok=True)
        lbl_dir.mkdir(parents=True, exist_ok=True)
        frames = video_frames(root, video)
        grey = lambda f: cv2.imread(str(frames[f]), cv2.IMREAD_GRAYSCALE)  # noqa: E731
        for f, img in frames.items():
            if kind == "temporal":  # missing neighbours (clip ends) repeat the frame itself
                prev, nxt = (f - TEMPORAL_OFFSET if f - TEMPORAL_OFFSET in frames else f,
                             f + TEMPORAL_OFFSET if f + TEMPORAL_OFFSET in frames else f)
                cv2.imwrite(str(img_dir / f"{img.stem}.png"), stack_temporal(grey(prev), grey(f), grey(nxt)))
            else:
                link(img, img_dir / img.name)
            rows = read_labels(label_path(root, video, img.stem))
            (lbl_dir / f"{img.stem}.txt").write_text("".join(
                f"{0 if labels == 'merged' else c} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}\n" for c, cx, cy, w, h, _ in rows))
    names = "  0: sperm\n" if labels == "merged" else "  0: sperm\n  1: cluster\n  2: pinhead\n"
    (out / "data.yaml").write_text(f"path: {out}\ntrain: train/images\nval: val/images\ntest: test/images\nnames:\n{names}")
    log(f"built {out.name} in {time.time() - t:.0f} s")
    return out / "data.yaml"


def grey_stats(paths: list[Path]) -> dict:
    """Pooled grey-level mean, standard deviation and skew over every pixel of the given frames."""
    n = s1 = s2 = s3 = 0.0
    for p in paths:
        g = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE).astype(np.float64)
        n, s1, s2, s3 = n + g.size, s1 + g.sum(), s2 + (g * g).sum(), s3 + (g ** 3).sum()
    mean = s1 / n
    var = s2 / n - mean ** 2
    skew = (s3 / n - 3 * mean * var - mean ** 3) / var ** 1.5
    return {"mean": round(mean, 2), "std": round(var ** 0.5, 2), "skew": round(skew, 3)}


def brightness_check(per_video: dict) -> dict:
    """Plan §4.1: do val/test videos sit inside the train videos' brightness range? Also sets E4's hsv_v."""
    train = {v: s["grey"] for v, s in per_video.items() if s["split"] == "train"}
    lo = {k: min(g[k] for g in train.values()) for k in ("mean", "std")}
    hi = {k: max(g[k] for g in train.values()) for k in ("mean", "std")}
    overall = sum(g["mean"] for g in train.values()) / len(train)
    spread = max(abs(g["mean"] - overall) for g in train.values()) / overall
    outside = {v: [k for k in ("mean", "std") if not lo[k] <= s["grey"][k] <= hi[k]]
               for v, s in per_video.items() if s["split"] != "train"}
    return {"train_range": {k: [lo[k], hi[k]] for k in lo}, "train_mean_of_means": round(overall, 2),
            "relative_spread": round(spread, 3), "hsv_v_auto": round(min(max(spread, 0.3), 0.5), 3),
            "outside_train_range": {v: ks for v, ks in outside.items() if ks}}


def summarize(root: Path) -> dict:
    per_video, totals = {}, {s: Counter() for s in ("train", "val", "test")}
    for video in videos(root):
        frames = video_frames(root, video)
        classes = Counter(r[0] for img in frames.values() for r in read_labels(label_path(root, video, img.stem)))
        split = split_of(video)
        per_video[video] = {"split": split, "frames_used": len(frames),
                            "boxes_by_class": {str(k): v for k, v in sorted(classes.items())},
                            "grey": grey_stats(list(frames.values()))}
        totals[split].update(images=len(frames), boxes=sum(classes.values()),
                             **{f"class_{k}": v for k, v in classes.items()})
    missing = [v for v in VAL_VIDEOS + TEST_VIDEOS if v not in per_video]
    return {"stride": STRIDE, "val_videos": VAL_VIDEOS, "test_videos": TEST_VIDEOS, "missing_videos": missing,
            "class_names": {"0": "sperm", "1": "sperm cluster", "2": "small or pinhead sperm"},
            "videos": per_video, "splits": {s: dict(c) for s, c in totals.items()},
            "brightness": brightness_check(per_video)}


def export_gt(root: Path) -> None:
    """Val and test boxes in pixels, with class and track id, for score_runs.py."""
    out: dict = {"border_margin": BORDER, "val": VAL_VIDEOS, "test": TEST_VIDEOS, "image_hw": {}, "videos": {}}
    for video in videos(root):
        if split_of(video) == "train":
            continue
        frames = video_frames(root, video)
        h, w = cv2.imread(str(next(iter(frames.values())))).shape[:2]
        out["image_hw"][video] = [h, w]
        out["videos"][video] = {
            str(f): [[round((cx - bw / 2) * w, 2), round((cy - bh / 2) * h, 2), round(bw * w, 2), round(bh * h, 2), c, t]
                     for c, cx, cy, bw, bh, t in read_labels(label_path(root, video, img.stem))]
            for f, img in frames.items()}
    with gzip.open(EXPORT / "gt_valtest.json.gz", "wt") as fh:
        json.dump(out, fh)


# ------------------------------------------------------------------ self-training (plan §5 E11)
def keep_pseudo_boxes(cur, prev, nxt, conf: float, tau_hi: float, image_hw, max_ambiguous: float = 0.2,
                      radius: float = 10.0) -> tuple[list, bool]:
    """Teacher boxes ``[x1, y1, x2, y2, score, cls]`` at frame t and t±k -> (boxes to keep, drop the image?).

    A box is kept if its score is >= tau_hi, the teacher also finds a box (score >= conf) within
    ``radius`` px of its centre at t-k or t+k, and it is centred >= BORDER px from the edge (as the
    annotators labelled). Interior candidates that are not kept are ambiguous; an image with more
    than ``max_ambiguous`` of them is dropped, because Ultralytics would learn them as background.

    The plan proposed a 6 px radius; on video-11 frames with the v7 teacher (conf 0.4) it marked 5.4 %
    of candidates inconsistent against 1.0 % at 10 px, mostly sperm swimming 6-10 px in 0.1 s, so the
    default is 10 px to avoid teaching that fast swimmers are background.
    """
    h, w = image_hw

    def centre(b):
        return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2

    def interior(b):
        cx, cy = centre(b)
        return BORDER <= cx <= w - BORDER and BORDER <= cy <= h - BORDER

    def seen_nearby(b):
        cx, cy = centre(b)
        return any(o[4] >= conf and np.hypot(centre(o)[0] - cx, centre(o)[1] - cy) <= radius for o in [*prev, *nxt])

    candidates = [b for b in cur if b[4] >= conf and interior(b)]
    kept = [b for b in candidates if b[4] >= tau_hi and seen_nearby(b)]
    return kept, bool(candidates) and (len(candidates) - len(kept)) / len(candidates) > max_ambiguous


def clip_sample_indices(n_frames: int, k: int, margin: int) -> list[int]:
    """``k`` evenly spaced frame indices, ``margin`` frames clear of both ends of the clip."""
    if n_frames <= 2 * margin:
        return []
    return sorted({int(round(v)) for v in np.linspace(margin, n_frames - 1 - margin, k)})


def read_clip_frames(path: Path, wanted: set[int]) -> dict[int, np.ndarray]:
    cap, out, i = cv2.VideoCapture(str(path)), {}, 0
    while i <= max(wanted):
        ok, frame = cap.read()
        if not ok:
            break
        if i in wanted:
            out[i] = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        i += 1
    cap.release()
    return out


def add_pseudo_labels(data_yaml: Path, exp: dict, clips_base: Path) -> Path:
    """Pseudo-label the unlabelled clips with a teacher model; returns a data.yaml that trains on both."""
    from ultralytics import YOLO

    p = exp["pseudo"]
    teacher_exp = next((e for e in SESSIONS[SESSION] if e["id"] == p["teacher"]), None)
    weights = EXPORT / p["teacher"] / "last.pt" if teacher_exp else Path(p["teacher"])
    teacher_kind = (teacher_exp or {}).get("input", "rgb")
    teacher_imgsz = {**RECIPE, **(teacher_exp or {})}["imgsz"]
    kind, merged = exp.get("input", "rgb"), exp["labels"] == "merged"
    conf, k = p["conf"], TEMPORAL_OFFSET
    tau_hi = min(conf + 0.15, 0.7)
    clips = [c for c in clip_files(clips_base) if clip_patient(c.name) not in VAL_VIDEOS + TEST_VIDEOS]
    clips = clips[: p["clips"]] if p.get("clips") else clips
    out = data_yaml.parent.parent / f"pseudo_{exp['id']}"
    img_dir, lbl_dir = out / "images", out / "labels"
    img_dir.mkdir(parents=True, exist_ok=True)
    lbl_dir.mkdir(parents=True, exist_ok=True)
    model, stats, t = YOLO(str(weights)), Counter(), time.time()

    def model_input(frames, i):
        g = lambda j: frames[min(max(j, min(frames)), max(frames))]  # noqa: E731  (clamp at clip ends)
        return stack_temporal(g(i - k), g(i), g(i + k)) if teacher_kind == "temporal" else cv2.cvtColor(g(i), cv2.COLOR_GRAY2BGR)

    for clip in clips:
        n = int(cv2.VideoCapture(str(clip)).get(cv2.CAP_PROP_FRAME_COUNT))
        picks = clip_sample_indices(n, p.get("frames_per_clip", 12), 2 * k)
        frames = read_clip_frames(clip, {i + d for i in picks for d in (-2 * k, -k, 0, k, 2 * k)}) if picks else {}
        for i in picks:
            if i not in frames:
                continue
            boxes = {}
            for j in (i - k, i, i + k):
                r = model.predict(model_input(frames, j), imgsz=teacher_imgsz, conf=conf, iou=0.5, agnostic_nms=True,
                                  verbose=False)[0]
                boxes[j] = [[*b, s, c] for b, s, c in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist(), r.boxes.cls.tolist())]
            kept, drop = keep_pseudo_boxes(boxes[i], boxes[i - k], boxes[i + k], conf, tau_hi, frames[i].shape[:2],
                                           p.get("max_ambiguous", 0.2), p.get("radius", 10.0))
            stats["images_dropped" if drop else "images_kept"] += 1
            if drop:
                continue
            stats["boxes_kept"] += len(kept)
            name = f"pl_{clip.stem}_frame_{i}"
            h, w = frames[i].shape[:2]
            if kind == "temporal":
                g = lambda j: frames[min(max(j, min(frames)), max(frames))]  # noqa: E731
                cv2.imwrite(str(img_dir / f"{name}.png"), stack_temporal(g(i - k), frames[i], g(i + k)))
            else:
                cv2.imwrite(str(img_dir / f"{name}.jpg"), frames[i])
            (lbl_dir / f"{name}.txt").write_text("".join(
                f"{0 if merged else int(b[5])} {(b[0] + b[2]) / 2 / w:.6f} {(b[1] + b[3]) / 2 / h:.6f} "
                f"{(b[2] - b[0]) / w:.6f} {(b[3] - b[1]) / h:.6f}\n" for b in kept))
    stats.update(clips=len(clips), seconds=round(time.time() - t))
    (EXPORT / exp["id"]).mkdir(parents=True, exist_ok=True)
    (EXPORT / exp["id"] / "pseudo_stats.json").write_text(json.dumps(
        {**stats, "tau_hi": tau_hi, "conf": conf, "max_ambiguous": p.get("max_ambiguous", 0.2),
         "radius": p.get("radius", 10.0)}, indent=2))
    log(f"pseudo-labels for {exp['id']}: {dict(stats)}")
    src = data_yaml.read_text().replace("train: train/images", f"train: [train/images, {img_dir.as_posix()}]")
    (out / "data.yaml").write_text(src)
    return out / "data.yaml"


# ------------------------------------------------------------------ training and export
MULTI_GPU = True  # set to False for the rest of the session if multi-GPU training fails once


def device():
    import torch

    n = torch.cuda.device_count()
    if n >= 2 and MULTI_GPU:
        return [0, 1]  # DDP on both T4s; batch must divide by the GPU count
    return 0 if n else "cpu"


def native_hw(imgsz: int, frame_hw=(480, 640)) -> tuple[int, int]:
    """ONNX input (H, W) with the frame's aspect ratio, so the app needs no padding."""
    h = frame_hw[0] * imgsz / frame_hw[1]
    if h != int(h) or int(h) % 32:
        raise ValueError(f"imgsz {imgsz} gives a {h}-px height, not a multiple of 32")
    return int(h), imgsz


def valtest_images(data_dir: Path) -> list[Path]:
    """Val and test frames of a built dataset; cache="disk" leaves .npy files beside them, which are skipped."""
    return sorted(p for split in ("val", "test") for p in (data_dir / split / "images").iterdir()
                  if p.suffix in (".jpg", ".png"))


def predict_valtest(weights: Path, data_dir: Path, imgsz: int) -> dict:
    from ultralytics import YOLO

    model = YOLO(str(weights))
    images = valtest_images(data_dir)
    out: dict = {}
    for i in range(0, len(images), 32):
        batch = images[i:i + 32]
        results = model.predict([str(p) for p in batch], imgsz=imgsz, conf=RAW_CONF, iou=RAW_NMS,
                                agnostic_nms=True, max_det=500, verbose=False)
        for img, r in zip(batch, results):
            video, frame = img.stem.split("_frame_")
            out.setdefault(video, {})[frame] = [
                [round(v, 2) for v in box] + [round(c, 4), int(k)]
                for box, c, k in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist(), r.boxes.cls.tolist())]
    return out


def run_experiment(exp: dict, root: Path, summary: dict, clips_base: Path) -> dict:
    global MULTI_GPU
    from ultralytics import YOLO

    t = time.time()
    kind = exp.get("input", "rgb")
    data_yaml = build_dataset(root, exp["labels"], kind)
    if exp.get("pseudo"):
        data_yaml = add_pseudo_labels(data_yaml, exp, clips_base)
    args = {**RECIPE, **{k: v for k, v in exp.items() if k not in META}}
    if args["hsv_v"] == "auto":
        args["hsv_v"] = summary["brightness"]["hsv_v_auto"]
    if kind == "temporal":
        args.update(hsv_h=0.0, hsv_s=0.0)  # the channels are different frames; colour jitter would mix them
    weights, dev = args.pop("model"), device()
    train = dict(data=str(data_yaml), project=str(WORK / "runs"), name=exp["id"], exist_ok=True, plots=True, **args)
    try:
        YOLO(weights).train(device=dev, **train)
    except Exception as e:  # multi-GPU training is the least tested path: fall back to one GPU for the session
        if not isinstance(dev, list):
            raise
        log(f"multi-GPU training failed ({type(e).__name__}: {e}); retrying {exp['id']} on one GPU")
        MULTI_GPU, dev = False, 0
        YOLO(weights).train(device=dev, **train)
    run_dir = next((WORK / "runs").rglob(f"{exp['id']}/weights/last.pt")).parent.parent
    out = EXPORT / exp["id"]
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy(run_dir / "weights" / "last.pt", out / "last.pt")
    for name in ("results.csv", "args.yaml", "results.png"):
        if (run_dir / name).is_file():
            shutil.copy(run_dir / name, out / name)
    train_h = (time.time() - t) / 3600
    preds = predict_valtest(out / "last.pt", data_yaml.parent if not exp.get("pseudo") else build_dataset(
        root, exp["labels"], kind).parent, args["imgsz"])
    with gzip.open(out / "preds_valtest.json.gz", "wt") as fh:
        json.dump(preds, fh)
    h, w = native_hw(args["imgsz"])
    onnx = YOLO(str(out / "last.pt")).export(format="onnx", imgsz=[h, w], opset=12, simplify=True, dynamic=False)
    shutil.move(onnx, out / f"{exp['id']}.onnx")
    return {"id": exp["id"], "status": "done", "note": exp.get("note"), "labels": exp["labels"], "input": kind,
            "train_hours": round(train_h, 3),
            "total_hours": round((time.time() - t) / 3600, 3), "input_hw": [h, w], "device": dev,
            "args": {k: v for k, v in args.items() if k not in ("project", "name")}}


def machine_facts() -> dict:
    import torch

    cmds = {"nproc": ["nproc"], "free_g": ["free", "-g"], "df": ["df", "-h", str(TMP), str(WORK)],
            "shm": ["df", "-h", "/dev/shm"], "gpus": ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv"]}
    out = {"torch": torch.__version__, "cuda_devices": torch.cuda.device_count()}
    for key, cmd in cmds.items():
        try:
            out[key] = subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout.strip()
        except (OSError, subprocess.SubprocessError) as e:
            out[key] = f"unavailable: {e}"
    return out


def main() -> None:
    t0 = time.time()
    if not SMOKE:
        import torch

        if not torch.cuda.is_available():
            sys.exit("No GPU in this session. Turn on a GPU accelerator (it needs a phone-verified Kaggle account).")
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", f"ultralytics=={ULTRALYTICS_VERSION}", "onnxslim"],
                       check=True)
    EXPORT.mkdir(parents=True, exist_ok=True)
    plan = SESSIONS[SESSION]
    (EXPORT / "env.json").write_text(json.dumps(machine_facts(), indent=2))
    root, clips_base = find_data(clips=any(e.get("pseudo") for e in plan))
    summary = summarize(root)
    (EXPORT / "data_summary.json").write_text(json.dumps(summary, indent=2))
    log(json.dumps({"splits": summary["splits"], "brightness": summary["brightness"]}, indent=2))
    export_gt(root)
    record: dict = {"session": SESSION, "experiments": []}
    for exp in plan:
        elapsed = (time.time() - t0) / 3600
        if elapsed + exp.get("est_h", 0) > SESSION_HOURS:
            record["experiments"].append({"id": exp["id"], "status": f"skipped: {elapsed:.2f} h used of {SESSION_HOURS}"})
        else:
            try:
                record["experiments"].append(run_experiment(exp, root, summary, clips_base))
            except Exception as e:  # one failed experiment must not cost the rest of the session
                traceback.print_exc()
                record["experiments"].append({"id": exp["id"], "status": f"failed: {type(e).__name__}: {e}",
                                              "traceback": traceback.format_exc()})
        record["session_hours"] = round((time.time() - t0) / 3600, 3)
        (EXPORT / "session.json").write_text(json.dumps(record, indent=2))
    log(json.dumps(record["experiments"], indent=2, default=str))


if __name__ == "__main__":
    main()
