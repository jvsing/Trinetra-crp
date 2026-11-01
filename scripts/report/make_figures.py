"""Draw the report's charts and diagrams from run_results.py output and collect all assets in one folder.

Usage: python scripts/report/make_figures.py [work_dir] [assets_dir]
Defaults: data/work/report  ->  docs/report/assets
"""

import json
import shutil
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402
from PIL import Image  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
W = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "work" / "report"
F = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "docs" / "report" / "assets"
F.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"font.family": "Times New Roman", "font.size": 12, "axes.titlesize": 13,
                     "axes.spines.top": False, "axes.spines.right": False, "savefig.dpi": 200})
res = json.loads((W / "result.json").read_text(encoding="utf-8"))
ext = json.loads((W / "extra.json").read_text())
GREEN, ORANGE, RED, BLUE, NAVY, GREY = "#2e9e5b", "#f0a030", "#e05040", "#2f6db5", "#1f3b63", "#7a7a7a"
PRF = [("precision", BLUE, "Precision"), ("recall", ORANGE, "Recall"), ("f1", GREEN, "F1")]


def save(name):
    plt.tight_layout()
    plt.savefig(F / name, bbox_inches="tight", facecolor="white")
    plt.close()


def box(ax, x, y, w, h, text, color, fs=11):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", fc=color, ec="none"))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", color="white", fontsize=fs, fontweight="bold")


def arrow(ax, x0, y0, x1, y1):
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-|>", mutation_scale=14, color="#444", lw=1.4))


def pipeline():
    stages = ["1\nVideo check &\nmetadata", "2\nFrame\nsampling", "3\nPre-\nprocessing", "4\nSperm head\ndetection",
              "5\nTracking", "6\nMotility\nanalysis", "7\nMorphology", "8\nStatistics &\nevaluation", "9\nCharts &\noverlays",
              "10\nAI interpre-\ntation", "11\nReport\n(PDF/JSON/CSV)"]
    col = {"m": GREEN, "h": ORANGE, "l": BLUE}
    kind = "mmmhmhhmmlm"
    _, ax = plt.subplots(figsize=(11, 4.6))
    ax.set_xlim(0, 12)
    ax.set_ylim(0.7, 5)
    ax.axis("off")
    pos = [(0.2 + i * 1.95, 3.0) for i in range(6)] + [(1.2 + i * 1.95, 0.9) for i in range(5)]
    for i, ((x, y), s) in enumerate(zip(pos, stages)):
        box(ax, x, y, 1.6, 1.4, s, col[kind[i]], 10)
        if i < 10 and i != 5:
            nx, ny = pos[i + 1]
            arrow(ax, x + 1.6, y + 0.7, nx, ny + 0.7)
    arrow(ax, pos[5][0] + 0.8, 3.0, pos[6][0] + 0.8, 2.3)
    for i, (k, lab) in enumerate([("m", "Measured directly from the video"), ("h", "Measured, but uses simple rules"),
                                  ("l", "Optional AI step with fallback")]):
        ax.add_patch(plt.Rectangle((0.3 + i * 4.0, 4.55), 0.3, 0.3, color=col[k]))
        ax.text(0.7 + i * 4.0, 4.7, lab, va="center", fontsize=11)
    save("pipeline.png")


def detector_steps():
    names = [("step_raw.png", "(a) Original frame"), ("step_clahe.png", "(b) Contrast enhanced (CLAHE)"),
             ("step_blur.png", "(c) Light Gaussian blur"), ("step_tophat.png", "(d) White top-hat response"),
             ("step_mask.png", "(e) Threshold + opening mask"), ("step_boxes.png", "(f) Detections vs expert boxes")]
    _, axes = plt.subplots(2, 3, figsize=(11, 6.2))
    for a, (n, t) in zip(axes.flat, names):
        a.imshow(Image.open(W / n).convert("RGB").crop((0, 0, 400, 300)))
        a.set_title(t, fontsize=12)
        a.axis("off")
    save("steps.png")


