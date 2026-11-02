# Project TRINETRA — Complete Deep-Dive, From Zero to End

> **What this document is.** A teaching guide to the project *as it exists today* (repository state of
> 1 November 2026, `main` at merge `92ccaeb`). Every number in it was read from the code, a result file
> or a measured run. Where something could not be verified, it says so.
>
> **Status labels used throughout**
>
> | Label | Meaning |
> |---|---|
> | ✅ **Working** | Implemented, runs, and has been measured |
> | 🟡 **Working, limited validation** | Implemented and runs; measured only on a small sample, or measured and found weak |
> | 🟠 **Partial** | Some of it exists |
> | 🔵 **Proposed** | Discussed or planned, not implemented |
> | ⚪ **External** | Depends on a key, service or file outside the code |
>
> **Where numbers come from.** `weights/evaluation.json` (detector scores), `training/runs/*`
> (training study), `docs/tracking-evaluation.json` (tracking), `docs/clinical-validation.json` and
> `docs/motility-calibration.json` (laboratory comparison), `docs/report/assets/result.json` (one full
> pipeline run on the bundled video). File and folder names are mentioned only so you can check a claim;
> the document explains concepts, not the folder layout.

## Contents

1. Project introduction
2. Problem statement
3. Motivation and objectives (why a pipeline)
4. Dataset investigation
5. Dataset preparation and usage
6. The current solution: architecture
7. The pipeline, stage by stage
8. Computer vision fundamentals
9. Mathematical foundation
10. Models and algorithms
11. One video, end to end
12. The Grok / xAI question (and what is really there: Groq)
13. Experiments and results
14. Complete system architecture
15. Engineering decisions
16. Limitations and improvements
17. Rejected approaches (brief)
18. Interview-ready explanation
19. Revision notes
20. Final quiz (answers at the end)

---

# PART A — UNDERSTANDING THE PROJECT FROM ZERO

## 1. Project introduction

### 1.1 What Trinetra is, three ways

**For a non-technical person.** When a couple has trouble having a child, one of the first tests is a
semen analysis: a lab worker looks at a drop of semen under a microscope and estimates how many sperm
there are, how many swim forward, and what their heads look like. Trinetra is a computer program that
watches a microscope *video* of such a sample and does the looking automatically: it finds every sperm
head in every frame, follows each one as it moves, measures how fast and how straight it swims, sorts
them into "swimming forward", "moving but not getting anywhere" and "not moving", describes their head
shapes, and writes a report. It is a research prototype, not a medical device.

**For a computer science student.** Trinetra is an 11-stage video-analysis pipeline written in Python.
It validates a video, samples frames at 10 fps, detects sperm heads with a trained YOLO11s neural network
(run on the CPU through ONNX Runtime), links detections into tracks with a nearest-centroid tracker,
computes kinematic features per track (VCL, VSL, straightness), classifies motility with explicit
threshold rules, measures head shape from contours, aggregates everything, scores itself against expert
annotations when they exist, draws figures, optionally asks a language model (Groq) for a plain-English
interpretation, and exports a 14-section report as PDF, JSON and CSV. It runs as a Streamlit web app
and as a FastAPI REST service that share the same pipeline code.

**For a computer vision engineer.** A detection-then-tracking system for small (≈10–25 px), dense
(about 2 to 66 annotated objects per frame, depending on the video), low-contrast objects in 640×480 phase-contrast video. Detection: YOLO11s
fine-tuned from COCO on every 5th frame of the 20 annotated VISEM-Tracking videos (one merged class),
exported to ONNX at the native 480×640 shape, confidence 0.425, NMS IoU 0.5. Association: greedy
global nearest-centroid matching, 25 px gate, 2-frame gap tolerance (an optional constant-velocity
predictor exists but was measured to be worse). Kinematics on 3-point-smoothed centroid trajectories in
uncalibrated px/s. Evaluation with one-to-one IoU≥0.3 matching, all-point AP, a 20 px border-ignore
"interior" variant, CLEAR-MOT/IDF1 for tracking, and a per-participant comparison with the dataset's
laboratory semen analysis.

### 1.2 Domain and type of system

- **Domain:** biomedical image analysis / andrology research (computer-assisted sperm analysis, "CASA").
- **Type:** a combination. Computer vision (detection, tracking, contour geometry) + machine learning
  (a trained detector) + rule-based analysis (motility classes, morphology categories) + automation and
  reporting (web app, REST API, PDF/JSON/CSV) + an optional generative-AI text step.

### 1.3 What it accomplishes and for whom

| Question | Answer |
|---|---|
| Primary objective | Turn a raw sperm microscopy video into measured, explained numbers without manual counting |
| What the whole system does | Video → validated frames → detections → tracks → motility & morphology → statistics → figures → report |
| Who would use it | Researchers and students in andrology/CV; people prototyping CASA ideas; teachers. **Not** clinicians making decisions |
| Practical importance | Manual analysis is slow and subjective; commercial CASA is expensive and opaque. An open, testable pipeline that states its accuracy is useful for research |

### 1.4 Why it is more than "a sperm detector"

A detector answers "where are the heads in *this* image?". Clinically relevant motility needs *the same
sperm over time* — so you need tracking; then you need measurements on each path (speed, straightness);
then rules that turn measurements into classes; then aggregation into sample-level percentages; then
honest evaluation and a readable report. Trinetra builds that whole chain and measures each link
(detection F1, tracking IDF1, motility agreement with expert tracks and with the laboratory).

### 1.5 Thirty-second presentation answer

> "Trinetra is an automated sperm-video analysis pipeline. It takes a phase-contrast microscopy video,
> detects sperm heads in every sampled frame with a YOLO11s model we fine-tuned on the VISEM-Tracking
> dataset, links them into tracks, measures each track's speed and straightness, classifies motility as
> progressive, non-progressive or immotile, describes head shape, and produces a PDF/JSON/CSV report
> with an optional AI-written summary. On unseen frames the detector reaches F1 0.845 versus 0.712 for
> a classical image-processing baseline, and the app's motility tracks the lab's motility across 20
> participants with a correlation of about 0.7. It's a transparent research prototype, not a
> diagnostic device."

### What I should understand
Trinetra is a *pipeline*, not a single model. One stage is a trained neural network (detection); the
others are classical algorithms, formulas and rules. It produces measurements plus a report, and it
always states how accurate those measurements are.

### Why this matters
Every later section explains one link in this chain. If you can say "video → detect → track →
measure → classify → aggregate → report", you already have the skeleton of the whole project.

### Important technical terms
CASA, phase-contrast microscopy, pipeline, detection, tracking, motility, morphology, ONNX, YOLO.

### Interview questions
1. **Q: Is Trinetra a deep-learning project?** A: Partly. Detection uses a fine-tuned YOLO11s network.
   Tracking, kinematics, motility rules, morphology and reporting are classical code and formulas. This
   split is deliberate: the hard perceptual task (finding tiny heads among debris) benefits from
   learning; the rest must be transparent and explainable, so formulas and stated thresholds are better.
2. **Q: What is the single output a user cares about?** A: The motility percentages (progressive /
   non-progressive / immotile) with the evidence behind them — tracks, figures and accuracy statements —
   delivered as a report.
3. **Q: Can it diagnose infertility?** A: No. It is not clinically validated; speeds are uncalibrated;
   morphology is geometric, not WHO grading; concentration and viability are not estimated.

### Check my understanding (answers in §20.2)
- C1.1 Why can't a single object detector produce motility percentages?
- C1.2 Name the one stage in Trinetra that was trained on data.

---

## 2. Problem statement — what problem are we actually solving?

### 2.1 How semen analysis is traditionally done
Following the WHO laboratory manual, a technician places a drop of semen in a counting chamber, looks
through a (often phase-contrast) microscope, and estimates: concentration (cells per mL, needs the
chamber depth), motility (share of sperm that are progressive, non-progressive, immotile), vitality
(needs a stain) and morphology (head/midpiece/tail defects, judged on a **stained smear at about
1000×**). Commercial CASA instruments automate parts of this with dedicated cameras and software.

### 2.2 What a phase-contrast video shows
Phase contrast turns small differences in optical thickness into brightness differences, so the
unstained sperm head appears as a **small bright spot with a halo** on a grey background; the thin tail
is faint. In VISEM-Tracking the frames are 640×480 pixels at about 50 fps; a head is roughly 10–25
pixels across.

### 2.3 Why manual and frame-by-frame analysis is hard
- **Many objects:** depending on the video, there are on average about 2 (video 23) to 66 (video 24)
  annotated objects per frame; video 13 has ~42.6 and the bundled video 11 ~38.
- **Movement:** fast sperm move several pixels per frame and cross each other; a person cannot follow
  dozens at once.
- **Subjectivity:** two technicians often disagree; results depend on experience.
- **Time:** counting a few hundred cells per sample is slow.

### 2.4 Why a video is harder than a still image
A still image only supports *counting* and *shape*. Motility is defined by movement *over time*, which
requires identifying the **same** sperm in consecutive frames (correspondence), coping with sperm that
enter/leave the field, overlap, or are missed for a frame, and measuring paths, not points.

### 2.5 Specific visual difficulties (all present in our data)
| Difficulty | Effect |
|---|---|
| Small objects | A 2-pixel box shift changes IoU a lot; shape detail is limited |
| Low contrast / brightness variation | Video means range from grey level 62 (video 13) to 170 (video 35) |
| Debris and round cells | Look like heads; cause false detections |
| Clusters / touching heads | One box for several cells, or ID switches |
| Edge objects | Half-visible heads at the border; annotators mostly skipped them |
| Noise / compression | Centroid jitter → spurious "movement" for immotile cells |

### 2.6 The concepts — kept separate
| Concept | Question it answers | In Trinetra |
|---|---|---|
| **Object detection** | Where are the sperm heads in *this* frame? | YOLO11s boxes + confidence |
| **Object tracking** | Which detection in frame *t* is the same sperm as in frame *t−1*? | `CentroidTracker` |
| **Motion estimation** | How far and how fast did it move? | Path length, displacement, VCL, VSL |
| **Motility analysis** | Is this sperm progressive, non-progressive or immotile? | Threshold rules on VCL/VSL/straightness |
| **Morphological analysis** | What does the head look like? | Area, aspect ratio, circularity, solidity → 7 geometric categories |
| **Statistical analysis** | What is true for the whole sample? | Percentages, means, counts per frame, evaluation metrics |
| **Interpretation & reporting** | What should a reader take away? | 14-section report; optional LLM paragraph or labelled template |

### 2.7 Problem statements
1. **Original problem:** Semen motility and morphology assessment is manual, slow, subjective, and
   automated systems are expensive and opaque.
2. **Technical problem:** Given a 640×480 phase-contrast video at ~50 fps, detect small, dense,
   low-contrast sperm heads in each sampled frame; associate them across frames into trajectories;
   compute per-trajectory kinematics; classify motility; describe head geometry; aggregate to
   sample-level statistics; and report these with measured accuracy.
3. **Objective of our solution:** An automated, transparent, testable pipeline whose every number is
   either measured, rule-derived (with the rule shown) or explicitly "not estimated", and whose accuracy
   is evaluated against expert annotations and laboratory values.
4. **Scope:**

| Can do (today) | Cannot do |
|---|---|
| Validate AVI/MP4/MOV, read metadata | Live microscope capture |
| Detect heads (F1 0.845 on unseen frames) | Separate a cluster into individual sperm (classes merged) |
| Track, compute VCL/VSL/straightness in **px/s** | Report µm/s (no calibration) |
| Classify motility with stated rules | WHO-validated motility thresholds |
| Geometric head categories | WHO/Kruger morphology grading, defect detection |
| Compare with expert labels and lab values | Clinical diagnosis or clinical validation |
| PDF/JSON/CSV report, optional LLM text | Concentration (needs chamber depth), vitality (needs stain) |

