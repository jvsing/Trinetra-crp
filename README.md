# Trinetra

> A Computational Framework for Automated Semen Analysis and Clinical Report Generation.

**Status:** research prototype — **not clinically validated**. Outputs are for research and education only.

Trinetra takes a phase-contrast sperm microscopy video and runs an 11-stage pipeline:
**validation + metadata → frame sampling → preprocessing → detection → tracking → motility → morphology →
aggregation & ground-truth evaluation → figures → LLM interpretation → 14-section report (PDF / JSON / CSV).**
The primary UI is a three-page Streamlit app (Workspace, Results, Reports); the same pipeline is also exposed
through a FastAPI backend.

## Quick start

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Upload a video or use the bundled VISEM-Tracking sample; watch the 11-stage pipeline run live, then download a PDF, JSON or CSV report.

## What is real vs. heuristic

| Stage | What it does | Nature |
|---|---|---|
| Validation & metadata | OpenCV decode check; resolution, FPS, frame count, codec, duration | Real measurement |
| Frame sampling | Streams a contiguous window at the chosen rate (never loads the whole video) | Real |
| Detection | YOLO11s fine-tuned on a VISEM-Tracking subset, run with onnxruntime (`weights/MODEL_CARD.md`); the classical top-hat detector is the fallback and an option in the UI | **Trained model**, scored on one held-out video |
| Tracking | Greedy nearest-centroid linking with gap tolerance | Real |
| Kinematics | Path length, displacement, straightness, VCL, VSL in **px/s** | Real (uncalibrated units) |
| Motility classes | Explicit, configurable VSL/VCL/straightness thresholds | Heuristic, not WHO-validated; tracks VISEM's lab motility (r ≈ 0.7) but ~10–13 pp off per class (`docs/clinical-validation.md`) |
| Morphology | Contour area, aspect ratio, circularity, solidity of detected heads | Real geometry; categories are heuristic, not WHO/Kruger; no agreement with lab morphology (r 0.08) |
| Evaluation | Precision / recall / F1 / IoU / AP / count error vs. **expert annotations** | Real — only when ground truth exists (bundled sample) |
| Concentration, viability | Not estimated | Stated explicitly in UI and report |
| LLM interpretation | Groq chat completion on aggregated metrics only | Real when a key is configured; otherwise a labelled template fallback |

## Measured detector accuracy

On the bundled VISEM-Tracking video 11 clip, against expert bounding boxes (IoU ≥ 0.3, one-to-one
matching), on held-out source frames 700–1399, every 5th (140 frames):

| Detector | Precision | Recall | F1 | AP | Count MAE | CPU ms/frame |
|---|---|---|---|---|---|---|
| **Trained YOLO11s** (default) | **0.808** | **0.886** | **0.845** | **0.809** | **3.64** | 88 |
| Classical baseline (top-hat heuristic) | 0.679 | 0.749 | 0.712 | 0.636 | 3.99 | 2.3 |

Video 11 was never used to train the model. The trained model runs at the confidence threshold 0.425
(`weights/sperm_yolo11s.json`), and the classical detector's 4 parameters were set by
`python scripts/tune_heuristic.py`; both were chosen on frames 0–699, not the frames scored here.
With objects centred within 20 px of the edge left out of the score (the annotators mostly skipped
half-visible objects), the trained model reaches F1 0.885 and the baseline 0.715. Reproduce with
`python training/evaluate.py --calibrate`, which writes `weights/evaluation.json`. Training data,
the inference fix of 2026-10-29 (same weights) and limitations are in `weights/MODEL_CARD.md`.
This is one video from one participant; it does not establish general accuracy.

A later study of eight training changes (`weights/MODEL_CARD.md`, "Improvement study") tested the same
recipe on three unseen videos (11, 60, 82) under a stricter split: macro interior F1 0.864. No change
passed the validation rule, so the shipped model is unchanged; pseudo-labels from unlabelled clips
scored 0.893 on those test videos and are the most promising next step.