def motility_rules():
    _, ax = plt.subplots(figsize=(9, 4.2))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 5)
    ax.axis("off")
    box(ax, 0.2, 2.0, 2.2, 1.0, "Track with\n≥ 5 frames", GREY)
    box(ax, 3.0, 2.8, 3.2, 1.3, "VSL < 4 px/s\nand VCL < 12 px/s ?", NAVY)
    box(ax, 3.0, 0.4, 3.2, 1.3, "VSL ≥ 20 px/s\nand straightness ≥ 0.5 ?", NAVY)
    box(ax, 7.2, 3.0, 2.4, 0.9, "IMMOTILE", RED)
    box(ax, 7.2, 1.6, 2.4, 0.9, "PROGRESSIVE", GREEN)
    box(ax, 7.2, 0.2, 2.4, 0.9, "NON-PROGRESSIVE", ORANGE, 10)
    arrow(ax, 2.4, 2.5, 3.0, 3.4)
    arrow(ax, 6.2, 3.45, 7.2, 3.45)
    arrow(ax, 4.6, 2.8, 4.6, 1.7)
    arrow(ax, 6.2, 1.2, 7.2, 2.0)
    arrow(ax, 6.2, 0.8, 7.2, 0.65)
    for x, y, t in [(6.5, 3.6, "yes"), (4.7, 2.2, "no"), (6.5, 1.75, "yes"), (6.5, 0.45, "no")]:
        ax.text(x, y, t, fontsize=11)
    save("motility_rules.png")


def gantt():
    tasks = [("Problem definition & planning", 1, 1), ("Literature review", 1, 2), ("Dataset study (VISEM, VISEM-Tracking)", 2, 2),
             ("Video loading & preprocessing", 3, 2), ("Detector design & tuning", 4, 2), ("Tracking & kinematics", 5, 2),
             ("Motility & morphology rules", 6, 2), ("Evaluation against annotations", 7, 2), ("Report generation & AI step", 8, 2),
             ("Streamlit app & FastAPI backend", 8, 3), ("Testing & bug fixing", 9, 3), ("Documentation & final report", 10, 3),
             ("Trained detector, study, validation", 13, 1)]
    _, ax = plt.subplots(figsize=(10, 5.3))
    for i, (_, s, d) in enumerate(tasks):
        ax.barh(i, d, left=s - 0.5, color=[BLUE, NAVY, GREEN, ORANGE][i % 4], height=0.6)
    ax.set_yticks(range(len(tasks)))
    ax.set_yticklabels([t for t, _, _ in tasks])
    ax.invert_yaxis()
    ax.set_xticks(range(1, 14))
    ax.set_xticklabels([f"W{i}" for i in range(1, 13)] + ["Ext."])
    ax.set_xlim(0.5, 13.5)
    ax.set_xlabel("Project week (20 July – 9 October 2026); Ext. = extension, 28 October – 1 November 2026")
    ax.grid(axis="x", alpha=0.3)
    save("gantt.png")


def tune_vs_hold():
    keys = [("precision", "Precision"), ("recall", "Recall"), ("f1", "F1-score"), ("mean_iou_matched", "Mean IoU"),
            ("average_precision", "AP@0.3")]
    _, ax = plt.subplots(figsize=(8, 3.8))
    for j, (split, c, lab) in enumerate([("tuning", BLUE, "Tuning frames 0–699"), ("heldout", ORANGE, "Held-out frames 700–1399")]):
        bars = ax.bar([i + (j - 0.5) * 0.38 for i in range(len(keys))], [ext[split][k] for k, _ in keys], 0.38, color=c, label=lab)
        ax.bar_label(bars, fmt="%.3f", fontsize=9, padding=2)
    ax.set_xticks(range(len(keys)))
    ax.set_xticklabels([lab for _, lab in keys])
    ax.set_ylim(0, 1)
    ax.set_ylabel("score")
    ax.legend(frameon=False, loc="upper right", ncol=2)
    save("tune_vs_hold.png")


def iou_sweep():
    ts = sorted(ext["iou_sweep"], key=float)
    _, ax = plt.subplots(figsize=(7.5, 3.6))
    for k, c, lab in PRF:
        ax.plot([float(t) for t in ts], [ext["iou_sweep"][t][k] for t in ts], "-o", color=c, label=lab)
    ax.axvline(0.3, ls="--", color=GREY)
    ax.text(0.31, 0.12, "threshold used (0.3)", color=GREY)
    ax.set_xlabel("IoU threshold for counting a match")
    ax.set_ylabel("score (held-out frames)")
    ax.set_ylim(0, 1)
    ax.legend(frameon=False)
    save("iou_sweep.png")


