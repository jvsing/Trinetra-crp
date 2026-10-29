"""One-off script: unzip each VISEM .avi.zip in data/raw/, sample
frames at ~2 FPS (capped at 400 frames/video), and save them as JPEGs under
data/raw/frames/<video_name>/frame_00001.jpg ... Cleans up the temp-extracted .avi
afterward to avoid duplicating ~1GB of video on disk.
"""
import cv2
import zipfile
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).parent.parent
RAW_DIR = ROOT / "data" / "raw"
DATASET_DIR = RAW_DIR / "frames"
TMP_DIR = ROOT / "data" / "work" / "extract_tmp"
SAMPLE_FPS = 2.0
MAX_FRAMES_PER_VIDEO = 400

def process_zip(zip_path: Path):
    stem = zip_path.name[:-4]  # strip ".zip", keep ".avi"
    video_name = Path(stem).stem  # strip ".avi"
    out_dir = DATASET_DIR / video_name
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"[{video_name}] extracting archive...")
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        members = zf.namelist()
        avi_member = next((m for m in members if m.lower().endswith(".avi")), members[0])
        zf.extract(avi_member, TMP_DIR)
    avi_path = TMP_DIR / avi_member

    cap = cv2.VideoCapture(str(avi_path))
    if not cap.isOpened():
        print(f"[{video_name}] ERROR: could not open extracted video, skipping.")
        avi_path.unlink(missing_ok=True)
        return

    src_fps = cap.get(cv2.CAP_PROP_FPS) or 50.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    step = max(int(round(src_fps / SAMPLE_FPS)), 1)
    print(f"[{video_name}] {width}x{height} @ {src_fps:.1f}fps, {total_frames} frames total, "
          f"sampling every {step} frames (~{SAMPLE_FPS}fps)")

    saved = 0
    frame_idx = 0
    while saved < MAX_FRAMES_PER_VIDEO:
        ok, frame = cap.read()
        if not ok:
            break
        if frame_idx % step == 0:
            saved += 1
            out_path = out_dir / f"frame_{saved:05d}.jpg"
            cv2.imwrite(str(out_path), frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        frame_idx += 1
    cap.release()
    print(f"[{video_name}] saved {saved} frames -> {out_dir}")

    avi_path.unlink(missing_ok=True)


def main():
    DATASET_DIR.mkdir(parents=True, exist_ok=True)
    zips = sorted(RAW_DIR.glob("*.avi.zip"))
    if not zips:
        print(f"No .avi.zip files found in {RAW_DIR}.")
        return
    for z in zips:
        process_zip(z)
    shutil.rmtree(TMP_DIR, ignore_errors=True)
    print("Done.")


if __name__ == "__main__":
    sys.exit(main())