### What I should understand
The real target is *motility over time*, which forces detection + tracking + measurement. Shape and
counting are secondary outputs.

### Why this matters
It justifies the architecture: each concept in the table above is one stage.

### Important technical terms
Concentration, motility (progressive / non-progressive / immotile), vitality, morphology, correspondence,
trajectory.

### Interview questions
1. **Q: Why is motility the hardest quantity to automate?** A: It is defined over time, so it needs
   correct identity across frames. Detection errors and identity switches both corrupt speed estimates;
   a still-image method cannot measure it at all.
2. **Q: Why doesn't Trinetra estimate concentration?** A: Concentration is cells per volume. Converting
   a count of cells in a field of view into a volume needs the counting-chamber depth and the field's
   physical size (microscope calibration). The dataset gives neither, so the system says "not estimated"
   instead of guessing.
3. **Q: Why is morphology weaker than motility?** A: Clinical morphology is judged on stained smears at
   ~1000×, including midpiece and tail. In a 640×480 phase-contrast video a head is 10–60 px of area and
   the tail is barely visible, so only coarse geometry is measurable.

### Check my understanding (answers in §20.2)
- C2.1 Give one reason a perfect detector could still produce wrong motility percentages.
- C2.2 Which two quantities from the WHO workflow does Trinetra explicitly *not* estimate, and why?

---

## 3. Why this approach? (Why a pipeline, not one model)

### 3.1 The argument stage by stage
| Stage | Why it exists | What breaks without it |
|---|---|---|
| Validation | Reject corrupt/unsupported files early with a clear code | Crashes deep inside detection; misleading partial results |
| Sampling (10 fps, contiguous) | 50 fps neighbours are nearly identical; 10 fps keeps motion and saves compute | 5× the compute; or, if frames were spread over the video, no consecutive motion to track |
| Preprocessing | Each detector needs its input in a specific form (grey, shape, scale) | Model sees wrong shape → misses (we measured this: square padding hid bottom-edge sperm) |
| Detection | Finds candidate heads | Nothing to track |
| Tracking | Gives each sperm an identity over time | No paths → no speeds → no motility |
| Kinematics + motility | Turns paths into numbers and classes | Only counts, no motility |
| Morphology | Describes head shape | No shape summary |
| Aggregation + evaluation | Sample-level results; accuracy where ground truth exists | No summary; no evidence of reliability |
| Visualization | Lets a human check the machine | Unverifiable numbers |
| Interpretation (optional) | Readable summary | Report still complete (template), just less prose |
| Report | Portable deliverable | Results stuck in the app |

### 3.2 Why temporal information matters
Speed is distance over time. With `Δt = 0.1 s` between samples, a sperm that moves 2 px per sample has
VSL ≈ 20 px/s — exactly the progressive threshold. Losing frames or mixing identities changes these
numbers directly.

### 3.3 Why separate stages are useful
Each stage has one input type and one output type, so it can be tested alone (131 automated tests),
replaced alone (classical detector → YOLO without touching tracking), and measured alone (detection F1,
tracking IDF1, motility agreement). A failure stops at a named stage with a message.

### What I should understand
Each stage removes one gap between "pixels" and "a motility percentage". Removing any stage breaks the
chain or removes the evidence.

### Interview questions
1. **Q: Could an end-to-end network predict motility percentages directly from video?** A: Research has
   tried (e.g. regression from VISEM videos [Hicks 2019]). It needs many labelled samples (we have 20
   participants with lab values) and gives no per-sperm evidence or explanation. A modular pipeline is
   explainable, testable and works with our small data.
2. **Q: Why sample contiguously instead of spreading frames over the whole video?** A: Tracking and
   velocity need consecutive frames close in time. The sampler takes a contiguous window (e.g. 300 frames
   at 10 fps = 30 s from the start time).

### Check my understanding (answers in §20.2)
- C3.1 What would happen to VSL if you sampled at 5 fps instead of 10 fps but forgot to change Δt?

---

# PART B — DATASET

## 4. Dataset investigation

