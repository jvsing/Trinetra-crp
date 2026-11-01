"""Full-page diagrams for the report: layered project architecture and a swimlane activity (data-flow) diagram.

Usage: python scripts/report/make_diagrams.py [assets_dir]      (default docs/report/assets)
Numbers shown in the data-flow diagram are read from result.json in the same folder.
"""

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "report" / "assets"
plt.rcParams.update({"font.family": "Times New Roman"})
RES = json.loads((OUT / "result.json").read_text(encoding="utf-8"))
W, H = 100, 140  # drawing units; figure is 7.0 x 9.8 in, so 1 unit = 0.07 in both ways
DARK = "#263238"


def canvas():
    fig, ax = plt.subplots(figsize=(7.0, 9.8))
    fig.subplots_adjust(0, 0, 1, 1)
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")
    return fig, ax


def rbox(ax, x, y, w, h, fc, ec="none", lw=1.0, r=1.2, ls="-", z=1, alpha=1.0):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}", fc=fc, ec=ec, lw=lw,
                                ls=ls, zorder=z, alpha=alpha))


def text(ax, x, y, s, size=7, color=DARK, weight="normal", ha="center", va="center", z=5, style="normal"):
    ax.text(x, y, s, fontsize=size, color=color, fontweight=weight, ha=ha, va=va, zorder=z, linespacing=1.15,
            fontstyle=style)


def arrow(ax, pts, color=DARK, lw=1.0, ls="-", head=8, z=3):
    for (x0, y0), (x1, y1) in zip(pts[:-2], pts[1:-1]):
        ax.plot([x0, x1], [y0, y1], color=color, lw=lw, ls=ls, zorder=z, solid_capstyle="round")
    ax.add_patch(FancyArrowPatch(pts[-2], pts[-1], arrowstyle="-|>", mutation_scale=head, color=color, lw=lw,
                                 linestyle=ls, zorder=z, shrinkA=0, shrinkB=0))


def save(fig, name):
    fig.savefig(OUT / name, dpi=260, facecolor="white")
    plt.close(fig)


# ------------------------------------------------------------------ architecture (presentation style)
SANS, MONO = "Segoe UI", "Consolas"
NAVY, MUTED, LINE = "#1b2a41", "#5c677d", "#495057"
ACC = {"clients": "#3b5bdb", "ui": "#7048e8", "orch": "#e8590c", "svc": "#2f9e44",
       "data": "#0c8599", "ext": "#c2255c", "out": "#f08c00", "ops": "#495057"}
AH = 126  # architecture canvas height (figure 7.0 x 8.82 in, same unit size as the other diagrams)


def tint(color, a):
    """Blend `color` with white; a = 1 keeps the colour, a = 0 gives white."""
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(round(255 - (255 - c) * a) for c in (r, g, b))


def t(ax, x, y, s, size, color=NAVY, weight="normal", ha="left", family=SANS, rot=0, z=6, style="normal"):
    ax.text(x, y, s, fontsize=size, color=color, fontweight=weight, ha=ha, va="center", family=family,
            rotation=rot, zorder=z, fontstyle=style, linespacing=1.2)


def container(ax, x, y, w, h, key, label, side=True):
    c = ACC[key]
    rbox(ax, x, y, w, h, tint(c, 0.06), tint(c, 0.45), lw=0.8, r=1.4, z=1)
    if side:  # coloured spine with the layer name
        rbox(ax, x, y, 5.4, h, c, r=1.4, z=2)
        ax.add_patch(Rectangle((x + 3.0, y), 2.4, h, fc=c, ec="none", zorder=2))
        t(ax, x + 2.7, y + h / 2, label, 7.0, "white", "bold", ha="center", rot=90, z=3)
    else:  # narrow side panels get a header bar instead
        rbox(ax, x, y + h - 4.4, w, 4.4, c, r=1.4, z=2)
        ax.add_patch(Rectangle((x, y + h - 4.4), w, 2.2, fc=c, ec="none", zorder=2))
        t(ax, x + w / 2, y + h - 2.2, label, 7.0, "white", "bold", ha="center", z=3)


