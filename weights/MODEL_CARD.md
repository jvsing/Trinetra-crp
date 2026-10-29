# Model card: `sperm_yolo11s.onnx`

A one-class sperm detector. It is the app's default detector (`OnnxSpermDetector` in
`src/trinetra/pipeline/detection.py`). Research prototype only, **not clinically validated**.

## Model

| | |
|---|---|
| Architecture | YOLO11s (Ultralytics 8.4.191), fine-tuned from COCO-pretrained `yolo11s.pt` |
| Input | 640 × 640 RGB, letterboxed (grey 114), scaled to 0–1 |
| Output | `(1, 5, 8400)`: box centre, width and height, and one class score; decoded and NMS'd in the app |
| Format | ONNX opset 12, simplified with onnxslim; 36 MB; run on CPU with onnxruntime |
| App settings | confidence ≥ 0.25, NMS IoU 0.5 |
| Class | `sperm` |

## Training data

[VISEM-Tracking](https://zenodo.org/records/7293726) (Thambawita et al., 2023, CC BY 4.0), a subset:

* All 20 annotated 30-second videos, **every 5th frame** (about 10 fps).
* VISEM-Tracking's three classes (sperm, sperm cluster, small or pinhead sperm) merged into one.
* Split by video, so no video appears in two splits:

| Split | Videos | Images | Boxes |
|---|---|---|---|
| train | 17 videos (all except 11, 14 and 38) | 4,992 | 115,472 |
| val | 14, 38 | 588 | 4,517 |
| test | 11 (the clip bundled in `samples/`) | 294 | 11,318 |

Per-video and per-class counts: `training/runs/v7/data_summary.json`.

## Training

One Kaggle run on a Tesla T4 (`training/kaggle_train.py`, settings in `training/runs/v7/args.yaml`):
batch 32, image size 640, vertical and horizontal flips, no hue jitter, mosaic, at most 3 h.
Early stopping (patience 30) ended it after **46 epochs in 0.88 h**. The kept checkpoint is from
**epoch 16**, the best on the validation videos. Per-epoch curves: `training/runs/v7/results.csv`.

## Results

### Ultralytics validator (IoU 0.5 for mAP50)

From `training/runs/v7/metrics.json`:

| Split | mAP50 | mAP50-95 | Precision | Recall |
|---|---|---|---|---|
| val (videos 14, 38) | 0.870 | 0.399 | 0.891 | 0.862 |
| test (video 11) | 0.635 | 0.180 | 0.732 | 0.776 |

### The app's own metric, against the classical baseline

From `weights/evaluation.json` (`python training/evaluate.py`). Bundled video 11, decoded from the
MP4 exactly as the app does. Matching is one-to-one with IoU ≥ 0.3, at confidence 0.25.

| Frames (every 5th) | Detector | Precision | Recall | F1 | Mean IoU | AP | Count MAE | CPU ms/frame |
|---|---|---|---|---|---|---|---|---|
| 700–1399 (held out) | **trained YOLO11s** | **0.744** | **0.861** | **0.798** | 0.660 | **0.752** | 5.86 | 162 |
| 700–1399 (held out) | classical baseline | 0.679 | 0.749 | 0.712 | 0.643 | 0.636 | 3.99 | 3.7 |
| 0–699 | trained YOLO11s | 0.838 | 0.934 | 0.883 | 0.674 | 0.847 | 4.60 | 151 |
| 0–699 | classical baseline | 0.681 | 0.825 | 0.746 | 0.674 | 0.660 | 8.49 | 3.6 |

Video 11 was never used in training, so both frame ranges are unseen by the trained model. The
classical baseline's parameters were tuned on frames 0–699, so the **700–1399 rows are the fair
comparison**. Timing is from one laptop CPU (AMD, onnxruntime 1.31.1).

## Limitations

* **Tested on one video.** Video 11 comes from one participant. The val score (0.870 mAP50)
  and the test score (0.635) differ a lot, so accuracy varies from video to video.
* **Box fit is loose.** mAP50-95 is low (0.180 on test), so boxes find sperm but don't fit them
  tightly. The app measures head shape on a top-hat mask inside each box, not from the box itself.
* **It over-counts.** On held-out frames it predicts about 6 more sperm per frame than the
  annotations list (42.9 vs 37.0). On those frames its per-frame count error (5.86) is higher than
  the baseline's (3.99) even though its detection F1 is better; on frames 0–699 it is lower (4.60 vs 8.49).
* **Merged classes.** Clusters and pinhead sperm are labelled `sperm` too, so a cluster is one
  detection, not a count of the sperm in it.
* **Slower.** It is about 40 times slower than the classical detector on CPU, which is still fine
  for the app's sampled frames.
* Only phase-contrast VISEM-style footage was seen in training. Other microscopes, stains or
  magnifications are untested.

## Reproduce

See `training/README.md`.