### 4.A Identity and origin
| Attribute | Verified information |
|---|---|
| Name | **VISEM-Tracking** (annotated tracking extension of **VISEM**) |
| Publisher | Simula Metropolitan Center / Oslo Metropolitan University; Thambawita et al., *Scientific Data* 10:260 (2023) |
| Sources we used | Zenodo record 7293726 (training sessions download it); Kaggle copy `vlbthambawita/visemtracking` (per-video MP4s and the lab CSV); Hugging Face mirror `sperm-net/VISEM-Tracking` (per-video JSON used to build the bundled sample's labels) |
| Public/private | Public |
| Licence | VISEM-Tracking: CC BY 4.0; original VISEM: CC BY-NC 4.0 |
| Original purpose | Benchmark for sperm detection and tracking (boxes + track IDs), building on VISEM's multimodal data |
| Why we chose it | It is one of very few open datasets with **expert boxes and track IDs** on human sperm video, which lets us train a detector and *measure* detection, tracking and motility honestly |

### 4.B Composition (measured)
| Item | Value | How verified |
|---|---|---|
| Annotated videos | **20**, IDs 11, 12, 13, 14, 15, 19, 21, 22, 23, 24, 29, 30, 35, 36, 38, 47, 52, 54, 60, 82 | Lab CSV + data summaries |
| Duration | 30.0 s each | `probe_video` on all 20 MP4s |
| Frame rate | 48–50 fps (most ~50) | `probe_video` |
| Resolution | 640×480 for all 20 | `probe_video` |
| Total frames (MP4s) | **29,370** | Sum of frame counts |
| Frames we used for training/eval | Every 5th frame: **5,874** images | Data summary |
| Annotated boxes in those 5,874 frames | **131,307** | Data summary |
| Classes (box counts in the 5,874 frames) | 0 = sperm **122,515** (93.3 %), 1 = sperm cluster **4,369** (3.3 %), 2 = small or pinhead sperm **4,423** (3.4 %) | Data summary |
| Unannotated clips | 457 thirty-second clips from other participants were used (after removing 45 from val/test participants) | Training script / plan |
| Laboratory data | `semen_analysis_data_Train.csv`: one row per participant (20 rows) | Downloaded file |
| Microscopy | Phase-contrast (bright heads with halo) | Visual inspection; dataset description |
| Original VISEM | Videos of 85 participants, **no boxes** | Dataset documentation |

Do not confuse: **20 videos** ≠ **29,370 frames** ≠ **5,874 used images** ≠ **131,307 boxes** ≠ **20
participants with lab values**.

### 4.C Data format
- **Video:** MP4 (H.264) in the Kaggle copy; per-frame JPEG images in the Zenodo archive
  (`<id>/images/<id>_frame_<n>.jpg`). Frames are stored as 3-channel images but the content is grey.
- **Labels (YOLO format), one text file per frame:** `class cx cy w h`, all normalised to 0–1 by the
  image width/height, box centre + size. A second folder (`labels_ftid`) prefixes each line with a
  **track ID**: `track class cx cy w h`.
- **Bundled sample labels** (in the app): converted to a compact JSON
  `{"frames": {"<frame>": [[x, y, w, h, class_id, track_id], ...]}}` in **pixels**, top-left corner.
- **Lab CSV columns:** ID, Sperm concentration (×10⁶/mL), Total sperm count, Ejaculate volume, Sperm
  vitality (%), Normal spermatozoa (%), Head defects (%), Midpiece and neck defects (%), Tail defects (%),
  Cytoplasmic droplet (%), Teratozoospermia index, Progressive motility (%), Non progressive sperm
  motility (%), Immotile sperm (%), HDS (%), DFI (%).

**Illustrative sample (schema real, values illustrative):**
```
11/images/11_frame_750.jpg           640×480 grey frame
11/labels_ftid/11_frame_750_with_ftid.txt
  23 0 0.4531 0.6125 0.0281 0.0354     # track 23, class sperm, centre (290, 294) px, 18×17 px box
  41 1 0.7016 0.2208 0.0563 0.0500     # track 41, class cluster
```
Conversion to pixels: `x_px = (cx − w/2)·640`, `y_px = (cy − h/2)·480`, `w_px = w·640`, `h_px = h·480`.

### 4.D Annotation structure
| Annotation | Available? | Used for |
|---|---|---|
| Bounding boxes per frame | ✅ yes | Training and scoring detection |
| Class per box (3 classes) | ✅ yes | Merged to one class for the shipped model; tested as 3 classes (E3) |
| Track IDs | ✅ yes (`labels_ftid`) | Tracking evaluation; "same rules on expert tracks" motility check; speed terciles |
| Segmentation masks | ❌ no | — (head shape comes from our own contour) |
| Per-sperm motility labels | ❌ no | Gap: we compute motility with rules; compare (a) with the rules applied to expert tracks, (b) with lab percentages |
| Per-sperm morphology labels | ❌ no | Gap: only participant-level lab morphology % exists |
| Sample-level lab values | ✅ yes (20 participants) | Section 13.6 comparison |

Annotations are **frame-level** (boxes) plus **track-level** identity; lab values are **participant-level**.

### What I should understand
VISEM-Tracking gives boxes and track IDs for 20 thirty-second videos; it does not give per-sperm motility
or morphology labels, so those are computed by rules and checked indirectly.

### Interview questions
1. **Q: How many training images did you have?** A: The full set has 29,370 frames; we used every 5th
   frame (5,874 images, 131,307 boxes) because neighbouring frames at 50 fps are near-duplicates. The
   shipped model trained on 4,992 images from 17 videos.
2. **Q: Is the dataset balanced?** A: No. 93 % of boxes are "sperm"; clusters and pinheads are ~3 %
   each. That is one reason we merged the classes.

### Check my understanding (answers in §20.2)
- C4.1 A label line reads `0.5 0.5 0.03125 0.0417`. What pixel box (x, y, w, h) is that in a 640×480 frame?
- C4.2 Which annotation makes tracking evaluation possible?

---

## 5. Dataset preparation and usage

### 5.1 Two different uses
| Use | Data | Preparation |
|---|---|---|
| **Training/evaluating the detector** (Kaggle) | Zenodo archive frames + labels | Every 5th frame; classes merged; split **by video**; letterbox to 640 inside Ultralytics |
| **Running the app** | Any AVI/MP4/MOV | Streamed, sampled at 10 fps, kept grey; the detector letterboxes to its 480×640 input |

### 5.2 Splits (always by video)
| Split | Shipped model (v7) | Improvement study (E1…E11b) |
|---|---|---|
| Train | 17 videos (all except 11, 14, 38): **4,992** images, **115,472** boxes | 14 videos: **4,110** images, 87,396 boxes |
| Validation | Videos 14, 38: 588 images, 4,517 boxes | Videos 13, 22, 52: 876 images, 19,321 boxes |
| Test | Video 11: 294 images, 11,318 boxes | Videos 11, 60, 82: 888 images, 24,590 boxes |

The bundled app sample is the first 30 s of **video 11**, never used to train the shipped model.

### 5.3 Why splitting by video matters (data leakage)
Consecutive frames of one video are almost identical (at 50 fps the median object moves well under a
pixel between frames in most videos). If frames of one video were in both train and test, the model
would be tested on near-copies of training images and the score would mostly measure memorisation.
The literature review behind our plan (evidence item 13 in `docs/final plan.md`) found how large this
effect is on VISEM-Tracking: split by video, mAP50 about 0.14; split by time within each video, 0.91;
every-5th-frame random split, 0.995. Most published scores use leaky splits, so we compare only with
video-disjoint results and always split by video.

### 5.4 Other preparation details
- **Frame stride 5** (≈10 fps): near-duplicate removal; also matches the app's sampling.
- **Resizing:** the training framework letterboxes 640×480 to its 640 input; the exported model runs at
  480×640 natively (no padding).
- **Normalisation:** pixel values divided by 255 (0–1) inside the model input.
- **Augmentation (training only):** horizontal and vertical flips (p = 0.5 each), scale ±0.3,
  brightness (HSV value) ±0.3, saturation ±0.2, **no hue change** (grey video), mosaic.
- **No denoising or contrast enhancement** is fed to the trained model; CLAHE is only a display preview.
- **Grey:** the app keeps grey frames in memory and converts to 3 identical channels for the network.

### 5.5 Quality and limitations
| Limitation | Evidence | Effect |
|---|---|---|
| Few participants (20) | Dataset | Noisy validation (3 videos); limited generalisation |
| Class imbalance | 93 / 3 / 3 % | Clusters never detected as such (cluster recall 0.00 in E3) |
| Border objects unlabelled | Error analysis: most "false positives" at the edge were half-visible sperm | Full-frame precision understated → we also report "interior" scores |
| Brightness range | Grey means 62–170; val video 13 darker than every training video | Possible domain shift |
| Label noise in box size | Low mAP50-95 (0.180 on test) | Boxes find sperm but don't fit tightly; IoU 0.3 used |
| Mostly immotile sperm | 15 of 20 videos: median motion ≤ 0.25 px per 5 frames | Few fast swimmers to learn/track; motion features weak |
| One lab, one microscope | Dataset | Unknown behaviour on other equipment |

### 5.6 Dataset summary
| Attribute | Actual information |
|---|---|
| Dataset name | VISEM-Tracking (from VISEM) |
| Source | Simula / OsloMet; Zenodo 7293726; Kaggle `vlbthambawita/visemtracking` |
| Total videos | 20 annotated (30 s each); 457 unannotated clips used for pseudo-labels; VISEM has 85 participants |
| Total frames | 29,370 (annotated MP4s); 5,874 used (every 5th) |
| Resolution | 640×480 |
| Frame rate | 48–50 fps |
| Annotation types | Boxes, 3 classes, track IDs (frame-level); lab semen analysis (participant-level) |
| Classes | sperm, sperm cluster, small/pinhead sperm (merged to "sperm" in the shipped model) |
| Train split | Shipped: 17 videos / 4,992 images. Study: 14 videos / 4,110 images |
| Validation split | Shipped: videos 14, 38. Study: 13, 22, 52 |
| Test split | Shipped: video 11. Study: 11, 60, 82 |
| Main limitations | 20 participants, class imbalance, unlabelled border objects, mostly immotile sperm, single source, no calibration |

### What I should understand
Training used every 5th frame of 20 videos split **by video**; the app samples at 10 fps; no denoising is
applied for the trained model; augmentations only during training.

### Interview questions
1. **Q: Why every 5th frame?** A: At ~50 fps consecutive frames are near-identical; every 5th frame
   (~10 fps) removes redundancy, cuts training time and RAM, and matches the app's sampling rate.
2. **Q: What is the "interior" score?** A: Scoring that ignores objects centred within 20 px of the
   edge, because annotators mostly skipped half-visible sperm there — so an edge detection can't be
   judged right or wrong. We always report full-frame and interior.

### Check my understanding (answers in §20.2)
- C5.1 Why would a random frame-level split give a near-perfect but meaningless score?
- C5.2 Why is hue augmentation disabled?

---

# PART C — THE CURRENT SOLUTION

## 6. Architecture at a glance

The orchestrator `run_analysis()` runs **11 named stages**. Each stage records `status` (queued /
processing / completed / warning / skipped / failed), duration and a message. If a stage raises, it is
marked failed and every later stage is marked skipped — no half-finished result is presented as
complete.

**Execution order (as the code runs it):**

```
 1 ingestion                 probe_video: validate + metadata
 2 frame_extraction          iter_sampled_frames: 10 fps, ≤300 frames, contiguous, kept grey
 3 preprocessing             choose detector; record its input steps; CLAHE preview image
 4 detection                 YOLO11s (ONNX) per frame  [fallback: classical top-hat]
 5 tracking                  CentroidTracker → tracks; keep tracks ≥ 5 points; kinematics
 6 motility                  classify each track; percentages and means
 7 morphology                head contour features of each track's best detection → categories
 8 statistical_aggregation   counts; "not estimated" fields; evaluation vs ground truth if supplied
 9 visualization             8 figures (overlays, charts, PR curve when GT exists)
10 llm_interpretation        Groq chat completion or labelled template  (runs BEFORE the report)
11 report_generation         14-section report → JSON, CSV, PDF
```

Note: the stage list *displayed* in the UI puts "Report generation" before "LLM interpretation", but the
code runs the interpretation first so the report can include it.

Two front doors call this same function: the **Streamlit app** (pages Workspace, Results, Reports) and
the **FastAPI backend** (`/api/videos`, `/api/analysis`, `/api/reports`, results stored in SQLite).

| Stage | Status |
|---|---|
| 1–9, 11 | ✅ Working (covered by tests; measured where measurable) |
| 7 Morphology | 🟡 Working; measured against lab: no agreement (expected for video) |
| 6 Motility | 🟡 Working; agrees with expert tracks (3.7 pp), ~10–13 pp from lab |
| 10 LLM | ⚪ External: needs a valid Groq key; otherwise a labelled template (always works) |

---

## 7. The pipeline, stage by stage

For each stage: **what / why / input / internals / technique / maths / output / dependants / failure /
validation.**

### Stage 1 — Video ingestion & validation (`probe_video`)
- **Why:** catch bad files before doing work; get real metadata for later maths (fps → Δt).
- **Input:** a file path and its name.
- **Internals:** checks extension ∈ {.avi, .mp4, .mov}; non-empty; `cv2.VideoCapture` opens; **decodes
  one frame** (proves the codec works); reads width/height from that frame, fps, frame count, FourCC codec.
  If fps is missing or absurd (≤0, ≥1000, NaN), assumes **50 fps** and flags `fps_assumed`.
- **Maths:** `duration = frame_count / fps`.
- **Output:** `VideoInfo` (filename, size, width, height, fps, fps_assumed, frame_count, duration, codec).
- **Dependants:** sampling (fps), reporting (metadata), the UI metadata row.
- **Failure:** raises `VideoValidationError` with a machine code: `unsupported_format`, `empty_file`,
  `unreadable_video`, `no_decodable_frames`. Assumed fps gives a *warning*, not a failure.
- **Validation:** tests for real metadata, corrupt file, unsupported type.

### Stage 2 — Frame extraction (`iter_sampled_frames`)
- **Why:** 50 fps is redundant; memory must stay small.
- **Input:** path, source fps, sampling fps (default 10), max frames (default 300), start time (default 0).
- **Internals:** `step = source_fps / sampling_fps` (49.8/10 = 4.98). Walk frames with `grab()` (no
  decoding); `retrieve()` (decode) only when `index ≥ round(next_pick)`, then `next_pick += step`.
  Contiguous window from `start_s`. Each kept frame is converted to **grey** (≈0.3 MB instead of ≈0.9 MB).
- **Maths:** sample *k* is source frame ≈ `round(start_index + k·step)`; timestamp = `source_index / fps`.
- **Output:** list of `SampledFrame(sample_index, source_index, timestamp_s, image)`; window length.
- **Dependants:** every later stage; timestamps feed velocity.
- **Failure:** no frame extracted → `StageFailed` ("No frames could be extracted…"). A start time beyond
  the video is blocked in the UI.
- **Validation:** test "contiguous capped sampling".

### Stage 3 — Preprocessing
- **Why:** each detector needs a specific input; the user needs a readable preview.
- **Input:** frames, detector choice.
- **Internals:** creates the detector. If YOLO weights or onnxruntime are missing, records a
  `fallback_reason` and switches to the classical detector. Records the detector's own input steps:
  - YOLO: `grayscale → 3 channels`, `letterbox(640×480, grey 114 above)`, `scale to 0–1`.
  - Classical: `grayscale`, `gaussian_blur(3)`, `white_tophat(11 px)`, `threshold(75)`, `morph_open(2 px)`.
  Saves a **CLAHE** preview (clip 2.0, 8×8 tiles) of the middle frame — display only.
- **Output:** detector object; `preprocessing` record; preview figure.
- **Failure:** fallback is a warning; detection stage fails if no detector is available.
- **Validation:** letterbox tests (native shape needs no padding; boxes map back to frame coordinates).

### Stage 4 — Detection
- **Why:** find candidate heads in each frame.
- **Input:** each grey frame.
- **Technique (default):** `OnnxSpermDetector` — YOLO11s (ONNX, CPU).
  1. Grey → 3-channel BGR; letterbox to the network shape (480×640 for our export → no resize, no padding);
     BGR→RGB, HWC→NCHW, `/255`.
  2. Network output `(1, 5, 6300)`: for each of 6,300 anchor points, box centre `(cx, cy)`, size `(w, h)`
     and one class score. 6,300 = 60×80 + 30×40 + 15×20 grid cells at strides 8, 16, 32 on 480×640.
  3. Keep scores ≥ **0.425** (from the sidecar `sperm_yolo11s.json`).
  4. Undo letterbox: `x = (cx − left)/r`, `y = (cy − top)/r`, sizes `/r`.
  5. **Non-maximum suppression** at IoU 0.5 (`cv2.dnn.NMSBoxes`).
  6. Clip to the image; centroid = box centre.
  7. **Head features** for morphology: inside the box, Gaussian blur (3) → white top-hat (11 px
     ellipse) → **Otsu** threshold → contours → the contour nearest the box centre →
     `contour_features`.
- **Output:** list of `Detection(frame_index, x, y, w, h, cx, cy, area, score, features)`; per-frame
  counts; mean/min/max per frame.
- **Dependants:** tracking (centroids), morphology (features), evaluation (boxes, scores), overlays.
- **Failure:** no detections → warning "downstream stages will report empty results"; detector
  unavailable → failure (after fallback attempt).
- **Validation:** `training/evaluate.py` on held-out frames (Section 13).

### Stage 5 — Tracking
- **Why:** identity over time.
- **Input:** per-frame detections with their sample index and timestamp.
- **Technique:** `CentroidTracker(max_distance=25 px, max_missed=2, motion_model="none")`:
  1. For every active track and every detection, distance from the track's last centre (or predicted
     centre if the motion model is on) to the detection centre.
  2. Keep pairs ≤ 25 px; **sort all pairs globally by distance**; accept greedily if neither the track nor
     the detection is already used.
  3. Unmatched track: `missed += 1`; closed when `missed > 2`.
  4. Unmatched detection: new track with a new ID.
  5. After the last frame, all tracks are returned; those with **≥ 5 points** are "valid".
  6. For each valid track: `compute_track_metrics` (Section 9.D).
- **Output:** tracks (`id`, points with frame index, time, x, y, detection index); counts of total/valid
  tracks; mean track length.
- **Dependants:** motility, morphology (which detections belong to a track), trajectory figure.
- **Failure:** no valid tracks → warning; later stages report empty results.
- **Validation:** unit tests (IDs kept, gaps, crossing tracks); `scripts/eval_tracking.py` (Section 13.5).

### Stage 6 — Motility
- **Input:** valid tracks with metrics.
- **Rules (`MotilityConfig` defaults, configurable in the UI):**
  ```
  if VSL < 4 px/s and VCL < 12 px/s:             immotile
  elif VSL ≥ 20 px/s and straightness ≥ 0.5:     progressive
  else:                                           non-progressive
  ```
- **Output:** counts and percentages per class, motile % = progressive + non-progressive, mean VCL, VSL,
  straightness; per-track class.
- **Validation:** unit tests; vs expert tracks (3.65 pp mean difference on video 11); vs lab (Section 13.6).

### Stage 7 — Morphology
- **Input:** valid tracks; for each, the detection with the highest score.
- **Technique:** classify that detection's contour features with the first matching rule:
  `small (area<10) → large (area>120) → low_solidity (<0.75) → elongated (AR>2.2) →
  rounded (AR≤1.4 and circularity≥0.7) → irregular (circularity<0.5) → normal_like`.
