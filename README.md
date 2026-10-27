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
| Detection | White top-hat → threshold → connected components on sperm heads | **Real, image-derived, but a heuristic (untrained) detector** |
| Tracking | Greedy nearest-centroid linking with gap tolerance | Real |
| Kinematics | Path length, displacement, straightness, VCL, VSL in **px/s** | Real (uncalibrated units) |
| Motility classes | Explicit, configurable VSL/VCL/straightness thresholds | Heuristic, not WHO-validated |
| Morphology | Contour area, aspect ratio, circularity, solidity of detected heads | Real geometry; categories are heuristic, not WHO/Kruger |
| Evaluation | Precision / recall / F1 / IoU / AP / count error vs. **expert annotations** | Real — only when ground truth exists (bundled sample) |
| Concentration, viability | Not estimated | Stated explicitly in UI and report |
| LLM interpretation | Groq chat completion on aggregated metrics only | Real when a key is configured; otherwise a labelled template fallback |

## Measured detector accuracy

On the bundled VISEM-Tracking video 11 clip, against expert bounding boxes (IoU ≥ 0.3, one-to-one matching):

| Split | Frames | Precision | Recall | F1 | Mean IoU | AP |
|---|---|---|---|---|---|---|
| Tuning (source frames 0–699, every 5th) | 140 | 0.681 | 0.825 | 0.746 | 0.674 | — |
| **Held-out (source frames 700–1399, every 5th)** | 140 | **0.679** | **0.749** | **0.712** | 0.643 | 0.637 |

Reproduce with `python scripts/tune_detector.py`. Only 4 parameters were tuned (top-hat kernel, threshold,
min area, box padding). This is one video from one participant; it does not establish general accuracy.

## Dataset

* **Bundled sample** (`samples/`, 3.6 MB video + 1.6 MB annotations): the first 30 s (1,470 frames at 49.8 fps)
  of VISEM video `11_09.01.23_JMA`, which is exactly **VISEM-Tracking video 11**, re-encoded to H.264 with
  frame passthrough. Annotations: VISEM-Tracking `data/json_per_video/11.json` from the Hugging Face mirror
  (`sperm-net/VISEM-Tracking`) converted to a compact per-frame format (57 annotated tracks, ~38 sperm/frame).
  MP4↔annotation frame alignment was verified for frames 0–1399; scoring uses only those frames.
  Rebuild with `python scripts/prepare_visem_tracking_sample.py --video <avi> --labels <11.json>`.
* **Subset size:** 1 of the 20 annotated VISEM-Tracking videos (5 %), 30 s of 1 of VISEM's 85 participants.
  Results do **not** represent the full datasets.
* Raw VISEM videos (the root `*.avi.zip`, 1.1 GB) and extracted frames (`dataset/`) are kept out of git.

## Run locally

```bash
python -m venv .venv
.venv\Scripts\activate              # Windows  (source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt     # Streamlit app only
pip install -e ".[dev]"             # + FastAPI backend, tests, lint
cp .env.example .env                # optionally set GROQ_API_KEY
streamlit run streamlit_app.py
```

FastAPI backend (optional): `cd backend && uvicorn app.main:app --reload` → http://127.0.0.1:8000/docs.

### Everything at once, including the 3D scroll-story site (Windows)

```powershell
powershell -ExecutionPolicy Bypass -File .\run_all.ps1
```

This opens three windows (API on :8000, Streamlit on :8501, static sites on :5173) and then
http://localhost:5173/advanced_frontend/: a five-chapter page that scrubs a 3D film as you scroll and
links into the running app. The hero video and scroll frames are built from the clips in
`frontend/advanced_frontend/` (`shot_0`, `shot_bridge`, `shot_2` … `shot_5`); `run_all.ps1` builds them on first run,
and `python scripts/build_story_frames.py` rebuilds them after replacing a clip. The video prompts are in
`docs/storytelling/trinetra-video-script.md`.

## Deploy to Streamlit Community Cloud

1. Push this repository to GitHub (`.env`, `.streamlit/secrets.toml`, raw videos and `dataset/` are gitignored).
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
| `YOLO_WEIGHTS` | No | Path to trained YOLO weights; the YOLO engine stays disabled when absent. |
| `DATA_DIR`, `DB_PATH`, `UPLOADS_DIR`, `FRAMES_DIR` | No | FastAPI storage locations. |

## Tests

```bash
pytest                       # 100 tests: formulas, edge cases, pipeline, API, UI logic, three-page UI end-to-end
pytest --cov=backend/app/services
```

## Project layout

| Path | Contents |
|---|---|
| `streamlit_app.py` | Streamlit entry point: shared setup, header and routing for the three pages |
| `app_pages/` | `workspace.py` (input, settings, run), `results.py` (one analysis), `reports.py` (session reports and exports) |
| `ui/` | Design tokens and styles (`theme.css`), shared components, session state, display helpers, run loader |
| `FRONTEND_AUDIT.md`, `FRONTEND_IMPLEMENTATION.md` | UI audit, architecture and refactor notes |
| `backend/app/services/` | `video`, `preprocessing`, `detection`, `tracking`, `motility`, `morphology`, `metrics`, `visualization`, `reporting`, `llm`, `pipeline` |
| `backend/app/api/` | FastAPI routers (`/api/videos`, `/api/analysis`, `/api/reports`) backed by the same pipeline |
| `samples/` | Bundled VISEM-Tracking clip + ground truth |
| `scripts/` | Sample preparation, detector tuning, frame extraction |
| `scripts/report/` | Tooling that regenerates the minor-project report from real pipeline runs |
| `docs/` | Minor-project report (`.docx` + `.pdf`), its figures and data in `docs/report_assets/` |
| `frontend/` | Legacy static demo with **simulated** detections (superseded; kept for reference) |
| `claude/` | Original specification and implementation plan |

## Project report

`docs/Semen_Analysis_Minor_Project_Report.docx` (and its PDF export) is the minor-project report. Every number,
chart and screenshot in it comes from running this code on the bundled sample. To regenerate it:

```bash
python scripts/report/run_results.py       # pipeline run + detector evaluation  -> _work/report/
python scripts/report/make_figures.py      # charts, detector steps, pipeline figures -> docs/report_assets/
python scripts/report/make_diagrams.py     # full-page architecture + swimlane data-flow diagrams
python scripts/report/capture_ui.py        # optional: UI screenshots (app running on :8599, needs Chrome)
python scripts/report/build_report.py      # writes the .docx
python scripts/report/finalize_docx.py     # Windows + Word: fills the table of contents, exports the PDF
```

## Limitations

* Heuristic detector, not a trained model; accuracy measured on a single annotated video only.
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
