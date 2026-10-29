# COMPUTATIONAL SEMEN ANALYSIS & CLINICAL REPORTING

> Historical note: written before the 2026-10-28 layout refactor, so paths such as `backend/app/`, `app_pages/`, `ui/` and `frontend/` refer to the old tree. The current layout is in `README.md` and `docs/refactor-plan.md`.

## Full-Stack Research Prototype / Demonstration System

## 1. YOUR ROLE

You are the lead software architect, computer-vision engineer, ML engineer, frontend engineer, backend engineer, data engineer, and UI/UX designer responsible for building a polished local-first research prototype.

The project is titled:

**A Computational Framework for Automated Semen Analysis and Clinical Report Generation**

The system must demonstrate the complete conceptual pipeline:

```text
Video Input
    ↓
Video Metadata Extraction
    ↓
Frame Sampling / Extraction
    ↓
Image Preprocessing
    ↓
Sperm Detection
    ↓
Object Tracking
    ↓
Trajectory Analysis
    ↓
Motility Classification
    ↓
Morphology Analysis
    ↓
Feature Extraction
    ↓
Statistical Analysis
    ↓
Performance Metrics
    ↓
Visualizations
    ↓
Clinical-Style Report
    ↓
LLM-Assisted Explanation
```

IMPORTANT:

This is a **research/educational prototype**, not a clinically validated diagnostic system.

Do NOT represent simulated, heuristic, placeholder, or synthetic results as experimentally validated ML results.

The application should therefore have a visible but elegant indicator such as:

> **RESEARCH PROTOTYPE — DEMONSTRATION / SIMULATION MODE**

The goal is to make the architecture, workflow, UI, data flow, formulas, visualizations, and reporting system realistic and technically coherent.

---

# 2. PROJECT CONTEXT

The proposed research framework is intended to analyze microscopic semen videos and extract:

* sperm count
* sperm concentration
* motility
* progressive motility
* non-progressive motility
* immotility
* velocity
* trajectory
* morphology
* morphology abnormalities
* viability-related information where supported
* statistical summaries
* model/performance metrics
* automated report information

The underlying dataset is VISEM.

The supplied dataset documentation states that VISEM contains:

* 85 male participants
* semen-analysis information
* live-sperm videos
* participant-related information
* fatty-acid information
* sex-hormone information
* WHO analysis data
* videos between approximately 2–7 minutes
* 640 × 480 resolution
* 50 FPS
* approximately 35 GB of videos
* CSV files containing semen analysis, fatty acids, participant data, hormones, and video-to-participant mappings

Use these facts when designing the data layer.

Do not invent additional dataset facts.

The dataset documentation also states that the dataset is intended for research/educational use and requires appropriate attribution.

Include an About / Dataset page that acknowledges VISEM appropriately.

---

# 3. CORE OBJECTIVE

Build a highly polished local web application that allows a user to:

1. Upload/select a microscopy video.
2. Inspect video metadata.
3. Start an analysis.
4. Display a convincing multi-stage analysis pipeline.
5. Extract/sample frames from the video.
6. Display representative microscopy frames.
7. Demonstrate sperm detection.
8. Demonstrate sperm tracking.
9. Display trajectories.
10. Calculate/display motility metrics.
11. Demonstrate morphology analysis.
12. Display statistical summaries.
13. Display evaluation metrics where reference/ground-truth data is available.
14. Display charts.
15. Generate a structured report.
16. Send aggregated results to Groq for natural-language interpretation.
17. Export/download the report.
18. Allow the user to revisit previous analyses.

Everything should feel like one cohesive scientific software product.

---

# 4. VERY IMPORTANT IMPLEMENTATION STRATEGY

Do NOT attempt to process an entire 400+ MB video synchronously in the browser.

Design the application around:

### REAL COMPONENTS

These should genuinely work:

* video upload
* video metadata extraction
* frame extraction
* frame sampling
* image preprocessing
* visualization
* basic image analysis
* deterministic calculations
* trajectory visualization
* metric calculation
* report generation
* Groq API integration
* local persistence
* report export

### PROTOTYPE / SIMULATION COMPONENTS

Where a real trained model is unavailable, create a clearly separated simulation layer.

Examples:

```text
Detection Engine
Tracking Engine
Motility Classifier
Morphology Classifier
```

These engines should expose clean interfaces so a real YOLO/CNN model can later replace the simulation.

For example:

```python
class SpermDetector:
    def detect(self, frame):
        ...
```