- **Output:** counts and % for 7 categories; mean area, aspect ratio, circularity, solidity; per-object records.
- **Can be disabled** in configuration (then "skipped", explained in the UI).
- **Validation:** feature tests (circle, rotated ellipse); lab comparison (no agreement, Section 13.6).

### Stage 8 — Statistical aggregation & evaluation
- **Internals:** detections per frame mean and population standard deviation (with the note "frame-level
  counts are not unique cells"); `concentration` and `viability` set to "Not estimated" with reasons.
  If ground truth is supplied (the bundled sample), `_evaluate` scores detection with IoU ≥ 0.3 and runs
  the **same motility rules on the expert tracks over the same frames**, reporting the difference.
- **Output:** `aggregation`, `evaluation` (detection metrics, PR curve, motility comparison).
- **Failure:** without GT → evaluation "not_available" with a reason.

### Stage 9 — Visualization
Up to 8 figures: detection overlay (yellow = detector, blue = expert), trajectories coloured by class,
motility bar chart, VCL histogram, morphology bar chart, detections-per-frame line (with expert counts),
precision–recall curve (with GT), plus the CLAHE preview from stage 3.

### Stage 10 — LLM interpretation (optional)
Builds a JSON of **aggregated numbers only** (no images, paths or identifiers), sends it to Groq with a
strict system prompt, or returns a labelled template. Details in Section 12.

### Stage 11 — Report generation
14 sections: sample info (synthetic IDs), analysis info, video info, detection, tracking, motility,
morphology, statistics, visualisation summary, evaluation, AI interpretation, limitations, research
disclaimer, dataset attribution. Every row has a **source label** (measured, heuristic, ground truth,
configuration, synthetic, not estimated). Exported as JSON, CSV and PDF (ReportLab, with figures).

### What I should understand
Eleven stages, each with one job and a status. Only stage 4 is a neural network; stage 10 is the only
external dependency and is optional.

### Interview questions
1. **Q: What happens if the trained weights are missing?** A: Stage 3 records a fallback reason and uses
   the classical top-hat detector; the run completes with a warning, and the report states which detector ran.
2. **Q: Why does stage 8 run motility rules on the expert tracks?** A: To isolate the error of our
   detection+tracking from the error of the rules: same rules, same frames, only the tracks differ.
3. **Q: Why is the LLM stage before the report even though the UI lists it last?** A: The report
   includes the interpretation section, so the text must exist first.

### Check my understanding (answers in §20.2)
- C7.1 A track has 4 points. Does it contribute to motility percentages?
- C7.2 Which stage would you change to support a new detector, and which stages would not change?

---

## 8. Computer vision fundamentals (as used here)

| Concept | Intuition | In Trinetra |
|---|---|---|
| **Pixel / image** | A grid of numbers; grey images have one number (0–255) per pixel | Frames are 480 rows × 640 columns, `uint8` |
| **Resolution** | How many pixels | 640×480; a head ≈ 10–25 px across |
| **Grayscale** | One intensity per pixel; colour adds nothing for phase contrast | `to_gray`: `Y = 0.299R + 0.587G + 0.114B` (OpenCV) |
| **Normalisation** | Rescale values to a standard range | Network input `/255` → 0–1. (A min-max `normalize` op exists but isn't in the default path) |
| **Filtering / noise reduction** | Replace each pixel by a weighted average of neighbours | Gaussian 3×3 (classical detector, head features) |
| **Contrast enhancement** | Stretch local contrast | CLAHE — preview only |
| **Thresholding** | Pixel → white/black by a cut-off | Fixed 75 (classical) or **Otsu** (head features) |
| **Morphological operations** | Shape-based filters on images | White top-hat (find small bright spots); opening (remove specks) |
| **Object detection** | Find each object's box + confidence | YOLO11s |
| **Bounding box** | Rectangle `(x, y, w, h)` | Pixels, top-left origin |
| **IoU** | Overlap of two boxes, 0–1 | NMS (0.5), evaluation (0.3), MOT scoring (0.3) |
| **Confidence** | Model's score for "this is a sperm" | Kept if ≥ 0.425 |
| **NMS** | Remove duplicate boxes on one object | `cv2.dnn.NMSBoxes`, IoU 0.5 |
| **Tracking / association** | Link detections over time | Greedy nearest centroid |
| **Centroid** | Centre point | Box centre (YOLO); contour moments (classical) |
| **Displacement** | Distance moved | Euclidean distance |
| **Velocity** | Distance / time | VCL, VSL in px/s |
| **Acceleration** | Change of velocity | **Not computed** |
| **Trajectory** | Ordered list of positions | `Track.points` |
| **Motion classification** | Group by movement | 3 motility classes |
| **Morphological measurements** | Shape numbers | Area, perimeter, aspect ratio, circularity, convexity, solidity, equivalent diameter |

Background techniques **not used** as part of our solution: optical flow, Kalman filtering, Hungarian
assignment in the app's tracker (the evaluation script uses Hungarian assignment for scoring only),
segmentation networks, appearance re-identification.

---

# PART D — MATHEMATICS

## 9. Mathematical foundation

### 9.A Image processing

**Pixel normalisation (network input)**
$$ \hat I(x,y)=\frac{I(x,y)}{255} $$
Example: a head pixel of 214 → 0.839. Keeps inputs in the range the network was trained on.

**Gaussian filter**
$$ G(x,y)=\frac{1}{2\pi\sigma^2}\,e^{-\frac{x^2+y^2}{2\sigma^2}} $$
`x, y` = offset from the kernel centre, `σ` = spread. The blurred image is the convolution
$I_b(x,y)=\sum_{i,j} G(i,j)\,I(x-i,y-j)$ with weights normalised to sum to 1. We use a **3×3** kernel;
the call passes σ = 0, so OpenCV picks the kernel itself; for size 3 it uses its fixed table
**[0.25, 0.5, 0.25]** per axis (the binomial approximation of a Gaussian; the formula
$\sigma = 0.3\,((k-1)/2-1)+0.8 = 0.8$ gives almost the same weights, [0.24, 0.52, 0.24]). The 2-D kernel
is the outer product, i.e. weights 1/16, 2/16, 1/16 / 2/16, 4/16, 2/16 / 1/16, 2/16, 1/16. Example (one
row, pixels 100, 200, 100 around a bright head pixel): $0.25·100+0.5·200+0.25·100 = 150$ — the spike is
softened, single-pixel noise is suppressed, the head stays bright. Next stage: the top-hat sees a smoother
peak.

**White top-hat**
$$ \text{TopHat}(I)=I-(I\circ B),\qquad I\circ B=(I\ominus B)\oplus B $$
Opening ($\circ$) with an 11-px elliptical element $B$ removes bright features smaller than $B$;
subtracting the opening from the image keeps **only** those small bright features (heads) and removes
slow background changes. Example: background 100, head 220 over 6 px. Opening flattens the head to
≈100, so top-hat ≈ 120 at the head and ≈ 0 elsewhere.

**Thresholding**
- Fixed: $M(x,y)=255$ if $R(x,y)>75$, else 0 (classical detector).
- **Otsu** (head features): chooses $t$ that maximises between-class variance
  $\sigma_b^2(t)=\omega_0(t)\,\omega_1(t)\,[\mu_0(t)-\mu_1(t)]^2$, where $\omega$ = class pixel fractions and
  $\mu$ = class means. Adapts to each box's contrast.

**Opening (2 px)** removes isolated white specks from the mask (classical detector).

**CLAHE** (preview): histogram equalisation per 8×8 tile with clip limit 2.0 to avoid amplifying noise.

### 9.B Object detection

**Box from YOLO output:** centre/size → corners: $x_1=c_x-\frac{w}{2},\; y_1=c_y-\frac{h}{2}$.
Letterbox inverse: $x=(x'-\text{left})/r$, $y=(y'-\text{top})/r$ with $r=\min(H_{in}/H, W_{in}/W)$.
For our 480×640 export, $r=1$, left = top = 0 — the identity.

**Area:** $A = w\cdot h$.

**IoU**
$$ \text{IoU}(A,B)=\frac{|A\cap B|}{|A\cup B|}=\frac{I}{A_A+A_B-I},\quad
I=\max(0,\min(x_2^A,x_2^B)-\max(x_1^A,x_1^B))\cdot\max(0,\min(y_2^A,y_2^B)-\max(y_1^A,y_1^B)) $$
Example: A = (100,100,18,18), B = (104,102,18,18). Overlap = 14×16 = 224; union = 324+324−224 = 424;
**IoU = 0.528**. A 4-px shift on an 18-px box already halves the overlap — why we use 0.3 for scoring.

**Confidence threshold:** keep box if $s\ge 0.425$. Chosen on frames 0–695 of video 11 by highest F1.

**NMS:** sort boxes by score; keep the best; drop any remaining box with IoU > 0.5 to a kept box;
repeat. Example: scores 0.91 and 0.62 on the same head with IoU 0.7 → keep 0.91 only.

### 9.C Tracking (association)

Implemented: **centroid distance with greedy global matching and gating.** Not implemented in the app:
IoU association, Hungarian assignment, Kalman filtering.

$$ d_{ij}=\sqrt{(x_j-\hat x_i)^2+(y_j-\hat y_i)^2} $$
$(\hat x_i,\hat y_i)$ = last position of track *i* (or its prediction), $(x_j,y_j)$ = detection *j*.
Candidate pairs: $d_{ij}\le 25$ px. Sort ascending; accept a pair if neither side is taken.

**Worked example (3 frames):**
- Frame 0: detections at (100,100) and (300,200) → tracks #1, #2.
- Frame 1: detections at (103,100) and (300,201). Distances: #1→(103,100) = 3; #2→(300,201) = 1;
  cross pairs > 25 → rejected. Accept 1 then 3. IDs kept.
- Frame 2: only (106,100) detected. #1 matched (d = 3). #2 unmatched → `missed = 1` (still alive).
- Frame 3: (300,203) reappears → d = 2 from #2's last point → #2 continues (gap bridged). If missing for
  3 frames (`missed = 3 > 2`), #2 closes and a reappearance gets a new ID.

**Optional constant-velocity prediction** (off by default):
$$ \mathbf v_t=\alpha\,\frac{\mathbf p_t-\mathbf p_{t-1}}{f_t-f_{t-1}}+(1-\alpha)\,\mathbf v_{t-1},\quad\alpha=0.5,\qquad
\hat{\mathbf p}(f)=\mathbf p_{last}+\mathbf v\,(f-f_{last}) $$
with $|\mathbf v|$ capped at 25 px/frame. Measured to give *more* ID switches on VISEM (Section 13.5).

### 9.D Motion and motility

Track points $p_0,\dots,p_{n-1}$ with times $t_0,\dots,t_{n-1}$ (Δt = 0.1 s at 10 fps).

**Smoothing (3-point moving average, endpoints fixed):** $\tilde p_i=\frac{1}{3}(p_{i-1}+p_i+p_{i+1})$
for $0<i<n-1$; $\tilde p_0=p_0$, $\tilde p_{n-1}=p_{n-1}$. Removes centroid jitter without shortening the path.

**Step distance:** $d_i=\sqrt{(\tilde x_i-\tilde x_{i-1})^2+(\tilde y_i-\tilde y_{i-1})^2}$

| Metric | Formula | Unit |
|---|---|---|
| Path length $L$ | $\sum_{i=1}^{n-1} d_i$ | px |
| Displacement $D$ | $\lVert p_{n-1}-p_0\rVert$ (raw end points) | px |
| Duration $T$ | $t_{n-1}-t_0$ | s |
| VCL | $L/T$ | px/s |
| VSL | $D/T$ | px/s |
| Straightness | $\min(1,\max(0,D/L))$, 0 if $L=0$ | — |
| Max speed | $\max_i d_i/(t_i-t_{i-1})$ | px/s |

**Worked example (5 points, Δt = 0.1 s):** (0,0), (3,0), (6,1), (9,1), (12,0).
Smoothed: (0,0), (3,0.33), (6,0.67), (9,0.67), (12,0). Steps ≈ 3.02, 3.02, 3.00, 3.07 → $L$ ≈ 12.11 px.
$D$ = 12 px, $T$ = 0.4 s. **VCL ≈ 30.3 px/s, VSL = 30 px/s, straightness ≈ 0.991.**
Rules: VSL ≥ 20 and straightness ≥ 0.5 → **progressive**.

**Why frame rate matters:** speeds divide by real time. The sampler stores real timestamps
(`source_index / fps`), so 5 or 10 fps both give px/s — but at lower fps the path between samples is
straighter (curves cut), which lowers VCL.

**Physical units:** converting px → µm needs the microscope's µm-per-pixel. The dataset provides none,
so **all speeds stay in px/s**, and the motility thresholds (4, 12, 20 px/s, 0.5) are our own, not WHO µm/s.

### 9.E Morphology (geometry of the head contour)
| Feature | Formula | Meaning |
|---|---|---|
| Area $A$ | pixels inside the contour (`contourArea`) | Size |
| Perimeter $P$ | contour length (`arcLength`) | Boundary length |
| Aspect ratio | major / minor side of the min-area rotated rectangle | Elongation (1 = round) |
| Circularity | $4\pi A/P^2$ | 1 for a circle, lower for irregular |
| Convexity | hull perimeter / $P$ | Boundary dents |
| Solidity | $A$ / hull area | Concavities |
| Equivalent diameter | $\sqrt{4A/\pi}$ | Diameter of a circle with the same area |

Example: a circle of radius 4 px: $A≈50.3$, $P≈25.1$, circularity $= 4\pi·50.3/25.1^2≈1.0$, equivalent
diameter 8 px. An ellipse with axes 10×4: aspect ratio 2.5 → "elongated".

These are **geometric** descriptors, not biological morphology. The system does not detect acrosome,
midpiece or tail defects.

### 9.F Statistics
| Statistic | Formula | Unit / interpretation | Limitation |
|---|---|---|---|
| Class % | $100·n_c/N_{valid}$ | % of valid tracks | Tracks ≠ cells (fragments, edge objects) |
| Motile % | progressive % + non-progressive % | % | Same |
| Mean VCL/VSL/straightness | arithmetic mean over valid tracks | px/s | Uncalibrated |
| Count per frame | mean, population SD of detections per frame | objects/frame | Counts the same cell in many frames |
| Precision / recall / F1 | §13.2 | 0–1 | Depends on IoU threshold and border policy |
| Count MAE | $\frac1F\sum_f |n^{gt}_f-n^{pred}_f|$ | heads/frame | — |
| Count RMSE | $\sqrt{\frac1F\sum_f (n^{gt}_f-n^{pred}_f)^2}$ | heads/frame | — |
| R² | $1-SS_{res}/SS_{tot}$ | — | Meaningless when GT counts barely vary (comes out negative) |

### What I should understand
The maths is short: IoU for boxes, Euclidean distance for association and path length, ratios for
speeds and shape. Everything is in pixels and seconds.

### Interview questions
1. **Q: Why use IoU 0.3 instead of 0.5 for scoring?** A: Heads are ~18 px boxes; a 4-px offset already
   drops IoU to ≈0.5 although the right object was found. 0.3 judges "found the right head" rather than
   "drew the box exactly like the annotator".
2. **Q: Difference between VCL and VSL?** A: VCL uses the full curved path; VSL only the straight line
   from start to end. Their ratio (straightness) separates forward swimmers from wobblers.
3. **Q: Why smooth before measuring?** A: Detection centres jitter by a pixel or two; summing jitter
   inflates path length and VCL, especially for immotile cells.

### Check my understanding (answers in §20.2)
- C9.1 Box A (0,0,10,10), box B (5,0,10,10). IoU?
- C9.2 A track: VSL 25 px/s, straightness 0.3. Which class?
- C9.3 Why does a circle have circularity 1?

---

# PART E — MODELS AND ALGORITHMS

## 10. Every model, algorithm and service

### 10.1 Inventory by kind
| Component | Kind | Where it runs | Status |
|---|---|---|---|
| YOLO11s sperm detector (`weights/sperm_yolo11s.onnx`) | **Model we trained** (fine-tuned) | Locally, CPU, ONNX Runtime | ✅ default |
| COCO-pretrained `yolo11s.pt` | Pretrained starting weights | Kaggle, training only | ✅ (used once) |
| Classical top-hat detector | Traditional CV | Locally | ✅ baseline + fallback |
| Otsu + top-hat head contour | Traditional CV | Locally | ✅ |
| `CentroidTracker` | Traditional algorithm | Locally | ✅ |
| Constant-velocity motion model | Traditional algorithm | Locally | 🟡 implemented, off (worse) |
| Kinematics, motility rules, morphology rules | Formulas / rules | Locally | ✅ |
| Evaluation metrics (P/R/F1/AP/IoU/MAE; MOTA/IDF1) | Statistics | Locally / scripts | ✅ |
| Groq chat completion (`openai/gpt-oss-20b`) | **External API** | Groq cloud | ⚪ needs valid key |
| Pseudo-labelling, temporal input, YOLO11n, 1024-px, 3-class models | Trained in experiments | Kaggle | Not shipped (Section 17) |

### 10.2 YOLO11s, the trained detector
- **What:** a one-stage object detector from Ultralytics (YOLO11 family, "s" = small, ~9.4 M
  parameters). One forward pass predicts boxes and class scores on a grid of anchor points at three
  scales (strides 8, 16, 32) — the stride-8 scale is what makes ~18-px heads detectable.
- **Architecture in one breath:** convolutional **backbone** (feature extraction) → **neck** (feature
  pyramid that mixes coarse and fine scales) → anchor-free **head** that regresses box centre/size and
  a class score per grid cell. Duplicates are removed afterwards by NMS (in our app, not in the graph).
- **Why chosen:** strong accuracy/speed trade-off; easy fine-tuning; exports to ONNX so the app needs
  no GPU and no PyTorch; small enough for CPU (88 ms/frame in the evaluation run).
- **Training (shipped "v7"):** Kaggle, NVIDIA Tesla T4; start from COCO weights; image size 640;
  batch 32; up to 300 epochs with early stopping (patience 30) on validation videos 14 and 38 → stopped
  after **46 epochs (0.88 h)**, kept **epoch 16**; flips ×2, scale 0.3, HSV-V 0.3, HSV-S 0.2, no hue,
  mosaic; one merged class.
- **Inference settings:** ONNX opset 12, input 1×3×480×640, output (1, 5, 6300), confidence 0.425,
  NMS IoU 0.5 (from the sidecar JSON).
- **Inputs/outputs:** grey frame → list of boxes + confidence + head features.
- **Performance:** Section 13. **Limitations:** clusters are one detection; some round cells detected;
  over-counts half-visible edge sperm; loose boxes (mAP50-95 0.180 on test).

### 10.3 Classical detector (baseline/fallback)
Gaussian 3×3 → white top-hat (11-px ellipse) → threshold 75 → opening 2 px → connected components with
area 4–220 px → box padded by 7 px; score = $(\text{peak}-75)/(255-75)$ clipped to 0–1 (a contrast score,
**not** a probability). Parameters tuned on frames 0–699 of video 11 by grid search. Held-out F1 0.712.

### 10.4 Tracker
Greedy global nearest-centroid with a 25-px gate and 2-frame gap tolerance (Section 9.C). Chosen for
simplicity, speed (0.17 s for 300 frames) and because, fed with perfect boxes, it already reaches IDF1
0.966 on our six evaluation videos — the remaining errors come from detection.

### 10.5 Why detector + tracker (two tasks)
A detector has no memory: each frame is independent and boxes have no identity. Tracking adds identity
across frames; without it you can count but not measure motion. Conversely a tracker needs positions —
it cannot find objects itself.

### 10.6 Groq LLM (optional)
Model `openai/gpt-oss-20b` at `https://api.groq.com/openai/v1/chat/completions`, temperature 0.2,
max 1,200 tokens, `reasoning_effort: low`. Input: aggregated numbers only. Output: 2–4 paragraphs ending
with a fixed disclaimer. Not used for any measurement. Section 12.

### What I should understand
One trained model (YOLO11s), everything else classical or rule-based, one optional external text service.

### Interview questions
1. **Q: Why ONNX?** A: It decouples the app from the training framework: the app only needs
   `onnxruntime` (CPU), not PyTorch/Ultralytics, and gets a fixed, reproducible graph.
2. **Q: Why was the confidence threshold 0.425 and not the default 0.25?** A: It was calibrated on
   frames 0–695 of video 11 by maximum F1, then applied unchanged to the scored frames 700–1399.
3. **Q: Why not a Kalman filter?** A: Our tracker is already near-perfect on expert boxes (IDF1 0.966);
   errors come from missed/extra detections. A simple motion predictor we tried made things worse
   because heads wobble at 10 fps. A Kalman filter remains a reasonable future experiment, not a proven win.

### Check my understanding (answers in §20.2)
- C10.1 Which components would still work with no internet connection?

---

# PART F — END-TO-END

## 11. One video, end to end (the bundled sample, real numbers)

The input is `samples/visem_tracking_11_first30s.mp4` (VISEM-Tracking video 11, first 30 s). All values
below are from the measured run behind the report (`result.json`).

**Step 1 — Input.** Streamlit "use bundled sample" (or upload ≤ 200 MB on Streamlit Cloud; the API
accepts AVI/MP4/MOV). `probe_video` decodes a frame: **640×480, 49.795 fps, 30.0 s, codec h264**.
Invalid input → a stage-1 failure with a code and a readable message; nothing else runs.

**Step 2 — Sampling.** 10 fps from 0 s, cap 300 → **300 frames covering 29.9 s**; step 4.98 source
frames; only kept frames are decoded; frames stored grey. Sampling cuts compute ~5× while preserving
motion (Δt = 0.1 s).

**Step 3 — Preprocessing.** Detector = YOLO11s. Recorded steps: grey → 3 channels → letterbox 640×480
(no padding needed) → /255. CLAHE preview saved. Nothing is "enhanced" for the model.

**Step 4 — Detection.** **12,751 detections, mean 42.5 per frame (min 36, max 49).** A detection looks
like `{x: 284, y: 286, w: 18, h: 17, cx: 293.0, cy: 294.5, score: 0.87, features: {area: 38, ...}}`
*(illustrative values)*. Many per frame; duplicates removed by NMS; false positives reduced by the
0.425 threshold (the rest remain — mostly edge objects and round cells).

**Step 5 — Tracking.** **174 tracks formed, 115 with ≥ 5 points**, mean length 110 sampled frames
(immotile cells stay in view the whole clip). A missed detection is bridged for up to 2 frames;
longer gaps start a new ID. Identity switches can happen when two heads pass within 25 px.

**Step 6 — Motility.** Per track: VCL, VSL, straightness → rules →
**progressive 24.35 %, non-progressive 11.3 %, immotile 64.35 %** (motile 35.65 %); mean VCL
18.06 px/s, VSL 12.63 px/s, straightness 0.519. The same rules on the 57 expert tracks: 29.82 / 8.77 /
61.4 % → mean difference **3.65 percentage points**.

**Step 7 — Morphology.** For each of 115 tracks, the highest-score detection's head contour (top-hat +
Otsu inside the box): **rounded 40.87 %, low solidity 27.83 %, normal-like 19.13 %, small 5.22 %, large
3.48 %, elongated 2.61 %, irregular 0.87 %**; mean area 39.5 px². Geometric only.

**Step 8 — Aggregation and evaluation.** Count mean/SD; concentration and viability "not estimated".
Ground truth exists for this video, so detection is scored on the 282 sampled frames inside the
annotated range: **P 0.828, R 0.907, F1 0.866, AP 0.799** (these frames include 0–695, used to choose the
threshold, so the fair figure is the held-out 0.845 in Section 13).

**Step 9 — Interpretation.** Deterministic: everything above. Model-dependent: only the optional
paragraph. With no valid Groq key the template says, e.g., "[Template fallback — not LLM-generated;
reason: …] The pipeline analysed 29.9 s … 115 tracks … 24.35 % progressive …".

