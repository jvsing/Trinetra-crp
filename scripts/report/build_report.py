"""Build the minor-project report (.docx) from measured results and figures in docs/report_assets/.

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
A = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "report_assets"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "docs" / "Semen_Analysis_Minor_Project_Report.docx"

RES = json.loads((A / "result.json").read_text(encoding="utf-8"))
EXT = json.loads((A / "extra.json").read_text())
FONT = "Times New Roman"
TITLE = "A Computational Framework for Automated Semen Analysis and Clinical Report Generation"
GUIDE, GUIDE_DESIG = "Dr. A. K. Jaiswal", "Associate Professor"
STUDENTS = [("Jaivardhan Singh", "A023167023049"), ("Divyansh Bagasi", "A023167023055")]
DATE = "19-10-2026"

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
tune, hold = EXT["tuning"], EXT["heldout"]
iou_s, thr_s, ker_s = EXT["iou_sweep"], EXT["threshold_sweep"], EXT["kernel_sweep"]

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
  "interpretation and finally a 14-section report exported as PDF, JSON and CSV. Detection uses a white top-hat filter "
  "followed by thresholding and connected-component analysis; tracking links detections between frames by nearest "
  "centroid; motility is decided from the curvilinear velocity (VCL), straight-line velocity (VSL) and straightness of "
  "each track. The whole pipeline is available through a Streamlit web application and through a FastAPI REST backend.")
P("We tested the system on video 11 of the public VISEM-Tracking dataset, which has bounding boxes drawn by experts. "
  "The detector settings were tuned on frames 0–699 only, and on the unseen frames 700–1399 it reached a "
  f"precision of {f3(hold['precision'])}, a recall of {f3(hold['recall'])} and an F1-score of {f3(hold['f1'])}. On a "
  f"30-second clip the pipeline processed 300 frames in about {RES['_total_time_s']:.1f} seconds, formed "
  f"{trk['valid_tracks']} usable tracks and classified {mot['progressive_percent']}% of them as progressive, "
  f"{mot['non_progressive_percent']}% as non-progressive and {mot['immotile_percent']}% as immotile. When the same rules "
  f"were applied to the expert tracks the average difference was {mc['mae_pp']} percentage points. The project is a "
  "research prototype and not a clinical device, but it shows that a transparent, testable and fully automatic semen "
  "analysis pipeline can be built with open tools and honestly measured against expert labels.")
P("**Keywords:** semen analysis, computer vision, sperm tracking, motility, CASA, VISEM-Tracking, Streamlit, report generation.")

# ================================================================ MAIN BODY (arabic numbers)
new_section("decimal", 1)
# The two full-page diagrams open the main text: a section break already starts a fresh page here,
# so they never leave a half-empty page behind them (Word cannot float a full-page picture).
H1("SYSTEM OVERVIEW", center=True)
FIG("arch_full.png", "Aerial isometric view of the project architecture: layers as terraces, 53 numbered components and key", 6.3, max_h=7.95)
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
P("Figure 1, on the first page of the main text, gives a one-page picture of the whole project, drawn as an aerial "
  "isometric view of a terraced building. Each terrace is one layer of the system and carries its name on its wall. "
  "The highest terrace at the back (L1) holds the people who use the system: a researcher in the browser, another "
  "program talking to the REST API, and the reader of the final report. Below it, the presentation terrace (L2) holds "
  "the two front doors, the Streamlit app and the FastAPI backend, with their main screens and endpoints. Both call "
  "the same orchestrator (L3), which owns the analysis settings, the eleven stage records and the rule that one failed "
  "stage stops the rest. The widest terrace (L4) holds the twelve service modules that do the real work, and the two "
  "lowest terraces show where data is kept (L5) and which outside libraries and services are used (L6). The DevOps "
  "tower at the back right shows how the code is tested and deployed, and the outputs pavilion at the front right "
  "holds everything the system produces. Every block is numbered on its roof, and the key under the drawing "
  "explains all 53 components.")
H2("1.3 Technical Overview")
H3("Video analysis")
P("A semen video is just a sequence of grey images. The VISEM recordings are 640×480 pixels at about 50 frames per "
  "second, so a 30-second clip has close to 1,500 frames. Loading all of them into memory at once is wasteful, so our "
  "system reads frames one by one and keeps only a sampled window, by default 300 frames at 10 frames per second.")
H3("Detection of sperm heads")
P("Under phase-contrast optics the sperm head shows up as a small bright spot surrounded by a darker background. A "
  "morphological operation called the white top-hat transform [14] keeps exactly such small bright features and removes "
  "slow changes in background brightness. After this, a fixed threshold turns the image into black and white, and every "
  "connected white blob of the right size is treated as one sperm head. This is a classical image-processing method, not "
  "a trained neural network, which means it needs no training data and is easy to explain, but it is also less accurate "
  "than a well-trained deep model.")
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
    "Detect sperm heads in each sampled frame using an image-derived method whose parameters are tuned on one part of the "
    "data and tested on another.",
    "Link detections into tracks and compute CASA-style kinematics (path length, displacement, VCL, VSL, straightness).",
    "Classify motility with explicit, configurable thresholds and describe head shape with geometric features.",
    "Measure detection accuracy against expert annotations using precision, recall, F1, mean IoU and average precision.",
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
    ["Sperm-head detection with a classical image-processing detector, plus a ready slot for trained YOLO weights", "Training a deep-learning detector (no GPU and not enough time in 12 weeks)"],
    ["Tracking, VCL, VSL and straightness in pixels per second", "Conversion to micrometres per second (needs microscope calibration)"],
    ["Rule-based motility classes and geometric head categories", "WHO/Kruger strict morphology grading and clinical diagnosis"],
    ["Accuracy measurement against VISEM-Tracking expert boxes", "Clinical validation on patient samples from a laboratory"],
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
  "[8–10] give strong results but need large labelled datasets and graphics hardware for training, which we did not "
  "have; we therefore chose a classical detector that needs no training and left a plug-in slot for a YOLO model [20]. "
  "Third, the arrival of VISEM-Tracking [4] meant we could measure our detector honestly against expert boxes using the "
  "same matching rules used in object-detection benchmarks [16].")
P("For tracking, the literature offers powerful probabilistic methods such as JPDAF [7] and Kalman-filter based trackers "
  "with optimal assignment [12, 13]. We started with a simpler greedy nearest-centroid linker because it is easy to "
  "explain and test, and because the review showed that simple linking can already be competitive [12]. Its main "
  "weakness, identity switches when two cells pass close to each other, is discussed openly in our limitations.")

H1("4. CONSTRAINTS")
P("Constraints are the limits within which the project had to be planned, built and evaluated. Some came from the data, "
  "some from our hardware and time, and some from the nature of medical software. Recognising them early helped us make "
  "honest design decisions instead of claiming more than the system can do.")
H3("Dataset and label constraints")
P("Expert annotations are expensive, so only a small part of the public data has bounding boxes. We used the first 30 "
  "seconds of VISEM-Tracking video 11, which has 57 annotated tracks and about 38 annotated sperm per frame. This is one "
  "video out of the 20 annotated videos (5%) and comes from one participant, so every accuracy number we report applies "
  "to this clip only. We also verified that the frames of our re-encoded MP4 line up with the annotation frames; this "
  "alignment was confirmed for frames 0–1399, so scoring is limited to those frames.")
H3("Computational constraints")
P("We worked on ordinary laptops without a dedicated GPU, and the free Streamlit Community Cloud tier has limited memory "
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
    ["GPU", "Not required", "The classical detector runs on the CPU"],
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
    ["4", "Sperm detection", "White top-hat, threshold, opening, connected components", "Boxes, centroids, areas, scores, shape features"],
    ["5", "Object tracking", "Greedy nearest-centroid linking with gap tolerance", "Tracks with identifiers"],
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
P("Figure 4 shows the user interface right after the bundled sample is selected. The metadata row is filled in by "
  "stage 1 of the pipeline before the analysis is even started, so the user can see immediately whether the file was "
  "read correctly.")
FIG("c_input.png", "Input screen of the web application with the measured video metadata", 5.8)
H2("6.4 Preprocessing and Detection")
P("Figure 5 shows each step of the detector on a real frame (source frame 750, which belongs to the held-out part). "
  "Panel (a) is the raw frame: bright heads with thin tails, dark debris and a grey background. Panel (b) shows the CLAHE "
  "contrast-enhanced version that the app displays as a preview [15]. For detection the frame is only lightly blurred "
  "(panel c) to remove pixel noise. The white top-hat transform (panel d) subtracts a morphological opening of the image "
  "from the image itself, which keeps only bright features smaller than the 11-pixel elliptical structuring element "
  "[14]. A threshold of 75 on this response and a small opening give the binary mask in panel (e). Every connected blob "
  "with an area between 4 and 220 pixels becomes a detection, and its box is padded by 7 pixels to cover the head and its "
  "bright halo in the same way as the expert boxes. Panel (f) shows our boxes in yellow and the expert boxes in blue.")
FIG("steps.png", "Step-by-step output of the detector on held-out frame 750", 6.0)
dp = det["params"]
TABLE("Detector parameters and how they were chosen", ["Parameter", "Value", "Meaning", "How chosen"], [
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
P("Tracking works frame by frame. For every open track and every new detection the distance between the last known "
  "centre and the new centre is computed. All pairs closer than 25 pixels are sorted from nearest to farthest and "
  "accepted greedily, so each track and each detection is used at most once. A track that finds no partner is allowed "
  "to miss up to two frames; after that it is closed. Detections that are left over start new tracks. Only tracks with "
  "at least 5 points are used for motility statistics.")
P("Before measuring, the path is smoothed with a three-point moving average while keeping the end points fixed, which "
  "removes the jitter of the detected centre without shortening the path. The two distances that matter are the length "
  "of the curved path and the straight line from start to end; Table 9 gives the formulas.")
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
  "are our own heuristic choices in pixel units and are not WHO-validated values.")
FIG("motility_rules.png", "Decision rules used for motility classification", 4.6)
H2("6.7 Morphology Descriptors")
P("For every valid track we take the detection with the highest contrast score and measure the shape of its blob. "
  "Table 10 lists the descriptors and the rule order used to assign one category per head. At 640×480 a sperm head "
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
  "pixels already changes IoU a lot. The formulas are given in Table 11. Average precision is computed with the "
  "all-point interpolation used in the PASCAL VOC benchmark [16].")
TABLE("Evaluation metrics used", ["Metric", "Formula / definition", "What it tells us"], [
    ["Precision", "TP ÷ (TP + FP)", "How many of our detections are real sperm heads"],
    ["Recall", "TP ÷ (TP + FN)", "How many of the real heads we found"],
    ["F1-score", "2 × P × R ÷ (P + R)", "Balance of precision and recall"],
    ["IoU", "Overlap area ÷ union area of two boxes", "How well a box is placed"],
    ["Average precision (AP)", "Area under the interpolated precision–recall curve", "Quality of the ranking by score"],
    ["Count MAE / RMSE", "Mean absolute / root-mean-square error of counts per frame", "Error in the number of heads per frame"],
], [1.6, 2.5, 2.2])
P("Specificity and accuracy are not reported, because object detection has no true-negative class: the empty background "
  "cannot be counted. All metric functions return “undefined” instead of a misleading zero when a denominator is "
  "zero. For motility, the expert tracks are classified with exactly the same rules on exactly the same frames, and the "
  "difference in percentage points is reported for each class.")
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
P("The FastAPI backend offers the endpoints listed in Table 12. An analysis is created with a POST request and runs as a "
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
P("The NTCC minor project ran for twelve weeks, from 20 July 2026 to 9 October 2026. Table 13 lists the main stages and "
  "Figure 8 shows the same plan as a Gantt chart. Some activities overlapped; for example the literature review "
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
], [0.7, 1.9, 3.7], size=10)
FIG("gantt.png", "Gantt chart of the twelve-week project plan", 5.3)
H2("7.2 Project Roles and Responsibilities")
P("The project was carried out by two members. Each member owned some parts of the pipeline, but integration, testing "
  "and the report were done together. Table 14 shows the division of work.")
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
    ["Too little annotated data", "High", "Accuracy numbers may not hold on other videos", "Report results for one clip only and state this everywhere"],
    ["Tuning on the test frames", "High", "Accuracy looks better than it really is", "Separate tuning (0–699) and held-out (700–1399) frames"],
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
P("Testing was part of the work from the first week. The repository contains 74 automated tests written with pytest, and "
  "a GitHub Actions workflow runs the linter and the complete test suite on every push and pull request. Table 16 shows "
  "how the tests are distributed and what each group checks.")
TABLE("Summary of automated tests", ["Test group", "Tests", "What is checked"], [
    ["Data models and schemas", "29", "Domain models, source tagging, request/response schemas, round-trip and invariant checks"],
    ["Metric formulas", "6", "Precision, recall, F1, accuracy, IoU, MAE, RMSE, R²; division by zero returns undefined; duplicate and empty detections"],
    ["Trajectory and motility", "6", "Straight-line track, one-frame and stationary tracks, straightness clamp, all three classes, percentages, zero tracks"],
    ["Tracker and morphology", "5", "Moving object keeps its ID, large jumps start new tracks, circle and rotated-ellipse features, category summary"],
    ["Detector and video", "5", "Blank frame gives no detections, bright blobs found inside bounds, real metadata, corrupt and unsupported files, contiguous capped sampling"],
    ["LLM service", "3", "Missing key falls back, HTTP error falls back without leaking the key, successful payload gets the disclaimer"],
    ["Pipeline end to end", "4", "Synthetic video, corrupt video fails honestly, blank video gives warnings not a crash, bundled sample against ground truth"],
    ["REST API", "15", "Upload, analysis creation, status polling, result endpoints, reports, error codes"],
    ["Streamlit UI", "1", "Runs the whole app headlessly on the bundled sample and checks there are no errors"],
], [1.6, 0.6, 4.1], size=10)
P("Besides automated tests we validated the system by hand. We checked the measured video properties against the "
  "values reported for the dataset, opened overlays frame by frame to confirm that yellow and blue boxes agree, compared "
  "track counts and speeds with what we saw in the video, and re-ran the tuning script to confirm that the published "
  "numbers can be reproduced exactly. All results in Chapter 10 were produced by the code in the repository on "
  "19 October 2026.")

H1("10. RESULT AND ANALYSIS")
P("All results in this chapter come from running the pipeline with its default settings (10 fps, 300 frames from the "
  "start, threshold 75, kernel 11, link distance 25 px, minimum track length 5) on the bundled VISEM-Tracking clip, and "
  "from the tuning script that scores the detector on the tuning and held-out frames.")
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
P("The run finished in a few seconds and every stage completed. The only warning came from the AI stage, which used the "
  f"template because no valid key was configured. The {ev['frames_evaluated']} frames scored in this run include frames "
  "from the tuning part, so the fair accuracy figure for the detector is the held-out result discussed in Section 10.2.")
H2("10.2 Detector Accuracy against Expert Annotations")
TABLE("Detector accuracy on tuning and held-out frames (IoU ≥ 0.3)",
      ["Split", "Frames", "TP", "FP", "FN", "Precision", "Recall", "F1", "Mean IoU", "AP"], [
    ["Tuning (0–699)", tune["frames_evaluated"], f"{tune['tp']:,}", f"{tune['fp']:,}", f"{tune['fn']:,}", f3(tune["precision"]), f3(tune["recall"]), f3(tune["f1"]), f3(tune["mean_iou_matched"]), f3(tune["average_precision"])],
    ["**Held-out (700–1399)**", hold["frames_evaluated"], f"{hold['tp']:,}", f"{hold['fp']:,}", f"{hold['fn']:,}", f"**{f3(hold['precision'])}**", f"**{f3(hold['recall'])}**", f"**{f3(hold['f1'])}**", f3(hold["mean_iou_matched"]), f3(hold["average_precision"])],
], [1.3, 0.55, 0.55, 0.55, 0.55, 0.65, 0.55, 0.5, 0.6, 0.5], size=10)
P(f"On the held-out frames, which played no part in choosing the parameters, the detector found {hold['tp']:,} of the "
  f"{hold['gt_objects']:,} expert-annotated heads, a recall of {f3(hold['recall'])}. About two out of every three things it "
  f"reported were real heads (precision {f3(hold['precision'])}), giving an F1-score of {f3(hold['f1'])}. The drop from "
  f"the tuning F1 of {f3(tune['f1'])} is small, which tells us the four tuned parameters did not over-fit the first half "
  "of the clip. Figure 9 compares the two splits on all five measures.")
FIG("tune_vs_hold.png", "Detector scores on the tuning frames and on the held-out frames", 4.8)
P("Figure 10 shows the detection overlay on the middle frame of the run. Most yellow boxes (ours) sit on top of blue "
  "boxes (experts). The typical errors are also visible: a few bright pieces of debris are detected as heads, and where "
  "two heads touch, our detector sometimes produces one box for both or two boxes for one.")
FIG("pipe_01.png", "Detection overlay: yellow = our detector, blue = expert annotation", 4.2)
P("The precision–recall curve in Figure 11 stays at about 0.8 precision over most of the recall range, which means "
  "the contrast score does a reasonable job of ranking real heads above debris. Precision falls only at the end of the "
  "curve, where low-contrast detections are added.")
FIG("pipe_07.png", f"Precision–recall curve against ground truth (AP = {ev['average_precision']:.3f})", 3.5)
H2("10.3 Sensitivity to IoU Threshold and Detector Parameters")
P("To understand how much the results depend on our choices we repeated the held-out evaluation with different settings "
  f"(Figures 12 and 13). Raising the IoU threshold from 0.3 to 0.5 lowers F1 from {iou_s['0.3']['f1']:.3f} to "
  f"{iou_s['0.5']['f1']:.3f}, and at 0.7 it falls to {iou_s['0.7']['f1']:.3f}. This confirms that our boxes find the "
  "right objects but are not drawn exactly like the expert boxes, which is expected for a padded blob box around objects "
  "only a few pixels wide.")
FIG("iou_sweep.png", "Effect of the IoU matching threshold on held-out precision, recall and F1", 4.4)
P(f"The threshold sweep shows the classic trade-off: a low threshold of 45 finds almost every head (recall "
  f"{thr_s['45']['recall']:.3f}) but also a lot of debris (precision {thr_s['45']['precision']:.3f}), while a high "
  f"threshold of 105 is very precise ({thr_s['105']['precision']:.3f}) but misses most heads (recall "
  f"{thr_s['105']['recall']:.3f}). The chosen value of 75 sits at the peak of F1. For the kernel size, 7 pixels is too "
  f"small for the heads and recall collapses to {ker_s['7']['recall']:.3f}, while 11 gives the best balance.")
FIG("param_sweeps.png", "Held-out scores for different top-hat thresholds (left) and kernel sizes (right)", 5.8)
H2("10.4 Counting Sperm Heads per Frame")
P("Figure 14 plots how many objects the detector found in each frame next to the number annotated by the experts. "
  "Our count is usually a few objects higher because of false positives from debris. Across the held-out frames the "
  f"detector found {hold['mean_pred_per_frame']:.2f} objects per frame against {hold['mean_gt_per_frame']:.2f} "
  f"annotated heads, a mean absolute error of {hold['count_mae']:.2f} heads per frame. The expert count changes very "
  "little from frame to frame (between about 36 and 43), so a correlation-type measure such as R² is not meaningful "
  "here and comes out negative; the absolute error is the more useful number.")
FIG("pipe_06.png", "Objects per frame over the 30-second clip: detector versus expert annotation", 4.4)
H2("10.5 Tracking and Motility Results")
P(f"The tracker formed {trk['total_tracks']} tracks, of which {trk['valid_tracks']} lasted at least five frames. "
  "Figure 15 draws these trajectories on the last frame, coloured by motility class. Immotile cells appear as short red "
  "squiggles, which is the jitter of a detected centre around a cell that is not really moving. The long green paths are "
  "fast swimmers. Some green paths show a zig-zag pattern; part of this is the real side-to-side movement of the head, "
  "and part comes from identity switches where the tracker jumps between two neighbouring cells. This is the weakest "
  "point of the greedy tracker.")
FIG("pipe_02.png", "Trajectories coloured by class: green = progressive, orange = non-progressive, red = immotile", 4.2)
P("Table 19 compares our motility percentages with those obtained by applying the same rules to the 57 expert tracks on "
  f"the same frames. The non-progressive share matches closely (difference {mc['abs_diff_pp']['non_progressive_percent']} "
  f"percentage points). Our pipeline finds fewer progressive cells ({mc['abs_diff_pp']['progressive_percent']} points "
  f"less) and more immotile ones. There are two reasons. First, our pipeline analyses {trk['valid_tracks']} tracks while "
  "the experts annotated 57, and our extra tracks include static debris that is naturally classed as immotile. Second, "
  "fast swimmers are the ones most likely to be broken into short pieces by the tracker. Averaged over the three classes "
  f"the difference is {mc['mae_pp']} percentage points.")
TABLE("Motility percentages: our pipeline versus expert tracks (same rules, same frames)",
      ["Class", "Expert tracks (57)", f"Our pipeline ({trk['valid_tracks']})", "Absolute difference"], [
    ["Progressive", f"{mc['gt']['progressive_percent']}%", f"{mc['pipeline']['progressive_percent']}%", f"{mc['abs_diff_pp']['progressive_percent']} pp"],
    ["Non-progressive", f"{mc['gt']['non_progressive_percent']}%", f"{mc['pipeline']['non_progressive_percent']}%", f"{mc['abs_diff_pp']['non_progressive_percent']} pp"],
    ["Immotile", f"{mc['gt']['immotile_percent']}%", f"{mc['pipeline']['immotile_percent']}%", f"{mc['abs_diff_pp']['immotile_percent']} pp"],
    ["**Mean absolute difference**", "", "", f"**{mc['mae_pp']} pp**"],
], [1.7, 1.5, 1.5, 1.6])
FIG("motility_compare.png", "Motility class percentages of our pipeline and of the expert tracks", 4.5)
P("Figure 17 (left) plots VCL against VSL for every track. Immotile tracks cluster near the origin, progressive tracks "
  "lie along the upper diagonal where most of the curved path is also net progress, and non-progressive tracks sit below "
  f"it, moving but not getting anywhere. The mean VCL was {mot['mean_vcl_px_s']} px/s and the mean VSL "
  f"{mot['mean_vsl_px_s']} px/s. The histogram on the right shows that many tracks are long: the mean track length is "
  f"{trk['mean_track_length']} sampled frames, partly because immotile cells stay in view for the whole clip.")
FIG("kinematics.png", "Left: VCL versus VSL for every track; right: distribution of track lengths", 5.8)
H2("10.6 Morphology Results")
pc = mor["percent"]
P(f"Of the {mor['total']} characterised heads, {pc['small']}% were placed in the small category, {pc['rounded']}% were "
  f"rounded, {pc['normal_like']}% normal-like, {pc['low_solidity']}% low solidity and {pc['elongated']}% elongated; no "
  f"head was large or irregular. The mean area was {mor['mean_area']:.1f} px², the mean aspect ratio "
  f"{mor['mean_aspect_ratio']:.2f}, the mean circularity {mor['mean_circularity']:.2f} and the mean solidity "
  f"{mor['mean_solidity']:.2f}. The large share of small heads is itself a finding: at this resolution the thresholded "
  "core of many heads covers fewer than 10 pixels, which is too little to judge shape. This supports our decision to "
  "present these numbers as image-derived groups and not as a morphology grade.")
FIG("pipe_05.png", "Distribution of image-derived head categories", 3.6)
H2("10.7 Processing Time, Report and Interpretation")
P(f"Figure 19 breaks the {RES['_total_time_s']}-second run down by stage. Detection, visualisation, evaluation and report "
  "generation take the most time, at around one second each; tracking takes about a third of a second, and motility and "
  "morphology classification are almost instant. The system is therefore fast enough to analyse a sample "
  "interactively, and the time grows roughly in proportion to the number of frames.")
FIG("timings.png", "Time taken by each pipeline stage for 300 frames", 4.7)
P("The evaluation tab of the app places the same accuracy numbers, the precision–recall curve and the motility "
  "comparison in front of the user. A separate report tab offers download buttons for the PDF, JSON "
  "and CSV files and shows each of the 14 report sections as an expandable panel, and the AI interpretation tab shows "
  "the generated paragraph. In our run the configured Groq key was rejected by the service with an “invalid API "
  "key” error, so the labelled template text was shown there, exactly as designed.")
H2("10.8 Discussion")
P("Taken together, the results show that a simple, explainable detector can find about three quarters of the sperm "
  "heads in a real phase-contrast video with about two-thirds precision, and that this accuracy holds on frames that were "
  "not used for tuning. The full pipeline runs in seconds and produces a report whose every number can be traced back to "
  "a stage and a setting. The motility estimates are within about seven percentage points of what the same rules give on "
  "the expert tracks, with most of the difference explained by debris and by broken tracks of fast swimmers. The main "
  "weaknesses, namely false positives from debris, identity switches and coarse morphology, are exactly the parts where "
  "a trained detector and a stronger tracker would help most, and the architecture already has a slot for them.")

H1("11. LIMITATIONS")
bullets([
    f"**Heuristic detector.** The detector is a classical image-processing method, not a trained model. Its held-out F1 "
    f"of {f3(hold['f1'])} leaves clear room for improvement, especially in precision.",
    "**Single annotated video.** Accuracy was measured on one 30-second clip from one participant (1 of 20 annotated "
    "VISEM-Tracking videos). It may be different for other samples, microscopes or preparations.",
    "**Uncalibrated speeds.** VCL and VSL are in pixels per second. Without microscope calibration they cannot be compared "
    "with clinical values in micrometres per second, and our motility thresholds are not WHO-validated.",
    "**Tracking identity.** Greedy nearest-centroid linking can swap identities when cells pass close to each other, and "
    "track identity has not been checked against the annotated track IDs.",
    "**Coarse morphology.** Heads cover only about 10–60 pixels, so the shape categories are not a WHO or Kruger "
    "strict morphology assessment.",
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
P("Most importantly, we measured the system honestly. On held-out frames of an expert-annotated VISEM-Tracking video the "
  f"detector reached precision {f3(hold['precision'])}, recall {f3(hold['recall'])} and F1 {f3(hold['f1'])}, and the "
  f"motility percentages were within {mc['mae_pp']} percentage points on average of the same rules applied to expert "
  "tracks. A full analysis of 300 frames takes only a few seconds on a laptop, and 74 automated tests check the formulas, "
  "edge cases, pipeline, API and user interface. The project also taught us that careful evaluation and clear "
  "communication of limits are as important as the algorithm itself, especially for medical software.")
P("For future work we plan the following improvements:")
bullets([
    "Train a YOLO detector on all 20 VISEM-Tracking videos and plug it into the existing detector slot, then compare it "
    "with the classical detector on the same held-out frames.",
    "Replace greedy linking with a Kalman-filter and Hungarian-assignment tracker [12, 13] and measure identity with "
    "standard tracking metrics against the annotated track IDs.",
    "Add a calibration step so that speeds can be reported in micrometres per second and compared with WHO criteria [1].",
    "Evaluate on more videos, participants and recording conditions to test how well the system generalises.",
    "Use higher-resolution head images to attempt real morphology grading, building on gold-standard datasets [11].",
    "Pin library versions such as OpenCV, add interactive correction of detections in the app, and support batch "
    "analysis of several videos.",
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
