"""Build the minor-project report (.docx) from measured results and figures in docs/report/assets/.

Usage: python scripts/report/build_report.py [assets_dir] [output.docx]
Then run scripts/report/finalize_docx.py (Windows + Word) to fill in the table of contents.
"""

import json
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
A = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "report" / "assets"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "docs" / "report" / "Semen_Analysis_Minor_Project_Report.docx"

RES = json.loads((A / "result.json").read_text(encoding="utf-8"))
EXT = json.loads((A / "extra.json").read_text())
# Trained detector, improvement study, tracking and lab comparison: each file is written by the script named
# in its chapter, and every number below is read from them.
EVAL = json.loads((ROOT / "weights" / "evaluation.json").read_text())
CLIN = json.loads((ROOT / "docs" / "clinical-validation.json").read_text(encoding="utf-8"))
CAL = json.loads((ROOT / "docs" / "motility-calibration.json").read_text(encoding="utf-8"))
TRKE = json.loads((ROOT / "docs" / "tracking-evaluation.json").read_text(encoding="utf-8"))
RUNS = ROOT / "training" / "runs"
STUDY = {e: {"val": json.loads((RUNS / e / "scores.json").read_text()),
             "test": json.loads((RUNS / e / "test_scores_sealed.json").read_text())}
         for e in ("E1", "E2", "E3", "E4", "E7", "E6", "E9", "E11", "E11b")}
FONT = "Times New Roman"
TITLE = "A Computational Framework for Automated Semen Analysis and Clinical Report Generation"
GUIDE, GUIDE_DESIG = "Dr. A. K. Jaiswal", "Associate Professor"
STUDENTS = [("Jaivardhan Singh", "A023167023049"), ("Divyansh Bagasi", "A023167023055")]
DATE = "01-11-2026"

doc = Document()
_fig = [0]
_tab = [0]


# ---------------------------------------------------------------- styles
def _font(obj, size=None, bold=None, italic=None):
    f = obj.font
    f.name = FONT
    el = obj.element if hasattr(obj, "element") else obj._element
    rpr = el.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for k in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(k), FONT)
    for k in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rfonts.get(qn(k)) is not None:
            del rfonts.attrib[qn(k)]
    if size:
        f.size = Pt(size)
    if bold is not None:
        f.bold = bold
    if italic is not None:
        f.italic = italic
    f.color.rgb = RGBColor(0, 0, 0)


normal = doc.styles["Normal"]
_font(normal, 12)
normal.paragraph_format.line_spacing = 1.5
normal.paragraph_format.space_after = Pt(6)
normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
for name, size in (("Heading 1", 14), ("Heading 2", 12)):
    st = doc.styles[name]
    _font(st, size, bold=True, italic=False)
    st.paragraph_format.space_before = Pt(14 if name == "Heading 1" else 8)
    st.paragraph_format.space_after = Pt(6)
    st.paragraph_format.keep_with_next = True
    st.paragraph_format.line_spacing = 1.15
    st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
for name in ("List Bullet", "Caption"):
    _font(doc.styles[name], 12, italic=False)
_font(doc.styles["Caption"], 11, bold=False, italic=False)

sec = doc.sections[0]
sec.page_width, sec.page_height = Inches(8.5), Inches(11)
sec.left_margin = sec.right_margin = Inches(1.1)
sec.top_margin, sec.bottom_margin = Inches(1.0), Inches(0.9)


# ---------------------------------------------------------------- helpers
def add_field(par, instr, placeholder=""):
    def fld(kind):
        r = par.add_run()
        fc = OxmlElement("w:fldChar")
        fc.set(qn("w:fldCharType"), kind)
        r._r.append(fc)
        return r

    r1 = fld("begin")
    r2 = par.add_run()
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = f" {instr} "
    r2._r.append(it)
    r3 = fld("separate")
    r4 = par.add_run(placeholder)
    r5 = fld("end")
    for r in (r1, r2, r3, r4, r5):
        _font(r)
    return r4


def runs(par, text, size=None, bold_all=False):
    """Plain text with **bold** spans."""
    for i, part in enumerate(text.split("**")):
        if part:
            _font(par.add_run(part), size, bold=bold_all or i % 2 == 1)
    return par


def P(text, align=None, size=None, bold=False, space_after=None):
    p = runs(doc.add_paragraph(), text, size, bold)
    if align is not None:
        p.alignment = align
    if space_after is not None:
        p.paragraph_format.space_after = Pt(space_after)
    return p


def C(text, size=12, bold=False, after=4):
    return P(text, WD_ALIGN_PARAGRAPH.CENTER, size, bold, after)


def H1(text, center=False):
    h = doc.add_heading(text, level=1)
    if center:
        h.alignment = WD_ALIGN_PARAGRAPH.CENTER
        h.paragraph_format.space_after = Pt(18)
    return h


def H2(text):
    return doc.add_heading(text, level=2)


def H3(text):
    p = runs(doc.add_paragraph(), text, bold_all=True)
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_after = Pt(2)
    return p


def bullets(items):
    for it in items:
        p = runs(doc.add_paragraph(style="List Bullet"), it)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.keep_with_next = False
        p.paragraph_format.keep_together = False
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY


def caption(kind, text):
    p = doc.add_paragraph(style="Caption")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    counter = _fig if kind == "Figure" else _tab
    counter[0] += 1
    _font(p.add_run("Fig " if kind == "Figure" else "Table "), 11)
    add_field(p, f"SEQ {kind} \\* ARABIC", str(counter[0]))
    _font(p.add_run(f": {text}"), 11)
    p.paragraph_format.space_after = Pt(10 if kind == "Figure" else 4)
    p.paragraph_format.space_before = Pt(2 if kind == "Figure" else 8)
    if kind == "Table":
        p.paragraph_format.keep_with_next = True
    return p


def FIG(name, cap, width=6.0, max_h=7.6):
    w, h = Image.open(A / name).size
    width = min(width, max_h * w / h)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.0
    p.add_run().add_picture(str(A / name), width=Inches(width))
    caption("Figure", cap)


def _shade(cell, color):
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    cell._tc.get_or_add_tcPr().append(shd)


def _cell(cell, text, size, bold=False):
    cell.text = ""
    p = runs(cell.paragraphs[0], str(text), size, bold)
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.space_after = Pt(2)


def TABLE(cap, header, rows, widths=None, size=10):
    caption("Table", cap)
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(header):
        _cell(t.rows[0].cells[i], h, size, True)
        _shade(t.rows[0].cells[i], "D9E2F3")
    th = OxmlElement("w:tblHeader")
    th.set(qn("w:val"), "true")
    t.rows[0]._tr.get_or_add_trPr().append(th)
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            _cell(cells[i], v, size)
    if widths:
        for row in t.rows:
            for i, wd in enumerate(widths):
                row.cells[i].width = Inches(wd)
    for row in t.rows:
        cs = OxmlElement("w:cantSplit")
        cs.set(qn("w:val"), "true")
        row._tr.get_or_add_trPr().append(cs)
    for c in t.rows[0].cells:  # never leave a header row alone at the bottom of a page
        for par in c.paragraphs:
            par.paragraph_format.keep_with_next = True
    if len(rows) <= 10:  # keep short tables on one page
        for row in t.rows[:-1]:
            for c in row.cells:
                for par in c.paragraphs:
                    par.paragraph_format.keep_with_next = True
    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(2)
    sp.paragraph_format.line_spacing = 1.0
    return t


def page_break():
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def new_section(fmt, start=1):
    s = doc.add_section(WD_SECTION.NEW_PAGE)
    pg = OxmlElement("w:pgNumType")
    pg.set(qn("w:fmt"), fmt)
    pg.set(qn("w:start"), str(start))
    s._sectPr.append(pg)
    s.footer.is_linked_to_previous = False
    fp = s.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_field(fp, "PAGE", "1")
    return s


def f3(x):
    return f"{x:.3f}"


det, trk, mot, mor = RES["detection"], RES["tracking"], RES["motility"], RES["morphology"]
ev = RES["evaluation"]["detection"]
mc = RES["evaluation"]["motility_comparison"]
tune, hold = EXT["tuning"], EXT["heldout"]  # classical baseline, tuned on frames 0-699
iou_s, thr_s, ker_s = EXT["iou_sweep"], EXT["threshold_sweep"], EXT["kernel_sweep"]
yh = EVAL["splits"]["held_out"]
y_full, c_full = yh["full_frame"]["trained_yolo11s"], yh["full_frame"]["classical_baseline"]
y_int, c_int = yh["interior_20px"]["trained_yolo11s"], yh["interior_20px"]["classical_baseline"]
cs = CLIN["summary"]
cal_err = CAL["mean_error_pp"]


def sgn(x):
    """Signed number with a typographic minus, which Word does not break across lines."""
    return f"{x:+.1f}".replace("-", "−")


_mads = [cs[k]["mean_abs_diff_pp"] for k in ("progressive", "non_progressive", "immotile")]


def test_f1(e):
    return STUDY[e]["test"]["test"]["macro"]["f1_interior"]


def val_f1(e):
    return STUDY[e]["val"]["val"]["macro"]["f1_interior"]


def _v11(e):
    """Interior F1 of a study run on the video-11 benchmark (training/evaluate.py output saved with the run)."""
    v = json.loads((RUNS / e / "eval_video11.json").read_text())["splits"]["held_out"]
    return v["interior_20px"]["trained_yolo11s"]["f1"]


def trk_total(src, model, dist=25):
    vs = TRKE["videos"].values()
    return (sum(v[f"{src}/{model}/{dist}"]["id_switches"] for v in vs),
            sum(v[f"{src}/{model}/{dist}"]["idf1"] for v in vs) / len(vs))

# ================================================================ TITLE PAGE
C("Project Report", 13, after=2)
C("On", 13, after=10)
C(TITLE.upper(), 15, True, after=12)
C("Submitted to", 12, after=2)
C("Amity University Uttar Pradesh", 13, True, after=10)
lp = doc.add_paragraph()
lp.alignment = WD_ALIGN_PARAGRAPH.CENTER
lp.add_run().add_picture(str(A / "logo.png"), width=Inches(1.7))
C("In partial fulfilment of the requirements for the award of the degree of", 12, after=2)
C("Bachelor of Technology", 12, after=0)
C("in", 12, after=0)
C("Computer Science and Engineering", 12, after=0)
C("by", 12, after=4)
for n, e in STUDENTS:
    C(f"{n} ({e})", 12, True, after=0)
C("", after=4)
C("Under the guidance of:", 12, after=0)
C(GUIDE, 12, True, after=0)
C(GUIDE_DESIG, 12, after=12)
C("AMITY SCHOOL OF ENGINEERING AND TECHNOLOGY", 12, after=0)
C("AMITY UNIVERSITY UTTAR PRADESH", 12, after=0)
C("NOIDA, 201303", 12, after=0)

# ================================================================ FRONT MATTER (roman numbers)
new_section("lowerRoman", 1)
H1("DECLARATION", center=True)
P("We, Jaivardhan Singh and Divyansh Bagasi, students of B.Tech CSE (Data Science), hereby declare that the project "
  f"titled “{TITLE}” which is submitted by us to the Department of Amity School of Engineering and Technology, "
  "Amity University Uttar Pradesh, Noida, in partial fulfilment of the requirement for the award of the degree of "
  "Bachelor of Technology in CSE (Data Science), has not previously formed the basis for the award of any degree, "
  "diploma or other similar title or recognition.")
P("We further declare that the software, experiments, figures and results presented in this report were produced by us "
  "during the project. Published works, datasets and tools that we used are acknowledged in the text and listed in the "
  "references.")
P("")
P("Noida", space_after=2)
P(f"Date: {DATE}", space_after=2)
P("Name: Jaivardhan Singh, Divyansh Bagasi", space_after=2)
P("Signature of Students -")

page_break()
H1("CERTIFICATE", center=True)
P("On the basis of the declaration submitted by Jaivardhan Singh and Divyansh Bagasi, students of B.Tech CSE (Data "
  f"Science), I hereby certify that the project titled “{TITLE}”, which is submitted to the Department of ASET, "
  "Amity University Uttar Pradesh, Noida, in partial fulfilment of the requirement for the award of the degree of Bachelor "
  "of Technology in CSE (Data Science), is an original contribution to existing knowledge and a faithful record of work "
  "carried out by them under my guidance and supervision.")
P("To the best of my knowledge this work has not been submitted in part or in full for any Degree or Diploma to this "
  "University or elsewhere.")
P("")
P("Noida", space_after=2)
P(f"Date: {DATE}")
P("")
for line in (GUIDE, GUIDE_DESIG, "Department of Computer Science and Engineering",
             "Amity School of Engineering and Technology", "Amity University Uttar Pradesh, Noida"):
    P(line, WD_ALIGN_PARAGRAPH.RIGHT, space_after=0)