## Dataset

* **Bundled sample** (`samples/`, 3.6 MB video + 1.6 MB annotations): the first 30 s (1,470 frames at 49.8 fps)
  of VISEM video `11_09.01.23_JMA`, which is exactly **VISEM-Tracking video 11**, re-encoded to H.264 with
  frame passthrough. Annotations: VISEM-Tracking `data/json_per_video/11.json` from the Hugging Face mirror
  (`sperm-net/VISEM-Tracking`) converted to a compact per-frame format (57 annotated tracks, ~38 sperm/frame).
  MP4↔annotation frame alignment was verified for frames 0–1399; scoring uses only those frames.
  Rebuild with `python scripts/prepare_visem_tracking_sample.py --video <avi> --labels <11.json>`.
* **Subset size:** 1 of the 20 annotated VISEM-Tracking videos (5 %), 30 s of 1 of VISEM's 85 participants.
  Results do **not** represent the full datasets.
* Raw VISEM videos (`data/raw/*.avi.zip`, 1.1 GB) and extracted frames (`data/raw/frames/`) are kept out of git.

## Run locally

```bash
python -m venv .venv
.venv\Scripts\activate              # Windows  (source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt     # Streamlit app only
pip install -e ".[dev]"             # + FastAPI backend, tests, lint
cp .env.example .env                # optionally set GROQ_API_KEY
streamlit run streamlit_app.py
```

FastAPI backend (optional): `uvicorn trinetra.api.main:app --reload` → http://127.0.0.1:8000/docs.

