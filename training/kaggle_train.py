"""Train the Trinetra sperm detector on a Kaggle GPU, end to end.

Runs as a Kaggle script kernel with GPU and internet on. VISEM-Tracking is used if attached as an
input and downloaded from its official Zenodo record otherwise. Kaggle only grants GPU and
internet to phone-verified accounts; without them the run stops at once instead of training on CPU.
Steps:

1. Build a YOLO dataset from a subset of VISEM-Tracking: every ``STRIDE``-th frame, one class
   (``sperm``; the original sperm / cluster / pinhead classes are merged), split by video.
2. Fine-tune COCO-pretrained YOLO11s, capped at ``TRAIN_HOURS`` of training.
3. Score the best checkpoint on the held-out test video, export it to ONNX, and save raw
   predictions on the benchmark frames so the repo can score them with its own metrics.

Everything worth keeping lands in ``/kaggle/working/export/``.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath

import torch

if not torch.cuda.is_available():
    sys.exit("No GPU in this session. Turn on a GPU accelerator (it needs a phone-verified Kaggle account).")
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "ultralytics", "onnxslim"], check=True)

from ultralytics import YOLO, __version__ as ULTRALYTICS_VERSION  # noqa: E402

ZENODO_URL = "https://zenodo.org/records/7293726/files/VISEM-Tracking.zip?download=1"  # official, CC BY 4.0
STRIDE = 5  # 49.8 fps -> ~10 fps; neighbouring frames are near-duplicates
TRAIN_HOURS = 3.0  # hard cap on training time; the whole run stays under 4 h
MODEL = "yolo11s.pt"  # COCO-pretrained; taken from the attached Kaggle model when present, else downloaded
IMGSZ = 640
TEST_VIDEOS = ["11"]  # the bundled sample in the repo, so both detectors face the same frames
VAL_VIDEOS = ["14", "38"]
BENCH_FRAMES = range(700, 1400, 5)  # the repo's held-out benchmark frames on video 11
WORK = Path("/kaggle/working")
DATA = Path("/tmp/visem_yolo")
EXPORT = WORK / "export"


def video_root_under(base: str) -> Path | None:
    """The folder holding one sub-folder per video (``<id>/images``, ``<id>/labels``) below ``base``."""
    candidates = []
    for top, dirs, _ in os.walk(base, followlinks=True):
        if "images" in dirs and "labels" in dirs:  # top is one video folder; its parent is the root
            candidates.append(Path(top).parent)
            dirs[:] = []
        elif len(Path(top).relative_to(base).parts) >= 8:
            dirs[:] = []
    return next((c for c in candidates if "VISEM_Tracking_Train_v4" in c.as_posix()), candidates[0] if candidates else None)


def fetch_from_zenodo() -> str:
    """Download the official zip and extract only the frames and labels this run uses."""
    zpath, dest = Path("/tmp/VISEM-Tracking.zip"), Path("/tmp/visem_raw")
    t = time.time()
    with urllib.request.urlopen(ZENODO_URL, timeout=60) as resp, zpath.open("wb") as fh:
        shutil.copyfileobj(resp, fh, length=16 << 20)
    print(f"downloaded {zpath.stat().st_size / 1e9:.2f} GB in {time.time() - t:.0f} s", flush=True)
    with zipfile.ZipFile(zpath) as zf:
        for name in zf.namelist():
            p = PurePosixPath(name)
            if p.parent.name not in ("images", "labels") or p.suffix not in (".jpg", ".txt"):
                continue
            n = p.stem.rsplit("_", 1)[-1]
            if n.isdigit() and int(n) % STRIDE == 0:
                zf.extract(name, dest)
    zpath.unlink()
    return str(dest)


def find_train_root() -> Path:
    """Use the dataset if it is attached as an input; otherwise download it from Zenodo (needs internet).

    Datasets cannot be attached from a non-interactive (API-started) session, so the download is the usual path.
    """
    root = video_root_under("/kaggle/input") or video_root_under(fetch_from_zenodo())
    if root is None:
        raise FileNotFoundError("No VISEM-Tracking video folders (<id>/images, <id>/labels) found")
    print("dataset root:", root, flush=True)
    return root


def frame_number(path: Path) -> int:
    return int(path.stem.rsplit("_", 1)[1])


def read_labels(path: Path) -> list[tuple[int, float, float, float, float]]:
    """YOLO label lines ``cls cx cy w h`` (normalised); malformed lines are skipped."""
    rows = []
    if not path.is_file():
        return rows
    for line in path.read_text().split("\n"):
        parts = line.split()
        if len(parts) < 5:
            continue
        cls = int(float(parts[0]))
        cx, cy, w, h = (min(max(float(v), 0.0), 1.0) for v in parts[1:5])
        if w > 0 and h > 0:
            rows.append((cls, cx, cy, w, h))
    return rows


def build_dataset(root: Path) -> dict:
    if DATA.exists():
        shutil.rmtree(DATA)
    videos = sorted(p.name for p in root.iterdir() if (p / "images").is_dir())
    split_of = {v: "test" if v in TEST_VIDEOS else "val" if v in VAL_VIDEOS else "train" for v in videos}
    summary: dict = {"videos": {}, "splits": {}, "stride": STRIDE, "classes_merged_into": "sperm",
                     "original_class_names": {"0": "sperm", "1": "sperm cluster", "2": "small or pinhead sperm"}}
    totals = {s: Counter() for s in ("train", "val", "test")}
    for video in videos:
        split = split_of[video]
        img_dir, lbl_dir = DATA / split / "images", DATA / split / "labels"
        img_dir.mkdir(parents=True, exist_ok=True)
        lbl_dir.mkdir(parents=True, exist_ok=True)
        images = sorted((root / video / "images").glob("*.jpg"), key=frame_number)
        kept = [p for p in images if frame_number(p) % STRIDE == 0]
        classes = Counter()
        for img in kept:
            rows = read_labels(root / video / "labels" / f"{img.stem}.txt")
            classes.update(r[0] for r in rows)
            os.symlink(img, img_dir / img.name)
            (lbl_dir / f"{img.stem}.txt").write_text(
                "".join(f"0 {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}\n" for _, cx, cy, w, h in rows))
        summary["videos"][video] = {"split": split, "frames_total": len(images), "frames_used": len(kept),
                                    "boxes_by_original_class": {str(k): v for k, v in sorted(classes.items())}}
        totals[split]["images"] += len(kept)
        totals[split]["boxes"] += sum(classes.values())
        for k, v in classes.items():
            totals[split][f"class_{k}"] += v
    summary["splits"] = {s: dict(c) for s, c in totals.items()}
    (DATA / "data.yaml").write_text(
        f"path: {DATA}\ntrain: train/images\nval: val/images\ntest: test/images\nnames:\n  0: sperm\n")
    return summary


def bench_predictions(model: YOLO, root: Path) -> dict:
    """Raw boxes on video 11's benchmark frames, scored later by the repo's own metrics."""
    out = {}
    for n in BENCH_FRAMES:
        img = root / "11" / "images" / f"11_frame_{n}.jpg"
        if not img.is_file():
            continue
        r = model.predict(str(img), imgsz=IMGSZ, conf=0.05, iou=0.6, verbose=False)[0]
        out[str(n)] = [[round(v, 2) for v in box] + [round(c, 4)]
                       for box, c in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist())]
    return out


def main() -> None:
    t0 = time.time()
    EXPORT.mkdir(parents=True, exist_ok=True)
    root = find_train_root()
    summary = build_dataset(root)
    summary.update(ultralytics=ULTRALYTICS_VERSION, torch=torch.__version__,
                   gpus=[torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())])
    (EXPORT / "data_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary["splits"], indent=2), flush=True)

    n_gpu = torch.cuda.device_count()
    device = 0 if n_gpu else "cpu"  # one GPU: DDP from a script kernel is fragile and time is capped anyway
    attached = sorted(Path("/kaggle/input").rglob(MODEL))
    model = YOLO(str(attached[0]) if attached else MODEL)
    model.train(
        data=str(DATA / "data.yaml"), imgsz=IMGSZ, epochs=300, time=TRAIN_HOURS, patience=30,
        batch=32, device=device, workers=4, cache="ram", seed=0, project=str(WORK / "runs"), name="sperm",
        exist_ok=True, plots=True, fliplr=0.5, flipud=0.5, hsv_h=0.0, hsv_s=0.2, hsv_v=0.3,
        scale=0.3, mosaic=1.0, close_mosaic=10,
    )
    t_train = time.time() - t0

    run_dir = next((WORK / "runs").rglob("weights/best.pt")).parent.parent
    best = YOLO(str(run_dir / "weights" / "best.pt"))
    metrics = {}
    for split in ("val", "test"):
        m = best.val(data=str(DATA / "data.yaml"), split=split, imgsz=IMGSZ, batch=16,
                     device=0 if n_gpu else "cpu", plots=False, verbose=False)
        metrics[split] = {"map50": float(m.box.map50), "map50_95": float(m.box.map),
                          "precision": float(m.box.mp), "recall": float(m.box.mr)}
    metrics.update(train_seconds=round(t_train), model=MODEL, imgsz=IMGSZ, train_hours_cap=TRAIN_HOURS)
    (EXPORT / "metrics.json").write_text(json.dumps(metrics, indent=2))
    (EXPORT / "bench_predictions_video11.json").write_text(json.dumps(bench_predictions(best, root)))

    onnx_path = Path(best.export(format="onnx", imgsz=IMGSZ, opset=12, simplify=True, dynamic=False))
    shutil.copy(onnx_path, EXPORT / "sperm_yolo11s.onnx")
    shutil.copy(run_dir / "weights" / "best.pt", EXPORT / "sperm_yolo11s.pt")
    for name in ("results.csv", "results.png", "args.yaml", "PR_curve.png", "BoxPR_curve.png",
                 "confusion_matrix.png", "labels.jpg", "val_batch0_pred.jpg"):
        if (run_dir / name).is_file():
            shutil.copy(run_dir / name, EXPORT / name)
    metrics["total_seconds"] = round(time.time() - t0)
    (EXPORT / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(json.dumps(metrics, indent=2), flush=True)


if __name__ == "__main__":
    main()