page_break()
H1("ACKNOWLEDGEMENT", center=True)
P(f"In the accomplishment of our minor project on “{TITLE}”, we would like to convey our gratitude to Amity "
  "University, Noida for giving us this opportunity. The project pushed us into an area we had not worked in before, "
  "the meeting point of computer vision and reproductive health, and it helped us learn many new concepts and update "
  "our knowledge in a practical way.")
P(f"We owe a special thanks to our faculty guide, {GUIDE}, for the regular guidance, the honest feedback on our "
  "progress reports and the many suggestions that shaped the direction of this work. The advice to measure our "
  "results against real expert annotations, instead of only showing pictures, changed the way we evaluated the "
  "whole system.")
P("We are also thankful to the researchers who made the VISEM and VISEM-Tracking datasets openly available. Without "
  "the expert-annotated videos it would not have been possible to check how accurate our detector actually is. We also "
  "thank the open-source communities behind OpenCV, NumPy, Streamlit, FastAPI and ReportLab, whose free tools form the "
  "base of our software.")
P("Finally, we thank our families and friends for their patience and support during the long evenings of coding, "
  "debugging and writing that went into this project.")
P("")
for n, e in STUDENTS:
    P(f"**{n} ({e[-3:]})**", space_after=0)
P("B.Tech CSE (DS)")

page_break()
H1("TABLE OF CONTENTS", center=True)
add_field(doc.add_paragraph(), 'TOC \\o "1-2" \\h \\z \\u', "Right-click and choose Update Field to build the table of contents.")
page_break()
H1("ABSTRACT", center=True)
P("Semen analysis is one of the first tests ordered when a couple has difficulty conceiving. In most laboratories it is "
  "still done by a trained person looking down a microscope, counting cells and judging by eye how well they swim. "
  "This is slow, and two people looking at the same sample often reach different answers. In this project we built a "
  "computational framework that takes a phase-contrast microscopy video of a semen sample and, without any manual "
  "counting, produces a structured report describing how many sperm heads were seen, how they moved and what their "
  "heads looked like.")
P("The framework is an eleven-stage pipeline: video validation, frame sampling, preprocessing, sperm-head detection, "
  "tracking, motility analysis, morphology analysis, statistics and evaluation, visualisation, an optional AI-written "
  "interpretation and finally a 14-section report exported as PDF, JSON and CSV. Detection uses a YOLO11s neural "
  "network that we fine-tuned on the 20 expert-annotated VISEM-Tracking videos with free cloud GPUs and run on the CPU "
  "through ONNX Runtime; a classical white top-hat detector is kept as the baseline and as a fallback. Tracking links "
  "detections between frames by nearest centroid, and motility is decided from the curvilinear velocity (VCL), "
  "straight-line velocity (VSL) and straightness of each track. The whole pipeline is available through a Streamlit web "
  "application and through a FastAPI REST backend.")
P("On held-out frames of VISEM-Tracking video 11, which the model never saw in training, the trained detector reached "
  f"a precision of {f3(y_full['precision'])}, a recall of {f3(y_full['recall'])} and an F1-score of {f3(y_full['f1'])} "
  f"({f3(y_int['f1'])} away from the frame edges), against {f3(c_full['f1'])} for the classical baseline. A controlled "
  "study of eight further training changes, decided on three validation videos and tested once on three unseen "
  f"participants, kept the recipe at a test F1 of {f3(test_f1('E1'))}. On the bundled clip the pipeline formed "
  f"{trk['valid_tracks']} usable tracks, and its motility percentages were within {mc['mae_pp']} percentage points of "
  "the same rules applied to the expert tracks. Run on all 20 annotated videos and compared with the laboratory's own "
  "semen analysis of the same participants, the app's motility followed the laboratory (correlation "
  f"{cs['progressive']['pearson_r']} for progressive and {cs['immotile']['pearson_r']} for immotile sperm, about "
  f"{cs['progressive']['mean_abs_diff_pp']:.0f} percentage points apart on average), while its image-derived "
  "morphology showed no agreement with stained-smear morphology. The project is a research prototype and not a "
  "clinical device, but it shows that a transparent, testable and fully automatic semen analysis pipeline can be built "
  "with open tools and honestly measured against expert labels and laboratory results.")
P("**Keywords:** semen analysis, computer vision, sperm tracking, motility, CASA, VISEM-Tracking, Streamlit, report generation.")

# ================================================================ MAIN BODY (arabic numbers)
new_section("decimal", 1)
# The two full-page diagrams open the main text: a section break already starts a fresh page here,
# so they never leave a half-empty page behind them (Word cannot float a full-page picture).
H1("SYSTEM OVERVIEW", center=True)
FIG("arch_full.png", "System architecture: clients, interfaces, the 11-stage orchestrator, services, data, external services, DevOps and outputs", 6.3, max_h=7.95)
FIG("dataflow.png", "Data flow of one analysis as an activity diagram with swimlanes", 6.3, max_h=8.45)
H1("1. INTRODUCTION")
H2("1.1 Background and Motivation")
P("Infertility affects a large number of couples worldwide, and a male factor is involved in a large share of the cases "
  "[2]. The basic test for the male partner is the semen analysis, whose procedure is described in the World Health "
  "Organization laboratory manual [1]. The manual asks the technician to look at a drop of semen under the microscope "
  "and estimate, among other things, what fraction of the sperm are swimming forward (progressive), what fraction are "
  "moving without making progress (non-progressive) and what fraction are not moving at all (immotile). The shape of the "
  "sperm heads is also assessed.")
P("Doing this by eye has well-known problems. Sperm move fast and in every direction, so following individual cells is "
  "tiring. Counting a few hundred cells takes time, and the result depends on the experience of the person doing it. "
  "Computer-Assisted Sperm Analysis (CASA) systems were developed to solve exactly this, but they are expensive "
  "instruments and their results depend heavily on settings such as frame rate and detection thresholds [5, 6]. Human "
  "samples are also messy: they contain debris, clumps and other cells, which confuse simple counting programs [5].")
P("At the same time, the last few years have brought open datasets of sperm videos such as VISEM [3] and VISEM-Tracking "
  "[4], in which experts have drawn a box around every sperm head in every frame. These datasets make it possible for "
  "students like us to build an analysis system and, more importantly, to check it against expert labels instead of "
  "just trusting the output. This was the main motivation for our project: to build an end-to-end pipeline that a "
  "researcher could run on a video, that explains every number it produces, and whose accuracy we could actually "
  "measure.")
H2("1.2 Purpose of the Project")
P("The purpose of the project was not to replace a clinical laboratory. It was to design and build a complete, working "
  "framework that goes all the way from a raw video file to a readable report, and to be honest at every step about "
  "what is measured and what is only estimated by simple rules. We wanted the system to be usable by a person who does "
  "not program, so a web interface was part of the goal from the beginning. We also wanted every stage to be testable "
  "on its own, so that a mistake in one stage can be found without running everything.")
P("A second purpose was learning. Building the pipeline forced us to understand video decoding, image filtering, "
  "object tracking, kinematic measurements, evaluation metrics such as precision, recall and intersection over union, "
  "and the practical side of software engineering: databases, REST APIs, automated tests and continuous integration.")
P("Figure 1, on the first page of the main text, gives a one-page picture of the whole project. It reads from top "
  "to bottom, one coloured band per layer. At the top are the clients: a researcher in the browser, another program "
  "talking to the REST API, and the reader of the final report. The interfaces band holds the two front doors, the "
  "Streamlit app and the FastAPI backend, with their main screens and endpoints. Both call the same orchestrator, "
  "shown with the eleven pipeline stages as a flow strip together with the parts that manage them: the settings, the "
  "stage records, the live progress callback and the rule that one failed stage stops the rest. Below it are the "
  "twelve service modules that do the real work, and at the bottom the data and storage layer and the outside "
  "libraries and services. On the right, the DevOps panel shows how the code is tested and deployed, and the outputs "
  "panel lists everything the system produces.")
H2("1.3 Technical Overview")
H3("Video analysis")
P("A semen video is just a sequence of grey images. The VISEM recordings are 640×480 pixels at about 50 frames per "
  "second, so a 30-second clip has close to 1,500 frames. Loading all of them into memory at once is wasteful, so our "
  "system reads frames one by one and keeps only a sampled window, by default 300 frames at 10 frames per second.")
H3("Detection of sperm heads")
P("Under phase-contrast optics the sperm head shows up as a small bright spot surrounded by a darker background. The "
  "system's detector is YOLO11s [25], a one-stage object-detection network in the YOLO family [20]. We fine-tuned it on "
  "every fifth frame of the 20 expert-annotated VISEM-Tracking videos using two free NVIDIA T4 GPUs on Kaggle, exported "
  "it to the ONNX format and run it on an ordinary CPU with ONNX Runtime [29], so the app itself needs no GPU. Before "
  "the trained model, the project used a classical method that is still built in as the baseline and as a fallback "
  "when the model file is missing: the white top-hat transform [14] keeps small bright features, a threshold turns the "
  "result into black and white, and every connected blob of the right size is treated as one head. Comparing the two on "
  "the same frames shows how much training helps.")
H3("Tracking and motility")
P("To say whether a sperm is swimming we need to follow it over time. Our tracker links each detection to the nearest "
  "detection in the previous frame, as long as it is within 25 pixels, and allows a cell to disappear for up to two "
  "frames before its track is closed. From each track we compute the length of the curved path, the straight-line "
  "distance from start to end, and from these the speeds VCL and VSL and the straightness. Simple, clearly stated rules "
  "then sort every track into progressive, non-progressive or immotile.")
H3("Morphology, report and interpretation")
P("For the head shape we measure the area, aspect ratio, circularity and solidity of the detected blob and place it in "
  "one coarse category. All results are collected into a 14-section report. If an API key for the Groq language-model "
  "service is configured, the system also asks a large language model to write a short plain-English interpretation of "
  "the numbers; if the key is missing or the call fails, a clearly labelled template paragraph is used instead, so the "
  "report is always produced.")
H3("End-to-end data flow")
P("Figure 2, on the page after it, follows one video through the system as a UML activity diagram with five swimlanes: the researcher, "
  "the web interface, the pipeline orchestrator, the analysis services and the data stores. Rounded boxes are "
  "actions, yellow diamonds are decisions, and dashed boxes are the pieces of data each step produces, filled "
  "with the real values from our run on the bundled sample. Two decisions shape the path: whether expert "
  "annotations exist (only then is accuracy measured) and whether a working Groq key is configured (otherwise "
  "the labelled template is used). The red branches show what the user sees when a file is rejected or a stage "
  "fails.")
H2("1.4 Project Goals and Objectives")
P("The main goal was to build an automated, transparent and testable framework for semen video analysis and report "
  "generation. The specific objectives were:")
bullets([
    "Accept AVI, MP4 and MOV videos, reject corrupt or unsupported files with a clear message, and read the resolution, "
    "frame rate, frame count, codec and duration.",
    "Detect sperm heads in each sampled frame with a trained neural network, chosen and tested on videos it never saw, "
    "and compare it with a classical image-processing baseline.",
    "Link detections into tracks and compute CASA-style kinematics (path length, displacement, VCL, VSL, straightness).",
    "Classify motility with explicit, configurable thresholds and describe head shape with geometric features.",
    "Measure detection accuracy against expert annotations using precision, recall, F1, mean IoU and average precision, "
    "tracking accuracy against the annotated track identities, and motility and morphology against the laboratory's own "
    "semen analysis of the same participants.",
    "Produce charts, overlays and a 14-section report in PDF, JSON and CSV form, with an optional AI-written summary.",
    "Provide a Streamlit web app and a FastAPI backend that both run the same pipeline code.",
    "Cover formulas, edge cases, the pipeline, the API and the user interface with automated tests.",
    "Document limitations openly so that no output is mistaken for a clinical diagnosis.",
])

H1("2. SCOPE")
P("The scope of the project is a research prototype that analyses phase-contrast sperm microscopy videos and produces a "
  "structured report. Table 1 summarises what was included and what was deliberately left out. Keeping the scope "
  "realistic was important for a twelve-week project with two members.")