**Step 10 — Output.** Results pages (metrics, overlays, trajectories, charts, PR curve, motility
comparison), 14-section report as **PDF, JSON, CSV**; via the API the analysis is stored in SQLite and
individual groups are available at `/api/analysis/{id}/detections|tracks|motility|morphology|metrics`.
**Runtime: 44.9 s total, of which detection 38.3 s** (CPU), preprocessing 3.4 s, everything else < 1 s
per stage.

**Step 11 — Failure handling.**
| Situation | Behaviour |
|---|---|
| Corrupt/unsupported/empty file | Stage 1 fails with `unreadable_video` / `no_decodable_frames` / `unsupported_format` / `empty_file`; others "skipped" |
| No fps in container | Assume 50 fps, stage 1 *warning* |
| Start time past the end / zero frames | Stage 2 fails "No frames could be extracted" (UI blocks it earlier) |
| Weights or onnxruntime missing | Classical detector used, warning with reason |
| No sperm detected | Detection warning; tracking/motility report empty results, run still completes |
| Low confidence | Boxes below 0.425 are dropped; no special handling beyond that |
| Short video / few tracks | Tracks < 5 points excluded; few tracks → percentages noisy (no minimum enforced) |
| Missing frames | Sampler stops at the first undecodable frame; tracker bridges ≤ 2-frame gaps |
| Groq down / key invalid | Template fallback, LLM stage *warning*, report still produced |
| Any exception mid-way | Current stage "failed" with message and error code; later stages "skipped"; status "failed" |

