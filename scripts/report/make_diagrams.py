"""Full-page diagrams for the report: layered project architecture and a swimlane activity (data-flow) diagram.

Usage: python scripts/report/make_diagrams.py [assets_dir]      (default docs/report_assets)
Numbers shown in the data-flow diagram are read from result.json in the same folder.
"""

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Polygon  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "report_assets"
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


# ------------------------------------------------------------------ architecture
def component(ax, x, y, w, h, title, desc, fc, ec, tc=DARK, ts=7.2, ds=6.4):
    rbox(ax, x, y, w, h, fc, ec, lw=0.9, r=0.9, z=2)
    if desc:
        text(ax, x + w / 2, y + h - 1.9, title, ts, tc, "bold")
        text(ax, x + w / 2, y + (h - 3.2) / 2, desc, ds, tc)
    else:
        text(ax, x + w / 2, y + h / 2, title, ts, tc, "bold")


def band(ax, x, y, w, h, title, fc, ec, num):
    rbox(ax, x, y, w, h, fc, ec, lw=1.2, r=1.6, z=1)
    rbox(ax, x + 1.0, y + h - 4.2, 6.0, 3.2, ec, r=0.8, z=2)
    text(ax, x + 4.0, y + h - 2.6, num, 7.5, "white", "bold")
    text(ax, x + 8.0, y + h - 2.6, title, 8.6, ec, "bold", ha="left")