TABLE("Scope of the project", ["Included in scope", "Outside the scope"], [
    ["Video upload, validation and metadata extraction for AVI, MP4 and MOV files up to 200 MB", "Live capture directly from a microscope camera"],
    ["Sperm-head detection with a YOLO11s model trained on free cloud GPUs, with a classical detector as baseline and fallback", "Training on private clinical data or very large models that need a GPU to run"],
    ["Tracking, VCL, VSL and straightness in pixels per second", "Conversion to micrometres per second (needs microscope calibration)"],
    ["Rule-based motility classes and geometric head categories, both compared with laboratory results", "WHO/Kruger strict morphology grading and clinical diagnosis"],
    ["Accuracy against VISEM-Tracking expert boxes and track IDs, and comparison with VISEM's laboratory results for 20 participants", "Prospective clinical validation on new patient samples"],
    ["Concentration and viability reported as “not estimated”", "Estimating concentration (needs chamber depth) or viability (needs staining)"],
    ["PDF, JSON and CSV reports with an optional AI interpretation", "Integration with hospital record systems"],
    ["Streamlit web app, FastAPI backend, SQLite storage, automated tests", "Multi-user accounts, authentication and cloud scaling"],
], [3.15, 3.15])
P("Inside this scope the project covers the full path from input to output. A user can open the web app, choose the "
  "bundled sample or upload their own video, adjust the sampling rate and thresholds, watch all eleven stages run with "
  "live status, look at the overlays and charts, compare the result with expert annotations where they exist, and "
  "download the report. A developer can call the same pipeline through REST endpoints and store the results in a "
  "database.")

H1("3. LITERATURE REVIEW")
P("Before designing the system we studied work on manual semen analysis, CASA, sperm tracking, sperm morphology and "
  "public datasets. Table 2 compares the studies that influenced our design most.")
TABLE("Comparative analysis of existing research related to automated semen analysis", [
    "Ref.", "Method", "Modality", "What is analysed", "Dataset", "Reported outcome"], [
    ["[1]", "WHO laboratory manual (6th ed.)", "Manual microscopy", "Count, motility grades, morphology, vitality", "Reference procedures", "Standard methods; motility graded as progressive, non-progressive and immotile"],
    ["[5]", "Review of CASA technology", "Video", "Kinematics such as VCL, VSL, LIN", "Commercial CASA systems", "Limited success on human samples because of clumping and debris"],
    ["[6]", "Review of CASA capabilities", "Video", "Kinematics and their dependence on settings", "Literature", "Results depend strongly on frame rate and instrument settings"],
    ["[7]", "JPDAF multi-target tracking", "Time-lapse video", "Tracks of hundreds of sperm, motility over time", "Human sperm recordings", "Tracks cells swimming close together and through apparent collisions"],
    ["[3]", "Multimodal dataset", "Video + participant data", "Motility, morphology, participant data", "VISEM (85 participants)", "Open benchmark for sperm video analysis"],
    ["[4]", "Annotated tracking dataset", "Video", "Bounding boxes and track IDs of sperm", "VISEM-Tracking (20 videos of 30 s)", "Baseline detection results with a YOLOv5 model"],
    ["[8]", "CNNs and linear regression", "Video + participant data", "Prediction of motility and morphology", "VISEM", "Deep-learning predictions fast and consistent; participant data did not help"],
    ["[9]", "Deep neural network", "Still images", "Head, acrosome and vacuole abnormalities", "MHSMA", "Automatic morphology assessment of sperm images"],
    ["[10]", "Transfer learning (VGG16)", "Still images", "WHO head-shape classes", "HuSHeM, SCIAN", "High accuracy reported on HuSHeM, lower on SCIAN"],
    ["[11]", "Gold-standard dataset; 1-NN, naive Bayes, decision tree, SVM", "Still images", "Head shape with Hu, Zernike and Fourier descriptors", "SCIAN-MorphoSpermGS", "Large disagreement between experts; no descriptor clearly best"],
    ["[12]", "SORT: Kalman filter + Hungarian matching", "General video", "Online multi-object tracking", "MOT benchmark", "Simple linking can be fast and competitive"],
], [0.45, 1.2, 0.95, 1.25, 1.05, 1.5], size=10)
P("Three lessons from this review shaped our work. First, CASA results are only meaningful when the settings are known "
  "[5, 6], so our system shows every threshold it uses in the interface and in the report. Second, deep-learning methods "
  "[8–10] give strong results but need labelled data and graphics hardware for training. We first built a classical "
  "detector that needs neither, and later fine-tuned a YOLO11s model [20, 25] on the VISEM-Tracking boxes using free "
  "cloud GPUs, keeping the classical detector as the baseline. Third, the arrival of VISEM-Tracking [4] meant we could "
  "measure our detectors honestly against expert boxes using the same matching rules used in object-detection "
  "benchmarks [16]. Its authors also warn that many published scores mix frames of the same video between training "
  "and testing; we therefore always split by video.")
P("For tracking, the literature offers powerful probabilistic methods such as JPDAF [7] and Kalman-filter based trackers "
  "with optimal assignment [12, 13]. We started with a simpler greedy nearest-centroid linker because it is easy to "
  "explain and test, and because the review showed that simple linking can already be competitive [12]. Its main "
  "weakness, identity switches when two cells pass close to each other, is discussed openly in our limitations.")

H1("4. CONSTRAINTS")
P("Constraints are the limits within which the project had to be planned, built and evaluated. Some came from the data, "
  "some from our hardware and time, and some from the nature of medical software. Recognising them early helped us make "
  "honest design decisions instead of claiming more than the system can do.")
H3("Dataset and label constraints")
P("Expert annotations are expensive, so only a small part of the public data has bounding boxes: VISEM has videos of "
  "85 participants, but only 20 thirty-second videos have boxes (VISEM-Tracking). Every model therefore trains and is "
  "tested on the same 20 participants, split by video so that no participant appears in both. The bundled sample, the "
  "first 30 seconds of video 11 (57 annotated tracks, about 38 sperm per frame), was never used to train the shipped "
  "model and is the headline benchmark. We verified that the frames of our re-encoded MP4 line up with the annotation "
  "frames for frames 0–1399, so scoring on it is limited to those frames.")
H3("Computational constraints")
P("We worked on ordinary laptops without a dedicated GPU. All training ran on Kaggle's free notebooks (two NVIDIA T4 "
  "GPUs, a weekly quota of about 30 GPU hours, at most 12 hours per session), which limited how many experiments we "
  "could run; the app itself runs the trained model on the CPU. The free Streamlit Community Cloud tier has limited memory "
  "and caps uploads at 200 MB, while full VISEM recordings are 230–480 MB. For this reason the pipeline streams frames "
  "instead of loading the whole video, keeps only grayscale copies (about one third of the memory of colour frames) and "
  "analyses a sampled window of up to 600 frames.")
H3("Measurement constraints")
P("Clinical motility thresholds are written in micrometres per second, but converting pixels into micrometres requires "
  "the microscope magnification and a calibration slide, which the dataset does not give us. All speeds are therefore "
  "reported in pixels per second and the motility thresholds are our own, clearly marked as heuristic. In the same way, "
  "concentration needs the depth of the counting chamber and viability needs staining, so the system states that these "
  "two values are not estimated.")
H3("Ethical and safety constraints")
P("Because the subject is medical, a wrong number could mislead someone. Every screen and every report carries a "
  "research disclaimer, the language model is given only aggregated numbers (never images or identifiers), and it is "
  "instructed not to invent diagnoses or reference ranges.")

H1("5. REQUIREMENT ANALYSIS")
P("Requirement analysis defines what the prototype must do and which qualities make it reliable and useful. We wrote "
  "the requirements before coding and used them as a checklist during testing. Each requirement below maps to one or "
  "more modules in the code base.")
H2("5.1 Functional Requirements")
P("Table 3 lists the functional requirements, that is, what the system must be able to do.")
TABLE("Functional requirements", ["ID", "Requirement", "Description"], [[t.split(": ")[0], t.split(": ")[1], d] for t, d in [
    ("FR-1: Video input and validation", "The system shall accept AVI, MP4 and MOV files, check that a frame can be decoded and reject empty, corrupt or unsupported files with a readable error code."),
    ("FR-2: Metadata extraction", "The system shall report resolution, frame rate, frame count, codec, duration and file size, and shall mark the frame rate as assumed (50 fps) when the container does not report one."),
    ("FR-3: Frame sampling", "The system shall stream a contiguous window of frames at a chosen rate (5, 10, 15 or 25 fps) from a chosen start time, up to a configurable maximum, without loading the full video."),
    ("FR-4: Preprocessing", "The system shall provide grayscale conversion, Gaussian and median blur, CLAHE contrast enhancement, normalisation and MOG2 background subtraction."),
    ("FR-5: Detection", "The system shall detect sperm heads in every sampled frame and return a bounding box, centroid, area, contrast score and shape features for each detection."),
    ("FR-6: Tracking", "The system shall link detections across frames into tracks with stable identifiers, tolerating short gaps."),
    ("FR-7: Kinematics and motility", "The system shall compute path length, displacement, straightness, VCL, VSL and maximum speed for each track and classify it as progressive, non-progressive or immotile using thresholds shown to the user."),
    ("FR-8: Morphology", "The system shall compute area, perimeter, aspect ratio, circularity, convexity, solidity and equivalent diameter and assign one geometric category per tracked head."),
    ("FR-9: Evaluation", "When expert annotations exist, the system shall compute precision, recall, F1, mean IoU, average precision and count errors, and compare motility percentages with the expert tracks."),
    ("FR-10: Visualisation", "The system shall render detection overlays, trajectory overlays, motility and morphology charts, a VCL histogram, a count-per-frame chart and a precision–recall curve."),
    ("FR-11: AI interpretation", "The system shall optionally request a plain-language interpretation from the Groq API and fall back to a labelled template on any failure."),
    ("FR-12: Report export", "The system shall assemble a 14-section report and export it as PDF, JSON and CSV."),
    ("FR-13: Stage status", "The system shall show the status of each of the 11 stages (queued, processing, completed, warning, skipped or failed) with its duration and a message."),
    ("FR-14: API access", "The system shall expose upload, analysis, status, result and report endpoints over REST and store analyses in a database."),
]], [0.6, 1.45, 4.25], size=10)
H2("5.2 Non-Functional Requirements")
P("Table 4 lists the non-functional requirements, which describe how well the system must do its job.")
TABLE("Non-functional requirements", ["Quality", "Requirement"], [[t, d] for t, d in [
    ("Usability", "A user with no programming knowledge should be able to run an analysis from the browser with one click on the bundled sample, and every setting should have a short help text."),
    ("Reliability", "A failure in one stage must never crash the application. The failed stage is marked, later stages are marked as skipped, and the error is shown in plain words."),
    ("Performance", "A 300-frame analysis should finish within seconds on a normal laptop; memory use is kept low by streaming and grayscale storage."),
    ("Transparency", "Every value in the report carries a source label such as measured, heuristic, ground truth, configuration or not estimated."),
    ("Maintainability", "Each stage lives in its own module with small functions so it can be changed and tested alone."),
    ("Security and privacy", "API keys are read from environment variables or Streamlit secrets and never shown or logged; only aggregated numbers are sent to the language model."),
    ("Portability", "The system runs on Windows, macOS and Linux with Python 3.10 or newer and can be deployed on Streamlit Community Cloud."),
    ("Ethical operation", "Outputs are for research and education only and must not be used for diagnosis or treatment."),
]], [1.5, 4.8], size=10)
H2("5.3 Hardware and Software Requirements")
TABLE("Hardware and software requirements", ["Item", "Requirement / version used", "Purpose"], [
    ["Processor and memory", "Any modern 64-bit CPU, 8 GB RAM recommended", "Running the pipeline and the web app"],
    ["GPU", "Not required to run; training used 2 × NVIDIA T4 on Kaggle", "The trained model runs on the CPU via ONNX Runtime"],
    ["Ultralytics, ONNX Runtime", "8.4.191 (training only), ≥ 1.18", "Training YOLO11s; running the exported model in the app"],
    ["Python", "3.10 or newer (3.12 on Streamlit Cloud)", "Programming language"],
    ["OpenCV (headless)", "≥ 4.9", "Video decoding, filtering, contours"],
    ["NumPy, pandas", "≥ 1.26, ≥ 2.1", "Numerical work and tables"],
    ["Streamlit", "≥ 1.40", "Web user interface"],
    ["FastAPI, Uvicorn, Pydantic", "≥ 0.110, ≥ 0.27, ≥ 2.6", "REST backend and data validation"],
    ["SQLModel / SQLite", "≥ 0.0.47", "Storing analyses"],
    ["ReportLab, Matplotlib", "≥ 4.1, ≥ 3.8", "PDF reports and charts"],
    ["httpx", "≥ 0.27", "Calling the Groq API"],
    ["pytest, ruff", "≥ 8.0, ≥ 0.5", "Automated tests and code style checks"],
    ["GitHub Actions", "—", "Continuous integration on every push"],
], [1.6, 2.4, 2.3])

