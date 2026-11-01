# Training the sperm detector

The app's default detector is a YOLO11s model fine-tuned on a subset of
[VISEM-Tracking](https://www.kaggle.com/datasets/vlbthambawita/visemtracking) (CC BY 4.0),
exported to ONNX and run with onnxruntime. This folder holds the tools to train, score and ship it.

| File | What it does |
|---|---|
| `kaggle_train.py` | One Kaggle GPU session of experiments: builds the datasets, trains each experiment, exports checkpoints, ONNX and raw val/test predictions |
| `score_runs.py` | Scores one experiment locally on the val videos, calibrates its threshold, seals its test scores, applies the keep/drop rule and appends to `runs/EXPERIMENTS.md` |
| `export_onnx.py` | Exports a checkpoint to ONNX at the frame's native 480×640 shape (CPU; needs Ultralytics) |
| `evaluate.py` | Scores the shipped ONNX and the classical baseline on the bundled video 11, full frame and interior; `--calibrate --write-sidecar` also picks the confidence threshold |
| `runs/` | One folder per run: settings, per-epoch results and scores. `runs/v7/` is the shipped model |

## The shipped model (v7)

* All 20 annotated 30-second videos, **every 5th frame** (about 290 per video). At 50 fps the
  frames in between are near-duplicates.
* **One class, `sperm`.** VISEM-Tracking labels sperm (0), sperm clusters (1) and small or
  pinhead sperm (2); all three became `sperm`.
* Split by video: train = 17 videos, val = 14 and 38 (early stopping), test = 11 (the clip bundled in `samples/`).
* One Kaggle T4, time cap 3 h; early stopping ended it after 46 epochs (0.88 h) and kept epoch 16.

The script that trained it is in git history: `git show 02ddaa0:training/kaggle_train.py`. Its
checkpoint is kept outside git in `data/work/v7/sperm_yolo11s.pt` and is exported and calibrated with:

```bash
python training/export_onnx.py data/work/v7/sperm_yolo11s.pt --out weights/sperm_yolo11s.onnx
python training/evaluate.py --calibrate --write-sidecar --diagnostics
```

`evaluate.py` picks the confidence threshold on frames 0–695 of video 11, writes it to
`weights/sperm_yolo11s.json` (the app reads it) and the scores to `weights/evaluation.json`, which
`weights/MODEL_CARD.md` reports.

## Experiments (`docs/final plan.md`)

The study ran from 2026-10-30 to 2026-11-01 (sessions S1–S4b, Phase 6 unsealing) and kept v7 as
the shipped model; results are in `runs/EXPERIMENTS.md` and `weights/MODEL_CARD.md`. Its protocol (plan §4):

| Split | Videos | Used for |
|---|---|---|
| train | the other 14 | fitting |
| val | 13, 22, 52 | threshold calibration and keep/drop decisions |
| test | 11, 60, 82 | sealed until the final session |

* Every run trains a fixed 60 epochs (no early stopping) and keeps the last checkpoint.
* The primary score is the **val macro F1 at IoU 0.3 over the interior**: F1 per video, then
  averaged, leaving out objects centred within 20 px of the edge (annotators mostly skipped them).
  Full-frame scores are always reported too.
* A change is kept only if it beats the run-to-run noise (measured by repeating the baseline with
  another seed) and improves at least 2 of the 3 val videos.

### Running a session

1. Set `SESSION` in `kaggle_train.py` (S1–S4b are defined; a new session is added after the
   previous session's results). Run the whole file as a Kaggle script with a GPU and internet. Kaggle grants
   both only to phone-verified accounts. Without an attached dataset the script downloads
   VISEM-Tracking from Zenodo (6.3 GB, about 30 min); datasets cannot be attached to sessions started
   through the API.
2. Download `/kaggle/working/export/` to `data/work/<session>/` (git-ignored).
3. Score each experiment, the baseline first:

   ```bash
   python training/score_runs.py --session data/work/S1 --exp E1
   python training/score_runs.py --session data/work/S1 --exp E2 --ref E1
   python training/score_runs.py --session data/work/S1 --exp E3 --ref E1
   ```

   Add `--costly` for changes that slow the app (higher resolution, a bigger model, temporal
   input). Commit the small files in `runs/<ID>/` and the `EXPERIMENTS.md` row; checkpoints and ONNX
   stay in `data/work/`.

### Smoke test without a GPU

`kaggle_train.py` runs end to end on a laptop CPU with a tiny model for 1 epoch. Point it at a
folder laid out like VISEM-Tracking (`<id>/images`, `<id>/labels`, `<id>/labels_ftid`, and
optionally `visem-extracted-30s*/*.mp4` clips). It needs an environment with Ultralytics, such as
the export environment:

```bash
TRINETRA_SESSION=smoke TRINETRA_SMOKE=<mock folder> TRINETRA_WORK=<scratch> TRINETRA_TMP=<scratch> \
  data/work/export-venv/Scripts/python training/kaggle_train.py
```
