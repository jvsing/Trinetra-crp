# Training the sperm detector

The app's default detector is a YOLO11s model fine-tuned on a subset of
[VISEM-Tracking](https://www.kaggle.com/datasets/vlbthambawita/visemtracking) (CC BY 4.0),
exported to ONNX and run with onnxruntime. This folder holds everything needed to reproduce it.

| File | What it does |
|---|---|
| `kaggle_train.py` | The whole training run on a Kaggle GPU: builds the dataset subset, trains, scores, exports ONNX |
| `export_onnx.py` | Exports a checkpoint to ONNX at the frame's native 480×640 shape (CPU; needs Ultralytics) |
| `evaluate.py` | Scores the trained model and the classical baseline on the bundled video 11 with the pipeline's own metric, full frame and interior; `--calibrate --write-sidecar` also picks the confidence threshold |
| `runs/v7/` | Record of the run that produced `weights/sperm_yolo11s.onnx`: settings, per-epoch results, data summary, validator metrics |

## The data subset

* All 20 annotated 30-second videos, **every 5th frame** (about 290 per video). At 50 fps the
  frames in between are near-duplicates.
* **One class, `sperm`.** VISEM-Tracking labels sperm (0), sperm clusters (1) and small or
  pinhead sperm (2); all three become `sperm`. The original class counts are kept in
  `data_summary.json`.
* **Split by video**, so no video appears in two splits:

| Split | Videos | Purpose |
|---|---|---|
| train | the other 17 | fitting |
| val | 14, 38 | early stopping and checkpoint choice |
| test | 11 | final score; it is also the clip bundled in `samples/`, so the classical detector is scored on the same frames |

## Reproduce

1. On Kaggle, create a notebook, turn on a GPU (T4) and internet, paste `kaggle_train.py` and run
   it. Kaggle grants a GPU and internet only to phone-verified accounts. If VISEM-Tracking is attached as an input
   it is used. Otherwise the script downloads the official zip from Zenodo (6.3 GB, about 30 min)
   and keeps only the frames it needs. Training is capped at 3 hours, so the run finishes in under 4.
   The recorded run stopped early after 46 epochs (0.88 h), keeping epoch 16. Note that
   `train_seconds` in its `metrics.json` includes the download.
2. Download `/kaggle/working/export/` and keep `sperm_yolo11s.pt` in `data/work/` (git-ignored).
   Export it at the native frame shape, in any environment with Ultralytics (the app's does not need it):

   ```bash
   python training/export_onnx.py data/work/v7/sperm_yolo11s.pt --out weights/sperm_yolo11s.onnx
   ```

   The ONNX exported by the training script is 640×640; with it the app has to pad every frame.
3. Calibrate and score it locally:

   ```bash
   python training/evaluate.py --calibrate --write-sidecar --diagnostics
   ```

   This picks the confidence threshold on frames 0–695 of video 11, writes it to
   `weights/sperm_yolo11s.json` (the app reads it), and writes `weights/evaluation.json`. The model
   card at `weights/MODEL_CARD.md` reports these numbers.
