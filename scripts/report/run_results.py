"""Run the pipeline and the detector evaluation on the bundled sample and save everything the report needs.

Outputs (default _work/report/): result.json, extra.json, pipe_XX.png (pipeline figures),
step_*.png (detector steps on held-out frame 750), report.pdf / report.csv.

Usage: python scripts/report/run_results.py [out_dir]
"""

import json
import sys
import time
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "_work" / "report"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / "backend"))

from app.services.detection import ClassicalCVDetector, DetectorParams  # noqa: E402
from app.services.llm import ReportInterpreter  # noqa: E402
from app.services.metrics import evaluate_detections  # noqa: E402
from app.services.pipeline import AnalysisConfig, GroundTruth, run_analysis  # noqa: E402
from app.services.preprocessing import clahe, gaussian_blur, to_gray  # noqa: E402

VIDEO = ROOT / "samples" / "visem_tracking_11_first30s.mp4"
GT_PATH = ROOT / "samples" / "visem_tracking_11_gt.json"
STEP_FRAME = 750  # in the held-out part of the clip
TUNE, HOLD = set(range(0, 700, 5)), set(range(700, 1400, 5))


def full_run() -> None:
    gt = GroundTruth.load(GT_PATH, max_frame=1400)
    # No key on purpose: the report documents the labelled template fallback.
    interpreter = ReportInterpreter("", "openai/gpt-oss-20b", "https://api.groq.com/openai/v1/chat/completions")
    t0 = time.time()
    out = run_analysis(VIDEO, config=AnalysisConfig(), ground_truth=gt, interpreter=interpreter)
    res = out.result
    res["_total_time_s"] = round(time.time() - t0, 2)
    res["_figure_names"] = []
    for i, (name, png) in enumerate(out.figures.items()):
        (OUT / f"pipe_{i:02d}.png").write_bytes(png)
        res["_figure_names"].append([f"pipe_{i:02d}.png", name])
    (OUT / "report.pdf").write_bytes(out.report_pdf)
    (OUT / "report.csv").write_text(out.report_csv, encoding="utf-8")
    slim = {k: v for k, v in res.items() if k != "report"}
    slim["frames"] = {k: v for k, v in res["frames"].items() if k != "source_indices"}
    slim["detection"] = {k: v for k, v in res["detection"].items() if k != "per_frame"}
    slim["detection_per_frame"] = res["detection"]["per_frame"]
    (OUT / "result.json").write_text(json.dumps(slim, indent=1, default=str), encoding="utf-8")
    print(f"pipeline: {res['status']} in {res['_total_time_s']} s")


def detector_steps() -> None:
    cap = cv2.VideoCapture(str(VIDEO))
    cap.set(cv2.CAP_PROP_POS_FRAMES, STEP_FRAME)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise SystemExit(f"could not read frame {STEP_FRAME}")
    p = DetectorParams()
    det = ClassicalCVDetector(p)
    gray = to_gray(frame)
    resp = det.response(frame)
    _, mask = cv2.threshold(resp, p.threshold, 255, cv2.THRESH_BINARY)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (p.open_kernel,) * 2))
    cv2.imwrite(str(OUT / "step_raw.png"), gray)
    cv2.imwrite(str(OUT / "step_clahe.png"), clahe(gray))
    cv2.imwrite(str(OUT / "step_blur.png"), gaussian_blur(gray, 3))
    cv2.imwrite(str(OUT / "step_tophat.png"), cv2.normalize(resp, None, 0, 255, cv2.NORM_MINMAX))
    cv2.imwrite(str(OUT / "step_mask.png"), mask)
    vis = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    gt_frames = json.loads(GT_PATH.read_text())["frames"]
    for b in gt_frames[str(STEP_FRAME)]:
        x, y, w, h = map(int, b[:4])
        cv2.rectangle(vis, (x, y), (x + w, y + h), (255, 120, 0), 1)
    for d in det.detect(frame, 0):
        cv2.rectangle(vis, (d.x, d.y), (d.x + d.w, d.y + d.h), (0, 230, 255), 1)
    cv2.imwrite(str(OUT / "step_boxes.png"), vis)


def load_frames(indices: set[int]) -> dict:
    cap = cv2.VideoCapture(str(VIDEO))
    got, i = {}, 0
    while i <= max(indices):
        ok, f = cap.read()
        if not ok:
            break
        if i in indices:
            got[i] = f
        i += 1
    cap.release()
    return got


def evaluation() -> None:
    frames = load_frames(TUNE | HOLD)
    gtf = json.loads(GT_PATH.read_text())["frames"]

    def score(params: DetectorParams, idx: set[int], iou: float = 0.3) -> dict:
        d = ClassicalCVDetector(params)
        preds = {i: [(x.bbox, x.score) for x in d.detect(frames[i], i)] for i in idx}
        gts = {i: [b[:4] for b in gtf[str(i)]] for i in idx}
        return evaluate_detections(preds, gts, iou_threshold=iou)

    prf = ("precision", "recall", "f1")
    hold = score(DetectorParams(), HOLD)
    extra = {
        "tuning": score(DetectorParams(), TUNE),
        "heldout": dict(hold),
        "iou_sweep": {str(t): {k: score(DetectorParams(), HOLD, t)[k] for k in prf} for t in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7)},
        "threshold_sweep": {str(t): {k: v for k, v in score(DetectorParams(threshold=t), HOLD).items() if k in prf}
                            for t in (45, 60, 75, 90, 105)},
        "kernel_sweep": {str(k): {kk: v for kk, v in score(DetectorParams(tophat_kernel=k), HOLD).items() if kk in prf}
                         for k in (7, 9, 11, 13)},
        "heldout_pr_curve": hold["pr_curve"],
    }
    for key in ("tuning", "heldout"):
        extra[key].pop("pr_curve", None)
    d = ClassicalCVDetector(DetectorParams())
    extra["heldout_counts"] = [[i, len(d.detect(frames[i], i)), len(gtf[str(i)])] for i in sorted(HOLD)]
    (OUT / "extra.json").write_text(json.dumps(extra, indent=1), encoding="utf-8")
    print(f"held-out F1={hold['f1']:.3f} P={hold['precision']:.3f} R={hold['recall']:.3f}")


if __name__ == "__main__":
    full_run()
    detector_steps()
    evaluation()
    print(f"written to {OUT}")