### Everything at once, including the 3D scroll-story site (Windows)

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run_all.ps1
```

This opens three windows (API on :8000, Streamlit on :8501, story site on :5173) and then
http://localhost:5173/story/: a five-chapter page that scrubs a 3D film as you scroll and
links into the running app. The hero video and scroll frames are built from the clips in
`web/story/` (`shot_0`, `shot_bridge`, `shot_2` … `shot_5`); `run_all.ps1` builds them on first run,
and `python scripts/build_story_frames.py` rebuilds them after replacing a clip. The video prompts are in
`docs/storytelling/trinetra-video-script.md`.

## Deploy to Streamlit Community Cloud

1. Push this repository to GitHub (`.env`, `.streamlit/secrets.toml`, raw videos and `data/raw/` are gitignored).
2. On share.streamlit.io → **Create app** → select the repo/branch, main file **`streamlit_app.py`**,
   Python **3.12**.
3. **Advanced settings → Secrets**, paste:
   ```toml
   GROQ_API_KEY = "<your Groq key>"
   # GROQ_MODEL = "openai/gpt-oss-20b"   # optional
   ```
4. Deploy. Without a key the app still runs; the interpretation is a clearly labelled template.

## Environment variables / secrets

| Name | Required | Purpose |
|---|---|---|
| `GROQ_API_KEY` | No (LLM falls back without it) | Groq API key — env, `.env`, or Streamlit Secrets. Never committed or displayed. |
| `GROQ_MODEL` | No | Defaults to `openai/gpt-oss-20b` (current Groq production model). |
| `SPERM_WEIGHTS` | No | ONNX weights for the trained detector; defaults to `weights/sperm_yolo11s.onnx`. If the file is missing, analyses fall back to the classical detector and say so. |
| `DATA_DIR`, `DB_PATH`, `UPLOADS_DIR`, `FRAMES_DIR` | No | FastAPI storage locations. |

## Tests

```bash
pytest                       # 108 tests: formulas, edge cases, pipeline, API, UI logic, three-page UI end-to-end
pytest --cov=trinetra.pipeline
```

## Project layout

| Path | Contents |
|---|---|
| `streamlit_app.py` | Streamlit entry point: shared setup, header and routing for the three pages |
| `src/trinetra/` | The one installable package (`pip install -e .`); everything imports as `trinetra.*` |
| `src/trinetra/pipeline/` | `video`, `preprocessing`, `detection`, `tracking`, `motility`, `morphology`, `metrics`, `visualization`, `reporting`, `llm`, and `runner` (the orchestrator); no web dependencies |
| `src/trinetra/api/` | FastAPI app (`main.py`), routers in `routes/` (`/api/videos`, `/api/analysis`, `/api/reports`), `schemas/`, SQLModel tables in `db/`, jobs, storage and persistence; backed by the same pipeline |
| `src/trinetra/ui/` | Streamlit UI: `pages/` (`workspace.py` input, settings, run; `results.py` one analysis; `reports.py` session reports and exports), shared components, session state, display helpers, and `assets/` (`theme.css` design tokens, `loader.html` run loader) |
| `samples/` | Bundled VISEM-Tracking clip + ground truth |
| `scripts/` | Sample preparation, heuristic-detector tuning, frame extraction, story frames, `run_all.ps1` |
| `scripts/report/` | Tooling that regenerates the minor-project report from real pipeline runs |
| `training/` | Kaggle training script, local evaluation, and the record of the training run in `runs/v7/` |
| `weights/` | The trained detector (`sperm_yolo11s.onnx`), its settings (`sperm_yolo11s.json`), model card and `evaluation.json` |
| `tests/` | Unit, API and end-to-end UI tests |
| `docs/report/` | Minor-project report (`.docx` + `.pdf`), its figures and data in `docs/report/assets/` |
| `docs/design/` | UI audit and implementation notes, original specification and plan |
| `docs/storytelling/` | Video scripts for the story site and the run loader |
| `web/story/` | 3D scroll-story site that the app links to as "How it works" |
| `static/` | Files Streamlit serves at `app/static/` (the run-loader film) |
| `data/` | Git-ignored runtime data: `uploads/`, `frames/`, `cache/`, plus `raw/` (VISEM zips, extracted frames) and `work/` (scratch) |

## Project report

`docs/report/Semen_Analysis_Minor_Project_Report.docx` (and its PDF export) is the minor-project report. Every number,
chart and screenshot in it comes from running this code on the bundled sample. To regenerate it:

```bash
python scripts/report/run_results.py       # pipeline run + detector evaluation  -> data/work/report/
python scripts/report/make_figures.py      # charts, detector steps, pipeline figures -> docs/report/assets/
python scripts/report/make_diagrams.py     # full-page architecture + swimlane data-flow diagrams
python scripts/report/capture_ui.py        # optional: UI screenshots (app running on :8599, needs Chrome)
python scripts/report/build_report.py      # writes the .docx
python scripts/report/finalize_docx.py     # Windows + Word: fills the table of contents, exports the PDF
```

## Limitations

* The detector was trained on 17 videos and tested on one (video 11); accuracy on other videos and microscopes is
  unmeasured. It does not detect sperm clusters as such, and over the full frame it over-counts by about 4 per frame, mostly
  half-visible objects at the edge.
* Velocities are uncalibrated pixels/second; motility thresholds are heuristic.
* Tracking is greedy nearest-centroid; in crowded fields identity switches are possible (track identity not validated against
  annotated IDs). Motility % on the sample differs from the same rules applied to expert tracks by 6.7 pp on average.
* Morphology categories are coarse geometric descriptors of ~10–60 px² heads, not a clinical assessment.
* Concentration and viability are not estimated. Only a sampled window of each video is analysed.
* Streamlit Cloud uploads are capped at 200 MB; full VISEM recordings (230–480 MB) must be trimmed first.

## Dataset attribution

* VISEM — Haugen et al., *VISEM: A Multimodal Video Dataset of Human Spermatozoa*, ACM MMSys 2019. CC BY-NC 4.0.
* VISEM-Tracking — Thambawita et al., *VISEM-Tracking, a human spermatozoa tracking dataset*, Scientific Data 10:260 (2023). CC BY 4.0.

## Research disclaimer

This software is an experimental research prototype. It must not be used for diagnosis, treatment, or any clinical decision.
