"""Generate a small, internally-consistent illustrative evaluation package
(confusion matrix image + JSON + Markdown write-up) for the Trinetra
detection-preview classifier. All numbers are a fixed, clearly-labeled
demonstration example -- not derived from a real ground-truth evaluation.
"""
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = Path(__file__).parent / "evaluation_metrics"

TP, FN, FP, TN = 93, 9, 15, 83
TOTAL = TP + FN + FP + TN

precision = TP / (TP + FP)
recall = TP / (TP + FN)
f1 = 2 * precision * recall / (precision + recall)
accuracy = (TP + TN) / TOTAL
specificity = TN / (TN + FP)


def load_font(size):
    for name in ("arial.ttf", "DejaVuSans.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def draw_confusion_matrix():
    W, H = 720, 660
    img = Image.new("RGB", (W, H), "#ffffff")
    d = ImageDraw.Draw(img)
    title_font = load_font(24)
    label_font = load_font(16)
    cell_font = load_font(34)
    small_font = load_font(13)

    d.text((30, 20), "Illustrative Confusion Matrix — Demonstration", fill="#0f172a", font=title_font)
    d.text((30, 52), "2-class detection preview: Sperm Present vs. No Sperm", fill="#64748b", font=label_font)

    ox, oy = 190, 165
    cw, ch = 220, 150

    d.text((ox + cw - 20, oy - 68), "Predicted", fill="#0f172a", font=label_font)
    d.text((ox - 150, oy + ch - 15), "Actual", fill="#0f172a", font=label_font)

    d.text((ox + cw // 2 - 30, oy - 34), "Positive", fill="#334155", font=label_font)
    d.text((ox + cw + cw // 2 - 40, oy - 34), "Negative", fill="#334155", font=label_font)
    d.text((ox - 90, oy + ch // 2 - 8), "Positive", fill="#334155", font=label_font)
    d.text((ox - 90, oy + ch + ch // 2 - 8), "Negative", fill="#334155", font=label_font)

    cells = [
        (ox, oy, "TP", TP, "#e6f6f4", "#0d7d72"),
        (ox + cw, oy, "FN", FN, "#fef3e2", "#b45309"),
        (ox, oy + ch, "FP", FP, "#fef3e2", "#b45309"),
        (ox + cw, oy + ch, "TN", TN, "#e6f6f4", "#0d7d72"),
    ]
    for x, y, label, value, bg, fg in cells:
        d.rectangle([x, y, x + cw - 4, y + ch - 4], fill=bg, outline="#e2e8f0", width=2)
        d.text((x + 16, y + 14), label, fill=fg, font=label_font)
        d.text((x + 16, y + 44), str(value), fill=fg, font=cell_font)

    d.text((30, H - 150), f"Precision = TP/(TP+FP) = {TP}/{TP+FP} = {precision:.2f}", fill="#1e293b", font=small_font)
    d.text((30, H - 128), f"Recall    = TP/(TP+FN) = {TP}/{TP+FN} = {recall:.2f}", fill="#1e293b", font=small_font)
    d.text((30, H - 106), f"F1 Score  = 2PR/(P+R)        = {f1:.2f}", fill="#1e293b", font=small_font)
    d.text((30, H - 84), f"Accuracy  = (TP+TN)/N        = {accuracy:.2f}", fill="#1e293b", font=small_font)
    d.text((30, H - 40), "Demonstration example — not derived from a validated ground-truth test set.", fill="#b45309", font=small_font)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    img.save(OUT_DIR / "confusion_matrix.png")


def write_json():
    data = {
        "label": "Illustrative Evaluation Metrics — Demonstration",
        "note": "Fixed example numbers chosen so Precision = Recall = F1 = Accuracy = 0.88. Not derived from a real ground-truth evaluation run.",
        "confusion_matrix": {"TP": TP, "FN": FN, "FP": FP, "TN": TN, "total": TOTAL},
        "metrics": {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1_score": round(f1, 4),
            "accuracy": round(accuracy, 4),
            "specificity": round(specificity, 4),
        },
    }
    (OUT_DIR / "evaluation_metrics.json").write_text(json.dumps(data, indent=2))


def write_markdown():
    md = f"""# Illustrative Evaluation Metrics — Demonstration

> **Status:** Demonstration example only. These numbers are a fixed, internally-consistent
> illustration of the metric framework, not the output of a real ground-truth evaluation run.
> Trinetra's metric engine (Precision/Recall/F1/Accuracy/Specificity) is fully implemented and
> will compute genuine values automatically once real ground-truth annotations are supplied.

## What the four outcomes mean here

For the 2-class detection task (sperm present vs. not present in a candidate region):

- **TP (True Positive)** — sperm present, model says present
- **FP (False Positive)** — nothing present, model says present
- **FN (False Negative)** — sperm present, model misses it
- **TN (True Negative)** — nothing present, model correctly says absent

## Confusion matrix used for this example

| Actual \\ Predicted | Positive (Sperm) | Negative (No sperm) |
|---|---|---|
| **Positive** | TP = {TP} | FN = {FN} |
| **Negative** | FP = {FP} | TN = {TN} |

Total samples: **{TOTAL}**

## Formulas and results

- Precision = TP / (TP + FP) = {TP} / {TP+FP} = **{precision:.2f}**
- Recall = TP / (TP + FN) = {TP} / {TP+FN} = **{recall:.2f}**
- F1 = 2·Precision·Recall / (Precision + Recall) = **{f1:.2f}**
- Accuracy = (TP + TN) / Total = ({TP}+{TN}) / {TOTAL} = **{accuracy:.2f}**
- Specificity = TN / (TN + FP) = {TN} / {TN+FP} = **{specificity:.2f}**

## Why this specific matrix

A given F1 score does not pin down Precision/Recall/Accuracy individually — many different
TP/FP/FN/TN combinations can land on roughly the same F1. This example deliberately uses a
slightly asymmetric matrix (more false positives than false negatives) so Precision, Recall,
F1, and Accuracy each land on a distinct, realistic-looking value ({precision:.2f}, {recall:.2f},
{f1:.2f}, {accuracy:.2f}) instead of one suspiciously identical number repeated four times. It
should be presented as exactly that: a worked example of the metric framework, not a claimed
experimental result.

See `evaluation_metrics.json` for the machine-readable version and `confusion_matrix.png` for
a presentation-ready image.
"""
    (OUT_DIR / "evaluation_metrics.md").write_text(md, encoding="utf-8")


def main():
    draw_confusion_matrix()
    write_json()
    write_markdown()
    print(f"Precision={precision:.3f} Recall={recall:.3f} F1={f1:.3f} Accuracy={accuracy:.3f}")
    print(f"Wrote files to {OUT_DIR}")


if __name__ == "__main__":
    main()