and:

```python
class SpermTracker:
    def update(self, detections):
        ...
```

and:

```python
class MotilityAnalyzer:
    def analyze(self, tracks):
        ...
```

The demo implementation may use deterministic computer-vision heuristics or generated track data when necessary.

Do not randomly regenerate different results every time.

A given input video should produce the same demonstration result unless the user explicitly changes the simulation seed.

---

# 5. APPLICATION ARCHITECTURE

Use a clean modular architecture.

Recommended architecture:

```text
Frontend
    |
    | REST API
    ↓
Backend
    |
    ├── Video Service
    ├── Frame Extraction Service
    ├── Preprocessing Service
    ├── Detection Service
    ├── Tracking Service
    ├── Motility Service
    ├── Morphology Service
    ├── Metrics Service
    ├── Visualization Service
    ├── Report Service
    └── LLM Interpretation Service
```

Suggested stack:

### Frontend

* React
* TypeScript
* Tailwind CSS
* shadcn/ui
* Recharts
* Lucide icons

### Backend

* Python
* FastAPI
* OpenCV
* NumPy
* Pandas
* Matplotlib where useful
* Pydantic

### Optional ML compatibility

* PyTorch
* Ultralytics YOLO

The architecture must allow YOLO to be plugged in later without redesigning the application.

---

# 6. UI/UX REQUIREMENTS

The website must look like a professional scientific research platform.

Avoid generic:

* Bootstrap dashboards
* excessive gradients
* giant colorful cards
* childish animations
* unnecessary rounded rectangles everywhere

Use a sophisticated medical/research aesthetic.

Think:

```text
Scientific imaging workstation
+
modern AI research dashboard
+
clinical analytics platform
```

Use:

* dark scientific dashboard
* high-quality typography
* restrained accent colors
* microscopy imagery
* subtle animations
* clear information hierarchy
* technical terminology
* charts
* pipeline status indicators
* compact data tables
* analysis timelines

The application should feel usable by:

* biomedical researchers
* computer-vision researchers
* laboratory personnel
* academic supervisors

---

# 7. MAIN NAVIGATION

Create:

```text
Dashboard
Analysis
Video Explorer
Detection
Motility
Morphology
Metrics
Reports
Dataset
Settings
About
```

---

# 8. DASHBOARD

The dashboard should immediately communicate what the platform does.

Header:

```text
SemenVision AI
Computational Semen Analysis Platform
```

Subtitle:

```text
Computer Vision • Tracking • Motility • Morphology • Automated Reporting
```

Include a prototype indicator:

```text
RESEARCH PROTOTYPE
Simulation components may be used where trained models are unavailable.
```

Dashboard cards:

```text
Videos Analyzed
Sperm Objects Detected
Tracked Objects
Average Motility
Morphology Score
Reports Generated
```

For demonstration mode these can be populated from the current analysis/session.

Do not imply that the values are clinical population statistics.

---

# 9. VIDEO UPLOAD

Create a beautiful upload interface.

Support:

```text
AVI
MP4
MOV
```

Display:

```text
Filename
File size
Duration
Resolution
FPS
Frame count
Codec
```

Example:

```text
Sample Video
--------------------------
File: 2_09.09.03_lots of debris_SSW.avi

Duration        02:37
Resolution      640 × 480
Frame Rate      50 FPS
Estimated Frames 7,850
Format          AVI
```

Do not hardcode metadata if OpenCV can read it.

Use actual metadata whenever possible.

---

# 10. VIDEO ANALYSIS WORKFLOW

When the user clicks:

```text
START ANALYSIS
```

display a professional pipeline.

Stages:

```text
01  Video ingestion
02  Frame extraction
03  Preprocessing
04  Sperm detection
05  Object tracking
06  Motility analysis
07  Morphology analysis
08  Statistical aggregation
09  Visualization
10  Report generation
11  LLM interpretation
```

Each stage should show:

```text
Queued
Processing
Completed
Warning
```

Do not simply use a fake 30-second progress bar.

Instead, make progress correspond to actual work where practical.

For expensive operations, process sampled frames.

---

# 11. FRAME EXTRACTION

Implement actual OpenCV frame extraction.

Provide:

```python
sample_video(
    video_path,
    sampling_fps=5,
    max_frames=500
)
```

Do not load the complete video into memory.

Process incrementally.

Save representative frames in a temporary analysis directory.

Display:

```text
Original Frame
Processed Frame
Detection Overlay
Tracking Overlay
```