def param_sweeps():
    _, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.8))
    for a, key, xl, chosen in [(a1, "threshold_sweep", "top-hat threshold", 75), (a2, "kernel_sweep", "top-hat kernel size (px)", 11)]:
        xs = sorted(ext[key], key=int)
        for k, c, lab in PRF:
            a.plot([int(x) for x in xs], [ext[key][x][k] for x in xs], "-o", color=c, label=lab)
        a.set_xlabel(xl)
        a.set_ylabel("score (held-out frames)")
        a.set_ylim(0, 1)
        a.axvline(chosen, ls="--", color=GREY)
    a1.legend(frameon=False, loc="lower left")
    save("param_sweeps.png")


def motility_compare():
    mc = res["evaluation"]["motility_comparison"]
    labs = [("progressive_percent", "Progressive"), ("non_progressive_percent", "Non-progressive"), ("immotile_percent", "Immotile")]
    n_tracks = res["tracking"]["valid_tracks"]
    _, ax = plt.subplots(figsize=(7.5, 3.8))
    for j, (src, c, lab) in enumerate([("pipeline", BLUE, f"Our pipeline ({n_tracks} tracks)"),
                                       ("gt", ORANGE, f"Expert tracks ({mc['gt']['total']} tracks)")]):
        bars = ax.bar([i + (j - 0.5) * 0.38 for i in range(3)], [mc[src][k] for k, _ in labs], 0.38, color=c, label=lab)
        ax.bar_label(bars, fmt="%.1f%%", fontsize=10, padding=2)
    ax.set_xticks(range(3))
    ax.set_xticklabels([lab for _, lab in labs])
    ax.set_ylabel("% of tracks")
    ax.set_ylim(0, 85)
    ax.legend(frameon=False)
    save("motility_compare.png")


def kinematics():
    tr = res["tracks"]
    cc = {"progressive": GREEN, "non_progressive": ORANGE, "immotile": RED}
    _, (a1, a2) = plt.subplots(1, 2, figsize=(10.5, 4))
    for k, c in cc.items():
        pts = [t for t in tr if t["motility_class"] == k]
        a1.scatter([t["vcl"] for t in pts], [t["vsl"] for t in pts], s=16, color=c, label=k.replace("_", "-"), alpha=0.8)
    a1.set_xlabel("VCL – curved-path speed (px/s)")
    a1.set_ylabel("VSL – straight-line speed (px/s)")
    a1.legend(frameon=False)
    a2.hist([t["length"] for t in tr], bins=20, color=NAVY)
    a2.set_xlabel("track length (sampled frames)")
    a2.set_ylabel("number of tracks")
    save("kinematics.png")


def timings():
    st = [(s["title"], s["duration_s"] or 0) for s in res["stages"]]
    _, ax = plt.subplots(figsize=(8, 4))
    b = ax.barh([t for t, _ in st], [d for _, d in st], color=NAVY)
    ax.bar_label(b, fmt="%.2f s", padding=3, fontsize=10)
    ax.invert_yaxis()
    ax.set_xlabel(f"time in seconds (total {res['_total_time_s']} s for {res['frames']['sampled']} frames)")
    save("timings.png")


def detector_compare():
    """Trained model vs classical baseline on the held-out frames (weights/evaluation.json)."""
    ev = json.loads((ROOT / "weights" / "evaluation.json").read_text())["splits"]["held_out"]
    keys = [("precision", "Precision"), ("recall", "Recall"), ("f1", "F1-score"), ("average_precision", "AP")]
    _, ax = plt.subplots(figsize=(8, 3.8))
    for j, (src, c, lab) in enumerate([("classical_baseline", GREY, "Classical top-hat baseline"),
                                       ("trained_yolo11s", BLUE, "Trained YOLO11s")]):
        bars = ax.bar([i + (j - 0.5) * 0.38 for i in range(len(keys))], [ev["full_frame"][src][k] for k, _ in keys], 0.38,
                      color=c, label=lab)
        ax.bar_label(bars, fmt="%.3f", fontsize=9, padding=2)
    ax.set_xticks(range(len(keys)))
    ax.set_xticklabels([lab for _, lab in keys])
    ax.set_ylim(0, 1)
    ax.set_ylabel("score (held-out frames 700–1399)")
    ax.legend(frameon=False, loc="upper left", ncol=2)
    save("detector_compare.png")