### What I should understand
You can narrate a run with real numbers: 300 frames → 12,751 detections → 115 tracks → 24 % progressive
→ report in 45 s.

### Interview questions
1. **Q: Where does the time go?** A: 85 % in detection (neural network on CPU, ~128 ms/frame in the
   app run). Tracking and classification are negligible.
2. **Q: Why are there more tracks (115) than expert tracks (57)?** A: Half-visible edge sperm the
   annotators skipped, occasional false positives, and tracks broken into fragments.

### Check my understanding (answers in §20.2)
- C11.1 Which numbers in this walkthrough would change if the Groq key worked?

---

# PART G — THE GROK / xAI QUESTION

## 12. What is happening with the "Grok" API key?

### 12.1 Grok ≠ Groq
- **Grok** is xAI's family of language models (API at x.ai).
- **Groq** is a different company that runs open models on its own inference hardware (api.groq.com).

### 12.2 Findings (from the code and configuration; no secret printed)
| Question | Finding |
|---|---|
| xAI/Grok integration present? | **No.** No reference to xAI, Grok, `x.ai` or an xAI key exists in the code or config |
| What is present? | A **Groq** integration (`trinetra.pipeline.llm.ReportInterpreter`) |
| Role | Optional stage 10: write a 2–4 paragraph interpretation of the aggregated numbers |
| Required for the CV pipeline? | **No.** Detection, tracking, motility, morphology, statistics, figures and report all run without it |
| Implemented or planned? | Implemented (HTTP call with httpx, error handling, tests) |
| Model / endpoint | `openai/gpt-oss-20b` at `https://api.groq.com/openai/v1/chat/completions` (overridable via `GROQ_MODEL`, `GROQ_ENDPOINT`) |
| Expected variable | **`GROQ_API_KEY`** (env, `.env`, or Streamlit secrets) |
| Configured here? | `.env` contains a **non-empty** `GROQ_API_KEY` (file is git-ignored). No `.streamlit/secrets.toml`. Not set in the shell environment |
| Does it work? | **No — the configured key is rejected.** The last app run (screenshot in the report) shows: "Template fallback used — Groq API returned HTTP 401: Invalid API Key" |
| Missing/invalid key handling | Never crashes: returns a **clearly labelled template** (`source: "fallback"`, reason recorded); stage status "warning"; report completes |
| Fallback provider? | None — the fallback is a deterministic template, not another LLM |
| Mocks that could fake success? | Tests use a mock HTTP client to check payloads, but the app never presents a mock as a real answer; the template begins "[Template fallback — not LLM-generated; reason: …]" |
| Frontend exposure | Only the boolean `llm_configured` is exposed; the key is never sent to the UI or logged |

### 12.3 Status
- **Grok (xAI): Not implemented.**
- **Groq: Integrated, configured with a key that is currently invalid → falls back to the template.**
  Fix: create a new key at console.groq.com and put it in `.env` as `GROQ_API_KEY=…` (never commit it).

### 12.4 Does an LLM add value here?
Modest value: it rewrites numbers as prose and reminds the reader of limitations. It adds no
measurement and could, in principle, misstate numbers — hence aggregated-only input, temperature 0.2, a
prompt forbidding invented values or diagnoses, and a mandatory disclaimer. The scientific results of
Trinetra do not depend on it, and the template already conveys the key facts.

### Interview questions
1. **Q: What breaks if the LLM key is missing?** A: Nothing essential. Stage 10 becomes a warning and the
   report's interpretation section contains the labelled template.
2. **Q: Why send only aggregated numbers?** A: Privacy (no images or identifiers leave the machine) and
   to stop the model from "seeing" things it could misinterpret; it can only rephrase measured values.

---

# PART H — EXPERIMENTS AND RESULTS

## 13. What we actually obtained

### 13.1 Environments
- **Training:** Kaggle notebooks, 2× NVIDIA Tesla T4 (DDP) for the study, 1× T4 for v7; Ultralytics 8.4.191.
- **Evaluation and app:** laptop CPU (AMD), onnxruntime 1.31.1; timings vary between runs.

### 13.2 Metrics explained
| Metric | Formula | Intuition |
|---|---|---|
| Precision | $TP/(TP+FP)$ | Of my boxes, how many are real heads |
| Recall | $TP/(TP+FN)$ | Of real heads, how many I found |
| F1 | $2PR/(P+R)$ | Harmonic mean; punishes imbalance |
| AP | area under interpolated P–R curve: $\sum (r_{k+1}-r_k)\,p^{interp}_{k+1}$ | Ranking quality over all thresholds |
| mAP50 / mAP50-95 | AP at IoU 0.5 / averaged over IoU 0.5…0.95 (Ultralytics) | Box tightness at stricter IoUs |
| Count MAE | mean abs. difference of counts per frame | Counting error |
| MOTA | $1-\frac{FN+FP+IDSW}{GT}$ | Overall tracking error |
| IDF1 | $\frac{2\,IDTP}{GT_{dets}+Pred_{dets}}$ with one-to-one track pairing maximising IDTP | Identity consistency |
| ID switches | a GT object matched to a different track than before | Identity errors |
| Pearson r | $\frac{\sum(x-\bar x)(y-\bar y)}{\sqrt{\sum(x-\bar x)^2\sum(y-\bar y)^2}}$ | Do app and lab rank participants alike |

Matching: predictions sorted by score; each takes the unused GT box with the highest IoU if ≥ 0.3
(one-to-one, greedy). "Interior": GT and unmatched predictions centred within 20 px of the edge are ignored.

### 13.3 Detector (headline) — `weights/evaluation.json`
Video 11, frames 700–1399, every 5th (140 frames); never used for training; thresholds chosen on frames 0–699.

| Detector | Area | Precision | Recall | F1 | AP | Count MAE | CPU ms/frame |
|---|---|---|---|---|---|---|---|
| **Trained YOLO11s** | Full | **0.808** | **0.886** | **0.845** | **0.809** | **3.64** | 88 |
| Classical | Full | 0.679 | 0.749 | 0.712 | 0.636 | 3.99 | 2.3 |
| **Trained YOLO11s** | Interior | 0.886 | 0.884 | **0.885** | 0.864 | **1.04** | — |
| Classical | Interior | 0.701 | 0.730 | 0.715 | 0.641 | 2.95 | — |
| First release (square input, conf 0.25) | Full | 0.744 | 0.861 | 0.798 | — | 5.86 | — |

- **Meaning:** the model finds 89 % of annotated heads and ~81 % of its boxes are real; away from edges
  both are ~88 %. Over the full frame it predicts 40.7 heads/frame vs 37.0 annotated (edge objects);
  over the interior 31.5 vs 31.6.
- **Good or bad?** Large gain over the baseline (+0.133 F1); interior counting error ≈ 1 head/frame.
- **Trade-off:** ~40× slower than the classical detector.
- **Does not prove:** generalisation — this is **one video from one participant**.
- **Ultralytics validator (IoU 0.5):** val (videos 14, 38) mAP50 0.870, mAP50-95 0.399; test (video 11)
  mAP50 0.635, mAP50-95 0.180 → boxes are found but fit loosely; accuracy varies between videos.

### 13.4 Improvement study — `training/runs/EXPERIMENTS.md`
Split: train 14 videos, val 13/22/52, test 11/60/82. Fixed 60 epochs, last checkpoint, threshold chosen on
val. Keep rule: val macro interior F1 ≥ +0.01 (0.02 for app-slowing changes) and ≥ 2 of 3 videos better.
Seed noise: E2 − E1 = 0.0043.

| Run | Change | Val F1 | Δ vs E1 | Test F1 |
|---|---|---|---|---|
| E1 | baseline (v7 recipe on new split) | 0.906 | — | **0.864** |
| E2 | seed 1 (noise check) | 0.910 | +0.004 | 0.870 |
| E3 | 3 classes | 0.900 | −0.006 | 0.864 |
| E4 | stronger scale/brightness augmentation | 0.908 | +0.003 | 0.864 |
| E7 | YOLO11n | 0.899 | −0.007 | 0.867 |
| E6 | 1024-px input | 0.900 | −0.006 | 0.872 |
| E9 | temporal input (frames t−5, t, t+5) | 0.908 | +0.002 | 0.868 |
| E11 | + 2,425 pseudo-labelled frames | 0.911 | +0.005 | **0.893** |
| E11b | + 4,176 pseudo-labelled frames (looser filter) | 0.904 | −0.002 | 0.882 |

- **Result:** no change passed; final recipe E1, test F1 **0.864** on three unseen participants.
- **Notable:** E11 was best on validation by a hair and +0.029 on test (all three videos better, ~5×
  seed noise) — but it was rejected before test was read, so 0.893 is reported, not used for selection.
- **App choice:** v7 kept: on the video-11 benchmark interior F1 v7 0.885 vs E11 0.872 vs E1 0.848.

### 13.5 Tracking — `docs/tracking-evaluation.md`
Six videos with exported track IDs (11, 13, 22, 52, 60, 82; 1,764 frames, 343 GT tracks), 25 px:

| Boxes in | Motion model | ID switches | Mean IDF1 | Mean MOTA |
|---|---|---|---|---|
| Expert | none (default) | **35** | **0.966** | 0.999 |
| Expert | constant velocity | 47 | 0.961 | 0.999 |
| Detector (E1) | none (default) | **259** | **0.768** | 0.697 |
| Detector (E1) | constant velocity | 307 | 0.748 | 0.696 |

Linking itself is near-perfect; detection errors cause most identity problems. The motion model was not
adopted.

### 13.6 Motility and morphology vs the laboratory — `docs/clinical-validation.md`
App run unchanged on all 20 videos; lab = WHO manual analysis of the whole sample (the app sees 30 s).
Detector trained on 17 of these 20 videos (rules never fitted to them).