H1("6. SYSTEM DESIGN AND METHODOLOGY")
H2("6.1 System Architecture")
P("The detailed architecture is shown in Figure 1 at the start of the main text. The core of the system is one shared pipeline package. Two different front "
  "doors use it: the Streamlit web application, which is the main interface, and a FastAPI backend that exposes the same "
  "functions as REST endpoints and saves results in an SQLite database. Because both use the same code, a result seen in "
  "the browser is exactly what a program calling the API would get.")
P("Inside the pipeline every stage is a separate Python module: video, preprocessing, detection, tracking, motility, "
  "morphology, metrics, visualization, llm, reporting and the pipeline orchestrator that runs them in order. The "
  "orchestrator records for each stage when it started, how long it took, whether it completed, completed with a warning, "
  "was skipped or failed, and a short message. If a stage raises an error, the remaining stages are marked as skipped and "
  "the error is shown instead of a half-finished result.")
H2("6.2 The Eleven-Stage Pipeline")
P("Figure 3 shows the order of the stages. Green boxes are direct measurements from the video, orange boxes are "
  "measurements that are then sorted by simple rules, and the blue box is the optional AI step. Table 6 describes what "
  "each stage does and what it produces.")
FIG("pipeline.png", "The eleven stages of the analysis pipeline", 5.9)
TABLE("Description of the pipeline stages", ["No.", "Stage", "What it does", "Main output"], [
    ["1", "Video ingestion & validation", "Opens the file with OpenCV, decodes a test frame, reads properties", "Resolution, fps, frames, codec, duration"],
    ["2", "Frame extraction", "Streams a contiguous window at the chosen rate; skipped frames are not decoded", "Up to 300 grayscale frames with time stamps"],
    ["3", "Preprocessing", "Grayscale and light blur; CLAHE preview for display", "Cleaned frames, preview image"],
    ["4", "Sperm detection", "Trained YOLO11s (ONNX) with non-maximum suppression; classical top-hat detector as fallback", "Boxes, centroids, areas, scores, shape features"],
    ["5", "Object tracking", "Greedy nearest-centroid linking with gap tolerance (optional constant-velocity prediction)", "Tracks with identifiers"],
    ["6", "Motility analysis", "Kinematics per track and rule-based classes", "Progressive / non-progressive / immotile %"],
    ["7", "Morphology analysis", "Shape features of each track's best detection", "Category percentages and mean features"],
    ["8", "Aggregation & evaluation", "Count statistics; comparison with expert boxes if available", "Precision, recall, F1, IoU, AP"],
    ["9", "Visualization", "Overlays and charts rendered to PNG", "8 figures"],
    ["10", "LLM interpretation", "Groq chat completion on aggregated numbers, or template", "Plain-language paragraph"],
    ["11", "Report generation", "14-section report assembled and exported", "PDF, JSON and CSV files"],
], [0.4, 1.45, 2.6, 1.85], size=10)
H2("6.3 Dataset")
P("We used the VISEM dataset [3] and its tracking extension VISEM-Tracking [4]. VISEM contains microscopy videos of "
  "semen samples from 85 participants, and VISEM-Tracking adds expert bounding boxes and track identifiers for 20 "
  "videos. Our bundled sample is the first 30 seconds of the recording named 11_09.01.23_JMA, which is VISEM-Tracking "
  "video 11. It was re-encoded to H.264 MP4 with every frame kept, and the matching annotations were converted into a "
  "compact per-frame JSON file. Table 7 lists its properties as measured by our own ingestion stage.")
v = RES["video"]
TABLE("Properties of the bundled VISEM-Tracking sample", ["Property", "Value"], [
    ["Source", "VISEM-Tracking video 11 (VISEM recording 11_09.01.23_JMA)"],
    ["Resolution", f"{v['width']} × {v['height']} pixels"],
    ["Frame rate", f"{v['fps']} frames per second"],
    ["Frames / duration", f"{v['frame_count']:,} frames / {v['duration_s']:.1f} seconds"],
    ["Codec / file size", f"{v['codec'].upper()} / {v['size_bytes'] / 1e6:.1f} MB"],
    ["Annotated tracks", "57 expert tracks, about 38 annotated sperm per frame"],
    ["Frames used for scoring", "0–1399 (alignment verified)"],
    ["Tuning split / held-out split", "Frames 0–699 / frames 700–1399, every 5th frame (140 frames each)"],
    ["Licence", "VISEM: CC BY-NC 4.0; VISEM-Tracking: CC BY 4.0"],
], [2.2, 4.1])
P("To train and test the detector we used all 20 annotated videos. Neighbouring frames at 50 frames per second are "
  "almost identical, so only every fifth frame was used: 5,874 images with 131,307 expert boxes. VISEM-Tracking labels "
  "three classes (sperm, sperm cluster, small or pinhead sperm); we merged them into one class, sperm. Table 8 shows how "
  "the videos were split. The shipped model used the first split. The improvement study in Section 10.3 used a "
  "stricter second split with three validation and three test videos, so that decisions and final scores rest on "
  "more than one participant. The 457 unannotated 30-second clips that come with VISEM-Tracking were used only for the "
  "pseudo-label experiment, and VISEM's laboratory semen analysis of the 20 participants (motility and morphology "
  "percentages) only for the comparison in Section 10.7.")
TABLE("How the 20 annotated videos were used", ["Use", "Shipped model (v7)", "Improvement study"], [
    ["Training", "17 videos: 4,992 images, 115,472 boxes", "14 videos: 4,110 images"],
    ["Validation (choices)", "Videos 14, 38: 588 images", "Videos 13, 22, 52: 876 images"],
    ["Test (final score)", "Video 11 (the bundled sample): 294 images", "Videos 11, 60, 82: 888 images, read once at the end"],
], [1.6, 2.35, 2.35])
P("Figure 4 shows the user interface right after the bundled sample is selected. The metadata row is filled in by "
  "stage 1 of the pipeline before the analysis is even started, so the user can see immediately whether the file was "
  "read correctly.")
FIG("c_input.png", "Input screen of the web application with the measured video metadata", 5.8)
H2("6.4 Preprocessing and Detection")
H3("Trained detector (default)")
P("The default detector is YOLO11s [25], a 9-million-parameter network that predicts a box and a confidence score for "
  "every object in one pass over the image. Starting from weights pre-trained on the COCO dataset, we fine-tuned it on "
  "the training videos of Table 8 at an input size of 640 pixels with batch size 32, vertical and horizontal flips, mild "
  "brightness and scale changes, mosaic augmentation and no colour-hue changes, since the videos are grey. Training ran "
  "on a Kaggle T4 GPU; early stopping chose the epoch with the best validation score (epoch 16 of 46, 0.88 hours). "
  "The trained network was exported to ONNX and the app runs it with ONNX Runtime on the CPU.")
P("Two details turned out to matter as much as training. First, the model must see frames at their real shape: our "
  "first release padded each 640×480 frame into a 640×640 square, and the model then missed most sperm near the bottom "
  "edge. Exporting the network at the native 480×640 shape fixed this without retraining and raised the held-out F1 "
  f"from 0.798 to {f3(y_full['f1'])}. Second, the confidence threshold ({EVAL['confidence_threshold']}) was chosen on "
  "frames 0–695 of video 11 (highest F1) and then applied unchanged to the scored frames 700–1399. Boxes are merged "
  "with non-maximum suppression at IoU 0.5. Head shape is measured on a top-hat mask inside each box, so morphology "
  "uses the same features as before.")
H3("Classical baseline detector")
P("Figure 5 shows each step of the classical detector on a real frame (source frame 750, which belongs to the held-out part). "
  "Panel (a) is the raw frame: bright heads with thin tails, dark debris and a grey background. Panel (b) shows the CLAHE "
  "contrast-enhanced version that the app displays as a preview [15]. For detection the frame is only lightly blurred "
  "(panel c) to remove pixel noise. The white top-hat transform (panel d) subtracts a morphological opening of the image "
  "from the image itself, which keeps only bright features smaller than the 11-pixel elliptical structuring element "
  "[14]. A threshold of 75 on this response and a small opening give the binary mask in panel (e). Every connected blob "
  "with an area between 4 and 220 pixels becomes a detection, and its box is padded by 7 pixels to cover the head and its "
  "bright halo in the same way as the expert boxes. Panel (f) shows our boxes in yellow and the expert boxes in blue.")
FIG("steps.png", "Step-by-step output of the classical baseline detector on held-out frame 750", 6.0)
dp = RES["config"]["detector_params"]  # the classical detector's defaults, recorded with every run
TABLE("Classical detector parameters and how they were chosen", ["Parameter", "Value", "Meaning", "How chosen"], [
    ["Top-hat kernel", f"{dp['tophat_kernel']} px", "Size of the elliptical element; bright features smaller than this are kept", "Grid search over 7, 9, 11"],
    ["Threshold", str(dp["threshold"]), "Minimum top-hat response (0–255) for a pixel to count", "Grid search over 45, 60, 75, 90"],
    ["Minimum area", f"{dp['min_area']} px²", "Smaller blobs are treated as noise", "Fixed at 4"],
    ["Maximum area", f"{dp['max_area']} px²", "Larger blobs are debris or clumps", "Fixed"],
    ["Box padding", f"{dp['box_pad']} px", "Expands the blob box to match expert boxes", "Grid search over 5, 7, 9"],
    ["Opening kernel", f"{dp['open_kernel']} px", "Removes one-pixel specks from the mask", "Fixed"],
], [1.3, 0.8, 2.6, 1.6], size=10)
P("Only four parameters were searched (36 combinations in total), and the search used only the tuning frames 0–699. "
  "The held-out frames 700–1399 were never looked at while choosing parameters, so the held-out score is a fair "
  "estimate of how the detector behaves on new frames of the same video. The contrast score of each detection is the "
  "height of its top-hat peak above the threshold, scaled to 0–1. It is useful for ranking detections but it is not a "
  "calibrated probability.")
H2("6.5 Tracking and Kinematics")
P("Tracking works frame by frame. For every open track and every new detection the distance between the track's last known "
  "centre and the new centre is computed. All pairs closer than 25 pixels are sorted from nearest to farthest and "
  "accepted greedily, so each track and each detection is used at most once. A track that finds no partner is allowed "
  "to miss up to two frames; after that it is closed. Detections that are left over start new tracks. Only tracks with "
  "at least 5 points are used for motility statistics. An optional motion model predicts where each track should be "
  "(its last position plus a smoothed velocity) and matches against that point instead; Section 10.6 shows it did not "
  "help on VISEM, so it is off by default.")
P("Before measuring, the path is smoothed with a three-point moving average while keeping the end points fixed, which "
  "removes the jitter of the detected centre without shortening the path. The two distances that matter are the length "
  "of the curved path and the straight line from start to end; Table 10 gives the formulas.")
TABLE("Kinematic measurements computed for every track", ["Measurement", "Formula", "Unit"], [
    ["Path length", "Sum of distances between consecutive smoothed points", "px"],
    ["Displacement", "Distance from the first point to the last point", "px"],
    ["Duration", "Time of last point − time of first point", "s"],
    ["VCL (curvilinear velocity)", "Path length ÷ duration", "px/s"],
    ["VSL (straight-line velocity)", "Displacement ÷ duration", "px/s"],
    ["Straightness", "Displacement ÷ path length, limited to 0–1 (0 if the path length is 0)", "—"],
    ["Maximum speed", "Largest step distance ÷ step time on the smoothed path", "px/s"],
], [1.9, 3.5, 0.9])
H2("6.6 Motility Classification")
P("The classification rules are shown in Figure 6. A track is immotile if it barely moves both in net terms and along "
  "its path. Otherwise it is progressive if it covers ground quickly in a fairly straight line, and non-progressive in "
  "all other cases. The thresholds are configurable in the sidebar of the app and printed in the report, because they "
  "are our own heuristic choices in pixel units and are not WHO-validated values. Section 10.7 compares the resulting "
  "percentages with the laboratory's for 20 participants and tests whether thresholds fitted to the laboratory would do "
  "better.")
FIG("motility_rules.png", "Decision rules used for motility classification", 4.6)
H2("6.7 Morphology Descriptors")
P("For every valid track we take the detection with the highest contrast score and measure the shape of its blob. "
  "Table 11 lists the descriptors and the rule order used to assign one category per head. At 640×480 a sperm head "
  "covers only about 10–60 pixels, so these categories are coarse and should be read as image-derived shape groups, "
  "not as a clinical morphology grade.")
