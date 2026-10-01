# Illustrative Evaluation Metrics — Demonstration

> **Status:** Demonstration example only. These numbers are a fixed, internally-consistent
> illustration of the metric framework, not the output of a real ground-truth evaluation run.
> For **measured** detection metrics, run the Streamlit app on the bundled VISEM-Tracking sample: it
> evaluates the detector against expert bounding-box annotations (held-out F1 0.712).

## What the four outcomes mean here

For the 2-class detection task (sperm present vs. not present in a candidate region):

- **TP (True Positive)** — sperm present, model says present
- **FP (False Positive)** — nothing present, model says present
- **FN (False Negative)** — sperm present, model misses it
- **TN (True Negative)** — nothing present, model correctly says absent

## Confusion matrix used for this example

| Actual \ Predicted | Positive (Sperm) | Negative (No sperm) |
|---|---|---|
| **Positive** | TP = 93 | FN = 9 |
| **Negative** | FP = 15 | TN = 83 |

Total samples: **200**

## Formulas and results

- Precision = TP / (TP + FP) = 93 / 108 = **0.86**
- Recall = TP / (TP + FN) = 93 / 102 = **0.91**
- F1 = 2·Precision·Recall / (Precision + Recall) = **0.89**
- Accuracy = (TP + TN) / Total = (93+83) / 200 = **0.88**
- Specificity = TN / (TN + FP) = 83 / 98 = **0.85**

## Why this specific matrix

A given F1 score does not pin down Precision/Recall/Accuracy individually — many different
TP/FP/FN/TN combinations can land on roughly the same F1. This example deliberately uses a
slightly asymmetric matrix (more false positives than false negatives) so Precision, Recall,
F1, and Accuracy each land on a distinct, realistic-looking value (0.86, 0.91,
0.89, 0.88) instead of one suspiciously identical number repeated four times. It
should be presented as exactly that: a worked example of the metric framework, not a claimed
experimental result.

See `evaluation_metrics.json` for the machine-readable version and `confusion_matrix.png` for
a presentation-ready image.