def architecture():
    fig, ax = canvas()
    text(ax, 50, 137.2, "Project Architecture", 15, "#0d47a1", "bold")
    text(ax, 50, 134.0, "Computational Framework for Automated Semen Analysis and Clinical Report Generation", 8.3,
         "#37474f", style="italic")

    # L1 users
    band(ax, 1, 121.5, 77, 10.5, "Users and clients", "#e3f2fd", "#1565c0", "L1")
    for i, (t, d) in enumerate([("Researcher / lab user", "web browser, no coding"),
                                ("Developer / other system", "HTTP + JSON requests"),
                                ("Report reader", "guide, reviewer (PDF)")]):
        component(ax, 3 + i * 25, 122.4, 23, 5.4, t, d, "white", "#1565c0", ts=7.0, ds=6.2)

    # L2 presentation
    band(ax, 1, 88.5, 77, 31.5, "Presentation layer", "#f3e5f5", "#6a1b9a", "L2")
    panels = [(2.5, "Streamlit web app  (streamlit_app.py)", [
        ("Sidebar settings", "fps · frames · start time\ndetector · motility rules"),
        ("Input & metadata", "bundled sample or\nupload ≤ 200 MB"),
        ("Run + live stages", "progress bar and\n11-row status table"),
        ("Result tabs (7)", "detection · tracking\nmorphology · evaluation …"),
        ("Downloads", "PDF · JSON · CSV\nreport files"),
        ("Session history", "earlier runs in\nthis browser session")]),
        (40.0, "FastAPI backend  (backend/app/main.py)", [
        ("/api/videos", "upload, validate,\nread metadata"),
        ("/api/analysis", "create · history · status\ndetections · tracks …"),
        ("/api/reports", "generate · interpret\nPDF / CSV download"),
        ("Background jobs", "utils/jobs.py runs the\npipeline off-request"),
        ("Swagger UI /docs", "interactive API\ndocumentation"),
        ("Error handling", "ApiError → JSON\ncode + message")])]
    for px, title, items in panels:
        rbox(ax, px, 89.7, 36.5, 25.8, "white", "#8e24aa", lw=0.9, r=1.0, z=2)
        text(ax, px + 18.25, 113.9, title, 7.6, "#6a1b9a", "bold")
        for k, (t, d) in enumerate(items):
            component(ax, px + 1.2 + (k % 2) * 17.3, 105.3 - (k // 2) * 7.3, 16.6, 7.0, t, d, "#f8eefb", "#ab47bc",
                      ts=6.9, ds=6.1)

    # L3 orchestration
    band(ax, 1, 74, 77, 13, "Orchestration — pipeline.py", "#fff3e0", "#e65100", "L3")
    for k, (t, d) in enumerate([("AnalysisConfig", "fps, frames,\nall thresholds"), ("11 stage records", "status, timing,\nmessage"),
                                ("Progress callback", "drives the live\nstage table"), ("Failure isolation", "failed stage →\nrest skipped"),
                                ("Settings", "config.py · .env\nst.secrets")]):
        component(ax, 2.5 + k * 15.0, 75.1, 14.0, 7.2, t, d, "white", "#ef6c00")

    # L4 services
    band(ax, 1, 40.8, 77, 31.7, "Analysis services — backend/app/services/", "#e8f5e9", "#2e7d32", "L4")
    services = [("video.py", "validate · metadata\nstreaming sampler"), ("preprocessing.py", "grey · blur · CLAHE\nnormalise · MOG2"),
                ("detection.py", "white top-hat detector\n+ YOLO plug-in slot"), ("tracking.py", "nearest-centroid tracker\nVCL · VSL · straightness"),
                ("motility.py", "progressive · non-prog.\nimmotile rules"), ("morphology.py", "area · aspect ratio\ncircularity · solidity"),
                ("metrics.py", "P · R · F1 · IoU · AP\nMAE · RMSE · R²"), ("visualization.py", "overlays, charts\nrendered to PNG"),
                ("llm.py", "Groq client, strict prompt\ntemplate fallback"), ("reporting.py", "14 sections →\nPDF · JSON · CSV"),
                ("persistence.py", "SQLModel tables\nsave / load results"), ("storage.py", "safe file names\nupload folders")]
    for k, (t, d) in enumerate(services):
        component(ax, 2.5 + (k % 4) * 18.8, 60.3 - (k // 4) * 9.1, 17.6, 8.4, t, d, "white", "#43a047", ts=7.4, ds=6.5)

    # L5 data
    band(ax, 1, 21, 77, 18.5, "Data and model layer", "#e0f7fa", "#00838f", "L5")
    for k, (t, d) in enumerate([("Pydantic schemas", "video · analysis\nreport requests"),
                                ("Domain models", "10 typed models\nwith source tags"),
                                ("SQLite database", "Video · Analysis\nStage · Report"),
                                ("File storage", "data/uploads\nframes · cache"),
                                ("Bundled sample", "VISEM-Tracking v11\nMP4 + GT JSON")]):
        component(ax, 2.5 + k * 14.2, 22.3, 13.4, 11.4, t, d, "white", "#00838f", ts=7.0, ds=6.4)

    # L6 external
    band(ax, 1, 1.5, 77, 18, "External libraries and services", "#fce4ec", "#ad1457", "L6")
    for k, (t, d) in enumerate([("OpenCV", "decode, filter,\ncontours"), ("NumPy · pandas", "arrays and\ntables"),
                                ("Matplotlib", "charts and\noverlays"), ("ReportLab", "PDF\nlayout"),
                                ("httpx", "HTTP client\nfor the LLM"), ("Groq LLM API", "openai/\ngpt-oss-20b")]):
        component(ax, 2.5 + k * 12.4, 3.0, 11.4, 10.6, t, d, "white", "#c2185b", ts=7.0, ds=6.4)

    # side column: DevOps and outputs
    band(ax, 79.5, 64, 19.5, 68, "DevOps", "#ede7f6", "#4527a0", "D")
    for k, (t, d) in enumerate([("GitHub repo", "feature branches\n+ pull requests"), ("GitHub Actions", "ruff lint and full\ntest run on each PR"),
                                ("74 pytest tests", "schemas 29 · services 29\nAPI 15 · UI 1"),
                                ("Streamlit Cloud", "Python 3.12\none-click deploy"), ("Secrets", ".env / st.secrets\nnever committed")]):
        component(ax, 80.8, 117.4 - k * 12.6, 16.9, 10.6, t, d, "white", "#5e35b1", ts=7.0, ds=6.0)
    band(ax, 79.5, 1.5, 19.5, 61, "Outputs", "#fffde7", "#f57f17", "O")
    for k, (t, d) in enumerate([("PDF report", "14 sections\n+ figures"), ("JSON report", "machine-readable\nfull result"),
                                ("CSV export", "rows with\nsource labels"), ("PNG figures", "8 overlays\nand charts"),
                                ("History", "analyses stored\nin SQLite")]):
        component(ax, 80.8, 47.5 - k * 11.0, 16.9, 9.6, t, d, "white", "#f9a825", ts=7.0, ds=6.0)

    # flows between layers
    blue = "#1565c0"
    arrow(ax, [(20.0, 122.4), (32.0, 115.5)], blue, 1.3)
    text(ax, 30.0, 118.6, "browser", 6.2, blue, ha="left", style="italic")
    arrow(ax, [(45.0, 122.4), (60.0, 115.5)], blue, 1.3)
    text(ax, 56.0, 118.6, "HTTP / JSON", 6.2, blue, ha="left", style="italic")
    for x in (37.5, 73.0):
        arrow(ax, [(x, 89.7), (x, 82.3)], "#e65100", 1.3)
    text(ax, 39.3, 85.4, "run_analysis(config, ground truth, interpreter)", 6.3, "#e65100", ha="left", style="italic")
    arrow(ax, [(66.0, 75.1), (66.0, 68.7)], "#2e7d32", 1.3)
    text(ax, 67.0, 73.3, "one call per stage", 6.1, "#2e7d32", ha="left", style="italic")
    arrow(ax, [(40.0, 42.1), (40.0, 33.7)], "#00838f", 1.3)
    text(ax, 41.0, 40.2, "read / write", 6.2, "#00838f", ha="left", style="italic")
    arrow(ax, [(75.6, 42.1), (75.6, 13.6)], "#ad1457", 1.3)
    ax.text(74.3, 27.5, "library calls", fontsize=6.2, color="#ad1457", fontstyle="italic", rotation=90,
            ha="center", va="center", zorder=5)
    arrow(ax, [(77.5, 47.0), (80.8, 47.0)], "#f57f17", 1.3)
    arrow(ax, [(80.8, 100.0), (77.6, 100.0)], "#4527a0", 1.0, ls="--")
    save(fig, "arch_full.png")


# ------------------------------------------------------------------ swimlane activity diagram
LANES = [("Researcher\n(user)", "#e3f2fd", "#1e88e5"), ("Web interface\n(Streamlit / FastAPI)", "#f3e5f5", "#8e24aa"),
         ("Pipeline orchestrator\n(pipeline.py)", "#fff3e0", "#fb8c00"), ("Analysis services\n(services/*.py)", "#e8f5e9", "#43a047"),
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
             (53.5, "4 Detect: top-hat →\nthreshold → contours", f"{det['total']:,} detections\nbox · score · shape"),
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
