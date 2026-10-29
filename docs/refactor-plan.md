# Refactor plan: from heuristic demo to a trained model, in a clean layout

Date: 2026-10-28 · Branch: `refactor/real-model-clean-layout`

## Why

1. **The detector is not a model.** `ClassicalCVDetector` is a white top-hat + threshold heuristic
   (held-out F1 0.712 on VISEM-Tracking video 11). The `YOLODetector` slot exists but has no weights,
   and it reloads the model on every frame.
2. **The layout is hard to read.** Code is spread over `backend/app/`, `app_pages/`, `ui/`, `scripts/`,
   `mentor_demo/`, `frontend/`, `static/`, `claude/`, and the root holds 1.1 GB of raw zips, two
   audit notes and a launcher. Dead code (`demo_engine/`, `demo_seed`) and a legacy dashboard with
   simulated detections are still in the tree.

## Part A: a real, trained sperm detector

### A1. Data: a small, honest subset of VISEM-Tracking

| Decision | Choice | Reason |
|---|---|---|
| Source | Kaggle `vlbthambawita/visemtracking` (official, CC BY 4.0) | Already on Kaggle, so no 6 GB download to the laptop |
| Videos | All 20 annotated 30 s clips | Variety matters more than frame count |
| Frames | Every 5th frame (~294 per video) | At 50 fps neighbouring frames are near-identical; this keeps ~20 % of the frames and nearly all of the information |
| Classes | **One class, `sperm`** (sperm 0, cluster 1 and pinhead 2 all become 0) | Removes the 3-class complexity. Clusters are rare; pinheads are still sperm. The original class mix is recorded in `data_summary.json` |
| Split | **By video**, never by frame | Frames from one video in both train and test would leak and inflate scores |
| Test | Video **11** | It is the bundled sample, so the trained model is scored on exactly the frames the heuristic was scored on (source frames 700–1399, every 5th) |
| Validation | Videos 14 and 38 | Used for early stopping and model selection |
| Train | The other 17 videos (~5,000 images) | |

### A2. Model and training budget

* **Model:** Ultralytics YOLO11s, COCO-pretrained, 640 px input (VISEM frames are 640×480, sperm
  heads are ~17×18 px, so no down-scaling is needed).
* **Budget:** hard cap of **3 hours of training** (`time=3.0`), early stopping after 30 epochs without
  improvement, so the whole Kaggle run (install, data prep, training, evaluation, export) finishes in
  well under 4 hours.
* **Hardware:** Kaggle GPU (T4, two GPUs if available). The account has 30 GPU-hours per week.
* **Augmentation:** vertical and horizontal flips (a microscope field has no "up"), mosaic, mild
  scale and brightness changes. No hue shift (phase-contrast images are effectively grey).
* **Script:** `training/kaggle_train.py` does the whole run end to end and writes everything to
  `/kaggle/working/export/`.

### A3. Deployable artefact

* Export the best checkpoint to **ONNX** and run it in the app with **onnxruntime** (about 15 MB),
  not PyTorch + Ultralytics (about 1 GB). That keeps Streamlit Cloud deploys light and separates
  the AGPL training library from the app.
* Weights live in `weights/sperm_yolo11s.onnx` with a `weights/MODEL_CARD.md` (data, split, training
  settings, metrics, limitations).

### A4. Integration into the pipeline

* New `OnnxSpermDetector`: letterbox → ONNX forward → decode → NMS → `Detection` objects. The model
  is loaded **once** and reused for every frame.
* Morphology needs head contours, which a box detector does not give. Inside each predicted box the
  head is segmented (top-hat + Otsu on the crop) and the existing `contour_features` are computed on
  it, so the morphology stage keeps working.
* The trained model becomes the **default** detector. The heuristic stays as a selectable baseline
  so the report can compare the two.
* UI: the detector choice shows "Trained model (YOLO11s)" and "Classical baseline". Confidence is
  now a real model score, and the labels say so.

### A5. Evaluation (same yardstick as before)

* Run the repo's own `evaluate_detections` (IoU ≥ 0.3, one-to-one matching) for both detectors on
  video 11 frames 700–1399, every 5th frame. Report precision, recall, F1, mean IoU, AP and count
  error side by side.
* Also record the Ultralytics mAP@0.5 and mAP@0.5:0.95 on the test video.
* Update README, the model card and `scripts/report/` inputs with the measured numbers. No number is
  written anywhere unless a run produced it.

## Part B: a clean, minimal layout

### B1. Target tree