TABLE("Morphology descriptors and category rules (applied in this order)", ["Category", "Rule", "Descriptor meaning"], [
    ["small", "area < 10 px²", "Area: number of pixels inside the contour"],
    ["large", "area > 120 px²", "Very large blobs are likely debris or overlaps"],
    ["low solidity", "solidity < 0.75", "Solidity: area ÷ area of the convex hull"],
    ["elongated", "aspect ratio > 2.2", "Aspect ratio: long side ÷ short side of the rotated box"],
    ["rounded", "aspect ratio ≤ 1.4 and circularity ≥ 0.7", "Circularity: 4π × area ÷ perimeter² (1 for a circle)"],
    ["irregular", "circularity < 0.5", "Uneven or broken outline"],
    ["normal-like", "none of the above", "Oval head of expected size"],
], [1.2, 2.3, 2.8])
H2("6.8 Evaluation Method")
P("When expert boxes are available, each frame is scored on its own. Our detections are sorted by score and each one is "
  "matched to the not-yet-used expert box with the highest intersection over union (IoU). A match counts as a true "
  "positive if IoU is at least 0.3; unmatched detections are false positives and unmatched expert boxes are false "
  "negatives. We chose 0.3 instead of the usual 0.5 because the objects are only a few pixels wide, so a shift of two "
  "pixels already changes IoU a lot. The formulas are given in Table 12. Average precision is computed with the "
  "all-point interpolation used in the PASCAL VOC benchmark [16].")
TABLE("Evaluation metrics used", ["Metric", "Formula / definition", "What it tells us"], [
    ["Precision", "TP ÷ (TP + FP)", "How many of our detections are real sperm heads"],
    ["Recall", "TP ÷ (TP + FN)", "How many of the real heads we found"],
    ["F1-score", "2 × P × R ÷ (P + R)", "Balance of precision and recall"],
    ["IoU", "Overlap area ÷ union area of two boxes", "How well a box is placed"],
    ["Average precision (AP)", "Area under the interpolated precision–recall curve", "Quality of the ranking by score"],
    ["Count MAE / RMSE", "Mean absolute / root-mean-square error of counts per frame", "Error in the number of heads per frame"],
    ["MOTA", "1 − (misses + false positives + ID switches) ÷ annotated objects", "Overall tracking accuracy"],
    ["IDF1", "2 × identity-matched detections ÷ (annotated + predicted detections)", "How well each sperm keeps one identity"],
], [1.6, 2.5, 2.2])
P("Specificity and accuracy are not reported, because object detection has no true-negative class: the empty background "
  "cannot be counted. All metric functions return “undefined” instead of a misleading zero when a denominator is "
  "zero. For motility, the expert tracks are classified with exactly the same rules on exactly the same frames, and the "
  "difference in percentage points is reported for each class.")
P("Three further measures were added with the trained detector. **Interior scores** leave out objects whose centre "
  "is within 20 pixels of the frame edge, because the annotators mostly skipped half-visible sperm there, so neither a "
  "miss nor an extra box near the edge can be judged; both full-frame and interior scores are always reported. "
  "**Tracking** is scored against the annotated track identities with MOTA and the number of identity switches from "
  "the CLEAR MOT measures [26] and with IDF1 [27], which rewards keeping one identity per sperm for its whole path. "
  "**Laboratory agreement** compares the app's motility and morphology percentages for each participant with "
  "VISEM's laboratory semen analysis, using the correlation (Pearson r) and the mean absolute difference in percentage "
  "points.")
P("For the improvement study (Section 10.3) the rules were fixed before any run: every model trains for the same 60 "
  "epochs and keeps the last weights; validation videos choose the confidence threshold and decide whether a change is "
  "kept; and the test videos were scored but not read until every decision had been made. A change was kept only if "
  "it raised the validation F1 (macro average of the three videos, interior) by at least 0.01 (0.02 for changes that "
  "make the app slower), more than twice the 0.004 difference between two training runs that differ only in their "
  "random seed, and improved at least two of the three videos.")
H2("6.9 Report Generation and AI Interpretation")
P("The report has 14 sections: sample information, analysis information, video information, detection summary, "
  "tracking summary, motility analysis, morphology analysis, statistical summary, visualisation summary, evaluation "
  "metrics, AI-assisted interpretation, limitations, research disclaimer and dataset attribution. Every row carries a "
  "source label (measured, heuristic, ground truth, configuration, synthetic or not estimated). Sample and patient "
  "identifiers are synthetic demonstration IDs. The PDF is built with ReportLab and includes the figures; JSON and CSV "
  "versions are produced from the same data.")
P("For the interpretation, only aggregated numbers are sent to the Groq API with a low temperature of 0.2 and a system "
  "prompt that forbids invented measurements, diagnoses or reference ranges and requires a fixed disclaimer sentence at "
  "the end. If the API key is missing, the service returns an error or the answer is empty, a deterministic template is "
  "used and clearly labelled as such.")
H2("6.10 User Interface and Backend API")
P("The Streamlit interface is organised in three steps: input video, run pipeline and results. The sidebar holds the "
  "sampling rate, maximum frames, start time, detector settings, tracking and motility thresholds and switches for "
  "morphology and the AI step. While the analysis runs, a progress bar and a live table show the status, duration and "
  "message of every stage (Figure 7).")
FIG("c_stages.png", "Stage table shown after the pipeline has run on the bundled sample", 5.4)
P("The FastAPI backend offers the endpoints listed in Table 13. An analysis is created with a POST request and runs as a "
  "background job, so a client can poll the status endpoint while the stages complete.")
TABLE("Main REST endpoints of the FastAPI backend", ["Method", "Endpoint", "Purpose"], [
    ["POST", "/api/videos", "Upload and validate a video"],
    ["GET", "/api/videos/{id}", "Video record and metadata"],
    ["POST", "/api/analysis", "Create an analysis and run the pipeline in the background"],
    ["GET", "/api/analysis", "Analysis history, newest first"],
    ["GET", "/api/analysis/{id}/status", "Stage-by-stage status for polling"],
    ["GET", "/api/analysis/{id}/detections, /tracks, /motility, /morphology, /metrics", "Individual result groups"],
    ["POST", "/api/reports/{analysis_id}/generate, /interpret", "Return the report or regenerate the interpretation"],
    ["GET", "/api/reports/{id}/pdf, /csv", "Download the report"],
], [0.8, 3.2, 2.3], size=10)

H1("7. PROJECT MANAGEMENT APPROACH")
P("We followed a step-by-step approach: get a thin working version of the whole pipeline running early, then improve "
  "one stage at a time. This avoided the common situation where every part works alone but nothing works together in the "
  "last week. Work was kept in one Git repository; every feature was developed on its own branch, merged through a pull "
  "request and checked by the automated test suite. The repository history shows nine merged pull requests covering "
  "the scaffold, data models, video and detection, tracking and motility, evaluation and reporting, the pipeline and "
  "API, the Streamlit app, documentation and continuous integration.")
P("Weekly progress reports to our guide acted as checkpoints. At each one we wrote down what was finished, what was "
  "blocked and which numbers had changed, so that the final report could be written from records rather than from "
  "memory.")
H2("7.1 Project Timeline")
P("The NTCC minor project ran for twelve weeks, from 20 July 2026 to 9 October 2026. Table 14 lists the main stages and "
  "Figure 8 shows the same plan as a Gantt chart. After the twelve weeks, a short extension replaced the classical "
  "detector with a trained one and added the validation work of Sections 10.2, 10.3, 10.6 and 10.7. Some activities overlapped; for example the literature review "
  "continued while the dataset was being prepared, and testing was done throughout, not only at the end.")
TABLE("Project timeline and activities", ["Week", "Main stage", "Activities and deliverables"], [
    ["1", "Problem definition and planning", "Finalise title and objectives, divide responsibilities, set up the repository and shared documents"],
    ["1–2", "Literature review", "Study WHO procedures, CASA, sperm tracking, morphology and public datasets"],
    ["2–3", "Dataset study", "Download VISEM and VISEM-Tracking, inspect annotations, check licences, verify frame alignment"],
    ["3–4", "Video and preprocessing", "Video validation, metadata, streaming sampler and preprocessing operations"],
    ["4–5", "Detector", "White top-hat detector, tuning script with tuning/held-out split"],
    ["5–6", "Tracking and kinematics", "Centroid tracker, smoothing, VCL, VSL and straightness"],
    ["6–7", "Motility and morphology", "Rule-based classes and contour descriptors"],
    ["7–8", "Evaluation", "Metric functions, IoU matching, AP, comparison with expert tracks"],
    ["8–9", "Reporting and AI step", "14-section report, PDF/JSON/CSV export, Groq interpretation with fallback"],
    ["8–10", "Interfaces", "Streamlit app, FastAPI endpoints, SQLite persistence"],
    ["9–11", "Testing", "74 automated tests, continuous integration, bug fixes"],
    ["10–12", "Documentation and report", "README, progress document, final report and presentation"],
    ["Ext.", "Trained detector and validation", "YOLO11s trained on Kaggle GPUs; input-shape fix; eight-experiment improvement study; tracking metrics; comparison with laboratory results (28 October – 1 November 2026)"],
], [0.7, 1.9, 3.7], size=10)
FIG("gantt.png", "Gantt chart of the twelve-week project plan and the extension", 5.3)
H2("7.2 Project Roles and Responsibilities")
P("The project was carried out by two members. Each member owned some parts of the pipeline, but integration, testing "
  "and the report were done together. Table 15 shows the division of work.")
TABLE("Project team roles and responsibilities", ["Team member", "Primary responsibilities", "Shared responsibilities"], [
    ["Jaivardhan Singh (A023167023049)", "Video ingestion and sampling, preprocessing, detector design and tuning, tracking and kinematics, ground-truth evaluation, FastAPI backend and database",
     "Weekly reviews with the guide, integration of the stages, testing, report and presentation"],
    ["Divyansh Bagasi (A023167023055)", "Motility and morphology rules, visualisation, 14-section report export, AI interpretation, Streamlit interface, documentation",
     "Weekly reviews with the guide, integration of the stages, testing, report and presentation"],
    ["Both members", "Literature review, dataset preparation, checking every number in the report against the code and results",
     "Scope decisions, citation checking, final review and demonstration"],
], [1.7, 2.6, 2.0], size=10)

H1("8. RISK ASSESSMENT")
P("Risk assessment helped us foresee problems that could delay the project or make its results unreliable. We rated "
  "each risk as high or medium priority. High-priority risks could damage the validity of the results and needed action "
  "immediately; medium risks were watched at every weekly checkpoint.")
H2("8.1 Project Risk Assessment")
TABLE("Risk assessment and mitigation", ["Risk", "Priority", "Possible effect", "Mitigation"], [
    ["Too little annotated data", "High", "Accuracy numbers may not hold on other videos", "Split by video; test on three unseen participants; state the sample size everywhere"],
    ["Tuning on the test frames", "High", "Accuracy looks better than it really is", "Separate tuning and held-out frames; test videos read only once, after every decision"],
    ["Run-to-run noise mistaken for progress", "High", "A lucky training run is kept as an improvement", "Seed replicate; keep a change only if it beats twice the seed difference"],
    ["Misaligned video and labels", "High", "Correct detections scored as wrong", "Verify alignment; score only frames 0–1399"],
    ["Identity switches in tracking", "Medium", "Wrong speeds for crossing cells", "Gap tolerance and smoothing; listed as a limitation"],
    ["Uncalibrated speeds", "High", "Thresholds mistaken for clinical values", "Report px/s and label thresholds as heuristic"],
    ["LLM invents numbers", "High", "Misleading interpretation", "Send aggregates only, strict prompt, fixed disclaimer, template fallback"],
    ["Invalid or missing API key", "Medium", "AI stage fails", "Graceful fallback; report still completes"],
    ["Large uploads / low memory", "Medium", "App crashes in the cloud", "Streaming, grayscale storage, 200 MB limit"],
    ["Library version changes", "Medium", "Tests or decoding break", "Minimum versions in pyproject, CI on every push"],
    ["Leaking secrets", "Medium", "API key misuse", ".env and secrets files ignored by Git; key never displayed"],
    ["Schedule delay", "Medium", "Rushed evaluation and report", "Thin end-to-end version first; weekly checkpoints"],
], [1.45, 0.7, 1.9, 2.25], size=10)
P("We revisited this register at every major step. Two of the risks actually happened. The Groq key we had configured "
  "turned out to be invalid, and the fallback path did exactly what it was designed for: the AI stage was marked as a "
  "warning, a labelled template was used and the report was still produced. During our final local check we also found "
  "that a newer OpenCV release (5.0) made some video tests fail intermittently when the full suite runs, although the "
  "same tests pass when run on their own; pinning the OpenCV version is the next step.")
H2("8.2 Research Gap and Project Motivation")
P("Our review showed a gap between two kinds of work. Commercial CASA systems are closed and expensive, and their "
  "settings strongly affect the result [5, 6]. Research papers with deep learning report high scores [8–10], but often "
  "focus on a single task such as classifying still head images, and the code that turns a raw video into a full report "
  "is rarely available. There are few open, end-to-end systems that a student or a small lab could run, inspect and test "
  "stage by stage.")