Allow frame navigation.

---

# 12. PREPROCESSING

Implement real preprocessing options.

Possible operations:

### Grayscale

```python
gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
```

### Gaussian blur

```python
cv2.GaussianBlur(...)
```

### Median filtering

```python
cv2.medianBlur(...)
```

### CLAHE

Use contrast-limited adaptive histogram equalization.

### Normalization

Normalize pixel intensity.

### Background subtraction

Provide an optional preprocessing stage.

UI:

```text
Preprocessing

☑ Denoising
☑ Contrast Enhancement
☑ Normalization
☐ Background Subtraction
```

Display before/after images.

---

# 13. SPERM DETECTION

Create a detection interface.

The interface should support two engines:

```text
Detection Engine

○ Demonstration CV Detector
○ YOLO Detector
```

The YOLO engine must be architecturally ready but should not claim trained performance unless an actual trained weight file exists.

For demonstration mode:

* detect candidate objects using image-processing heuristics where possible
* or generate deterministic synthetic detections based on the extracted image/frame
* draw bounding boxes
* assign IDs
* assign confidence values

Example:

```text
ID  Confidence
01  0.91
02  0.87
03  0.84
04  0.79
```

Label these as:

```text
Demonstration confidence
```

unless they originate from an actual trained model.

---

# 14. DETECTION OUTPUT

Display:

```text
Total Objects
Average Confidence
Objects / Frame
Minimum Confidence
Maximum Confidence
```

Visual:

```text
Microscopy Frame
+
Bounding Boxes
+
Object IDs
```

Allow:

```text
Previous Frame
Next Frame
Play
Pause
Overlay On/Off
```

---

# 15. TRACKING

Implement a clean tracking abstraction.

Possible architecture:

```python
class Tracker:
    def update(self, detections, frame_index):
        ...
```

A demonstration tracker can associate detections between consecutive frames using:

* centroid distance
* nearest-neighbour matching
* maximum displacement threshold

Optionally implement a simple SORT-compatible abstraction.

Display:

```text
Track ID
Start Frame
End Frame
Track Length
Mean Speed
Maximum Speed
Path Length
Displacement
```

Visualize trajectories with lines.

---

# 16. MOTILITY ANALYSIS

Create a dedicated Motility dashboard.

Metrics:

```text
Total sperm objects
Progressively motile
Non-progressively motile
Immotile
Total motile
Motility %
Progressive motility %
Non-progressive motility %
Immotility %
```

Formula:

```text
Motility % =
(Motile sperm / Total sperm) × 100
```

where:

```text
Motile = Progressive + Non-progressive
```

Progressive motility:

```text
Progressive Motility % =
(Progressively motile sperm / Total sperm) × 100
```

Non-progressive:

```text
Non-progressive % =
(Non-progressively motile sperm / Total sperm) × 100
```

Immotility:

```text
Immotility % =
(Immotile sperm / Total sperm) × 100
```

Ensure:

```text
Progressive %
+
Non-progressive %
+
Immotile %
≈
100%
```

---

# 17. VELOCITY

For a tracked sperm:

```text
distance = sqrt(
    (x2 - x1)^2 +
    (y2 - y1)^2
)
```

Pixel velocity:

```text
velocity_pixels_per_second =
distance_pixels × FPS
```

If physical calibration is unavailable, NEVER label this:

```text
µm/s
```

Instead label:

```text
pixels/s
```

or:

```text
relative velocity
```

Only convert to physical units if a legitimate microscope calibration factor is supplied.

This is important scientifically.

---

# 18. TRAJECTORY METRICS

Calculate:

### Track length

Number of frames associated with the track.

### Path length

```text
Path Length =
Σ distance between consecutive positions
```

### Net displacement

```text
Net Displacement =
distance(first_position, last_position)
```

### Straightness

```text
Straightness =
Net Displacement / Path Length
```

Clamp to:

```text
0 ≤ Straightness ≤ 1
```

### Mean velocity

```text
Mean Velocity =
Path Length / Track Duration
```

Display trajectory plots.

---

# 19. MOTILITY CLASSIFICATION

Implement a configurable rule-based demonstration classifier.

Example:

```text
Progressive:
    sufficient displacement
    sufficient track duration
    high directional consistency

Non-progressive:
    measurable movement
    limited net displacement

Immotile:
    displacement below threshold
```

Put thresholds in configuration.

Do not pretend these thresholds are medically validated.

Display:

```text
Classification Thresholds
```

so the user can see exactly how the demonstration classification works.

---

# 20. MORPHOLOGY ANALYSIS

Create a morphology dashboard.

Potential features:

```text
Area
Perimeter
Bounding-box width
Bounding-box height
Aspect ratio
Circularity
Convexity
Solidity
Equivalent diameter
```

Formula:

```text
Aspect Ratio =
Width / Height
```

Circularity:

```text
Circularity =
4πA / P²
```

where:

```text
A = area
P = perimeter
```

Solidity:

```text
Solidity =
Contour Area / Convex Hull Area
```

These are image features, not clinical diagnoses.

---

# 21. MORPHOLOGY CATEGORIES

Create demonstration categories:

```text
Normal-like
Elongated
Rounded
Irregular
Small
Large
Low-solidity
```

Clearly distinguish:

```text
Image-derived morphology category
```

from:

```text
Clinical morphology diagnosis
```

Do not claim that a geometric heuristic is equivalent to a WHO morphology assessment.

---

# 22. MORPHOLOGY VISUALIZATION

Create:

### Morphology distribution

Donut chart.

### Feature distribution

Histograms for:

```text
Area
Aspect ratio
Circularity
Solidity
```

### Object gallery

Display cropped candidate sperm objects.

Each card:

```text
Object #024
----------------
Area: 184 px²
Aspect Ratio: 2.14
Circularity: 0.63
Solidity: 0.82

Category:
Elongated
```

---

# 23. COUNT ANALYSIS

Display:

```text
Detected Objects
Unique Tracks
Mean Objects / Frame
Maximum Objects / Frame
Minimum Objects / Frame
```

Important distinction:

```text
Detected objects ≠ unique sperm cells
```

because the same sperm can appear across multiple frames.

Therefore the interface must distinguish:

```text
Frame-level detections
```

from:

```text
Tracked unique objects
```

This makes the system technically much more credible.

---

# 24. CONCENTRATION

Do not manufacture a clinically valid concentration measurement from video alone.

If actual concentration information exists in a CSV:

```text
Source:
VISEM semen_analysis_data
```

display the dataset-provided value.

If it does not exist:

```text
Concentration:
Not estimated in demonstration mode
```

This is preferable to presenting a fake clinical measurement.

---

# 25. VIABILITY

Do not claim viability can be determined from ordinary motility video unless appropriate staining or validated image data is available.

Instead create:

```text
Viability

Status:
Not directly estimated from current video modality
```

If the dataset contains a relevant reference value, display it as:

```text
Reference Dataset Value
```

and clearly identify its source.

---

# 26. PERFORMANCE METRICS

Create a dedicated evaluation page.

Metrics:

```text
Accuracy
Precision
Recall
F1 Score
Specificity
Sensitivity
IoU
mAP
MAE
RMSE
R²
```

### Classification Accuracy

```text
Accuracy =
(TP + TN) /
(TP + TN + FP + FN)
```

### Precision

```text
Precision =
TP / (TP + FP)
```

### Recall

```text
Recall =
TP / (TP + FN)
```

### F1

```text
F1 =
2 × Precision × Recall /
(Precision + Recall)
```

### Specificity

```text
Specificity =
TN / (TN + FP)
```

### Sensitivity

```text
Sensitivity =
TP / (TP + FN)
```

### Intersection over Union

```text
IoU =
Area(Detection ∩ GroundTruth) /
Area(Detection ∪ GroundTruth)
```

### MAE

```text
MAE =
(1/n) Σ |yi - ŷi|
```

### RMSE

```text
RMSE =
sqrt[
(1/n) Σ(yi - ŷi)²
]
```

### R²

```text
R² =
1 -
Σ(yi - ŷi)² /
Σ(yi - ȳ)²
```

---

# 27. CRITICAL METRIC RULE

Never display fabricated benchmark numbers under a heading such as:

```text
Model Validation
```

unless actual ground-truth predictions exist.

Instead create two modes:

### Demonstration Metrics

```text
Simulation / demonstration data
```

### Experimental Evaluation

```text
No validated ground-truth experiment configured.
```

If reference labels are later supplied, the same metric engine should calculate genuine metrics.

The UI can still demonstrate the complete metric framework.

---

# 28. CONFUSION MATRIX

Build a confusion matrix component.

Classes:

```text
Progressive
Non-progressive
Immotile
```

Display:

```text
                 Predicted
             P       NP      I

Actual P
Actual NP
Actual I
```