def card(ax, x, y, w, h, title, desc, key, mono=False, ts=7.0, ds=5.9):
    rbox(ax, x + 0.3, y - 0.3, w, h, "black", r=0.8, z=3, alpha=0.07)
    rbox(ax, x, y, w, h, "white", "#ced4da", lw=0.6, r=0.8, z=4)
    rbox(ax, x, y, 1.0, h, ACC[key], r=0.5, z=5)
    fam = MONO if mono else SANS
    if not desc:
        t(ax, x + 2.2, y + h / 2, title, ts, NAVY, "bold", family=fam)
    elif "\n" in desc:
        t(ax, x + 2.2, y + h - 1.75, title, ts, NAVY, "bold", family=fam)
        t(ax, x + 2.2, y + (h - 2.9) / 2, desc, ds, MUTED)
    else:
        t(ax, x + 2.2, y + h * 0.66, title, ts, NAVY, "bold", family=fam)
        t(ax, x + 2.2, y + h * 0.30, desc, ds, MUTED)


def flow(ax, pts, label=None, at=None, ha="left", dashed=False):
    arrow(ax, pts, LINE, 1.1, "--" if dashed else "-", 9, z=8)
    if label:
        t(ax, at[0], at[1], label, 5.9, MUTED, ha=ha, z=8, style="italic")