P("Our project addresses this gap at prototype level. It joins all steps from video to report in one modular system, "
  "makes every threshold visible, separates measured values from heuristic ones, and measures its own accuracy against "
  "expert labels with a proper held-out split. The contribution is therefore not a new algorithm, but a transparent and "
  "verifiable framework into which better detectors and trackers can be plugged later.")

H1("9. TESTING AND VALIDATION")
P("Testing was part of the work from the first week. The repository contains 131 automated tests written with pytest, "
  "and a GitHub Actions workflow runs the linter and the complete test suite on every push and pull request. Table 17 "
  "shows how the tests are distributed and what each group checks.")
TABLE("Summary of automated tests", ["Test group", "Tests", "What is checked"], [
    ["Data models and schemas", "26", "Domain models, source tagging, request/response schemas, round-trip and invariant checks"],
    ["Pipeline services", "39", "Metric formulas and edge cases; kinematics and motility classes; tracker (IDs kept, gaps, crossing tracks with and without the motion model); morphology features; both detectors; video validation and sampling; LLM fallback; end-to-end runs including the bundled sample against ground truth"],
    ["Trained detector input and output", "5", "Native 480×640 shape needs no padding, square inputs are padded above the frame, boxes map back to frame coordinates, settings come from the file next to the weights"],
    ["Training and scoring tools", "14", "Label parsing, temporal stacking identical in training and app, pseudo-label filter, clip sampling, scorer equals the app metric, keep/drop rule, disk-cache files skipped"],
    ["Tracking measures", "5", "MOTA, IDF1 and identity switches on hand-worked cases"],
    ["REST API", "15", "Upload, analysis creation, status polling, result endpoints, reports, error codes"],
    ["Streamlit UI", "27", "Page logic and session state; the whole app run headlessly on the bundled sample, empty states, recoverable errors, settings that persist"],
], [1.6, 0.6, 4.1], size=10)
P("Besides automated tests we validated the system by hand. We checked the measured video properties against the "
  "values reported for the dataset, opened overlays frame by frame to confirm that yellow and blue boxes agree, compared "
  "track counts and speeds with what we saw in the video, and re-ran the tuning script to confirm that the published "
  "numbers can be reproduced exactly. All results in Chapter 10 were produced by the code in the repository between "
  "19 October and 1 November 2026, and the result files they come from are kept in the repository.")

H1("10. RESULT AND ANALYSIS")
P("Sections 10.1, 10.2 and 10.4–10.9 come from running the pipeline with its default settings (trained detector, "
  "10 fps, 300 frames from the start, link distance 25 px, minimum track length 5) on the bundled VISEM-Tracking clip, "
  "from training/evaluate.py, which scores both detectors on the same held-out frames, and from the tuning script of "
  "the classical baseline. Section 10.3 summarises the improvement study, Section 10.6 the tracking evaluation and "
  "Section 10.7 the comparison with the laboratory results of all 20 participants.")
H2("10.1 Pipeline Run Summary")
TABLE("Summary of one complete pipeline run on the bundled sample", ["Quantity", "Value"], [
    ["Frames analysed", f"{RES['frames']['sampled']} frames at {RES['frames']['sampling_fps']:g} fps covering {RES['frames']['window_s']:.1f} s"],
    ["Total detections", f"{det['total']:,} (mean {det['mean_per_frame']} per frame, min {det['min_per_frame']}, max {det['max_per_frame']})"],
    ["Tracks formed / usable (≥ 5 frames)", f"{trk['total_tracks']} / {trk['valid_tracks']} (mean length {trk['mean_track_length']} frames)"],
    ["Motile tracks", f"{mot['motile_percent']}% ({mot['progressive_percent']}% progressive, {mot['non_progressive_percent']}% non-progressive)"],
    ["Immotile tracks", f"{mot['immotile_percent']}%"],
    ["Mean VCL / VSL / straightness", f"{mot['mean_vcl_px_s']} px/s / {mot['mean_vsl_px_s']} px/s / {mot['mean_straightness']}"],
    ["Heads characterised (morphology)", f"{mor['total']}"],
    [f"Detection F1 on the {ev['frames_evaluated']} scored frames of this run", f"{f3(ev['f1'])} (precision {f3(ev['precision'])}, recall {f3(ev['recall'])})"],
    ["Figures rendered / report sections", "8 / 14"],
    ["Total processing time", f"{RES['_total_time_s']} s on a laptop CPU"],
], [2.9, 3.4])
P("Every stage completed. The only warning came from the AI stage, which used the template because no valid key was "
  f"configured. The {ev['frames_evaluated']} frames scored in this run include frames 0–695, which were used to choose "
  "the confidence threshold, so the fair accuracy figure is the held-out result in Section 10.2.")
H2("10.2 Detector Accuracy against Expert Annotations")
P("Table 19 compares the trained model with the classical baseline on the same 140 held-out frames (700–1399, every "
  "fifth frame) of video 11, which neither detector saw while it was being built: the model never trained on video 11, "
  "and both the model's threshold and the baseline's parameters were chosen on frames 0–699.")
TABLE("Trained detector versus classical baseline on held-out frames 700–1399 (IoU ≥ 0.3)",
      ["Detector", "Scored area", "Precision", "Recall", "F1", "AP", "Count MAE", "CPU ms/frame"], [
    ["**Trained YOLO11s**", "Full frame", f"**{f3(y_full['precision'])}**", f"**{f3(y_full['recall'])}**", f"**{f3(y_full['f1'])}**", f3(y_full["average_precision"]), f"{y_full['count_mae']:.2f}", f"{y_full['ms_per_frame']:.0f}"],
    ["Classical baseline", "Full frame", f3(c_full["precision"]), f3(c_full["recall"]), f3(c_full["f1"]), f3(c_full["average_precision"]), f"{c_full['count_mae']:.2f}", f"{c_full['ms_per_frame']:.1f}"],
    ["**Trained YOLO11s**", "Interior (20 px)", f3(y_int["precision"]), f3(y_int["recall"]), f"**{f3(y_int['f1'])}**", f3(y_int["average_precision"]), f"{y_int['count_mae']:.2f}", ""],
    ["Classical baseline", "Interior (20 px)", f3(c_int["precision"]), f3(c_int["recall"]), f3(c_int["f1"]), f3(c_int["average_precision"]), f"{c_int['count_mae']:.2f}", ""],
], [1.35, 1.0, 0.7, 0.6, 0.55, 0.55, 0.75, 0.8], size=10)
P(f"Training raised the F1-score from {f3(c_full['f1'])} to {f3(y_full['f1'])} and the average precision from "
  f"{f3(c_full['average_precision'])} to {f3(y_full['average_precision'])}. Both precision and recall improved: the "
  f"model finds {f3(y_full['recall'])} of the annotated heads against {f3(c_full['recall'])}, and fewer of its boxes are "
  f"debris. Away from the edges the gap is larger still (interior F1 {f3(y_int['f1'])} against {f3(c_int['f1'])}), and "
  f"the model's count error there is about one head per frame ({y_int['count_mae']:.2f}). The price is speed: the model "
  f"needs about {y_full['ms_per_frame']:.0f} ms per frame on a laptop CPU against {c_full['ms_per_frame']:.1f} ms, which "
  "is still only a few seconds per 30-second clip at 10 frames per second. Figure 9 shows the comparison.")
FIG("detector_compare.png", "Trained YOLO11s and the classical baseline on held-out frames 700–1399", 4.8)
P("For the classical baseline, Table 20 also shows its tuning frames, which tells us whether its four tuned parameters "
  "over-fitted the first half of the clip.")
TABLE("Classical baseline on tuning and held-out frames (IoU ≥ 0.3)",
      ["Split", "Frames", "TP", "FP", "FN", "Precision", "Recall", "F1", "Mean IoU", "AP"], [
    ["Tuning (0–699)", tune["frames_evaluated"], f"{tune['tp']:,}", f"{tune['fp']:,}", f"{tune['fn']:,}", f3(tune["precision"]), f3(tune["recall"]), f3(tune["f1"]), f3(tune["mean_iou_matched"]), f3(tune["average_precision"])],
    ["**Held-out (700–1399)**", hold["frames_evaluated"], f"{hold['tp']:,}", f"{hold['fp']:,}", f"{hold['fn']:,}", f"**{f3(hold['precision'])}**", f"**{f3(hold['recall'])}**", f"**{f3(hold['f1'])}**", f3(hold["mean_iou_matched"]), f3(hold["average_precision"])],
], [1.3, 0.55, 0.55, 0.55, 0.55, 0.65, 0.55, 0.5, 0.6, 0.5], size=10)
P(f"The baseline's F1 drops only from {f3(tune['f1'])} on the tuning frames to {f3(hold['f1'])} on the held-out "
  "frames, so its parameters did not over-fit (Figure 10). It remains a useful fallback that needs no model file, "
  "but it reports about one debris object for every two real heads.")
FIG("tune_vs_hold.png", "Classical baseline scores on the tuning frames and on the held-out frames", 4.8)
P("Figure 11 shows the trained model's detection overlay on the middle frame of the run. Almost every yellow box "
  "(the model) sits on a blue box (the experts). The remaining errors are mostly half-visible objects at the frame "
  "edge, which the annotators usually skipped, a few round cells that look like heads, and touching heads that get one "
  "box between them.")
FIG("pipe_01.png", "Detection overlay: yellow = trained detector, blue = expert annotation", 4.2)
P(f"The precision–recall curve of this run (Figure 12, AP {ev['average_precision']:.3f}) stays high over most of the "
  "recall range, so the model's confidence ranks real heads above debris well; precision falls only where the "
  "least confident boxes are added.")
FIG("pipe_07.png", f"Precision–recall curve of the trained detector against ground truth (AP = {ev['average_precision']:.3f})", 3.5)
H2("10.3 Improvement Study: Eight Training Changes")
P("After the first trained model we tried to improve it in a controlled way, following the rules of Section 6.8: one "
  "change per experiment, the same fixed schedule, decisions on validation videos 13, 22 and 52 only, and test videos "
  "11, 60 and 82 read once at the end. A run at 640 pixels took about 0.65 GPU hours on Kaggle (1.4–2.1 hours for the "
  "larger input and the pseudo-label runs). Table 21 lists every run.")
_notes = {"E1": "baseline: the shipped recipe on the new split", "E2": "E1 with another random seed (measures noise)",
          "E3": "three classes instead of one", "E4": "stronger scale and brightness augmentation",
          "E7": "smaller YOLO11n model (faster)", "E6": "larger 1024-pixel input",
          "E9": "three neighbouring frames as input (motion)", "E11": "+ 2,425 pseudo-labelled frames from 457 clips",
          "E11b": "+ 4,176 pseudo-labelled frames (looser filter)"}
TABLE("Improvement study: validation F1 decided, test F1 was read once at the end (macro interior F1)",
      ["Run", "Change", "Validation F1", "Change vs E1", "Kept?", "Test F1"], [
    [e, _notes[e], f3(val_f1(e)), "—" if e == "E1" else f"{val_f1(e) - val_f1('E1'):+.3f}",
     "reference" if e == "E1" else ("noise check" if e == "E2" else "no"), f3(test_f1(e))]
    for e in STUDY
], [0.5, 2.45, 0.85, 0.85, 0.75, 0.6], size=10)
P(f"No change passed the rule. The seed replicate E2 differs from E1 by {val_f1('E2') - val_f1('E1'):+.3f} on "
  "validation without any change at all, which is the noise every other result has to beat. Three classes, stronger "
  "augmentation, a larger input and temporal input all stayed within that noise or fell below it; the smaller YOLO11n "
  "lost 0.034 on one video. The pseudo-label run E11 [28], which adds frames from other participants labelled by the "
  f"model itself, scored best on validation ({f3(val_f1('E11'))}) but only {val_f1('E11') - val_f1('E1'):+.3f} above E1, "
  "below the 0.01 needed. By the rule, E1 stays the final recipe, and its test F1 on three participants it never saw "
  f"is {f3(test_f1('E1'))}.")
P(f"When the test videos were finally read, E11 scored {f3(test_f1('E11'))} against E1's {f3(test_f1('E1'))}, better "
  "on all three test videos and about five times the seed difference. Three validation videos were too few to see "
  "this gain. Because E11 had already been rejected, we report this result but did not choose a model by it: picking "
  "the best test score after looking would make that score optimistic. It marks pseudo-labelling as the most "
  "promising next step (Figure 13). The app keeps the first trained model: on the video-11 benchmark of Table 19 its "
  f"interior F1 of {f3(y_int['f1'])} is still higher than E11's {f3(_v11('E11'))} and E1's {f3(_v11('E1'))}, partly "
  "because it trained on 17 videos instead of 14.")