STUDY = [("E1", "baseline"), ("E2", "seed 1"), ("E3", "3 classes"), ("E4", "augment"), ("E7", "YOLO11n"),
         ("E6", "1024 px"), ("E9", "temporal"), ("E11", "pseudo-labels"), ("E11b", "pseudo, loose")]


def study_results():
    """Val (decides) and test (reported) macro interior F1 of every experiment."""
    runs = ROOT / "training" / "runs"
    val = [json.loads((runs / e / "scores.json").read_text())["val"]["macro"]["f1_interior"] for e, _ in STUDY]
    test = [json.loads((runs / e / "test_scores_sealed.json").read_text())["test"]["macro"]["f1_interior"] for e, _ in STUDY]
    _, ax = plt.subplots(figsize=(10, 4))
    for j, (vals, c, lab) in enumerate([(val, BLUE, "Validation videos 13, 22, 52 (used to decide)"),
                                        (test, ORANGE, "Test videos 11, 60, 82 (read once, at the end)")]):
        bars = ax.bar([i + (j - 0.5) * 0.38 for i in range(len(STUDY))], vals, 0.38, color=c, label=lab)
        ax.bar_label(bars, fmt="%.3f", fontsize=8, padding=2, rotation=90)
    ax.set_xticks(range(len(STUDY)))
    ax.set_xticklabels([f"{e}\n{n}" for e, n in STUDY], fontsize=10)
    ax.set_ylim(0.8, 0.95)
    ax.set_ylabel("macro interior F1")
    ax.legend(frameon=False, loc="upper left", fontsize=10)
    save("study_results.png")


def clinical_motility():
    """App motility percentages against the laboratory's, one point per participant (docs/clinical-validation.json)."""
    cv = json.loads((ROOT / "docs" / "clinical-validation.json").read_text(encoding="utf-8"))
    _, axes = plt.subplots(1, 3, figsize=(11, 3.8))
    for ax, (k, lab, c) in zip(axes, [("progressive", "Progressive", GREEN), ("non_progressive", "Non-progressive", ORANGE),
                                      ("immotile", "Immotile", RED)]):
        xs = [v["lab"][k] for v in cv["videos"]]
        ys = [v["app"][k] for v in cv["videos"]]
        ax.scatter(xs, ys, color=c, s=28)
        ax.plot([0, 100], [0, 100], ls="--", color=GREY, lw=1)
        ax.set_xlim(0, 100)
        ax.set_ylim(0, 100)
        ax.set_aspect("equal")
        s = cv["summary"][k]
        ax.set_title(f"{lab}: r = {s['pearson_r']}, |diff| = {s['mean_abs_diff_pp']} pp", fontsize=11)
        ax.set_xlabel("laboratory (%)")
    axes[0].set_ylabel("app, 30-second clip (%)")
    save("clinical_motility.png")


def collect():
    """Copy the pipeline's own figures (by title) and the result data next to the charts."""
    wanted = {"Detection overlay": "pipe_01.png", "Trajectories": "pipe_02.png", "Morphology categories": "pipe_05.png",
              "Detections per frame": "pipe_06.png", "Precision": "pipe_07.png"}
    for src, title in res["_figure_names"]:
        for prefix, dst in wanted.items():
            if title.startswith(prefix):
                shutil.copyfile(W / src, F / dst)
    for name in ("result.json", "extra.json"):
        shutil.copyfile(W / name, F / name)


if __name__ == "__main__":
    for fn in (pipeline, detector_steps, motility_rules, gantt, tune_vs_hold, iou_sweep, param_sweeps,
               motility_compare, kinematics, timings, detector_compare, study_results, clinical_motility, collect):
        fn()
    print(f"assets written to {F}")