If the values are demonstration values, label:

```text
Illustrative confusion matrix
```

---

# 29. PRECISION-RECALL CURVE

Create the component architecture for:

```text
Precision-Recall Curve
```

If confidence scores and ground truth are available, calculate it properly.

Otherwise display:

```text
Evaluation curve unavailable:
ground-truth annotations not supplied.
```

Do not fabricate a scientific validation result.

---

# 30. RANKING / RETRIEVAL METRICS

If the UI needs an R1-style metric, define it correctly according to the actual task.

For example:

```text
Recall@1 =
Correct top-1 predictions /
Total queries
```

Do not display “R1 score” without explaining what R@1 means.

Include a tooltip:

```text
Recall@1 measures the proportion of queries for which the correct target
appears as the top-ranked prediction.
```

Only enable this metric when the corresponding ranking task exists.

---

# 31. REPORT GENERATION

Create a professional report.

Sections:

```text
1. Patient / Sample Information
2. Analysis Information
3. Video Information
4. Detection Summary
5. Tracking Summary
6. Motility Analysis
7. Morphology Analysis
8. Statistical Summary
9. Visualization Summary
10. Evaluation Metrics
11. AI-Assisted Interpretation
12. Limitations
13. Research Disclaimer
14. Dataset Attribution
```

Use a clean medical-research layout.

---

# 32. SAMPLE INFORMATION

Use synthetic identifiers in demonstration mode.

Example:

```text
Sample ID:
DEMO-2026-001

Patient ID:
ANON-DEMO-001

Analysis Date:
Current date

Analysis Mode:
Research Demonstration
```

Do not use real patient identities.

---

# 33. REPORT METRICS

Example structure:

```text
VIDEO
Resolution: 640 × 480
Frame Rate: 50 FPS
Duration: actual metadata

DETECTION
Frames sampled: ...
Total detections: ...
Unique tracks: ...

MOTILITY
Motile: ...
Progressive: ...
Non-progressive: ...
Immotile: ...

MORPHOLOGY
Normal-like: ...
Irregular: ...
Elongated: ...

TRACKING
Mean track length: ...
Mean velocity: ...
Mean straightness: ...
```

---

# 34. GROQ INTEGRATION

Create a backend service:

```python
class ReportInterpreter:
    def generate_interpretation(self, analysis_result):
        ...
```

Use an environment variable:

```text
GROQ_API_KEY
```

Never hardcode the API key.

The frontend must NEVER directly expose the API key.

Backend:

```text
POST /api/reports/{analysis_id}/interpret
```

Send only aggregated analysis information to the LLM.

Do not send unnecessary raw patient information.

---

# 35. LLM PROMPT

The LLM must receive structured JSON like:

```json
{
  "analysis_mode": "research_demonstration",
  "video": {
    "duration_seconds": 120,
    "fps": 50,
    "resolution": "640x480"
  },
  "detection": {
    "detections": 1234,
    "tracks": 87
  },
  "motility": {
    "motile_percent": 62.4,
    "progressive_percent": 41.2,
    "non_progressive_percent": 21.2,
    "immotile_percent": 37.6
  },
  "morphology": {
    "normal_like_percent": 54.2,
    "irregular_percent": 21.1,
    "elongated_percent": 24.7
  }
}
```

The LLM must NOT invent:

* measurements
* diagnoses
* patient history
* laboratory values
* validation statistics
* WHO classifications
* medical conclusions unsupported by supplied data

The LLM should explicitly state:

```text
This interpretation is generated from a research prototype and should
not be considered a clinical diagnosis.
```

---

# 36. REPORT LANGUAGE

Use professional language.

Instead of:

> The patient has infertility.

write:

> The analyzed demonstration metrics indicate the observed movement characteristics in this sample. These results are generated by a research prototype and require validation against laboratory measurements before any clinical interpretation.

If actual reference data exists, the report can distinguish:

```text
Reference dataset measurement
```

from:

```text
Computer-vision-derived demonstration estimate
```

---

# 37. REPORT EXPORT

Support:

```text
Generate PDF
Download JSON
Download CSV
```

The PDF should contain:

* title
* sample information
* metrics
* charts
* representative images
* tables
* interpretation
* limitations
* prototype disclaimer
* dataset attribution

---

# 38. ANALYSIS HISTORY

Store previous analyses locally.

Example:

```text
Analysis History

DEMO-001
Video: sample_01.avi
Status: Complete
Created: 19 Aug 2026

DEMO-002
Video: sample_02.avi
Status: Complete
Created: 19 Aug 2026
```

Allow:

```text
View
Duplicate
Export
Delete
```

---

# 39. DATA MODEL

Create models such as:

```python
Analysis
VideoMetadata
FrameSample
Detection
Track
MotilityResult
MorphologyResult
EvaluationResult
Report
```

Example:

```python
class Analysis:
    id: str
    video_path: str
    created_at: datetime
    mode: str
    status: str
```

---

# 40. API DESIGN

Create endpoints:

```text
POST   /api/videos/upload
GET    /api/videos/{id}

POST   /api/analysis
GET    /api/analysis/{id}
GET    /api/analysis/{id}/status

GET    /api/analysis/{id}/frames
GET    /api/analysis/{id}/detections
GET    /api/analysis/{id}/tracks
GET    /api/analysis/{id}/motility
GET    /api/analysis/{id}/morphology
GET    /api/analysis/{id}/metrics

POST   /api/reports/{id}/generate
POST   /api/reports/{id}/interpret
GET    /api/reports/{id}
GET    /api/reports/{id}/pdf
```

---

# 41. ERROR HANDLING

Do not allow the demo to break because of:

* corrupted video
* unsupported codec
* missing FPS
* zero frame count
* very short video
* empty frames
* no detections
* no tracks
* invalid morphology contours
* missing Groq API key
* Groq API failure
* malformed CSV
* missing participant mapping
* missing ground truth
* insufficient frames
* extremely large videos

Every failure should produce a useful UI message.

Example:

```text
Analysis could not determine physical velocity because microscope
calibration information was not supplied.

Displaying relative pixel velocity instead.
```

---

# 42. LARGE VIDEO HANDLING

The videos can be large.

Therefore:

DO NOT:

```python
video.read_all()
```

or load the entire video into RAM.

Use streaming frame processing.

Allow:

```text
Analysis Sampling Rate:
1 FPS
2 FPS
5 FPS
10 FPS
```

Default:

```text
5 FPS
```

Allow:

```text
Maximum analyzed frames
```

Example:

```text
500 frames
```

This allows a large video to be demonstrated locally without excessive processing time.

---

# 43. DEMONSTRATION DATA ENGINE

Create:

```text
demo_engine/
```

with deterministic generation.

The seed should be based on:

```text
hash(video filename + analysis ID)
```

or another stable identifier.

The engine should generate realistic-looking but clearly labeled demonstration values.

Example:

```python
DemoResult(
    detections=...,
    tracks=...,
    motility=...,
    morphology=...
)
```

Do not make every run identical across all videos.

Different videos should produce different deterministic demonstrations.

---

# 44. REAL DATA + DEMO DATA SEPARATION

Create:

```text
REAL
DEMO
REFERENCE
```

as explicit source types.

Every result should carry:

```python
source_type
```

Example:

```python
{
    "value": 62.4,
    "source_type": "demo_simulation"
}
```

This prevents accidental presentation of simulated values as experimental results.

---

# 45. DATASET EXPLORER

Create a Dataset page.

Show:

```text
VISEM

Participants:
85

Video Resolution:
640 × 480

Frame Rate:
50 FPS

Video Duration:
2–7 minutes

Video Dataset Size:
~35 GB

Associated Tables:
5 CSV datasets
+
video mapping
```

Include links/references to the dataset paper.

Also state:

```text
Dataset usage is restricted to research and educational purposes
according to the supplied dataset documentation.
```

---

# 46. DATASET CSV EXPLORER

If the CSV files are supplied locally, allow users to inspect:

```text
semen_analysis_data
fatty_acids_spermatozoa
fatty_acids_serum
participant_related_data
sex_hormones
videos
```

Features:

* searchable table
* pagination
* column filtering
* participant lookup
* video mapping

Do not expose unnecessary personal information.

---

# 47. ABOUT PAGE

Include:

```text
Project

A Computational Framework for Automated Semen Analysis
and Clinical Report Generation

Technology

Python
OpenCV
PyTorch
YOLO-compatible architecture
React
FastAPI
Groq
```

Research pipeline:

```text
Video
→ Frames
→ Preprocessing
→ Detection
→ Tracking
→ Motility
→ Morphology
→ Statistics
→ Reporting
```

---

# 48. SCIENTIFIC LIMITATIONS PAGE

This is important.

Include:

```text
This application is a research prototype.

Certain components may operate in demonstration/simulation mode when
validated machine-learning models or ground-truth annotations are not
available.

Results must not be interpreted as clinical diagnoses.

The system has not been clinically validated.

Image-derived morphology categories are not automatically equivalent
to formal clinical morphology assessment.

Video-derived measurements require appropriate calibration before
physical-unit interpretation.

Performance metrics require independent ground-truth annotations.
```

This makes the prototype academically defensible.

---

# 49. PROFESSIONAL DETAILS

Add small technical details throughout the interface.

Examples:

```text
Processing FPS
Inference FPS
Frames sampled
Frames processed
Average processing time
Track persistence
Detection threshold
Morphology threshold
Sampling interval
Analysis seed
```

These should be real values whenever possible.

---

# 50. ANALYSIS CONFIGURATION PANEL

Allow:

```text
Sampling FPS
Detection threshold
Maximum frames
Tracking distance threshold
Minimum track length
Motility displacement threshold
Morphology extraction enabled
LLM interpretation enabled
```

Include:

```text
Reset to defaults
```

---

# 51. VISUALIZATION REQUIREMENTS

Create:

### Chart 1

Motility distribution.

### Chart 2

Morphology distribution.

### Chart 3

Objects detected per frame.

### Chart 4

Track length distribution.

### Chart 5

Velocity distribution.

### Chart 6

Trajectory visualization.

### Chart 7

Confidence distribution.

### Chart 8

Morphological feature distributions.

### Chart 9

Confusion matrix where valid.

### Chart 10

Precision-recall curve where valid.

All charts need:

* axis labels
* units
* legends
* tooltips
* export functionality

---

# 52. MICROSCOPY VIEWER

Create the centerpiece of the application.

Layout:

```text
┌──────────────────────────────────────────────┐
│              MICROSCOPY VIEWER               │
├──────────────────────────────────────────────┤
│                                              │
│            [ microscopy frame ]              │
│                                              │
│       bounding boxes / tracks / IDs          │
│                                              │
├──────────────────────────────────────────────┤
│ Frame: 124 / 500     FPS: 5                  │
│ [Play] [Pause] [Previous] [Next]             │
└──────────────────────────────────────────────┘
```

Controls:

```text
Detection overlay
Tracking overlay
Trajectory overlay
Confidence
IDs
Preprocessed view
```

---

# 53. RESPONSIVENESS

The application must work on:

* desktop
* laptop
* tablet

Primary optimization should be desktop because this is a research dashboard.

---

# 54. PERFORMANCE

Use:

* lazy loading
* pagination
* memoization
* WebSocket or polling for analysis progress
* backend processing
* temporary file cleanup
* bounded frame sampling
* caching

Never freeze the UI during analysis.

---

# 55. SECURITY

Never commit:

```text
GROQ_API_KEY
```

Use:

```text
.env
```

and:

```text
.env.example
```

Example:

```text
GROQ_API_KEY=
```

Add `.env` to `.gitignore`.

---

# 56. CODE QUALITY

The project should be structured professionally.

Avoid:

```text
everything.py
app_final_final.py
```

Use modules.

Suggested backend:

```text
backend/
    app/
        main.py
        config.py
        api/
        services/
            video.py
            preprocessing.py
            detection.py
            tracking.py
            motility.py
            morphology.py
            metrics.py
            reporting.py
            llm.py
            demo_engine.py
        models/
        schemas/
        utils/
```

Frontend:

```text
frontend/
    src/
        components/
        pages/
        hooks/
        services/
        types/
        charts/
        viewers/
```

---

# 57. TESTING

Create tests for:

```text
motility percentage
progressive percentage
non-progressive percentage
immotility percentage
velocity
path length
displacement
straightness
precision
recall
F1
accuracy
IoU
MAE
RMSE
morphology features
```

Test edge cases:

```text
zero sperm
zero tracks
one detection
one-frame track
missing FPS
missing calibration
empty video
no contours
duplicate detections
division by zero
```

---

# 58. DEMONSTRATION SCENARIO

The application should support a polished demonstration flow.

Example:

### Step 1

Open Dashboard.

### Step 2

Click:

```text
New Analysis
```

### Step 3

Select a VISEM video.

### Step 4

Show metadata.

### Step 5

Click:

```text
Start Analysis
```

### Step 6

Show pipeline processing.

### Step 7

Open Detection.

Show:

```text
microscopy frame
+
bounding boxes
+
IDs
+
confidence
```

### Step 8