def architecture():
    fig, ax = plt.subplots(figsize=(7.0, 8.82))
    fig.subplots_adjust(0, 0, 1, 1)
    ax.set_xlim(0, W)
    ax.set_ylim(0, AH)
    ax.axis("off")
    t(ax, 50, 123.0, "System Architecture", 15.5, NAVY, "bold", ha="center")
    t(ax, 50, 119.6, "Computational Framework for Automated Semen Analysis and Clinical Report Generation", 8.0,
      MUTED, ha="center")

    # clients
    container(ax, 2.5, 107.5, 73.5, 9.0, "clients", "CLIENTS")
    for i, (a, b) in enumerate([("Researcher", "web browser, no coding"), ("API client", "HTTP + JSON requests"),
                                ("Report reader", "guide or reviewer, PDF")]):
        card(ax, 9.0 + i * 22.3, 109.0, 20.9, 6.0, a, b, "clients")

    # interfaces
    container(ax, 2.5, 80.0, 73.5, 24.5, "ui", "INTERFACES")
    panels = [(9.0, "Streamlit web app", "streamlit_app.py", False, [
        ("Sidebar settings", "fps, frames, thresholds"), ("Input & metadata", "sample or upload"),
        ("Live stage table", "progress of 11 stages"), ("Result tabs", "7 tabs of results"),
        ("Downloads", "PDF · JSON · CSV"), ("Session history", "earlier runs")]),
        (42.25, "FastAPI REST backend", "trinetra/api/main.py", True, [
        ("/api/videos", "upload and validate"), ("/api/analysis", "create, status, results"),
        ("/api/reports", "generate, PDF, CSV"), ("jobs.py", "background pipeline"),
        ("/docs", "Swagger UI explorer"), ("ApiError", "JSON error codes")])]
    for px, name, src, mono, items in panels:
        rbox(ax, px + 0.3, 81.2, 32.25, 21.8, "black", r=1.0, z=3, alpha=0.06)
        rbox(ax, px, 81.5, 32.25, 21.8, "white", tint(ACC["ui"], 0.45), lw=0.7, r=1.0, z=3)
        t(ax, px + 1.4, 101.0, name, 7.6, NAVY, "bold")
        t(ax, px + 31.0, 101.0, src, 6.0, MUTED, ha="right", family=MONO)
        for k, (a, b) in enumerate(items):
            card(ax, px + 1.0 + (k % 2) * 15.6, 93.2 - (k // 2) * 5.6, 14.6, 5.0, a, b, "ui", mono=mono and k != 3,
                 ts=6.6, ds=5.6)

    # orchestrator with the 11-stage pipeline strip
    container(ax, 2.5, 59.0, 95.0, 18.0, "orch", "ORCHESTRATOR")
    t(ax, 9.2, 74.6, "runner.py  ·  run_analysis()", 6.6, NAVY, "bold", family=MONO)
    t(ax, 96.4, 74.6, "every stage ends completed, warning, skipped or failed", 5.9, MUTED, ha="right",
      style="italic")
    stages = ["Ingest", "Sample", "Preprocess", "Detect", "Track", "Motility", "Morphology", "Evaluate",
              "Visualise", "Interpret", "Report"]
    orange = ACC["orch"]
    for i, s in enumerate(stages):
        x, y, w, h, tip = 9.0 + i * 7.9, 66.4, 8.6, 6.2, 1.5
        pts = [(x, y), (x + w - tip, y), (x + w, y + h / 2), (x + w - tip, y + h), (x, y + h)]
        if i:
            pts.append((x + tip, y + h / 2))
        ax.add_patch(Polygon(pts, closed=True, fc=tint(orange, 0.13 if i % 2 else 0.24), ec=orange, lw=0.7, zorder=4))
        cx = x + (w + (tip if i else 0)) / 2 - tip / 2
        t(ax, cx, y + 4.3, str(i + 1), 7.0, orange, "bold", ha="center")
        t(ax, cx, y + 1.9, s, 5.5 if len(s) < 10 else 5.0, NAVY, "bold", ha="center")
    for k, (a, b) in enumerate([("AnalysisConfig", "fps, frames, thresholds"), ("Stage records", "status, time, message"),
                                ("Progress callback", "drives the live table"), ("Failure isolation", "failed → rest skipped"),
                                ("Settings", "config.py · .env · secrets")]):
        card(ax, 9.0 + k * 17.7, 60.3, 16.5, 4.9, a, b, "orch", ts=6.5, ds=5.6)

    # analysis services
    container(ax, 2.5, 30.5, 73.5, 26.0, "svc", "ANALYSIS SERVICES")
    services = [("video.py", "validate, metadata\nstreaming sampler"), ("preprocessing.py", "grey, blur, CLAHE\nnormalise, MOG2"),
                ("detection.py", "trained YOLO11s (ONNX)\nclassical fallback"), ("tracking.py", "nearest centroid\nVCL · VSL · STR"),
                ("motility.py", "3 motility classes\nexplicit thresholds"), ("morphology.py", "area, aspect ratio\ncircularity, solidity"),
                ("metrics.py", "P · R · F1 · IoU · AP\nMAE · RMSE · R²"), ("visualization.py", "overlays and charts\nrendered to PNG"),
                ("llm.py", "Groq interpretation\ntemplate fallback"), ("reporting.py", "14-section report\nPDF · JSON · CSV"),
                ("persistence.py", "SQLModel tables\nsave and load runs"), ("storage.py", "safe file names\nupload folders")]
    for k, (a, b) in enumerate(services):
        card(ax, 9.0 + (k % 4) * 16.675, 47.6 - (k // 4) * 8.1, 15.475, 7.3, a, b, "svc", mono=True, ts=6.5, ds=5.7)

    # outputs and devops side panels
    container(ax, 78.0, 30.5, 19.5, 26.0, "out", "OUTPUTS", side=False)
    for k, a in enumerate(["PDF report", "JSON report", "CSV export", "PNG figures (8)", "Analysis history"]):
        card(ax, 79.0, 47.6 - k * 4.15, 17.5, 3.6, a, None, "out", ts=6.4)
    container(ax, 78.0, 80.0, 19.5, 36.5, "ops", "DEVOPS", side=False)
    for k, (a, b) in enumerate([("GitHub", "branches + pull requests"), ("Actions CI", "ruff + full test run"),
                                ("74 pytest tests", "schemas · API · UI"), ("Streamlit Cloud", "Python 3.12 deploy"),
                                ("Secrets", ".env · st.secrets")]):
        card(ax, 79.0, 105.5 - k * 6.2, 17.5, 5.4, a, b, "ops", ts=6.4, ds=5.6)

    # data and external services
    container(ax, 2.5, 2.5, 46.5, 25.5, "data", "DATA & STORAGE")
    data = [("Pydantic schemas", "request / response"), ("Domain models", "10 typed models"),
            ("SQLite database", "Video · Analysis · Stage · Report"), ("File storage", "uploads, frames, cache"),
            ("Bundled sample", "VISEM-Tracking video 11 + expert annotations")]
    for k, (a, b) in enumerate(data):
        w = 39.0 if k == 4 else 18.9
        card(ax, 9.0 + (k % 2) * 20.1, 20.0 - (k // 2) * 7.6, w, 6.4, a, b, "data", ts=6.6, ds=5.7)
    container(ax, 51.0, 2.5, 46.5, 25.5, "ext", "EXTERNAL SERVICES")
    ext = [("OpenCV", "video decode, filters"), ("NumPy · pandas", "arrays and tables"), ("Matplotlib", "charts and overlays"),
           ("ReportLab", "PDF layout"), ("httpx", "HTTP client"), ("Groq LLM API", "openai/gpt-oss-20b")]
    for k, (a, b) in enumerate(ext):
        card(ax, 57.5 + (k % 2) * 20.1, 20.0 - (k // 2) * 7.6, 18.9, 6.4, a, b, "ext", ts=6.6, ds=5.7)

    # flows
    flow(ax, [(19.5, 109.0), (19.5, 103.3)], "browser", (20.4, 106.0))
    flow(ax, [(41.7, 109.0), (41.7, 106.0), (58.4, 106.0), (58.4, 103.3)], "HTTP · JSON", (42.6, 107.2))
    flow(ax, [(25.1, 81.5), (25.1, 77.0)])
    flow(ax, [(58.4, 81.5), (58.4, 77.0)])
    t(ax, 41.75, 78.5, "run_analysis(config, ground truth, interpreter)", 5.8, MUTED, ha="center", family=MONO, z=8)
    flow(ax, [(42.0, 59.0), (42.0, 56.5)], "calls one service per stage", (43.0, 57.75))
    flow(ax, [(75.95, 43.6), (78.0, 43.6)])
    flow(ax, [(25.75, 30.5), (25.75, 28.0)], "read / write", (26.7, 29.25))
    flow(ax, [(66.0, 30.5), (66.0, 28.0)], "library and API calls", (67.0, 29.25))
    flow(ax, [(78.0, 92.0), (76.0, 92.0)], dashed=True)
    save(fig, "arch_full.png")


# ------------------------------------------------------------------ swimlane activity diagram
LANES = [("Researcher\n(user)", "#e3f2fd", "#1e88e5"), ("Web interface\n(Streamlit / FastAPI)", "#f3e5f5", "#8e24aa"),
         ("Pipeline orchestrator\n(runner.py)", "#fff3e0", "#fb8c00"), ("Analysis services\n(pipeline/*.py)", "#e8f5e9", "#43a047"),
         ("Data stores and\nexternal services", "#eceff1", "#546e7a")]
LX = [10, 30, 50, 70, 90]
BW, BH = 17.0, 4.8


def act(ax, lane, y, s, w=BW):
    c = LANES[lane][2]
    rbox(ax, LX[lane] - w / 2, y - BH / 2, w, BH, c, "white", lw=0.6, r=1.3, z=4)
    text(ax, LX[lane], y, s, 6.7, "white", "bold", z=6)


def data(ax, lane, y, s, w=BW):
    x0, y0 = LX[lane] - w / 2, y - BH / 2
    ax.add_patch(Polygon([(x0, y0), (x0 + w, y0), (x0 + w, y0 + BH - 1.3), (x0 + w - 1.3, y0 + BH), (x0, y0 + BH)],
                         closed=True, fc="white", ec="#455a64", lw=0.8, ls="--", zorder=4))
    text(ax, LX[lane], y, s, 6.5, "#263238", "bold", z=6)


def decision(ax, lane, y, s, w=11.0, h=6.2):
    x = LX[lane]
    ax.add_patch(Polygon([(x - w / 2, y), (x, y + h / 2), (x + w / 2, y), (x, y - h / 2)], closed=True,
                         fc="#fdd835", ec="#f57f17", lw=0.9, zorder=4))
    text(ax, x, y, s, 6.2, "#3e2723", "bold", z=6)


def note(ax, lane, y, s, h=7.0):
    rbox(ax, LX[lane] - BW / 2, y - h / 2, BW, h, "#fffde7", "#f57f17", lw=0.8, r=0.8, ls="--", z=4)
    text(ax, LX[lane], y, s, 6.3, "#5d4037", z=6, style="italic")


def label(ax, x, y, s, color="#b71c1c"):
    text(ax, x, y, s, 6.4, color, "bold", z=7)


def dataflow():
    det, trk = RES["detection"], RES["tracking"]
    ev = RES["evaluation"]["detection"]
    fig, ax = canvas()
    text(ax, 50, 137.6, "Data Flow — Activity Diagram with Swimlanes", 14.5, "#0d47a1", "bold")
    text(ax, 50, 134.6, "from a microscopy video to a 14-section report (values from the run on the bundled VISEM-Tracking clip)",
         7.6, "#37474f", style="italic")
    for i, (name, fc, ec) in enumerate(LANES):
        x0 = i * 20
        rbox(ax, x0 + 0.3, 1.0, 19.4, 127.5, fc, ec, lw=0.8, r=1.0, z=0)
        rbox(ax, x0 + 0.3, 126.0, 19.4, 6.6, ec, r=1.0, z=1)
        text(ax, x0 + 10, 129.3, name, 7.0, "white", "bold", z=2)

    # user starts
    ax.add_patch(Circle((10, 121.5), 1.5, fc="#212121", zorder=5))
    act(ax, 0, 116, "Open the web app\nin a browser")
    act(ax, 0, 109, "Choose bundled sample\nor upload a video")
    act(ax, 1, 109, "Accept AVI / MP4 / MOV\n≤ 200 MB; save temp copy")
    data(ax, 4, 109, "VISEM-Tracking clip\nMP4 + expert GT JSON")
    arrow(ax, [(10, 120.0), (10, 118.4)])
    arrow(ax, [(10, 113.6), (10, 111.4)])
    arrow(ax, [(18.5, 109), (21.5, 109)])
    arrow(ax, [(81.5, 109), (38.5, 109)], "#546e7a", 0.8, "--")
    act(ax, 3, 102, "probe_video(): decode\ncheck, fps, codec, length")
    arrow(ax, [(30, 106.6), (30, 104.5), (61.5, 104.5), (61.5, 103.6)])
    decision(ax, 1, 95, "Video\nvalid?")
    data(ax, 4, 102, "Video metadata\n1,494 frames · 30.0 s")
    arrow(ax, [(78.5, 102), (81.5, 102)], "#546e7a", 0.8, "--")
    data(ax, 4, 85.0, "Settings: .env /\nst.secrets (Groq key)")
    arrow(ax, [(81.5, 85.0), (55.0, 85.0), (55.0, 75.9)], "#546e7a", 0.8, "--")
    arrow(ax, [(70, 99.6), (70, 95), (35.5, 95)])
    act(ax, 0, 95, "Read error code;\npick another file")
    arrow(ax, [(24.5, 95), (18.5, 95)], "#b71c1c")
    label(ax, 21.5, 96.6, "no")
    arrow(ax, [(5, 97.4), (5, 106.6)], "#b71c1c")
    act(ax, 1, 87.5, "Show metadata row:\n640×480 · 49.8 fps · 1,494 fr.")
    arrow(ax, [(30, 91.9), (30, 89.9)], "#1b5e20")
    label(ax, 32.2, 91.0, "yes", "#1b5e20")
    act(ax, 0, 80.5, "Set sampling, detector and\nmotility thresholds; Run")
    arrow(ax, [(30, 85.1), (30, 83.6), (12.0, 83.6), (12.0, 82.9)])
    act(ax, 1, 73.5, "run_analysis(config,\nground truth, interpreter)")
    arrow(ax, [(10, 78.1), (10, 73.5), (21.5, 73.5)])
    act(ax, 2, 73.5, "Create 11 stage records\n(queued); start timer")
    arrow(ax, [(38.5, 73.5), (41.5, 73.5)])

    # services column
    steps = [(66.5, f"2 Stream frames: {RES['frames']['sampling_fps']:g} fps,\n≤ 300, grayscale only",
              f"frames[ ]  {RES['frames']['sampled']} ×\n640×480 grey"),
             (60.0, "3 Preprocess: Gaussian\nblur; CLAHE preview", None),
             (53.5, "4 Detect: YOLO11s ONNX\n→ NMS → head contours", f"{det['total']:,} detections\nbox · score · shape"),
             (47.0, "5 Track: nearest centroid\n≤ 25 px, gap ≤ 2 frames", f"{trk['total_tracks']} tracks\n({trk['valid_tracks']} with ≥ 5 frames)"),
             (40.5, "6 Kinematics + motility\nrules (VCL · VSL · STR)", f"{RES['motility']['progressive_percent']}% prog. ·\n{RES['motility']['immotile_percent']}% immotile"),
             (34.0, "7 Morphology: area, AR,\ncircularity, solidity", f"{RES['morphology']['total']} head\nshape records")]
    arrow(ax, [(50, 71.1), (50, 66.5), (61.5, 66.5)])
    for k, (y, s, d) in enumerate(steps):
        act(ax, 3, y, s)
        if d:
            data(ax, 4, y, d)
            arrow(ax, [(78.5, y), (81.5, y)], "#546e7a", 0.8, "--")
        if k:
            arrow(ax, [(70, steps[k - 1][0] - 2.4), (70, y + 2.4)])

    # orchestrator side notes
    act(ax, 1, 63.0, "Live progress bar and\n11-row stage table")
    arrow(ax, [(45, 71.1), (45, 63.0), (38.5, 63.0)], "#fb8c00", 0.8, "--")
    label(ax, 41.7, 64.6, "progress", "#e65100")
    note(ax, 2, 55.0, "On any exception:\nstage = failed,\nlater stages skipped")
    act(ax, 1, 51.0, "Show 'failed at stage'\nwith the error message")
    arrow(ax, [(41.5, 55.0), (34.0, 55.0), (34.0, 53.4)], "#b71c1c", 0.8, "--")

    # ground truth decision
    decision(ax, 2, 27.0, "Ground truth\navailable?", w=12.5)
    arrow(ax, [(61.5, 34.0), (50, 34.0), (50, 30.1)])
    act(ax, 3, 27.0, "8 Evaluate vs expert boxes\n(IoU ≥ 0.3, one-to-one)")
    arrow(ax, [(56.25, 27.0), (61.5, 27.0)], "#1b5e20")
    label(ax, 58.8, 28.6, "yes", "#1b5e20")
    data(ax, 4, 27.0, f"P {ev['precision']:.3f} · R {ev['recall']:.3f}\nF1 {ev['f1']:.3f} · AP {ev['average_precision']:.3f}")
    arrow(ax, [(81.5, 27.0), (78.5, 27.0)], "#546e7a", 0.8, "--")
    act(ax, 2, 20.0, "Evaluation marked\n'not available'")
    arrow(ax, [(50, 23.9), (50, 22.4)], "#b71c1c")
    label(ax, 52.0, 23.4, "no")
    act(ax, 3, 20.0, "9 Render overlays and\ncharts (8 PNG figures)")
    arrow(ax, [(70, 24.6), (70, 22.4)])
    arrow(ax, [(58.5, 20.0), (61.5, 20.0)])

    # LLM decision
    decision(ax, 3, 13.4, "Groq key\nvalid?")
    arrow(ax, [(70, 17.6), (70, 16.5)])
    data(ax, 4, 13.4, "Groq LLM API\n(aggregates only)")
    arrow(ax, [(75.5, 13.4), (81.5, 13.4)], "#1b5e20")
    label(ax, 78.3, 15.0, "yes", "#1b5e20")
    act(ax, 3, 7.0, "10 Interpret: LLM text\nor labelled template")
    arrow(ax, [(70, 10.3), (70, 9.4)], "#b71c1c")
    label(ax, 72.3, 9.9, "no")
    arrow(ax, [(90, 11.0), (90, 7.0), (78.5, 7.0)], "#546e7a", 0.8, "--")

    # report + finish (flow returns leftwards)
    act(ax, 2, 7.0, "11 Build 14-section report\n→ PDF · JSON · CSV")
    arrow(ax, [(61.5, 7.0), (58.5, 7.0)])
    data(ax, 4, 3.4, "Report files + SQLite\nrecords (API path)", w=17.0)
    arrow(ax, [(53.0, 4.6), (53.0, 3.0), (81.5, 3.0)], "#546e7a", 0.8, "--")
    act(ax, 1, 7.0, "Show results tabs and\ndownload buttons")
    arrow(ax, [(41.5, 7.0), (38.5, 7.0)])
    act(ax, 0, 7.0, "Review results;\ndownload the report")
    arrow(ax, [(21.5, 7.0), (18.5, 7.0)])
    ax.add_patch(Circle((3.3, 2.6), 1.4, fc="white", ec="#212121", lw=1.0, zorder=5))
    ax.add_patch(Circle((3.3, 2.6), 0.85, fc="#212121", zorder=6))
    arrow(ax, [(5.0, 4.6), (4.2, 3.9)])

    # legend in the free part of the user lane
    rbox(ax, 1.3, 26.0, 17.4, 45.0, "white", "#90a4ae", lw=0.7, r=1.0, z=3)
    text(ax, 10, 68.6, "Legend", 7.6, DARK, "bold", z=6)
    ax.add_patch(Circle((4.0, 64.2), 1.1, fc="#212121", zorder=5))
    text(ax, 6.5, 64.2, "start", 6.6, ha="left", z=6)
    ax.add_patch(Circle((4.0, 59.6), 1.1, fc="white", ec="#212121", lw=0.9, zorder=5))
    ax.add_patch(Circle((4.0, 59.6), 0.6, fc="#212121", zorder=6))
    text(ax, 6.5, 59.6, "end", 6.6, ha="left", z=6)
    rbox(ax, 2.5, 53.3, 3.6, 2.6, "#43a047", r=0.6, z=5)
    text(ax, 6.9, 54.6, "activity (colour =\nswimlane)", 6.4, ha="left", z=6)
    ax.add_patch(Polygon([(2.5, 48.4), (4.3, 49.8), (6.1, 48.4), (4.3, 47.0)], closed=True, fc="#fdd835", ec="#f57f17",
                         lw=0.8, zorder=5))
    text(ax, 6.9, 48.4, "decision", 6.6, ha="left", z=6)
    ax.add_patch(Polygon([(2.5, 41.6), (6.1, 41.6), (6.1, 43.6), (5.5, 44.2), (2.5, 44.2)], closed=True, fc="white",
                         ec="#455a64", lw=0.8, ls="--", zorder=5))
    text(ax, 6.9, 42.9, "data object\n(real values)", 6.4, ha="left", z=6)
    arrow(ax, [(2.5, 37.6), (6.3, 37.6)])
    text(ax, 6.9, 37.6, "control flow", 6.6, ha="left", z=6)
    arrow(ax, [(2.5, 33.6), (6.3, 33.6)], "#546e7a", 0.8, "--")
    text(ax, 6.9, 33.6, "data flow", 6.6, ha="left", z=6)
    arrow(ax, [(2.5, 29.6), (6.3, 29.6)], "#b71c1c")
    text(ax, 6.9, 29.6, "error / 'no' branch", 6.4, ha="left", z=6)
    save(fig, "dataflow.png")


if __name__ == "__main__":
    architecture()
    dataflow()
    print(f"diagrams written to {OUT}")