| Measure | Pearson r | Mean abs. diff. | Mean bias (app − lab) |
|---|---|---|---|
| Progressive % | 0.667 | 12.1 pp | +9.2 pp |
| Non-progressive % | 0.488 | 10.4 pp | −7.8 pp |
| Immotile % | 0.708 | 13.2 pp | −1.4 pp |
| Normal morphology % | 0.078 | 14.1 pp | +13.9 pp |

- On the six videos with expert tracks, app vs rules-on-expert-tracks: progressive r 0.976, mean diff
  2.2 pp → the gap to the lab is in the **rules and the clip-vs-sample difference**, not tracking.
- Fitting thresholds to the lab (leave-one-out): error 11.9 → 10.95 pp; too small to adopt.
- Morphology: app normal-like 16.3 % vs lab 2.4 %, r 0.08 → no agreement (expected; stained 1000× smears
  vs 10–60 px heads).

### 13.7 Software quality
131 automated tests (pytest) + lint in GitHub Actions; all pass.

### 13.8 Final results table
| Component | Metric | Result | Context | Interpretation |
|---|---|---|---|---|
| Detector (v7) | F1 / P / R | **0.845** / 0.808 / 0.886 | Video 11, 140 held-out frames | Strong on this video; +0.133 over baseline |
| Detector (v7) | Interior F1 / count MAE | 0.885 / 1.04 | Same, 20 px border ignored | ≈1 head/frame counting error |
| Classical baseline | F1 | 0.712 | Same frames | Useful fallback, many false positives |
| Detector (v7) | mAP50 / mAP50-95 | 0.635 / 0.180 | Video 11, Ultralytics | Loose boxes |
| Recipe E1 | Macro interior F1 | 0.864 | Test videos 11, 60, 82 | Generalises to 3 unseen participants |
| Pseudo-labels E11 | Macro interior F1 | 0.893 | Same (read after rejection) | Promising, not proven |
| Tracker | IDF1 / ID switches | 0.966 / 35 | Expert boxes, 6 videos | Linking is not the bottleneck |
| Tracker | IDF1 / ID switches | 0.768 / 259 | Detector boxes, 6 videos | Detection errors break tracks |
| Motility | Mean abs. diff. vs expert tracks | 3.65 pp | Video 11 | Pipeline reproduces annotated motion |
| Motility | r / abs. diff. vs lab | ~0.67–0.71 / 10–13 pp | 20 participants | Right order, loose levels |
| Morphology | r vs lab | 0.078 | 20 participants | Not a morphology grade |
| Runtime | Total / detection | 44.9 s / 38.3 s | 300 frames, laptop CPU | Under a minute per clip |

### 13.9 Honest assessment
- **Working well:** detection (big gain), linking, end-to-end robustness, transparency, tests.
- **Demonstrated:** detector on unseen frames and unseen participants; tracking on GT IDs; motility
  agreement with expert tracks; motility correlation with lab values.
- **Unverified:** other microscopes/labs; calibrated speeds; clinical usefulness.
- **Biggest limitations:** 20 participants; one lab; uncalibrated px/s; heuristic motility thresholds;
  morphology from low-res video; the 30-s clip vs whole sample.
- **Clinical validity:** **not established.** Good metrics on a research dataset ≠ clinical validation.
- **Needed for stronger evaluation:** more participants and labs, prospective samples, calibrated
  optics, per-sperm motility labels, repeated measurements, comparison with a certified CASA system.

### Interview questions
1. **Q: Why report both full-frame and interior?** A: Full-frame is the honest raw number; interior removes
   a known annotation artefact (unlabelled edge sperm). Reporting both avoids hiding either view.
2. **Q: Why didn't you pick E11 after seeing its test score?** A: Choosing by test score turns the test
   set into a validation set; the reported number would be optimistic. Protocol: decide on val, read test once.
3. **Q: What does r = 0.7 with lab motility mean?** A: Participants the lab rates more motile are also
   rated more motile by the app, but the absolute percentages differ by ~10–13 points; it is a trend, not
   agreement good enough for clinical use.

### Check my understanding (answers in §20.2)
- C13.1 Precision 0.808, recall 0.886: compute F1.
- C13.2 Why is the tracker's IDF1 on expert boxes the upper bound for our system?

---

# PART I — ARCHITECTURE

## 14. How everything fits together

```
            ┌──────────────┐        ┌───────────────┐
 Researcher │ Streamlit app│        │ FastAPI (REST)│ ← other programs
            └──────┬───────┘        └──────┬────────┘
                   └──────────┬────────────┘
                              ▼
                 run_analysis(video, AnalysisConfig, ground_truth?, interpreter?)
                              │
 MP4/AVI/MOV ──▶ [1 Ingestion] ── VideoInfo (w, h, fps, frames, codec) ─────────────┐
                              │                                                       │
                              ▼                                                       │
                 [2 Sampling] ── 300 grey frames, timestamps (Δt = 0.1 s) ────────┐  │
                              │                                                   │  │
                              ▼                                                   │  │
                 [3 Preprocessing] ── detector choice, input steps, CLAHE preview │  │
                              │                                                   │  │
                              ▼                                                   │  │
                 [4 Detection: YOLO11s ONNX] ── boxes, scores, head features      │  │
                              │           (model-dependent; ~85 % of runtime)     │  │
                              ▼                                                   │  │
                 [5 Tracking] ── tracks (IDs, points) ── kinematics per track     │  │
                              │                                                   │  │
                 ┌────────────┴────────────┐                                      │  │
                 ▼                         ▼                                      │  │
          [6 Motility]               [7 Morphology]                               │  │
          classes, %, means          7 categories, mean shape                     │  │
                 └────────────┬────────────┘                                      │  │
                              ▼                                                   │  │
                 [8 Aggregation & evaluation] ◀── expert boxes/tracks (optional)  │  │
                              │                                                   │  │
                              ▼                                                   │  │
                 [9 Visualization] ◀──────────────── frames ──────────────────────┘  │
                              │                                                       │
                              ▼                                                       │
                 [10 LLM interpretation] ── Groq API (optional) or template           │
                              │                                                       │
                              ▼                                                       │
                 [11 Report] ◀────────────────── metadata ────────────────────────────┘
                   14 sections → PDF / JSON / CSV  (+ SQLite record via the API)
```

| Property | Stages |
|---|---|
| Deterministic | 1–3, 5–9, 11 (and 4 given fixed weights: ONNX inference is deterministic on CPU) |
| Model-dependent | 4 (trained network); 10 (LLM text) |
| External service | 10 only |
| Intermediate outputs | frames, detections, tracks, per-track metrics |
| Final outputs | percentages, means, figures, evaluation, report files |
| Bottleneck | 4 (≈38 s of 45 s) |

**Illustrative example (invented numbers, for explanation only):** a 20-s upload at 30 fps → 200
frames at 10 fps → ~25 heads/frame → 5,000 detections → 60 valid tracks → 15 progressive (25 %), 9
non-progressive (15 %), 36 immotile (60 %) → morphology percentages → report with "no ground truth —
evaluation not computed" and either an LLM paragraph or the template.

---

# PART J — ENGINEERING DECISIONS

## 15. Why we chose what we chose
(D) = documented in the repository; (I) = engineering interpretation.

| Decision | Choice | Alternatives | Why | Trade-off |
|---|---|---|---|---|
| Sampling | 10 fps, contiguous, ≤300 frames | All 50 fps; spread frames | (D) neighbours near-identical; contiguity needed for velocity; memory | Fast sperm move more between samples; curves are cut |
| Memory | Keep grey frames only | Keep colour | (D) ~0.3 MB vs ~0.9 MB per frame | None for phase contrast |
| Preprocessing | None for the model; CLAHE only for display | Denoise/enhance before detection | (I) the model was trained on raw frames; changing input would shift its distribution | — |
| Input shape | Native 480×640 ONNX | 640×640 square, centred padding | (D) square/centred missed bottom-edge sperm; native shape raised F1 0.798 → 0.845 | Fixed input size |
| Detector | Fine-tuned YOLO11s | Classical top-hat; YOLO11n; 1024 px; 3 classes; temporal input | (D) +0.133 F1 over classical; alternatives didn't beat E1 in the study | ~40× slower than classical on CPU |
| Runtime | ONNX Runtime on CPU | PyTorch/Ultralytics in the app; GPU | (D) no GPU or PyTorch needed to run the app | ~90–130 ms/frame |
| Threshold | 0.425, chosen on frames 0–695 | 0.25 default; val-video calibration | (D) max F1 on early frames, applied unchanged to held-out | Tuned on the same video (noted in limitations) |
| Classes | One merged class | Three classes | (D) E3 −0.006; cluster recall 0 | A cluster counts as one sperm |
| Tracker | Greedy nearest centroid, 25 px, 2-frame gaps | Hungarian, Kalman, SORT, constant velocity | (D) IDF1 0.966 on expert boxes; constant velocity worse; (I) simple and explainable | ID switches in crossings |
| Kinematics | 3-point smoothing, endpoints fixed | Raw path; longer windows | (D) removes jitter without shortening path | Slightly lowers VCL for wiggly swimmers |
| Units | px/s | µm/s | (D) no calibration available | Not comparable to WHO thresholds |
| Motility thresholds | 4/12/20 px/s, 0.5 straightness, editable | Fitted to lab values | (D) lab fit improved < 1 pp (noise) → kept | ~10–13 pp from lab |
| Morphology | Contour geometry, 7 categories | Learned morphology classifier | (D) no per-sperm labels; video resolution too low | Not a clinical grade |
| Aggregation | Per-track percentages; "not estimated" fields | Estimate concentration | (D) needs chamber depth/calibration | Fewer outputs, but honest |
| LLM | Optional Groq, aggregated numbers only, template fallback | Required LLM; image-level LLM | (D) privacy, reliability, report always completes | Text quality depends on key |
| Evaluation | Video-level splits, seed-noise gate, sealed test | Frame-level split; pick best test | (D) avoid leakage and selection bias | Slower, more conservative decisions |

---

# PART K — LIMITATIONS AND IMPROVEMENTS

## 16. Weaknesses (honest)

| Area | Limitation | Inherent or fixable? |
|---|---|---|
| Data | 20 participants, one lab, mostly immotile sperm | Fixable with more data |
| Training data | Class imbalance; edge objects unlabelled; loose boxes | Partly fixable (relabel, more data) |
| Detection | Round cells, clusters as one, edge over-counting | Partly fixable |
| Tracking / occlusion | Greedy linking; ID switches in crossings; 2-frame gap limit | Fixable (appearance cues, better motion models — to be tested) |
| Motion | Uncalibrated px/s; 10 fps cuts curves | Calibration needs optics data |
| Morphology | 10–60 px heads; no tail/midpiece | Inherent to this video modality |
| Calibration | None | Needs microscope µm/px |
| Evaluation | Headline on one video; study test on three; lab comparison n = 20 | Fixable with more data |
| Runtime | ~38 s detection per 300 frames on CPU | Fixable (GPU, smaller/quantised model) |
| API | Groq key invalid; optional anyway | Configuration |
| Generalisation | Other microscopes/stains untested | Needs external data |

### Improvements, in priority order
| # | Issue | Improvement | Why / benefit | Complexity | Essential? |
|---|---|---|---|---|---|
| 1 | Generalisation unknown | Evaluate on more participants/labs (e.g. a second VISEM split, external videos) | Trustworthy accuracy | Medium | Essential for any claim |
| 2 | Pseudo-label gain unconfirmed | Re-run E1 vs E11 on a second video split; if it holds, ship it | Likely +detection accuracy | Medium (~3 GPU-h) | Optional |
| 3 | Uncalibrated speeds | Add µm/px calibration input; report µm/s; compare with WHO criteria | Clinical comparability | Low code, needs optics | Essential for clinical relevance |
| 4 | Motility vs lab gap | Longer/multiple clips per sample; per-sperm motility labels | Close the clip-vs-sample gap | Medium–high | Optional |
| 5 | ID switches | Appearance features / Kalman tracker, evaluated with the existing script | Better motion stats | Medium | Optional |
| 6 | Runtime | Quantised ONNX or GPU provider | Faster analysis | Low–medium | Optional |
| 7 | Morphology | Use stained/high-resolution images and a labelled morphology dataset | Real morphology | High | Optional (different modality) |
| 8 | LLM | Replace the invalid Groq key | Prose summaries | Trivial | Optional |

