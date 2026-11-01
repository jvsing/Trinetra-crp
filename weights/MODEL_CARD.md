# Model card: `sperm_yolo11s.onnx`

A one-class sperm detector. It is the app's default detector (`OnnxSpermDetector` in
`src/trinetra/pipeline/detection.py`). Research prototype only, **not clinically validated**.

## Model

| | |
|---|---|
| Architecture | YOLO11s (Ultralytics 8.4.191), fine-tuned from COCO-pretrained `yolo11s.pt` |
| Input | 480 × 640 (height × width) RGB, the VISEM frame size, scaled to 0–1. Other sizes are letterboxed with grey 114 padding, all of it above the frame |
| Output | `(1, 5, 6300)`: box centre, width and height, and one class score; decoded and NMS'd in the app |
| Format | ONNX opset 12, simplified with onnxslim; 36 MB; run on CPU with onnxruntime. Exported from the v7 checkpoint with `training/export_onnx.py` |
| App settings | `sperm_yolo11s.json` next to the weights: confidence ≥ 0.425, NMS IoU 0.5 |
| Class | `sperm` |
| Checksums (SHA-256) | ONNX `03da24dd…f30df0`; source checkpoint `sperm_yolo11s.pt` (kept outside git in `data/work/v7/`) `a4cf276c…04c7a0` |

**Inference fix, 2026-10-29 (same weights).** The first release fed frames through a square 640 × 640
input with the frame centred, and the model then missed most sperm near the bottom edge (recall
0.33 within 20 px of it). Exporting at the native 480 × 640 shape and calibrating the confidence
threshold improved every score below without retraining. The weights are unchanged.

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

From `weights/evaluation.json` (`python training/evaluate.py --calibrate`). Bundled video 11,
decoded from the MP4 exactly as the app does. Matching is one-to-one with IoU ≥ 0.3. The trained
model runs at confidence 0.425, chosen on frames 0–695 (highest F1; ties within 0.003 go to the
lower count error) and then applied unchanged to frames 700–1399. Its AP uses every prediction at
confidence ≥ 0.05, so it does not depend on the threshold.

**Full frame** (the metric used before):

| Frames (every 5th) | Detector | Precision | Recall | F1 | AP | Count MAE | CPU ms/frame |
|---|---|---|---|---|---|---|---|
| 700–1399 (held out) | **trained YOLO11s** | **0.808** | **0.886** | **0.845** | **0.809** | **3.64** | 88 |
| 700–1399 (held out) | classical baseline | 0.679 | 0.749 | 0.712 | 0.636 | 3.99 | 2.3 |
| 0–695 | trained YOLO11s | 0.849 | 0.928 | 0.887 | 0.842 | 3.78 | — |
| 0–695 | classical baseline | 0.681 | 0.825 | 0.746 | 0.660 | 8.49 | — |

**Interior** (objects centred within 20 px of the edge left out of the score; the annotators mostly
skipped half-visible objects there, so neither a miss nor an extra detection can be judged):

| Frames (every 5th) | Detector | Precision | Recall | F1 | AP | Count MAE |
|---|---|---|---|---|---|---|
| 700–1399 (held out) | **trained YOLO11s** | **0.886** | **0.884** | **0.885** | **0.864** | **1.04** |
| 700–1399 (held out) | classical baseline | 0.701 | 0.730 | 0.715 | 0.641 | 2.95 |

The interior score is a stricter choice of what to score, not a better model; both are reported.

Video 11 was never used in training. Frames 0–695 tuned both the classical baseline's parameters
and the trained model's confidence threshold, so the **700–1399 rows are the fair comparison**.
Timing is from one run on a laptop CPU (AMD, onnxruntime 1.31.1) and varies between runs.

For reference, the first release on the same held-out frames (square input, confidence 0.25):
precision 0.744, recall 0.861, F1 0.798, count MAE 5.86.

## Improvement study (2026-10-30 to 2026-11-01): this model was kept

Eight experiments tried to beat this model's recipe (`training/runs/EXPERIMENTS.md`, plan in
`docs/final plan.md`). They used a stricter protocol than v7: a new split by video (train 14
videos, val 13, 22 and 52, test 11, 60 and 82), a fixed 60-epoch schedule with the last checkpoint
kept, thresholds chosen on val, and test scores sealed until every decision was made. The baseline
E1 is the v7 recipe on that split. The other runs changed one factor each: a second seed, three
classes, wider augmentation, YOLO11n, 1024 px, temporal input (frames t−5, t, t+5), and
pseudo-labels from 457 unlabelled clips (two filter settings).

No change beat E1 on val by the required margin (+0.01, at least 2 of 3 videos better), so E1 is the
protocol's final recipe. Unsealed test scores, macro interior F1 over videos 11, 60 and 82:

| Run | Change | Val | Test | Test per video (11 / 60 / 82) |
|---|---|---|---|---|
| E1 | baseline (final by the val rule) | 0.906 | **0.864** | 0.863 / 0.863 / 0.867 |
| E2 | E1, seed 1 | 0.910 | 0.870 | 0.885 / 0.844 / 0.880 |
| E11 | + pseudo-labels (2,425 images) | 0.911 | 0.893 | 0.896 / 0.891 / 0.894 |
| E11b | + pseudo-labels, looser filter (4,176 images) | 0.904 | 0.882 | 0.901 / 0.864 / 0.882 |

E11 failed the val gate (+0.005) but tests 0.029 above E1, about five times the seed difference
between E1 and E2, with all three videos better. Val with three videos was too noisy to see this.
E11 was rejected before the test scores were read, so its test score is reported, not used to pick
a model; choosing it now would make the number optimistic.

On this card's benchmark (held-out frames 700–1399 of video 11, interior F1), the shipped v7 scores
0.885, E11 0.872 and E1 0.848 (`training/runs/E1/eval_video11.json`, `E11/eval_video11.json`). v7
trained on 17 videos rather than 14 and its threshold was tuned on the first half of video 11, so this
is not a fair comparison of recipes, but swapping the model would not improve the app. **v7 stays the
shipped model.**

## Limitations

* **Tested on one video.** Video 11 comes from one participant. The val score (0.870 mAP50)
  and the test score (0.635) differ a lot, so accuracy varies from video to video.
* **Box fit is loose.** mAP50-95 is low (0.180 on test), so boxes find sperm but don't fit them
  tightly. The app measures head shape on a top-hat mask inside each box, not from the box itself.
* **It over-counts at the edges.** Over the full frame it predicts 40.7 sperm per held-out frame
  against 37.0 annotated, mostly half-visible objects at the border that the annotators skipped.
  Over the interior the two agree (31.5 vs 31.6 per frame).
* **The confidence threshold was tuned on the test video** (frames 0–695 of video 11, not the
  scored frames). A threshold chosen on separate validation videos is planned
  (`docs/final plan.md` §4).
* **Static round cells** produce false detections that no threshold removes; sperm clusters are
  never detected as such (the error analysis found cluster recall 0 for the first release).
* **Merged classes.** Clusters and pinhead sperm are labelled `sperm` too, so a cluster is one
  detection, not a count of the sperm in it.
* **Slower.** It is about 40 times slower than the classical detector on CPU (88 vs 2.3 ms per
  frame in the run above), which is still fine for the app's sampled frames.
* Only phase-contrast VISEM-style footage was seen in training. Other microscopes, stains or
  magnifications are untested.

## Reproduce

See `training/README.md`.