Open Tracking.

Show:

```text
trajectory lines
+
track statistics
```

### Step 9

Open Motility.

Show:

```text
62.4% Motile
41.2% Progressive
21.2% Non-progressive
37.6% Immotile
```

These numbers are examples only; generate deterministic demonstration values.

### Step 10

Open Morphology.

Show:

```text
Normal-like
Elongated
Irregular
```

### Step 11

Open Metrics.

Show the metric definitions and, where no ground truth exists:

```text
Evaluation unavailable
Ground-truth annotations required
```

### Step 12

Generate report.

### Step 13

Send aggregate results to Groq.

### Step 14

Display AI-assisted interpretation.

### Step 15

Export PDF.

The entire flow should feel seamless.

---

# 59. NO FAKE BACKEND CONTRACTS

Do not build buttons that simply pretend an API call succeeded.

Every button must either:

1. perform a real operation,
2. run a deterministic demonstration implementation,
3. or clearly state that the feature is unavailable.

For example:

GOOD:

```text
YOLO Model
Status: No trained weights configured
Use Demonstration Detector
```

BAD:

```text
YOLO v8 Accuracy: 97.8%
```

when no actual YOLO experiment produced that number.

---

# 60. NO FAKE SCIENTIFIC CLAIMS

Never create statements such as:

```text
97.8% accuracy
98.2% precision
96.7% recall
0.94 R²
```

unless the application actually calculates them from a defined ground-truth evaluation set.

Instead provide an interface capable of displaying those values once actual experiments are performed.

For demonstration purposes, use labels such as:

```text
Illustrative
Demonstration
Simulated
Not experimentally validated
```

---

# 61. REPORT STATUS LABELS

Every report should contain:

```text
Analysis Type:
Research Demonstration
```

and:

```text
Validation Status:
Not clinically validated
```

This must not dominate the UI, but it must be discoverable.

---

# 62. FINAL QUALITY BAR

Before declaring the project finished, verify:

* [ ] Frontend starts
* [ ] Backend starts
* [ ] Video upload works
* [ ] Video metadata works
* [ ] Frame extraction works
* [ ] Preprocessing works
* [ ] Detection visualization works
* [ ] Tracking visualization works
* [ ] Motility calculations work
* [ ] Morphology calculations work
* [ ] Statistical calculations work
* [ ] Metric formulas are implemented
* [ ] Ground-truth absence is handled correctly
* [ ] Report generation works
* [ ] Groq integration works when API key exists
* [ ] Groq failure is handled
* [ ] PDF export works
* [ ] JSON export works
* [ ] CSV export works
* [ ] Large videos do not crash the application
* [ ] Empty detections do not crash the application
* [ ] No API key is exposed
* [ ] No fabricated validation claims appear
* [ ] Prototype status is visible
* [ ] Dataset attribution is present
* [ ] README exists
* [ ] Installation instructions exist
* [ ] `.env.example` exists
* [ ] Tests exist
* [ ] Demo mode is deterministic
* [ ] UI is polished

---

# 63. README

Generate a professional README containing:

```text
Project Overview
Architecture
Pipeline
Technology Stack
Dataset
Installation
Environment Variables
Running the Backend
Running the Frontend
Analysis Workflow
Demo Mode
Evaluation Framework
Report Generation
Limitations
Dataset Attribution
Research Disclaimer
Future Work
```

Future work should mention:

```text
YOLO training
ground-truth annotation
multi-object tracking evaluation
CNN-based morphology classification
cross-validation
independent test set
clinical validation
microscope calibration
real-world deployment
```

---

# 64. FINAL PRODUCT PRINCIPLE

The most important design principle is:

**Build the software architecture as though it is the foundation of a real research system, while being completely honest about which components are currently implemented, which are heuristic, which are simulated, and which require trained models or ground-truth data.**

The resulting application should demonstrate that the proposed methodology is technically implementable.

It should not falsely claim clinical validation or experimental ML performance that has not actually been performed.

The prototype should be polished enough that a researcher can understand exactly how the eventual full system would operate.

Start by inspecting the repository and determining the existing stack.

Then:

1. establish the architecture,
2. implement backend services,
3. implement the deterministic demonstration engine,
4. implement real video/frame processing,
5. implement the analysis dashboard,
6. implement visualizations,
7. implement reporting,
8. integrate Groq,
9. implement tests,
10. polish the UI,
11. run the complete demonstration locally,
12. fix all errors before considering the project complete.
