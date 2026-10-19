"""Full-page diagrams for the report: aerial isometric project architecture and a swimlane activity (data-flow) diagram.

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
from matplotlib.patches import PathPatch  # noqa: E402
from matplotlib.font_manager import FontProperties  # noqa: E402
from matplotlib.textpath import TextPath  # noqa: E402
from matplotlib.transforms import Affine2D  # noqa: E402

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


# ------------------------------------------------------------------ architecture (aerial isometric)
C30 = 0.8660254
INK = "white"
SANS = FontProperties(family="Arial", weight="bold")
CELL, BLOCK = 6.5, 5.2  # plan grid: one component per cell, block footprint inside it


class Iso:
    """True isometric projection onto the page; draw order = painter's order (back to front)."""

    def __init__(self, ax, u0, v0):
        self.ax, self.u0, self.v0, self.z = ax, u0, v0, 10.0

    def p(self, x, y, z=0.0):
        return self.u0 + (x - y) * C30, self.v0 - (x + y) * 0.5 + z

    def next(self):
        self.z += 1.0
        return self.z

    def face(self, pts, z, fc="black", ec="none", lw=0.0):
        self.ax.add_patch(Polygon([self.p(*q) for q in pts], closed=True, fc=fc, ec=ec, lw=lw, zorder=z))

    def line(self, a, b, z, lw=0.22, alpha=0.55):
        (u1, v1), (u2, v2) = self.p(*a), self.p(*b)
        self.ax.plot([u1, u2], [v1, v2], color=INK, lw=lw, alpha=alpha, zorder=z, solid_capstyle="butt")

    def prism(self, x0, y0, z0, dx, dy, dz, grid=(1.3, 1.0), top_grid=None, glass=None, parapet=False):
        """Box with visible top, front-left (y = y1) and front-right (x = x1) faces, tiled like a facade."""
        z = self.next()
        x1, y1, z1 = x0 + dx, y0 + dy, z0 + dz
        left = [(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)]
        right = [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)]
        top = [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        self.face(left, z, "#060606")
        self.face(right, z, "#141414")
        self.face(top, z, "black")
        sx, sz = grid
        k = x0 + sx
        while k < x1 - 1e-6:
            self.line((k, y1, z0), (k, y1, z1), z + 0.1)
            k += sx
        k = y0 + sx
        while k < y1 - 1e-6:
            self.line((x1, k, z0), (x1, k, z1), z + 0.1)
            k += sx
        k = z0 + sz
        while k < z1 - 1e-6:
            self.line((x0, y1, k), (x1, y1, k), z + 0.1)
            self.line((x1, y0, k), (x1, y1, k), z + 0.1)
            k += sz
        if top_grid:
            k = x0 + top_grid
            while k < x1 - 1e-6:
                self.line((k, y0, z1), (k, y1, z1), z + 0.1, 0.18, 0.28)
                k += top_grid
            k = y0 + top_grid
            while k < y1 - 1e-6:
                self.line((x0, k, z1), (x1, k, z1), z + 0.1, 0.18, 0.28)
                k += top_grid
        for fx0, fx1, fz0, fz1 in glass or []:  # bright glazing panels on the front-left face
            self.face([(x0 + fx0 * dx, y1, z0 + fz0 * dz), (x0 + fx1 * dx, y1, z0 + fz0 * dz),
                       (x0 + fx1 * dx, y1, z0 + fz1 * dz), (x0 + fx0 * dx, y1, z0 + fz1 * dz)], z + 0.15, "white")
        for poly in (left, right, top):
            self.face(poly, z + 0.2, "none", INK, 0.7)
        if parapet:
            i = 0.45
            self.face([(x0 + i, y0 + i, z1), (x1 - i, y0 + i, z1), (x1 - i, y1 - i, z1), (x0 + i, y1 - i, z1)],
                      z + 0.2, "none", INK, 0.35)
        return z + 0.3

    def roof_label(self, x0, y0, z1, num, name, zo):
        cu, cv = self.p(x0 + BLOCK / 2, y0 + BLOCK / 2, z1)
        self.ax.add_patch(Circle((cu, cv + 1.05), 0.88, fc="white", ec="none", zorder=zo))
        self.ax.text(cu, cv + 1.02, str(num), fontsize=5.2, color="black", fontweight="bold", ha="center",
                     va="center", zorder=zo + 0.05, family="Arial")
        size = 5.1 if len(name) <= 7 else max(4.2, 5.1 - 0.3 * (len(name) - 7))  # keep long names on the roof
        self.ax.text(cu, cv - 0.85, name, fontsize=size, color=INK, ha="center", va="center", zorder=zo + 0.05,
                     family="Arial")

    def sign(self, s, plane, origin, length, h, zo, max_h=None):
        """Text painted on a vertical face. plane 'x': runs along +x on a face y = const;
        plane '-y': runs along -y on a face x = const. origin = (x, y, z) of the text's lower-left corner."""
        tp = TextPath((0, 0), s, size=1, prop=SANS)
        ext = tp.get_extents()
        h = min(h, length / ext.width) if ext.width else h
        x, y, z = origin
        a, b = self.p(x, y, z)
        if plane == "x":
            m = [[h * C30, 0, a], [-h * 0.5, h, b], [0, 0, 1]]
        else:
            m = [[h * C30, 0, a], [h * 0.5, h, b], [0, 0, 1]]
        path = Affine2D(m).transform_path(tp)
        self.ax.add_patch(PathPatch(path, fc=INK, ec="none", zorder=zo))


def architecture():
    fig, ax = canvas()
    fig.patch.set_facecolor("black")
    ax.set_facecolor("black")
    ax.add_patch(plt.Rectangle((0, 0), W, H, fc="black", zorder=0))
    ax.text(50, 136.6, "P R O J E C T    A R C H I T E C T U R E", fontsize=14, color=INK, fontweight="bold",
            ha="center", va="center", family="Arial")
    ax.text(50, 132.6, "Computational Framework for Automated Semen Analysis and Clinical Report Generation",
            fontsize=7.6, color="#bdbdbd", ha="center", va="center", style="italic", family="Arial")
    iso = Iso(ax, 56.5, 110.0)

    # terraces: (sign, plinth x-range, y start, rows, top z, block height, rows of component names)
    terraces = [
        ("L1  USERS AND CLIENTS", (9.75, 29.25), 0.0, 18, 3.5,
         [(0, ["Researcher", "Developer", "Reader"])]),
        ("L2  PRESENTATION  ·  STREAMLIT 4–9  ·  FASTAPI 10–15", (0.0, 39.0), 9.0, 15, 3.0,
         [(0, ["Sidebar", "Input", "Live run", "/videos", "/analysis", "/reports"]),
          (0, ["Results", "Download", "History", "Jobs", "Swagger", "Errors"])]),
        ("L3  ORCHESTRATION  ·  pipeline.py", (0.0, 39.0), 24.5, 12, 3.0,
         [(0.5, ["Config", "Stages", "Progress", "Isolation", "Settings"])]),
        ("L4  ANALYSIS SERVICES  ·  backend/app/services", (0.0, 39.0), 33.5, 9, 3.0,
         [(0, ["video", "preproc", "detection", "tracking", "motility", "morph"]),
          (0, ["metrics", "visual", "llm", "reporting", "persist", "storage"])]),
        ("L5  DATA AND MODELS", (0.0, 39.0), 49.0, 6, 2.6,
         [(0.5, ["Schemas", "Models", "SQLite", "Files", "Sample"])]),
        ("L6  EXTERNAL LIBRARIES AND SERVICES", (0.0, 39.0), 58.0, 3, 2.6,
         [(0, ["OpenCV", "NumPy", "Matplotlib", "ReportLab", "httpx", "Groq"])]),
    ]
    # L2 numbering: Streamlit 4–9 then FastAPI 10–15, laid out as 3 + 3 columns over two rows
    l2_numbers = [[4, 5, 6, 10, 11, 12], [7, 8, 9, 13, 14, 15]]
    num = 1
    for li, (label, (xa, xb), y0, ztop, hb, rows) in enumerate(terraces):
        depth = len(rows) * CELL
        zo = iso.prism(xa, y0, 0, xb - xa, depth, ztop, grid=(1.3, 1.0), top_grid=1.3)
        iso.sign(label, "x", (xa + 0.9, y0 + depth, ztop - 2.55), xb - xa - 1.8, 1.55, zo)
        for ri, (offset, names) in enumerate(rows):
            ry = y0 + ri * CELL
            glass = [(0.12, 0.38, 0.15, 0.85), (0.62, 0.88, 0.15, 0.85)] if li == 2 else None
            for i, name in enumerate(names):
                bx = xa + (offset + i) * CELL + (CELL - BLOCK) / 2
                by = ry + (CELL - BLOCK) / 2
                z = iso.prism(bx, by, ztop, BLOCK, BLOCK, hb, grid=(0.65, 0.75), glass=glass, parapet=True)
                n = l2_numbers[ri][i] if li == 1 else num
                iso.roof_label(bx, by, ztop + hb, n, name, z)
                num = max(num, n + 1)
        if li == 1:  # divider between the Streamlit and FastAPI halves
            iso.line((3 * CELL, y0, ztop), (3 * CELL, y0 + depth, ztop), zo + 0.05, 0.9, 0.9)

    # Outputs pavilion (front right): five blocks along y on a low plinth
    zo = iso.prism(44.0, 34.0, 0, CELL, 5 * CELL, 2.0, grid=(1.3, 1.0), top_grid=1.3)
    iso.sign("O  OUTPUTS", "-y", (44.0 + CELL, 34.0 + 5 * CELL - 0.8, 0.3), 5 * CELL - 1.6, 1.4, zo)
    for i, name in enumerate(["PDF", "JSON", "CSV", "PNG", "History"]):
        bx, by = 44.0 + (CELL - BLOCK) / 2, 34.0 + i * CELL + (CELL - BLOCK) / 2
        z = iso.prism(bx, by, 2.0, BLOCK, BLOCK, 2.6, grid=(0.65, 0.75), parapet=True)
        iso.roof_label(bx, by, 4.6, 49 + i, name, z)

    # DevOps tower (back right): five stacked floors on a base, each floor one component
    tx, ty, tw = 42.0, 2.0, 9.0
    zo = iso.prism(tx - 0.6, ty - 0.6, 0, tw + 1.2, tw + 1.2, 1.5, grid=(1.3, 0.75))
    for i, name in enumerate(["GitHub repo", "Actions CI", "74 tests", "Cloud", "Secrets"]):
        z0 = 1.5 + i * 6.4
        zf = iso.prism(tx, ty, z0, tw, tw, 6.4, grid=(0.75, 0.8), glass=[(0.06, 0.94, 0.62, 0.8)],
                       parapet=(i == 4))
        iso.sign(f"{44 + i}  {name.upper()}", "x", (tx + 0.6, ty + tw, z0 + 1.0), tw - 1.2, 1.25, zf)
    tu, tv = iso.p(tx + tw / 2, ty + tw / 2, 1.5 + 5 * 6.4)
    ax.text(tu, tv + 4.2, "D   DEVOPS", fontsize=8, color=INK, fontweight="bold", ha="center", family="Arial",
            zorder=200)

    # drawing caption and north arrow, as on an architectural sheet
    ax.add_patch(Polygon([(88.0, 66.0), (91.5, 58.0), (89.4, 59.6), (88.4, 55.8)], closed=True, fc="none",
                         ec=INK, lw=0.9, zorder=200))
    ax.add_patch(Polygon([(88.0, 66.0), (89.4, 59.6), (91.5, 58.0)], closed=True, fc=INK, ec=INK, lw=0.6, zorder=200))
    ax.text(98.5, 51.4, "AERIAL  ISOMETRIC  FROM  SOUTHEAST", fontsize=6.6, color=INK, ha="right",
            family="Arial", zorder=200)

    # key: every numbered block with what it does
    ax.plot([2, 98], [48.6, 48.6], color=INK, lw=0.6)
    ax.text(2, 46.6, "KEY", fontsize=7.4, color=INK, fontweight="bold", family="Arial", va="center")
    cols = [
        [("L1  USERS AND CLIENTS", None), (1, "Researcher / lab user — browser, no coding"),
         (2, "Developer / other system — HTTP + JSON"), (3, "Report reader — guide, reviewer (PDF)"),
         ("L2  STREAMLIT APP  (streamlit_app.py)", None), (4, "Sidebar — fps, frames, start, thresholds"),
         (5, "Input & metadata — sample or upload ≤ 200 MB"), (6, "Live run — progress bar + 11-row stage table"),
         (7, "Result tabs (7) — detection … evaluation"), (8, "Downloads — PDF · JSON · CSV"),
         (9, "Session history — earlier runs"), ("L2  FASTAPI BACKEND  (main.py)", None),
         (10, "/api/videos — upload, validate, metadata"), (11, "/api/analysis — create, status, results"),
         (12, "/api/reports — generate, interpret, PDF/CSV"), (13, "Background jobs — utils/jobs.py"),
         (14, "Swagger UI /docs — interactive API docs"), (15, "Error handling — ApiError → JSON code"),
         ("D  DEVOPS", None), (44, "GitHub repo — branches + pull requests"),
         (45, "GitHub Actions — ruff lint + full test run"), (46, "74 pytest tests — schemas, services, API, UI"),
         (47, "Streamlit Community Cloud — Python 3.12"), (48, "Secrets — .env / st.secrets, never committed")],
        [("L3  ORCHESTRATION  (pipeline.py)", None), (16, "AnalysisConfig — fps, frames, thresholds"),
         (17, "11 stage records — status, timing, message"), (18, "Progress callback — live stage table"),
         (19, "Failure isolation — failed → rest skipped"), (20, "Settings — config.py · .env · st.secrets"),
         ("L4  ANALYSIS SERVICES  (services/)", None), (21, "video.py — validate, metadata, sampler"),
         (22, "preprocessing.py — grey, blur, CLAHE, MOG2"), (23, "detection.py — top-hat detector + YOLO slot"),
         (24, "tracking.py — centroid tracker, VCL, VSL"), (25, "motility.py — prog. / non-prog. / immotile"),
         (26, "morphology.py — area, AR, circularity"), (27, "metrics.py — P, R, F1, IoU, AP, MAE"),
         (28, "visualization.py — overlays, charts (PNG)"), (29, "llm.py — Groq client + template fallback"),
         (30, "reporting.py — 14 sections → PDF/JSON/CSV"), (31, "persistence.py — SQLModel tables"),
         (32, "storage.py — safe names, upload folders")],
        [("L5  DATA AND MODELS", None), (33, "Pydantic schemas — video, analysis, report"),
         (34, "Domain models — 10 typed, source-tagged"), (35, "SQLite — Video · Analysis · Stage · Report"),
         (36, "File storage — data/uploads, frames, cache"), (37, "Bundled sample — VISEM-Tracking 11 + GT"),
         ("L6  EXTERNAL LIBRARIES AND SERVICES", None), (38, "OpenCV — decode, filter, contours"),
         (39, "NumPy · pandas — arrays and tables"), (40, "Matplotlib — charts and overlays"),
         (41, "ReportLab — PDF layout"), (42, "httpx — HTTP client for the LLM"),
         (43, "Groq LLM API — openai/gpt-oss-20b"), ("O  OUTPUTS", None),
         (49, "PDF report — 14 sections + figures"), (50, "JSON report — full machine-readable result"),
         (51, "CSV export — rows with source labels"), (52, "PNG figures — 8 overlays and charts"),
         (53, "History — analyses stored in SQLite")],
    ]
    for ci, col in enumerate(cols):
        x, y = 2 + ci * 32.6, 43.4
        for num_or_head, txt in col:
            if txt is None:
                ax.text(x, y, num_or_head, fontsize=6.0, color=INK, fontweight="bold", family="Arial", va="center")
            else:
                ax.add_patch(Circle((x + 0.9, y), 0.82, fc="white", ec="none"))
                ax.text(x + 0.9, y - 0.02, str(num_or_head), fontsize=4.6, color="black", fontweight="bold",
                        ha="center", va="center", family="Arial")
                ax.text(x + 2.4, y, txt, fontsize=5.5, color="#d9d9d9", family="Arial", va="center")
            y -= 1.75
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
