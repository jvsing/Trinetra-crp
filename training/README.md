# Training the sperm detector

The app's default detector is a YOLO11s model fine-tuned on a subset of
[VISEM-Tracking](https://www.kaggle.com/datasets/vlbthambawita/visemtracking) (CC BY 4.0),
exported to ONNX and run with onnxruntime. This folder holds everything needed to reproduce it.

| File | What it does |
|---|---|
| `kaggle_train.py` | The whole training run on a Kaggle GPU: builds the dataset subset, trains, scores, exports ONNX |
| `evaluate.py` | Scores the trained model and the classical baseline on the bundled video 11 with the pipeline's own metric |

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

1. On Kaggle, create a notebook, attach the dataset `vlbthambawita/visemtracking`, turn on a GPU
   (T4) and internet, paste `kaggle_train.py` and run it. Training is capped at 3 hours, so the
   run finishes in under 4.
2. Download `/kaggle/working/export/` and copy `sperm_yolo11s.onnx` into `weights/`.
3. Score it locally:

   ```bash
   python training/evaluate.py
   ```

   This writes `weights/evaluation.json`. The model card at `weights/MODEL_CARD.md` reports
   these numbers.