None of these are implemented.

---

# PART L — REJECTED APPROACHES (BRIEF)

## 17. What we tried and dropped
| Approach | Why considered | Why dropped |
|---|---|---|
| Classical top-hat detector as the main detector | No training data/GPU needed; explainable | Trained model +0.133 F1; kept as baseline and fallback |
| 640×640 square input, frame centred | Default export | Missed sperm near the bottom edge (recall 0.33 within 20 px); native 480×640 fixed it |
| Three classes (E3) | Count clusters/pinheads separately | −0.006 F1; cluster recall 0.00 |
| Stronger augmentation (E4) | Brightness differences between videos | +0.003, within noise |
| YOLO11n (E7) | 3.5× cheaper | −0.007; −0.034 on video 22 |
| 1024-px input (E6) | Small objects | −0.006; slower |
| Temporal input t−5/t/t+5 (E9) | Motion separates sperm from debris | +0.002; hurt slow sperm |
| Pseudo-labels (E11, E11b) | More participants' data | Below the +0.01 val gate; looser filter worse; test result promising |
| Constant-velocity tracking | Fewer ID switches in crossings | More switches, lower IDF1 |
| Fitting motility thresholds to lab | Close the lab gap | < 1 pp improvement (noise) |
| Early stopping on val in experiments | Standard practice | Replaced by fixed 60 epochs so val is used only for decisions |

---

# PART M/N — INTERVIEW AND REVISION

## 18. Interview-ready explanation

**Two-minute version.** "Trinetra is a research prototype for automated semen video analysis. Manual
motility assessment is slow and subjective, and CASA systems are expensive and opaque. We built an
11-stage pipeline: validate the video, sample 300 frames at 10 fps, detect sperm heads with a YOLO11s
we fine-tuned on VISEM-Tracking (20 expert-annotated videos, split by video to avoid leakage), link
detections into tracks with a nearest-centroid tracker, compute VCL, VSL and straightness, classify
motility with explicit thresholds, measure head geometry, aggregate, evaluate against ground truth, and
export a 14-section report with an optional LLM summary. The detector reaches F1 0.845 on unseen frames
versus 0.712 for a classical baseline; a controlled eight-experiment study kept the recipe at F1 0.864
on three unseen participants; the tracker is near-perfect on expert boxes (IDF1 0.966), so remaining
errors come from detection; and the app's motility correlates with the lab's (r ≈ 0.7) but is 10–13
points off, while video morphology doesn't match lab morphology. Everything is in pixels per second
because there's no calibration, and it is not a clinical device."

**Likely questions and short answers**
| Question | Answer |
|---|---|
| Why YOLO11s? | Good accuracy/speed, small objects via stride-8 head, ONNX export for CPU |
| How do you avoid leakage? | Split by video; never frames of one video in two splits |
| What is your test set? | Shipped model: video 11 frames 700–1399. Study: videos 11, 60, 82 |
| How is motility computed? | VSL/VCL/straightness on smoothed tracks; thresholds 4/12/20 px/s and 0.5 |
| Biggest weakness? | Small single-source data; uncalibrated units; heuristic thresholds |
| What does the LLM do? | Rephrases aggregated numbers; optional; template fallback |
| What would you do next? | More data, calibration, confirm pseudo-labels, better tracking |

## 19. Revision notes (one page)
- **Dataset:** VISEM-Tracking, 20 × 30 s, 640×480, ~50 fps, 29,370 frames; every 5th frame → 5,874
  images, 131,307 boxes (93 % sperm, 3 % cluster, 3 % pinhead); track IDs; lab CSV for 20 participants.
- **Splits by video.** v7: train 17 / val 14, 38 / test 11. Study: train 14 / val 13, 22, 52 / test 11, 60, 82.
- **Pipeline:** ingest → sample (10 fps, 300) → preprocess → YOLO11s (conf 0.425, NMS 0.5) → tracker
  (25 px, 2 gaps, ≥5 points) → motility (4/12/20 px/s, 0.5) → morphology (7 categories) → aggregate &
  evaluate → 8 figures → LLM/template → 14-section report.
- **Key formulas:** IoU; $d=\sqrt{\Delta x^2+\Delta y^2}$; VCL = L/T; VSL = D/T; STR = D/L;
  circularity = $4\pi A/P^2$; P, R, F1; AP; MOTA; IDF1.
- **Results:** F1 0.845 (classical 0.712), interior 0.885; test macro 0.864 (E11 0.893, not selected);
  IDF1 0.966 expert / 0.768 detector; motility vs expert tracks 3.65 pp; vs lab r 0.67–0.71, 10–13 pp;
  morphology r 0.08; 44.9 s per 300-frame run (detection 38.3 s).
- **Grok:** not implemented. **Groq:** implemented, key present but rejected (HTTP 401) → template.
- **Not estimated:** concentration, viability; no µm/s; not clinical.

---

## 20. Final quiz

### 20.1 Questions
1. What are the 11 stages, in execution order?
2. Why does the tracker need the timestamps from the sampler?
3. A head moves from (100, 100) to (106, 108) between two samples 0.1 s apart. Step distance and speed?
4. Why is the "interior" F1 higher than the full-frame F1?
5. What does the confidence threshold trade off?
6. Explain NMS in one sentence. What IoU does Trinetra use for it?
7. Why can the tracker's ID switches be low on expert boxes and high on detector boxes?
8. Why are speeds in px/s, and what would you need to report µm/s?
9. A track has L = 40 px, D = 8 px, T = 2 s. Compute VCL, VSL, straightness and the class.
10. Why didn't the project adopt E11 although its test F1 was best?
11. What happens if `GROQ_API_KEY` is wrong?
12. Name two reasons the app's motility can differ from the lab's even with perfect tracking.
13. Why was the dataset split by video?
14. What does mAP50-95 = 0.180 tell you that F1 does not?
15. Which stage dominates runtime and why?
16. What is the difference between circularity and solidity?
17. Why are classes merged into one?
18. What does R² come out as for per-frame counts and why is it not used?
19. Which outputs remain available with no internet connection?
20. State one thing the results do **not** prove.

### 20.2 Answers (section check questions first, then the quiz)

**Section checks**
- **C1.1** A detector has no memory: it gives boxes per frame without identity, so it cannot measure
  movement over time; motility needs tracking plus kinematics.
- **C1.2** Detection (YOLO11s).
- **C2.1** Identity switches: two sperm crossing can swap IDs, mixing their paths and speeds; also
  fragmentation, or a 30-s clip unrepresentative of the whole sample.
- **C2.2** Concentration (needs chamber depth and calibration) and vitality/viability (needs staining).
- **C3.1** Speeds are distance/time; if Δt stayed 0.1 s while samples were really 0.2 s apart, VSL
  would double. (Trinetra uses real timestamps, so this doesn't happen.)
- **C4.1** x = (0.5 − 0.015625)·640 = 310, y = (0.5 − 0.02085)·480 = 230, w = 20, h = 20 → (310, 230, 20, 20).
- **C4.2** The track IDs (`labels_ftid`).
- **C5.1** Near-identical neighbouring frames would be in train and test, so the model is tested on
  near-copies of training images (memorisation, not generalisation).
- **C5.2** The video is grey; hue changes add nothing real and could create colour cues that don't exist.
- **C7.1** No — fewer than 5 points; it is not "valid" and is excluded from motility statistics.
- **C7.2** Stage 4 (and the detector choice in stage 3). Tracking, motility, morphology, aggregation and
  reporting stay the same because they only consume `Detection` objects.
- **C9.1** Overlap 5×10 = 50; union 100 + 100 − 50 = 150; IoU = 0.333.
- **C9.2** Not immotile (VSL ≥ 4); not progressive (straightness < 0.5) → non-progressive.
- **C9.3** Among shapes of equal perimeter, the circle has the most area: $A=\pi r^2$, $P=2\pi r$ →
  $4\pi A/P^2 = 4\pi\cdot\pi r^2/(4\pi^2 r^2)=1$.
- **C10.1** Everything except the LLM paragraph (which falls back to the template).
- **C11.1** Only the interpretation text; every measurement stays the same.
- **C13.1** 2·0.808·0.886/(0.808+0.886) = 0.845.
- **C13.2** With perfect boxes the only errors left are linking errors; real detections can only add
  errors (misses, false positives), so IDF1 on expert boxes bounds what our tracker can achieve.

**Quiz**
1. Ingestion → frame extraction → preprocessing → detection → tracking → motility → morphology →
   statistical aggregation & evaluation → visualization → LLM interpretation → report generation.
2. Velocity = distance / time; timestamps give real Δt between samples (and handle any sampling rate).
3. $d=\sqrt{6^2+8^2}=10$ px; speed = 10/0.1 = 100 px/s.
4. It ignores objects centred within 20 px of the edge, where annotators skipped half-visible sperm, so
   many "false positives" there were real sperm; removing that band removes an annotation artefact.
5. Higher threshold → fewer false positives (precision ↑) but more misses (recall ↓); 0.425 maximised F1
   on calibration frames.
6. Keep the highest-scoring box and remove other boxes overlapping it too much; IoU 0.5.
7. Linking is near-perfect when positions are perfect; detector misses and extra boxes break tracks and
   let the greedy matcher attach the wrong detection.
8. No µm-per-pixel calibration exists in the dataset; you need the microscope magnification/camera pixel
   size (or a calibration slide) to convert.
9. VCL = 20 px/s, VSL = 4 px/s, straightness = 0.2; immotile requires VSL < 4 (4 is not < 4) → not
   immotile; progressive needs VSL ≥ 20 → **non-progressive**.
10. It failed the pre-registered validation rule; choosing it after reading test scores would bias the
    reported test number.
11. The Groq call returns an error (e.g. HTTP 401); the system uses the labelled template, marks the LLM
    stage as a warning and still produces the report.
12. The app sees a 30-s clip, the lab the whole sample; the thresholds are heuristic px/s, not WHO µm/s;
    the lab's method (manual, different field selection) differs.
13. Frames within a video are near-duplicates; splitting by frame would leak and inflate scores.
14. Boxes fit loosely at strict IoUs — the model finds sperm but box boundaries differ from annotators'.
15. Detection: a neural network runs on every frame on the CPU (≈38 of 45 s).
16. Circularity compares area to perimeter (penalises jagged or elongated outlines); solidity compares
    area to its convex hull (penalises concavities/dents).
17. Clusters and pinheads are ~3 % each; the three-class model was worse (−0.006) and never detected
    clusters as clusters.
18. Negative, because the annotated count barely changes between frames (low variance), so R² is
    unstable; absolute error (MAE) is used instead.
19. All measurements, figures, evaluation and the report; only the LLM text needs internet (template otherwise).
20. Clinical validity; or generalisation to other microscopes/labs; or that pseudo-labels truly help.

---

*Sources inside the repository: `src/trinetra/pipeline/*` (implementation), `weights/MODEL_CARD.md` and
`weights/evaluation.json` (detector), `training/runs/EXPERIMENTS.md` (study), `docs/tracking-evaluation.md`,
`docs/clinical-validation.md`, `docs/final plan.md` (protocol and evidence), `docs/report/` (report).
External: Thambawita et al. 2023 (VISEM-Tracking, Sci Data 10:260); Haugen et al. 2019 (VISEM); WHO
laboratory manual, 6th ed. (2021); Ultralytics YOLO11; Bernardin & Stiefelhagen 2008 (CLEAR MOT);
Ristani et al. 2016 (IDF1).*
