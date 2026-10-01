"""Pick the sharpest N frames per video from dataset/ (via Laplacian-variance
focus score) and copy them into presentation/dataset_best_frames/<video>/ for
use in slides/screenshots.
"""
import cv2
from pathlib import Path

ROOT = Path(__file__).parent.parent
DATASET_DIR = ROOT / "dataset"
OUT_DIR = Path(__file__).parent / "dataset_best_frames"
TOP_N = 8

def sharpness(path: Path) -> float:
    img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        return -1.0
    return cv2.Laplacian(img, cv2.CV_64F).var()

def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for video_dir in sorted(DATASET_DIR.iterdir()):
        if not video_dir.is_dir():
            continue
        frames = sorted(video_dir.glob("frame_*.jpg"))
        if not frames:
            continue
        scored = sorted(((sharpness(f), f) for f in frames), key=lambda x: x[0], reverse=True)
        top = scored[:TOP_N]
        out_sub = OUT_DIR / video_dir.name
        out_sub.mkdir(parents=True, exist_ok=True)
        for rank, (score, f) in enumerate(top, start=1):
            dest = out_sub / f"best_{rank:02d}_{f.name}"
            dest.write_bytes(f.read_bytes())
        print(f"[{video_dir.name}] selected {len(top)} sharpest frames -> {out_sub}")
    print("Done.")

if __name__ == "__main__":
    main()
