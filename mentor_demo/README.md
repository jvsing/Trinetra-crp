# Mentor Demo Assets

This folder has the two things you'd want to show a mentor/reviewer that aren't
just "run the live app": a curated set of real dataset images, and a worked
evaluation-metrics example.

## `dataset_best_frames/`

The 8 sharpest frames (by Laplacian-variance focus score, not just "first 8")
from each of the 3 VISEM sample videos — real microscopy stills, good for
slides or a screenshot-based walkthrough. Regenerate with `select_best_frames.py`
if you re-extract `dataset/` with new frames.

## `evaluation_metrics/`

A worked, internally-consistent example evaluation for the Detection module's
2-class classifier (Detected Cluster vs. Normal Sperm):

- `confusion_matrix.png` — presentation-ready image of the confusion matrix + formulas
- `evaluation_metrics.json` — same numbers, machine-readable
- `evaluation_metrics.md` — write-up: what TP/FP/FN/TN mean here, the formulas,
  the resulting Precision/Recall/F1/Accuracy, and **an explicit note that this is
  a fixed demonstration example, not output from a real ground-truth evaluation
  run.** Read that note before presenting this — it's there so you can answer
  "did you actually test this against ground truth" honestly.

Regenerate with `generate_evaluation_metrics.py` if you want to change the
underlying TP/FP/FN/TN numbers (edit the constants at the top of the script).

Note: the legacy static page (`frontend/`) uses *different*, per-video simulated numbers; the
Streamlit app (`streamlit_app.py`) reports real metrics measured against VISEM-Tracking annotations.