FIG("study_results.png", "Validation and test F1 of every experiment in the improvement study", 6.0)
H2("10.4 Classical Baseline: Sensitivity to IoU Threshold and Parameters")
P("To understand how much the baseline depends on its settings we repeated its held-out evaluation with different values "
  f"(Figures 14 and 15). Raising the IoU threshold from 0.3 to 0.5 lowers F1 from {iou_s['0.3']['f1']:.3f} to "
  f"{iou_s['0.5']['f1']:.3f}, and at 0.7 it falls to {iou_s['0.7']['f1']:.3f}. This confirms that its boxes find the "
  "right objects but are not drawn exactly like the expert boxes, which is expected for a padded blob box around objects "
  "only a few pixels wide.")
FIG("iou_sweep.png", "Classical baseline: effect of the IoU matching threshold on held-out precision, recall and F1", 4.4)
P(f"The threshold sweep shows the classic trade-off: a low threshold of 45 finds almost every head (recall "
  f"{thr_s['45']['recall']:.3f}) but also a lot of debris (precision {thr_s['45']['precision']:.3f}), while a high "
  f"threshold of 105 is very precise ({thr_s['105']['precision']:.3f}) but misses most heads (recall "
  f"{thr_s['105']['recall']:.3f}). The chosen value of 75 sits at the peak of F1. For the kernel size, 7 pixels is too "
  f"small for the heads and recall collapses to {ker_s['7']['recall']:.3f}, while 11 gives the best balance.")
FIG("param_sweeps.png", "Classical baseline: held-out scores for different top-hat thresholds (left) and kernel sizes (right)", 5.8)
H2("10.5 Counting Sperm Heads per Frame")
P("Figure 16 plots how many objects the trained detector found in each frame next to the number annotated by the "
  f"experts. Over the full frame the model finds {y_full['mean_pred_per_frame']:.1f} objects per held-out frame against "
  f"{y_full['mean_gt_per_frame']:.1f} annotated (count error {y_full['count_mae']:.2f} per frame). Almost all of the "
  "excess is half-visible sperm at the frame edge, which the annotators mostly skipped: over the interior the two counts "
  f"agree ({y_int['mean_pred_per_frame']:.1f} against {y_int['mean_gt_per_frame']:.1f}, error "
  f"{y_int['count_mae']:.2f}). The classical baseline's count error on the same frames is {c_full['count_mae']:.2f} "
  f"(full frame) and {c_int['count_mae']:.2f} (interior). The expert count changes very little from frame to frame, so "
  "a correlation-type measure such as R² is not meaningful here; the absolute error is the more useful number.")
FIG("pipe_06.png", "Objects per frame over the 30-second clip: trained detector versus expert annotation", 4.4)
H2("10.6 Tracking and Motility Results")
P(f"The tracker formed {trk['total_tracks']} tracks, of which {trk['valid_tracks']} lasted at least five frames. "
  "Figure 17 draws these trajectories on the last frame, coloured by motility class. Immotile cells appear as short red "
  "squiggles, the jitter of a detected centre around a cell that is not really moving. The long green paths are fast "
  "swimmers; where a green path zig-zags, part of it is the real side-to-side movement of the head and part comes from "
  "identity switches, where the tracker jumps between two neighbouring cells.")
FIG("pipe_02.png", "Trajectories coloured by class: green = progressive, orange = non-progressive, red = immotile", 4.2)
P("Table 22 compares our motility percentages with those obtained by applying the same rules to the 57 expert tracks on "
  f"the same frames. With the trained detector the three classes differ by {mc['abs_diff_pp']['progressive_percent']}, "
  f"{mc['abs_diff_pp']['non_progressive_percent']} and {mc['abs_diff_pp']['immotile_percent']} percentage points, "
  f"{mc['mae_pp']} on average; with the classical detector the average difference was about seven points, mostly "
  "because static debris added immotile tracks. The pipeline still forms more tracks than the experts annotated "
  f"({trk['valid_tracks']} against 57), mainly half-visible sperm at the edge and fragments of broken tracks.")
TABLE("Motility percentages: our pipeline versus expert tracks (same rules, same frames)",
      ["Class", "Expert tracks (57)", f"Our pipeline ({trk['valid_tracks']})", "Absolute difference"], [
    ["Progressive", f"{mc['gt']['progressive_percent']}%", f"{mc['pipeline']['progressive_percent']}%", f"{mc['abs_diff_pp']['progressive_percent']} pp"],
    ["Non-progressive", f"{mc['gt']['non_progressive_percent']}%", f"{mc['pipeline']['non_progressive_percent']}%", f"{mc['abs_diff_pp']['non_progressive_percent']} pp"],
    ["Immotile", f"{mc['gt']['immotile_percent']}%", f"{mc['pipeline']['immotile_percent']}%", f"{mc['abs_diff_pp']['immotile_percent']} pp"],
    ["**Mean absolute difference**", "", "", f"**{mc['mae_pp']} pp**"],
], [1.7, 1.5, 1.5, 1.6])
FIG("motility_compare.png", "Motility class percentages of our pipeline and of the expert tracks", 4.5)
P("Figure 19 (left) plots VCL against VSL for every track. Immotile tracks cluster near the origin, progressive tracks "
  "lie along the upper diagonal where most of the curved path is also net progress, and non-progressive tracks sit below "
  f"it, moving but not getting anywhere. The mean VCL was {mot['mean_vcl_px_s']} px/s and the mean VSL "
  f"{mot['mean_vsl_px_s']} px/s. The histogram on the right shows that many tracks are long: the mean track length is "
  f"{trk['mean_track_length']} sampled frames, because immotile cells stay in view for the whole clip.")
FIG("kinematics.png", "Left: VCL versus VSL for every track; right: distribution of track lengths", 5.8)
H3("Tracking accuracy against annotated identities")
o_n, o_cv, m_n, m_cv = (trk_total("oracle", "none"), trk_total("oracle", "constant_velocity"),
                        trk_total("model", "none"), trk_total("model", "constant_velocity"))
P("To check tracking itself we used the six videos whose annotated track identities were exported with the study "
  "(11, 13, 22, 52, 60 and 82; 1,764 frames, 343 annotated tracks) and scored the tracker twice: once fed with the "
  "expert boxes, which isolates the linking step, and once with the detector's boxes (the E1 model, which never "
  "trained on these videos). Table 23 shows the result at the app's link distance of 25 pixels, with and without the "
  "constant-velocity motion model of Section 6.5.")
TABLE("Tracking accuracy on six annotated videos (link distance 25 px, IoU ≥ 0.3)",
      ["Boxes fed to the tracker", "Motion model", "ID switches", "Mean IDF1"], [
    ["Expert boxes", "none (default)", f"{o_n[0]}", f"{o_n[1]:.3f}"],
    ["Expert boxes", "constant velocity", f"{o_cv[0]}", f"{o_cv[1]:.3f}"],
    ["Detector boxes", "none (default)", f"{m_n[0]}", f"{m_n[1]:.3f}"],
    ["Detector boxes", "constant velocity", f"{m_cv[0]}", f"{m_cv[1]:.3f}"],
], [2.0, 1.6, 1.2, 1.2])
P(f"Fed with expert boxes, the simple linker is almost perfect (IDF1 {o_n[1]:.3f}, {o_n[0]} identity switches over "
  "six videos), so linking itself is not the weak point. With the detector's boxes IDF1 falls to "
  f"{m_n[1]:.3f}: missed and extra detections break tracks and let identities jump. Predicting each sperm's next "
  f"position did not help; it caused more switches ({o_cv[0]} and {m_cv[0]}) and lower IDF1 on both inputs, because at "
  "10 frames per second most heads wobble or swim in curves and the last step's direction is a poor guide. The "
  "default therefore stays without a motion model.")
H2("10.7 Comparison with Laboratory Semen Analysis")
P("The strongest check available is VISEM's own laboratory semen analysis, done by WHO manual methods on the whole "
  "sample of each participant. We ran the complete app, with default settings and no changes, on all 20 annotated "
  "videos and compared its percentages with the laboratory's (scripts/validate_clinical.py). Two cautions apply: the "
  "app sees one 30-second clip while the laboratory examined the whole sample, and the detector had trained on 17 of "
  "these 20 videos (all but 11, 14 and 38), although the motility and morphology rules were never fitted to them. "
  "Table 24 summarises the agreement.")
TABLE("App against laboratory semen analysis, 20 participants",
      ["Measure", "Pearson r", "Mean |difference|", "Mean bias (app − lab)"], [
    ["Progressive motility (%)", f"{cs['progressive']['pearson_r']}", f"{cs['progressive']['mean_abs_diff_pp']} pp", f"{sgn(cs['progressive']['mean_diff_pp'])} pp"],
    ["Non-progressive motility (%)", f"{cs['non_progressive']['pearson_r']}", f"{cs['non_progressive']['mean_abs_diff_pp']} pp", f"{sgn(cs['non_progressive']['mean_diff_pp'])} pp"],
    ["Immotile (%)", f"{cs['immotile']['pearson_r']}", f"{cs['immotile']['mean_abs_diff_pp']} pp", f"{sgn(cs['immotile']['mean_diff_pp'])} pp"],
    ["Normal morphology (%)", f"{cs['normal_morphology']['pearson_r']}", f"{cs['normal_morphology']['mean_abs_diff_pp']} pp", f"{sgn(cs['normal_morphology']['mean_diff_pp'])} pp"],
], [2.2, 1.1, 1.5, 1.5])
avg = cs["app_vs_gt_tracks"]
P(f"Motility follows the laboratory: participants with more progressive sperm in the laboratory also get more in the "
  f"app (r = {cs['progressive']['pearson_r']}), and the same holds for immotile sperm (r = {cs['immotile']['pearson_r']}). "
  f"The absolute agreement is looser, about {min(_mads):.0f}–{max(_mads):.0f} percentage points per class, and the app "
  f"calls more sperm progressive than the laboratory ({sgn(cs['progressive']['mean_diff_pp'])} points on average) and "
  f"fewer non-progressive ({sgn(cs['non_progressive']['mean_diff_pp'])}). Figure 20 shows each participant. The "
  "largest gaps come from "
  "videos with few usable tracks (10 or 11 in videos 23 and 29) and from videos 35 and 47, where the app finds many "
  "more progressive swimmers in its 30-second clip than the laboratory reported for the sample.")
FIG("clinical_motility.png", "Motility percentages of the app against the laboratory, one point per participant; dashed line = perfect agreement", 6.2)
P("Two further analyses locate the source of the gap. On the six videos with annotated tracks, the app's motility "
  f"agrees closely with the same rules applied to the expert tracks (progressive r = {avg['progressive']['pearson_r']}, "
  f"mean difference {avg['progressive']['mean_abs_diff_pp']} points), so detection and tracking reproduce the "
  "annotated motion; the gap to the laboratory lies in the rules and in the clip-versus-sample difference. We then "
  "fitted the four motility thresholds to the laboratory values (scripts/calibrate_motility.py), scoring each "
  "participant with thresholds fitted only on the other 19. The mean error over the three classes fell from "
  f"{cal_err['default']} to {cal_err['fitted_leave_one_out']} percentage points, less than one point, while the fit on "
  f"all 20 reached {cal_err['fitted_in_sample']}; a wider search fitted better in sample but did worse on the left-out "
  "participants. With 20 participants such a small gain cannot be told apart from chance, so the app keeps its "
  "original thresholds. The thresholds are not the main source of disagreement.")
H2("10.8 Morphology Results")
pc = mor["percent"]
_order = sorted(pc, key=pc.get, reverse=True)
_names = {"small": "small", "large": "large", "low_solidity": "low solidity", "elongated": "elongated",
          "rounded": "rounded", "irregular": "irregular", "normal_like": "normal-like"}
P(f"Of the {mor['total']} characterised heads in the bundled clip, "
  + ", ".join(f"{pc[k]}% were {_names[k]}" for k in _order[:-1]) + f" and {pc[_order[-1]]}% {_names[_order[-1]]}. "
  f"The mean area was {mor['mean_area']:.1f} px², the mean aspect ratio {mor['mean_aspect_ratio']:.2f}, the mean "
  f"circularity {mor['mean_circularity']:.2f} and the mean solidity {mor['mean_solidity']:.2f} (Figure 21).")
FIG("pipe_05.png", "Distribution of image-derived head categories", 3.6)
_app_norm = sum(v["app"]["normal_like"] for v in CLIN["videos"]) / len(CLIN["videos"])
_lab_norm = sum(v["lab"]["normal"] for v in CLIN["videos"]) / len(CLIN["videos"])
P("Across the 20 participants the app's normal-like share averaged "
  f"{_app_norm:.1f}% against the laboratory's {_lab_norm:.1f}% normal spermatozoa, with no relationship between the two "
  f"(r = {cs['normal_morphology']['pearson_r']}). This is the expected result, not a fault to be tuned away: the "
  "laboratory grades stained smears at about 1000× magnification by strict criteria for the head, midpiece and tail, "
  "while a head in a 640×480 phase-contrast video covers 10–60 pixels and its tail is barely visible. The categories "
  "therefore describe image shape only and are labelled that way in the app and the report.")