```
Minor-project/
├── README.md
├── pyproject.toml              one installable package: trinetra
├── requirements.txt            Streamlit Cloud runtime
├── Makefile
├── streamlit_app.py            thin Streamlit entry point (Streamlit Cloud needs a root file)
├── src/trinetra/
│   ├── config.py
│   ├── pipeline/               the analysis stages; no web dependencies
│   │   ├── video.py  preprocessing.py  detection.py  tracking.py
│   │   ├── motility.py  morphology.py  metrics.py  visualization.py
│   │   ├── reporting.py  llm.py
│   │   └── runner.py           (was services/pipeline.py)
│   ├── api/                    FastAPI
│   │   ├── main.py  errors.py  jobs.py  storage.py  persistence.py
│   │   ├── routes/             videos.py  analysis.py  reports.py
│   │   ├── schemas/
│   │   └── db/                 SQLModel tables (was models/)
│   └── ui/                     Streamlit
│       ├── pages/              workspace.py  results.py  reports.py
│       ├── components.py  state.py  present.py
│       └── assets/             theme.css  loader.html
├── training/                   trained-model pipeline (Part A)
├── weights/                    sperm_yolo11s.onnx + MODEL_CARD.md
├── samples/                    bundled VISEM-Tracking clip + ground truth
├── scripts/                    dev tools: sample prep, heuristic tuning, frames, run_all.ps1, report/
├── tests/
├── docs/
│   ├── report/                 report .docx/.pdf + assets
│   ├── design/                 frontend audit, implementation notes, original spec and plan
│   └── storytelling/
├── web/story/                  3D scroll-story site (was frontend/advanced_frontend)
├── static/                     Streamlit static files (Streamlit requires this name and place)
└── data/                       git-ignored runtime data: raw/, uploads/, frames/, cache/, work/
```

### B2. Moves and removals

| From | To | Note |
|---|---|---|
| `backend/app/services/*` | `src/trinetra/pipeline/` | `pipeline.py` → `runner.py` |
| `backend/app/api/*`, `main.py`, `utils/jobs.py`, `services/{storage,persistence}.py` | `src/trinetra/api/` | |
| `backend/app/models/` | `src/trinetra/api/db/` | the name `models` now means trained models |
| `backend/app/schemas/` | `src/trinetra/api/schemas/` | |
| `backend/app/config.py` | `src/trinetra/config.py` | |
| `app_pages/`, `ui/` | `src/trinetra/ui/` | |
| `frontend/advanced_frontend/` | `web/story/` | |
| `frontend/index.html`, `frontend/app.js` | **deleted** | legacy dashboard with simulated detections |
| `mentor_demo/` | **deleted** | one-off mentor hand-out; superseded by the real evaluation (kept in git history) |
| `backend/app/demo_engine/`, `models/_seed.py` | **deleted** | unused demo-seed code |
| `claude/spec.md`, `claude/plan.md`, `FRONTEND_*.md` | `docs/design/` | |
| `docs/*.docx/.pdf`, `docs/report_assets/` | `docs/report/` | |
| `run_all.ps1` | `scripts/run_all.ps1` | |
| root `*.avi.zip`, `dataset/`, `_work/` | `data/raw/`, `data/raw/frames/`, `data/work/` | untracked; moved, not deleted |
| `backend/*.egg-info` | **deleted** | build output |

### B3. Naming rules

* Folders and modules: short, lower-case nouns (`pipeline`, `api`, `ui`, `training`, `weights`).
* No `_v2`, `final`, `new`, `demo` or `advanced` in names.
* One import root: `trinetra.*`. No `sys.path` hacks except the one line in `streamlit_app.py` that
  Streamlit Cloud needs.

## Part C: things that were missing

* The YOLO slot reloaded the model on every frame; the new detector loads it once.
* `requirements.txt` gains `onnxruntime`; CI lints `src/` and `training/`.
* Tests: a detector test that runs the committed ONNX weights on one sample frame, and a regression
  test that the trained model beats the heuristic F1 on the held-out frames.
* README, model card and report inputs describe the trained model, the subset and the split honestly.

## Order of work

| # | Step | Who | Done when |
|---|---|---|---|
| 1 | This plan | lead | committed |
| 2 | Kaggle training run (`training/kaggle_train.py`) | lead, on Kaggle GPU | weights + metrics downloaded |
| 3 | Layout refactor (Part B), no behaviour change | agent, in parallel with 2 | all tests pass, app starts |
| 4 | ONNX detector + morphology-in-box + default switch (A4) | agent, after 2 and 3 | tests pass, model scored on video 11 |
| 5 | Docs: README, model card, report inputs (A5, C) | lead | numbers come from step 4 |

Nothing is pushed or opened as a PR until the user asks.