H2("10.9 Processing Time, Report and Interpretation")
_st = {s["name"]: s["duration_s"] or 0 for s in RES["stages"]}
P(f"Figure 22 breaks the {RES['_total_time_s']}-second run down by stage. Detection dominates at "
  f"{_st['detection']:.0f} seconds for 300 frames, because the neural network runs on the CPU; every other stage takes "
  "at most a few seconds, and tracking, motility and morphology take well under a second. A 30-second clip is "
  "therefore analysed in under a minute on a laptop, and the time grows in proportion to the number of frames.")
FIG("timings.png", "Time taken by each pipeline stage for 300 frames", 4.7)
P("The evaluation tab of the app places the same accuracy numbers, the precision–recall curve and the motility "
  "comparison in front of the user. A separate report tab offers download buttons for the PDF, JSON "
  "and CSV files and shows each of the 14 report sections as an expandable panel, and the AI interpretation tab shows "
  "the generated paragraph. In our run no valid Groq key was configured, so the labelled template text was shown "
  "there, exactly as designed.")
H2("10.10 Discussion")
P(f"Training a detector was the largest single improvement: on unseen frames F1 rose from {f3(c_full['f1'])} to "
  f"{f3(y_full['f1'])}, and away from the frame edges to {f3(y_int['f1'])} with a count error of about one head per "
  "frame. The controlled study showed how hard it is to improve further with 20 participants: most changes were "
  "smaller than the difference between two random seeds, and the one promising change, pseudo-labelling, only showed "
  "its gain on the test videos. Downstream, the trained detector brought the pipeline's motility to within "
  f"{mc['mae_pp']} percentage points of the expert tracks. Against the laboratory, motility ranks participants in the "
  "right order but differs by about ten percentage points per class, and morphology from video does not reproduce a "
  "laboratory grade. Every one of these numbers can be traced to a script and a result file, which was the aim of the "
  "project from the start.")

H1("11. LIMITATIONS")
bullets([
    "**Small, single-source data.** All annotated data comes from 20 participants of one laboratory. The headline "
    "detector score is from one held-out video, and the strict study tested on three; other microscopes, stains or "
    "magnifications were never seen.",
    f"**Detector errors remain.** The trained model's interior F1 is {f3(y_int['f1'])}. It still over-counts "
    "half-visible sperm at the frame edge, mistakes some round cells for heads, and treats a cluster as one sperm because "
    "the three annotated classes were merged. Its confidence threshold was chosen on the first half of the same video.",
    "**Uncalibrated speeds.** VCL and VSL are in pixels per second, and the motility thresholds are our own, not WHO "
    "criteria in micrometres per second. Against the laboratory they are about ten percentage points off per class, "
    "and fitting them to the laboratory values did not reduce this meaningfully.",
    f"**Tracking identity.** With the model's detections the tracker keeps one identity per sperm only moderately well "
    f"(mean IDF1 {trk_total('model', 'none')[1]:.3f} on six videos); identities still swap when cells pass close.",
    f"**Morphology is not a clinical grade.** Heads cover only about 10–60 pixels. The app's normal-like share showed no "
    f"relationship with the laboratory's stained-smear morphology (r = {cs['normal_morphology']['pearson_r']}), so "
    "the shape categories describe the image, not WHO or Kruger morphology.",
    "**One clip against a whole sample.** The app sees one 30-second clip, while the laboratory examined the whole "
    "sample, so some disagreement is expected even from a perfect system.",
    "**Not estimated.** Concentration and viability are not estimated, and only a sampled window of each video is analysed.",
    "**Upload size.** Streamlit Cloud limits uploads to 200 MB, so full-length VISEM recordings must be trimmed first.",
    "**Not clinically validated.** The system is a research prototype and must not be used for diagnosis or treatment.",
])

H1("12. CONCLUSION AND FUTURE WORK")
P("In this project we designed and built a computational framework that turns a sperm microscopy video into a "
  "structured, multi-format report without manual counting. The framework runs eleven clearly separated stages, from "
  "video validation to report export, and is available both as a Streamlit web application and as a FastAPI service. "
  "Every threshold is visible, every value in the report says whether it was measured, derived by a rule or not "
  "estimated, and the optional AI interpretation is protected by a strict prompt and a reliable fallback.")
P("Most importantly, we measured the system honestly. Replacing the classical detector with a YOLO11s model trained on "
  "free cloud GPUs raised the held-out F1 on an expert-annotated VISEM-Tracking video from "
  f"{f3(c_full['f1'])} to {f3(y_full['f1'])} ({f3(y_int['f1'])} away from the frame edges). A controlled study of eight "
  "further training changes, decided on validation videos and tested once on three unseen participants, kept the "
  f"recipe at a test F1 of {f3(test_f1('E1'))} and pointed to pseudo-labelling as the most promising next step. Against "
  "the laboratory's own semen analysis of all 20 participants, the app's motility followed the laboratory "
  f"(r = {cs['progressive']['pearson_r']} for progressive sperm) but was about {cal_err['default']:.0f} percentage "
  "points off per class, and the morphology categories showed no agreement, which we report as a limit of "
  "low-resolution video. A full analysis of 300 frames takes under a minute on a laptop CPU, and 131 automated tests "
  "check the formulas, edge cases, pipeline, "
  "API and user interface. The project taught us that careful evaluation and clear communication of limits are as "
  "important as the algorithm itself, especially for medical software.")
P("For future work we plan the following improvements:")
bullets([
    "Confirm the pseudo-label gain on a second split of the videos and, if it holds, train the shipped model with the "
    "unannotated clips of the other VISEM participants.",
    "Improve tracking with appearance cues or a Kalman-filter tracker [12, 13]; the simple constant-velocity prediction "
    "we tested did not reduce identity switches.",
    "Add a calibration step so that speeds can be reported in micrometres per second and compared with WHO criteria [1].",
    "Evaluate on more participants, laboratories and recording conditions to test how well the system generalises.",
    "Use higher-resolution or stained head images to attempt real morphology grading, building on gold-standard "
    "datasets [11].",
    "Add interactive correction of detections in the app and support batch analysis of several videos.",
])
P("With these steps the framework could grow from a research prototype into a useful assistant for andrology research, "
  "while keeping the transparency that guided its design from the beginning.")

H1("REFERENCES")
REFS = [
    "World Health Organization (2021) WHO Laboratory Manual for the Examination and Processing of Human Semen, 6th ed. Geneva: WHO. https://www.who.int/publications/i/item/9789240030787",
    "Agarwal A, Baskaran S, Parekh N, Cho CL, Henkel R, Vij S, Arafa M, Panner Selvam MK, Shah R (2021) Male infertility. The Lancet 397(10271):319–333. https://doi.org/10.1016/S0140-6736(20)32667-2",
    "Haugen TB, Hicks SA, Andersen JM, Witczak O, Hammer HL, Borgli R, Halvorsen P, Riegler M (2019) VISEM: A multimodal video dataset of human spermatozoa. Proceedings of the 10th ACM Multimedia Systems Conference (MMSys), 261–266. https://doi.org/10.1145/3304109.3325814",
    "Thambawita V, Hicks SA, Storås AM, Nguyen T, Andersen JM, Witczak O, Haugen TB, Hammer HL, Halvorsen P, Riegler MA (2023) VISEM-Tracking, a human spermatozoa tracking dataset. Scientific Data 10:260. https://doi.org/10.1038/s41597-023-02173-4",
    "Mortimer ST, van der Horst G, Mortimer D (2015) The future of computer-aided sperm analysis. Asian Journal of Andrology 17(4):545–553. https://doi.org/10.4103/1008-682X.154312",
    "Amann RP, Waberski D (2014) Computer-assisted sperm analysis (CASA): capabilities and potential developments. Theriogenology 81(1):5–17. https://pubmed.ncbi.nlm.nih.gov/24274405/",
    "Urbano LF, Masson P, VerMilyea M, Kam M (2017) Automatic tracking and motility analysis of human sperm in time-lapse images. IEEE Transactions on Medical Imaging 36(3):792–801. https://doi.org/10.1109/TMI.2016.2630720",
    "Hicks SA, Andersen JM, Witczak O, Thambawita V, Halvorsen P, Hammer HL, Haugen TB, Riegler MA (2019) Machine learning-based analysis of sperm videos and participant data for male fertility prediction. Scientific Reports 9:16770. https://doi.org/10.1038/s41598-019-53217-y",
    "Javadi S, Mirroshandel SA (2019) A novel deep learning method for automatic assessment of human sperm images. Computers in Biology and Medicine 109:182–194. https://doi.org/10.1016/j.compbiomed.2019.04.030",
    "Riordon J, McCallum C, Sinton D (2019) Deep learning for the classification of human sperm. Computers in Biology and Medicine 111:103342. https://doi.org/10.1016/j.compbiomed.2019.103342",
    "Chang V, Garcia A, Hitschfeld N, Härtel S (2017) Gold-standard for computer-assisted morphological sperm analysis. Computers in Biology and Medicine 83:143–150. https://doi.org/10.1016/j.compbiomed.2017.03.004",
    "Bewley A, Ge Z, Ott L, Ramos F, Upcroft B (2016) Simple online and realtime tracking. IEEE International Conference on Image Processing (ICIP), 3464–3468. https://arxiv.org/abs/1602.00763",
    "Kuhn HW (1955) The Hungarian method for the assignment problem. Naval Research Logistics Quarterly 2(1–2):83–97.",
    "Soille P (2003) Morphological Image Analysis: Principles and Applications, 2nd ed. Berlin: Springer.",
    "Zuiderveld K (1994) Contrast limited adaptive histogram equalization. In: Heckbert PS (ed) Graphics Gems IV. Academic Press, 474–485.",
    "Everingham M, Van Gool L, Williams CKI, Winn J, Zisserman A (2010) The PASCAL Visual Object Classes (VOC) challenge. International Journal of Computer Vision 88(2):303–338. https://doi.org/10.1007/s11263-009-0275-4",
    "Bradski G (2000) The OpenCV Library. Dr. Dobb’s Journal of Software Tools. https://opencv.org",
    "Harris CR, Millman KJ, van der Walt SJ, et al. (2020) Array programming with NumPy. Nature 585:357–362. https://doi.org/10.1038/s41586-020-2649-2",
    "Hunter JD (2007) Matplotlib: A 2D graphics environment. Computing in Science & Engineering 9(3):90–95. https://doi.org/10.1109/MCSE.2007.55",
    "Redmon J, Divvala S, Girshick R, Farhadi A (2016) You only look once: Unified, real-time object detection. Proceedings of the IEEE Conference on Computer Vision and Pattern Recognition (CVPR), 779–788. https://arxiv.org/abs/1506.02640",
    "Streamlit documentation. https://docs.streamlit.io (accessed October 2026).",
    "FastAPI documentation. https://fastapi.tiangolo.com (accessed October 2026).",
    "Groq API documentation. https://console.groq.com/docs (accessed October 2026).",
    "ReportLab documentation. https://docs.reportlab.com (accessed October 2026).",
    "Jocher G, Qiu J (2024) Ultralytics YOLO11. https://github.com/ultralytics/ultralytics (accessed October 2026).",
    "Bernardin K, Stiefelhagen R (2008) Evaluating multiple object tracking performance: the CLEAR MOT metrics. EURASIP Journal on Image and Video Processing 2008:246309. https://doi.org/10.1155/2008/246309",
    "Ristani E, Solera F, Zou R, Cucchiara R, Tomasi C (2016) Performance measures and a data set for multi-target, multi-camera tracking. European Conference on Computer Vision (ECCV) Workshops, 17–35. https://arxiv.org/abs/1609.01775",
    "Lee DH (2013) Pseudo-label: the simple and efficient semi-supervised learning method for deep neural networks. ICML Workshop on Challenges in Representation Learning.",
    "ONNX Runtime developers (2021) ONNX Runtime. https://onnxruntime.ai (accessed October 2026).",
]
for i, r in enumerate(REFS, 1):
    p = runs(doc.add_paragraph(), f"[{i}]  {r}")
    p.paragraph_format.left_indent = Inches(0.45)
    p.paragraph_format.first_line_indent = Inches(-0.45)
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.space_after = Pt(5)
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT

OUT.parent.mkdir(parents=True, exist_ok=True)
doc.save(OUT)
print(f"saved {OUT}  figures={_fig[0]} tables={_tab[0]}")
