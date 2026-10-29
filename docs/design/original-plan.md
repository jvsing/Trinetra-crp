# Implementation Plan — SemenVision AI

> Historical note: written before the 2026-10-28 layout refactor, so paths such as `backend/app/`, `app_pages/`, `ui/` and `frontend/` refer to the old tree. The current layout is in `README.md` and `docs/refactor-plan.md`.

A Computational Framework for Automated Semen Analysis and Clinical Report Generation

This plan breaks the full specification (`spec.md`) into **27 sequential, agent-delegable phases**. Each phase has:

- **Scope** — exactly what is built
- **Files to create / modify** — explicit paths
- **Definition of Done (DoD)** — verifiable acceptance criteria
- **Deliverables** — concrete outputs
- **Out of Scope** — what the next phase handles
- **Stop Point** — pause, wait for approval, run verification

**Working directory**: `C:\Users\jaiva\OneDrive\Desktop\Minor-project\`
**Architecture**: `backend/` (FastAPI + Python) ↔ `frontend/` (React + TS + Vite + Tailwind + shadcn/ui)
**Mode**: Local-first research prototype. Deterministic demo engine; YOLO plug-in ready but not required.

---

## Phase 0 — Repository Bootstrap & Tooling

**Purpose**: Establish project skeleton, dependencies, config, and run scripts so every later phase can plug in without re-doing setup.

### Scope
- Create root-level files: `README.md` (skeleton), `.gitignore`, `.env.example`, `pyproject.toml` (Python deps), `package.json` (frontend scaffold will be initialized inside `frontend/`), `Makefile` or `scripts/` for orchestration.
- Backend folder layout: `backend/app/{main.py, config.py, api/, services/, models/, schemas/, utils/, demo_engine/}`.
- Frontend folder: `frontend/` initialized via Vite + React + TS.
- `data/` folder with `.gitkeep` for uploaded videos, extracted frames, analysis cache.
- `tests/` folder with placeholder `conftest.py`.
- Decide and document the **demo seed strategy** in code comments: `seed = sha256(filename + analysis_id) % (2**32)`.

### Files to create
```
C:\Users\jaiva\OneDrive\Desktop\Minor-project\
├── .gitignore
├── .env.example
├── README.md  (skeleton only; full README in Phase 27)
├── pyproject.toml
├── Makefile
├── data\
│   ├── uploads\.gitkeep
│   ├── frames\.gitkeep
│   └── cache\.gitkeep
├── backend\
│   └── app\
│       ├── __init__.py
│       ├── main.py  (FastAPI app skeleton with CORS)
│       ├── config.py  (Pydantic Settings: GROQ_API_KEY, paths, defaults)
│       ├── api\__init__.py
│       ├── services\__init__.py
│       ├── models\__init__.py
│       ├── schemas\__init__.py
│       ├── utils\__init__.py
│       └── demo_engine\__init__.py
├── frontend\  (initialized in Phase 14)
└── tests\
    ├── __init__.py
    └── conftest.py
```

### Definition of Done
- [ ] `python -m venv .venv` works from root; activate is documented.
- [ ] `pip install -e .` installs backend deps (fastapi, uvicorn, opencv-python-headless, numpy, pandas, pydantic, pydantic-settings, python-multipart, reportlab, httpx, pytest).
- [ ] `uvicorn app.main:app --reload` boots from `backend/` with a `/health` endpoint returning `{"status":"ok"}`.
- [ ] `.env.example` contains `GROQ_API_KEY=` placeholder.
- [ ] `.gitignore` excludes `.venv`, `__pycache__`, `data/uploads/*`, `data/frames/*`, `data/cache/*`, `.env`, `node_modules`, `dist`.
- [ ] `Makefile` provides targets: `install`, `backend`, `frontend`, `test`, `lint`.
- [ ] Folder structure exactly matches the spec §56.

### Deliverables
- Working backend that boots and responds 200 OK on `/health`.
- All folders in place; no business logic yet.

### Out of Scope
- Frontend scaffolding (Phase 14).
- Any actual CV/ML logic (later phases).

### Stop Point
- Verify `uvicorn` boots; screenshot/curl `/health`.
- Wait for approval before Phase 1.

---

## Phase 1 — Pydantic Schemas & Data Models

**Purpose**: Define the typed contract that every service will produce/consume. This is the source of truth for Analysis, VideoMetadata, FrameSample, Detection, Track, MotilityResult, MorphologyResult, EvaluationResult, Report (spec §39).

### Scope
Create Pydantic v2 models in `backend/app/models/`:
- `analysis.py` — `Analysis`, `AnalysisStatus` (Queued/Processing/Completed/Warning/Failed), `AnalysisMode` (RESEARCH_DEMONSTRATION / EXPERIMENTAL).
- `video.py` — `VideoMetadata` (filename, size_bytes, duration_s, width, height, fps, frame_count, codec).
- `frame.py` — `FrameSample` (index, timestamp_s, path, preprocessing_applied).
- `detection.py` — `Detection` (id, frame_index, bbox [x,y,w,h], confidence, source_type), `SourceType` enum (REAL / DEMO / REFERENCE).
- `track.py` — `Track` (id, start_frame, end_frame, length, positions[], mean_speed, max_speed, path_length, displacement, straightness, motility_class).
- `motility.py` — `MotilityResult` (total, progressive, non_progressive, immotile, motile_percent, progressive_percent, non_progressive_percent, immotility_percent, mean_velocity_pixels_per_s, mean_straightness).
- `morphology.py` — `MorphologyResult`, `MorphologyCategory` enum (NORMAL_LIKE / ELONGATED / ROUNDED / IRREGULAR / SMALL / LARGE / LOW_SOLIDITY), `MorphologyFeature` (area, perimeter, bbox_w, bbox_h, aspect_ratio, circularity, convexity, solidity, equivalent_diameter).
- `evaluation.py` — `EvaluationResult`, `MetricSet` (accuracy, precision, recall, f1, specificity, sensitivity, iou, map_, mae, rmse, r2).
- `report.py` — `Report` (id, analysis_id, sections[], generated_at, llm_interpretation, prototype_disclaimer).
- `pipeline.py` — `PipelineStage` (name, status, progress, message, started_at, finished_at).

Add API request/response schemas in `backend/app/schemas/` mirroring the models but tuned for HTTP contracts (separate request/response DTOs).

### Files to create
```
backend/app/models/{analysis.py, video.py, frame.py, detection.py, track.py,
                     motility.py, morphology.py, evaluation.py, report.py,
                     pipeline.py, __init__.py}
backend/app/schemas/{analysis.py, video.py, frame.py, detection.py, track.py,
                     motility.py, morphology.py, evaluation.py, report.py,
                     pipeline.py, __init__.py}
```

### Definition of Done
- [ ] All spec §39 entities exist as Pydantic v2 BaseModels.
- [ ] Every measurement value is paired with `source_type: SourceType` field (spec §44).
- [ ] Percentages carry both `value` and `percent` representations.
- [ ] `python -c "from app.models import *"` imports cleanly.
- [ ] `pytest tests/test_schemas.py` (added in Phase 1 too) passes basic round-trip tests.

### Deliverables
- Typed contract library shared across all services.
- Schemas ready for FastAPI request/response models.

### Out of Scope
- Actual computation (later phases).
- API endpoints (Phase 2).

### Stop Point
- Run pytest on schema round-trips.
- Wait for approval before Phase 2.

---

## Phase 2 — FastAPI Router Skeleton & Persistence Layer

**Purpose**: Wire up all REST endpoints from spec §40 with stub responses so the frontend can begin development against real URLs. Add local persistence (SQLite via SQLModel) so analyses survive restarts.

### Scope
- Implement `backend/app/services/persistence.py` using SQLite + SQLModel. Tables mirror the models.
- Implement `backend/app/api/` routers:
  - `videos.py` — `POST /api/videos/upload` (multipart, accepts AVI/MP4/MOV), `GET /api/videos/{id}`.
  - `analysis.py` — `POST /api/analysis`, `GET /api/analysis/{id}`, `GET /api/analysis/{id}/status`, `GET /api/analysis/{id}/frames`, `GET /api/analysis/{id}/detections`, `GET /api/analysis/{id}/tracks`, `GET /api/analysis/{id}/motility`, `GET /api/analysis/{id}/morphology`, `GET /api/analysis/{id}/metrics`.
  - `reports.py` — `POST /api/reports/{id}/generate`, `POST /api/reports/{id}/interpret`, `GET /api/reports/{id}`, `GET /api/reports/{id}/pdf`.
- Wire routers into `main.py` under `/api` prefix.
- Background job runner using FastAPI `BackgroundTasks` (replace with proper queue in Phase 12 if needed) that updates `PipelineStage.status` per phase.

### Files to create / modify
```
backend/app/services/persistence.py
backend/app/services/storage.py        # save uploaded files under data/uploads/{video_id}
backend/app/api/videos.py
backend/app/api/analysis.py
backend/app/api/reports.py
backend/app/main.py                   # register routers
backend/app/utils/jobs.py             # in-memory job state + background runner
```

### Definition of Done
- [ ] All endpoints from spec §40 exist (with stubs where data not yet computed).
- [ ] `POST /api/videos/upload` accepts a file, persists it under `data/uploads/{uuid}/`, returns `{video_id, metadata}`.
- [ ] `POST /api/analysis` creates an analysis row, kicks off the background pipeline, returns `{analysis_id}`.
- [ ] `GET /api/analysis/{id}/status` returns `PipelineStage[]` with `status: queued` initially.
- [ ] SQLite file lives at `data/cache/semenvision.db`; migrations are created via `SQLModel.metadata.create_all` on startup.
- [ ] Swagger UI at `/docs` lists every endpoint.

### Deliverables
- End-to-end stubbed API.
- Persistent storage for analyses and reports.

### Out of Scope
- Real CV/ML logic.
- Real PDF/JSON/CSV export (Phase 11).

### Stop Point
- `curl` the upload + analysis-create flow end to end and confirm DB rows.
- Wait for approval before Phase 3.

---

## Phase 3 — Video Metadata & Streaming Frame Extraction

**Purpose**: Real OpenCV metadata extraction and sampled frame extraction per spec §9, §11, §42. No full video loaded into RAM.

### Scope
- `backend/app/services/video.py`:
  - `extract_metadata(path) -> VideoMetadata` — uses `cv2.VideoCapture` to read `cv.CAP_PROP_FPS`, frame count, width, height, fourcc → codec string, computes size_bytes.
  - `sample_video(path, sampling_fps=5, max_frames=500) -> list[FrameSample]` — streaming iteration; saves JPEG frames under `data/frames/{analysis_id}/frame_{idx:06d}.jpg` at quality 90.
  - Configurable sampling_fps from AnalysisConfig (1/2/5/10), default 5; max_frames default 500.
- `backend/app/services/preprocessing.py`:
  - Implement `apply_pipeline(frame_bgr, ops: list[PreprocessOp]) -> frame_bgr` supporting grayscale, gaussian blur (kernel configurable), median blur, CLAHE, normalization, background subtraction (MOG2).
  - Persist original + preprocessed side-by-side preview frames for the UI.

### Files to create
```
backend/app/services/video.py
backend/app/services/preprocessing.py
backend/app/utils/image_io.py        # save_frame_jpg, encode_image_b64
backend/app/services/analysis_runner.py  # orchestrates stages 01-02 here; later phases extend
```

### Definition of Done
- [ ] Metadata extraction returns accurate duration, fps, width/height, codec from a real VISEM .avi (use the bundled `2_09.09.03_lots of debris_SSW.avi.zip`).
- [ ] Frame extraction streams frames; never holds full video in RAM (verify with `tracemalloc`).
- [ ] A 7-minute 50 FPS video produces ≤500 sampled frames at 5 FPS default; ≤50 frames at 1 FPS.
- [ ] Corrupted/unsupported videos raise typed exceptions that map to a clean 4xx response with helpful message (spec §41).
- [ ] Preprocessing functions produce correct outputs verified by pytest using synthetic frames.
- [ ] Files written to `data/frames/{analysis_id}/`; cleanup function for analysis deletion.

### Deliverables
- Real video ingestion path.
- Real preprocessing primitives.

### Out of Scope
- Detection (Phase 4).
- Tracking (Phase 5).

### Stop Point
- Run on one of the supplied .avi.zip files; verify metadata matches spec §9 example (≈640×480, ≈50 FPS, ≈2–7 min).
- Wait for approval before Phase 4.

---

## Phase 4 — Sperm Detection Engine (Demo CV + YOLO-Compatible Stub)

**Purpose**: Provide a `SpermDetector` interface with two implementations: a deterministic demonstration CV detector and a YOLO-compatible stub. Spec §13.

### Scope
- `backend/app/services/detection.py`:
  - Abstract `SpermDetector.detect(frame_bgr, frame_index) -> list[Detection]`.
  - `DemoCVDetector` — deterministic heuristics:
    1. Convert to grayscale → CLAHE → Gaussian blur.
    2. Adaptive thresholding + morphological opening.
    3. Connected components filter by area range (sperm ≈ 30–400 px²), circularity > 0.2.
    4. NMS to suppress duplicates.
    5. Deterministic confidence based on component size + shape score (range 0.6–0.95).
  - `YOLODetector` — loads weights only if file exists at `data/models/yolo.pt`; otherwise returns `DetectorStatus.NO_WEIGHTS_CONFIGURED` and the API surfaces that to the frontend.
  - `DetectionFactory.get_detector(mode: Literal["demo","yolo"]) -> SpermDetector`.
- All detections tagged `source_type: SourceType.DEMO` (or `REAL` if YOLO is real and weights loaded).
- Aggregations: `summarize_detections(list[Detection], frames_processed) -> DetectionSummary` (total, mean/min/max confidence, objects_per_frame).
- Save detection overlay PNGs to `data/frames/{analysis_id}/detections/`.

### Files to create
```
backend/app/services/detection.py
backend/app/services/detection_overlay.py   # draws bboxes + ids + confidence
backend/app/services/analysis_runner.py    # extend with stage 03-04
backend/tests/test_detection.py            # heuristics correctness
```

### Definition of Done
- [ ] `DemoCVDetector` produces ≥0 detections on a real VISEM frame; produces 0 (cleanly) on a blank synthetic frame.
- [ ] Bounding boxes are valid (x,y,w,h ≥ 0 within image bounds).
- [ ] Confidence correlates with area+circularity score deterministically (same frame → same confidences).
- [ ] `YOLODetector` exists; calling it without weights returns a clear status string (no crash).
- [ ] Detection overlays saved and accessible via `/api/analysis/{id}/frames?overlay=detection`.
- [ ] pytest covers: empty frame, single component, NMS dedup, area filter, zero-frame edge case.

### Deliverables
- Pluggable detection pipeline producing real demo detections.
- YOLO slot ready (no fabrication).

### Out of Scope
- Tracking (Phase 5).
- Motility classification (Phase 6).

### Stop Point
- Run end-to-end: upload → run analysis → confirm `GET /api/analysis/{id}/detections` returns non-empty list.
- Wait for approval before Phase 5.

---

## Phase 5 — Object Tracking Engine

**Purpose**: Associate detections across frames; produce tracks with trajectory metrics per spec §15, §18.

### Scope
- `backend/app/services/tracking.py`:
  - `Tracker.update(detections, frame_index) -> list[TrackUpdate]`.
  - `CentroidTracker` — centroid + nearest-neighbor matching within `max_distance` threshold (configurable, default 60 px).
  - Optional SORT-compatible interface (`predict`, `update`) implemented as a thin wrapper that delegates to the centroid tracker (so a real SORT/DeepSORT can drop in later).
  - Track lifecycle: new → tracked → lost (after N missed frames) → terminated.
- `backend/app/services/trajectory.py`:
  - `compute_track_metrics(positions, fps) -> TrackMetrics`:
    - track_length = len(positions)
    - path_length = Σ euclidean distance between consecutive positions (px)
    - displacement = euclidean(first, last)
    - straightness = clamp(displacement/path_length, 0, 1) when path_length > 0 else 0
    - mean_velocity = path_length / (track_length / fps) in pixels/s (spec §17, never µm/s without calibration)
    - max_velocity = max instantaneous velocity in pixels/s
- Save trajectory overlay PNG (line + endpoints + ID) per track to `data/frames/{analysis_id}/tracks/`.

### Files to create
```
backend/app/services/tracking.py
backend/app/services/trajectory.py
backend/app/services/tracking_overlay.py
backend/tests/test_tracking.py
backend/tests/test_trajectory_metrics.py
```

### Definition of Done
- [ ] Same input detections → identical tracks every run (deterministic).
- [ ] Straightness is clamped to [0,1]; NaN-safe (zero path length → straightness=0).
- [ ] Velocity unit label is "pixels/s" or "relative velocity"; never µm/s.
- [ ] Edge cases handled: zero detections, single detection, single-frame track, gap > max_distance.
- [ ] Tracks have stable IDs across frames (no flicker under no-conflict conditions).
- [ ] Trajectory overlay PNGs viewable.

### Deliverables
- Multi-object tracker producing Track records.
- Trajectory metrics math.

### Out of Scope
- Motility classification (Phase 6).
- Morphology (Phase 7).

### Stop Point
- pytest passes; demo run produces ≥1 track of length ≥3 frames.
- Wait for approval before Phase 6.

---

## Phase 6 — Motility Analysis & Classification

**Purpose**: Compute motility percentages and per-track classification per spec §16, §17, §18, §19.

### Scope
- `backend/app/services/motility.py`:
  - `classify_track(track) -> MotilityClass` based on thresholds from `MotilityConfig`:
    - Progressive: displacement ≥ `prog_displacement_px` AND straightness ≥ `prog_straightness` AND track_length ≥ `min_track_len`.
    - Non-progressive: displacement ≥ `min_displacement_px` AND fails progressive.
    - Immotile: displacement < `min_displacement_px`.
  - `summarize_motility(tracks) -> MotilityResult`:
    - total = len(tracks)
    - progressive, non_progressive, immotile counts
    - motile_percent = (progressive + non_progressive)/total × 100
    - progressive_percent = progressive/total × 100
    - non_progressive_percent = non_progressive/total × 100
    - immotility_percent = immotile/total × 100
    - Invariant check: prog% + non_prog% + immotile% ≈ 100% (allow ±0.5 rounding).
  - `MotilityConfig` exposed at `/api/analysis/{id}/motility/config` so the UI can display thresholds (spec §19).
- All values tagged `source_type: SourceType.DEMO` with a `method` description string.

### Files to create
```
backend/app/services/motility.py
backend/app/schemas/motility.py        # extend with config schema
backend/tests/test_motility.py         # all formulas + invariants + edge cases
```

### Definition of Done
- [ ] Formula tests for motility%, progressive%, non_progressive%, immotility% match spec exactly.
- [ ] Threshold values are exposed and displayed.
- [ ] All percentages sum to 100 ± 0.5.
- [ ] Edge cases: 0 tracks (return zeros, not crash), 1 track, all-immotile.
- [ ] `velocity_pixels_per_s` reported, never labeled µm/s.
- [ ] Configuration endpoint returns JSON thresholds for the UI panel.

### Deliverables
- Motility engine producing spec-compliant numbers.
- Threshold panel for honest display.

### Out of Scope
- Morphology (Phase 7).
- Visualization charts (Phase 21).

### Stop Point
- pytest green; demo analysis produces plausible motility split.
- Wait for approval before Phase 7.

---

## Phase 7 — Morphology Analysis & Classification

**Purpose**: Compute geometric morphology features per detection, classify into image-derived categories per spec §20, §21, §22.

### Scope
- `backend/app/services/morphology.py`:
  - `extract_contour(bbox, frame) -> contour`.
  - `compute_features(contour) -> MorphologyFeature`:
    - area (`cv2.contourArea`), perimeter (`cv2.arcLength`).
    - bbox_w, bbox_h, aspect_ratio = w/h.
    - circularity = 4πA / P² (0 if P=0).
    - convexity = convex hull perimeter / P.
    - solidity = contour area / convex hull area (0 if hull area=0).
    - equivalent_diameter = sqrt(4A/π).
  - `classify_morphology(features) -> MorphologyCategory`:
    - NORMAL_LIKE: aspect_ratio in [1.4, 2.2] AND circularity ≥ 0.5 AND solidity ≥ 0.85.
    - ELONGATED: aspect_ratio > 2.2.
    - ROUNDED: aspect_ratio ≤ 1.4 AND circularity ≥ 0.7.
    - IRREGULAR: circularity < 0.5.
    - SMALL: area < `small_px_threshold`.
    - LARGE: area > `large_px_threshold`.
    - LOW_SOLIDITY: solidity < 0.75.
  - `summarize_morphology(features_list) -> MorphologyResult` with distribution percentages.
- Persist object gallery crops under `data/frames/{analysis_id}/morphology/{idx}.jpg`.
- All values tagged `source_type: SourceType.DEMO` (or REAL if a real classifier replaces).

### Files to create
```
backend/app/services/morphology.py
backend/app/services/morphology_crop.py
backend/tests/test_morphology.py
```

### Definition of Done
- [ ] Features match hand-computed values for synthetic shapes (circle, ellipse, irregular blob) within 0.01.
- [ ] Circularity of a perfect circle = 1.0 ± ε.
- [ ] Solidity = 1.0 for convex shapes.
- [ ] Aspect ratio invariant: rotated ellipses of equal axes produce same aspect ratio.
- [ ] Edge cases: empty contour → all features zero, not crash.
- [ ] Category distribution percentages sum to 100 ± 0.5.
- [ ] Gallery crops exist and are non-empty JPEGs.

### Deliverables
- Morphology engine with all spec formulas.
- Object gallery assets.

### Out of Scope
- Metrics/evaluation (Phase 8).
- Demo engine (Phase 9 — though demo engine may *call* morphology).

### Stop Point
- pytest green; gallery page returns crops.
- Wait for approval before Phase 8.

---

## Phase 8 — Statistical Aggregation & Evaluation Metrics

**Purpose**: Compute count analysis (spec §23), concentration handling (spec §24), viability handling (spec §25), and the metrics framework with honest "no ground truth" handling (spec §26–30).

### Scope
- `backend/app/services/aggregation.py`:
  - `count_analysis(detections, tracks, frames_processed) -> CountResult` with objects_per_frame stats and clear label that frame-level ≠ unique cells.
  - `concentration(...)` — only if reference CSV value exists; otherwise return `{"status":"not_estimated_in_demo_mode","value":null,"source":"VISEM semen_analysis_data"}`.
  - `viability(...)` — return `{"status":"not_directly_estimated_from_video","reference":<if available>}`.
- `backend/app/services/metrics.py`:
  - Implement formulas: accuracy, precision, recall, f1, specificity, sensitivity, IoU, mAP (skeleton), MAE, RMSE, R², Recall@1 (skeleton).
  - `EvaluationEngine.evaluate(ground_truth: GroundTruth | None, predictions)`:
    - If `ground_truth is None`: returns `EvaluationResult` with `mode="demonstration_metrics"` and `experimental_available=False`, illustrative confusion matrix from deterministic demo seed (clearly labeled "Illustrative"), no fabricated precision/recall curve (UI shows placeholder per spec §29).
    - If `ground_truth provided`: real computation; confusion matrix + per-class precision/recall + PR curve data points.
- `backend/app/services/confusion_matrix.py` — 3×3 matrix (Progressive / Non-progressive / Immotile) with row-normalized display.
- `backend/app/services/pr_curve.py` — precision-recall curve generator from confidence scores; if no GT, returns None and UI shows honest placeholder.

### Files to create
```
backend/app/services/aggregation.py
backend/app/services/metrics.py
backend/app/services/confusion_matrix.py
backend/app/services/pr_curve.py
backend/app/schemas/evaluation.py     # extend with mode + experimental_available fields
backend/tests/test_metrics.py         # all formulas + edge cases
backend/tests/test_aggregation.py
```

### Definition of Done
- [ ] Formula tests for accuracy, precision, recall, f1, specificity, sensitivity, IoU, MAE, RMSE, R² match spec exactly.
- [ ] Zero-prediction / zero-GT edge cases handled (no division by zero).
- [ ] `EvaluationResult.mode` is always either `"demonstration_metrics"` or `"experimental_evaluation"` — never fabricated "validated".
- [ ] Confusion matrix present in demo mode but labeled "Illustrative".
- [ ] PR curve absent (not fabricated) when GT missing; UI shows explicit "ground-truth annotations required" copy.
- [ ] Concentration returns demo-not-estimated unless reference CSV loaded.
- [ ] Viability returns "not directly estimated" with optional reference value.

### Deliverables
- Statistically correct metric engine.
- Honest "no ground truth" handling wired into the API.

### Out of Scope
- Demo engine (Phase 9) — though demo engine reads these services.
- Charts (frontend Phase 21).

### Stop Point
- pytest green for all formulas.
- Wait for approval before Phase 9.

---

## Phase 9 — Deterministic Demo Engine

**Purpose**: Centralized simulation layer (spec §43, §44) that produces plausible-but-honest demo values deterministically when real CV/ML is unavailable or insufficient.

### Scope
- `backend/app/demo_engine/engine.py`:
  - `DemoEngine(seed: int)`.
  - `generate_analysis_demo(video_id, analysis_id) -> DemoResult`:
    - Detections: count ~ N(180, 40) clipped [50, 400].
    - Tracks: ~ 0.6 × detections.
    - Motility split sampled from a Dirichlet prior biased toward realistic ranges (motile 50–70%).
    - Morphology split from another Dirichlet prior (normal-like 40–60%).
    - Morphology features drawn from truncated normals per category.
  - Seed derivation: `seed = int.from_bytes(sha256(f"{video_id}:{analysis_id}".encode()).digest()[:4], "big")`.
  - Every emitted value wrapped in `{value, source_type: "demo_simulation", method: "<text>"}` (spec §44).
- `backend/app/demo_engine/integrations.py`:
  - `augment_with_demo(real_result, video_id, analysis_id)` — fills in missing values when real CV produced zeros, without overwriting real values.
- `backend/app/demo_engine/__init__.py` exports.

### Files to create
```
backend/app/demo_engine/engine.py
backend/app/demo_engine/integrations.py
backend/app/demo_engine/__init__.py
backend/tests/test_demo_engine.py       # determinism + per-video variation + source tagging
```

### Definition of Done
- [ ] Same `(video_id, analysis_id)` → byte-identical output.
- [ ] Different video filenames → different outputs (verify with hash comparison).
- [ ] All outputs carry `source_type` field; demo values never masquerade as experimental.
- [ ] Real values are never overwritten by demo values.
- [ ] Distribution checks: percentages sum to 100 ± 0.5; counts non-negative.
- [ ] pytest with 5 fixed seeds produces snapshot tests.

### Deliverables
- Deterministic, source-tagged simulation layer.
- Honest demo augmentation of real results.

### Out of Scope
- Groq (Phase 12).
- Frontend (Phase 14+).

### Stop Point
- pytest green; cross-video variation demo.
- Wait for approval before Phase 10.

---

## Phase 10 — Pipeline Orchestrator & Status Webhooks

**Purpose**: Wire the full 11-stage pipeline (spec §10) end-to-end with real progress updates. Replace background task polling with WebSocket + polling fallback (spec §54).

### Scope
- `backend/app/services/pipeline.py`:
  - `PipelineOrchestrator.run(analysis_id)` — runs each stage sequentially, persists `PipelineStage.status`, broadcasts via WebSocket.
  - Stages 01–11 mapped to existing services:
    1. ingestion → video service
    2. frame_extraction → video.sample_video
    3. preprocessing → preprocessing.apply
    4. detection → detection.DemoCVDetector / YOLODetector
    5. tracking → tracking.CentroidTracker
    6. motility → motility.summarize
    7. morphology → morphology.summarize
    8. statistical_aggregation → aggregation
    9. visualization → placeholder; real chart generation is Phase 11/21
    10. report_generation → deferred to Phase 11
    11. llm_interpretation → deferred to Phase 12
  - Per-stage failure isolation: a failure in stage N leaves analysis in `status="warning"` with the failed stage marked `failed` and a useful message; later stages do not run.
- `backend/app/api/ws.py`:
  - `WS /api/analysis/{id}/ws` — pushes `{"stage":"detection","status":"processing","progress":0.42}` frames.
- `GET /api/analysis/{id}/status` polling fallback.

### Files to create / modify
```
backend/app/services/pipeline.py
backend/app/api/ws.py
backend/app/main.py                   # register WS
backend/tests/test_pipeline.py
```

### Definition of Done
- [ ] Running an analysis walks through all 11 stages with status transitions.
- [ ] WS broadcasts emit at least one message per stage.
- [ ] Status endpoint returns full `PipelineStage[]` after completion.
- [ ] Stage 4 (detection) failure leaves analysis recoverable; stages 5+ not attempted.
- [ ] Empty video → stages 1–3 succeed, stage 4 returns 0 detections with `warning`, stages 5–7 handle empty input gracefully.

### Deliverables
- Live pipeline orchestrator.
- Real-time progress channel.

### Out of Scope
- Report PDF (Phase 11).
- Groq (Phase 12).

### Stop Point
- Manual run + WS smoke test; status endpoint snapshots.
- Wait for approval before Phase 11.

---

## Phase 11 — Report Generation (JSON, CSV, PDF)

**Purpose**: Spec §31–§33, §37. Generate the structured clinical-style report with all 14 sections, exportable to PDF/JSON/CSV.

### Scope
- `backend/app/services/reporting.py`:
  - `generate_report(analysis_id) -> Report` assembles all 14 sections from analysis data + sample info + visualization summary.
  - `SampleInfo` uses synthetic IDs (`DEMO-{YYYY}-{seq}`, `ANON-DEMO-{seq}`), real analysis date, real video metadata.
  - Every section explicitly includes `Analysis Type: Research Demonstration` and `Validation Status: Not clinically validated` (spec §61).
  - `Limitations` and `Research Disclaimer` blocks included verbatim from spec §48.
  - `Dataset Attribution` block cites VISEM.
- `backend/app/services/export.py`:
  - `to_json(report) -> bytes` — full structured JSON.
  - `to_csv(report) -> bytes` — flat metric table with source_type column.
  - `to_pdf(report) -> bytes` using ReportLab:
    - Cover page (title, sample info, analysis date, prototype badge).
    - Sections per spec §31.
    - Embedded chart PNGs (from Phase 21 outputs).
    - Embedded detection/tracking overlay PNGs (selected).
    - Limitations + Disclaimer + Attribution footer on every page.
- `GET /api/reports/{id}/pdf` returns `application/pdf`.
- `GET /api/reports/{id}` returns JSON.
- `GET /api/reports/{id}/csv` returns CSV.

### Files to create
```
backend/app/services/reporting.py
backend/app/services/export.py
backend/app/services/pdf_layout.py
backend/tests/test_reporting.py
backend/tests/test_export.py
```

### Definition of Done
- [ ] All 14 spec §31 sections present.
- [ ] Sample info uses synthetic IDs; never real patient data.
- [ ] Prototype badge and validation status appear on cover + footer.
- [ ] PDF opens in standard readers; images embedded; tables formatted.
- [ ] JSON export is round-trippable (re-import yields same object).
- [ ] CSV export includes `source_type` column for every measurement.
- [ ] pytest: report assembly, JSON schema, PDF byte generation, CSV header row.

### Deliverables
- Polished report generator.
- Three export formats.

### Out of Scope
- LLM interpretation (Phase 12).
- Analysis history UI (Phase 22).

### Stop Point
- Generate report on demo analysis; download PDF/JSON/CSV and inspect.
- Wait for approval before Phase 12.

---

## Phase 12 — Groq LLM Interpretation

**Purpose**: Spec §34–§36. Backend-mediated Groq call with strict prompt constraints; honest disclaimer.

### Scope
- `backend/app/services/llm.py`:
  - `ReportInterpreter.generate_interpretation(analysis_result: AnalysisResult) -> str`.
  - Reads `GROQ_API_KEY` from settings; raises typed `LLMUnavailable` if missing (frontend shows "LLM interpretation disabled — no API key configured").
  - Sends the exact JSON shape from spec §35 (no raw patient data; aggregated metrics only).
  - System prompt enforces:
    - "You interpret research prototype output. Do not invent measurements, diagnoses, validation statistics, WHO classifications, or medical conclusions."
    - Always include: "This interpretation is generated from a research prototype and should not be considered a clinical diagnosis."
  - Uses `httpx` against Groq's `/openai/v1/chat/completions` endpoint.
- `POST /api/reports/{id}/interpret` — invokes interpreter, stores `llm_interpretation` on the report.
- Graceful failure: any HTTP error → return cached explanation string like "AI interpretation unavailable; analysis continues without LLM commentary."
- `LLMConfig` exposed at `/api/analysis/{id}/config` so Settings UI can show "enabled" / "disabled — set GROQ_API_KEY".

### Files to create
```
backend/app/services/llm.py
backend/app/api/reports.py            # extend
backend/app/config.py                 # add LLMConfig
backend/tests/test_llm.py             # mocks httpx; verifies prompt structure
```

### Definition of Done
- [ ] No API key → endpoint returns 200 with `{"interpretation": null, "reason": "GROQ_API_KEY not configured"}`; UI can disable the button.
- [ ] API key configured → real call attempted; success returns interpretation with mandatory disclaimer line.
- [ ] Prompt JSON contains exactly the spec §35 fields; never includes raw pixels, paths, or PHI.
- [ ] Groq 4xx/5xx → graceful fallback message; never crashes the report.
- [ ] pytest with mocked httpx validates prompt shape + response parsing.

### Deliverables
- Honest, backend-mediated LLM integration.
- Graceful degradation when key missing.

### Out of Scope
- Frontend (Phase 14+).

### Stop Point
- pytest green; manual curl with and without API key.
- Wait for approval before Phase 13.

---

## Phase 13 — Dataset Service (CSV Loading + VISEM Attribution)

**Purpose**: Spec §45, §46, §2 (VISEM facts). Backend service that loads optional VISEM CSVs and exposes a safe explorer endpoint.

### Scope
- `backend/app/services/dataset.py`:
  - CSV tables expected: `semen_analysis_data`, `fatty_acids_spermatozoa`, `fatty_acids_serum`, `participant_related_data`, `sex_hormones`, `videos` (spec §46).
  - Auto-detect CSVs in `data/visem/` on startup; gracefully handle missing folder.
  - Load with pandas; store schema metadata (columns, dtypes, row count).
  - `get_table(name, page=1, page_size=50, search=..., column_filters=...) -> TablePage`.
  - `get_participant(pid) -> ParticipantSummary` with non-PII fields only (no names, no addresses — only aggregate demographics if present).
  - `get_video_mapping(video_filename) -> VideoMapping` (joins videos → participants → semen_analysis_data).
- `GET /api/dataset/tables` lists detected tables + row counts.
- `GET /api/dataset/tables/{name}` paginated.
- `GET /api/dataset/participants/{pid}` non-PII lookup.
- `GET /api/dataset/info` returns VISEM facts (85 participants, 640×480, 50 FPS, ~35 GB, attribution string).

### Files to create
```
backend/app/services/dataset.py
backend/app/api/dataset.py
backend/app/utils/csv_loader.py
backend/tests/test_dataset.py
```

### Definition of Done
- [ ] Missing CSVs → empty listing, no crash; API returns `{tables: []}` with a helpful note.
- [ ] Malformed CSV → that table marked `status="error"`, others still load.
- [ ] Search/filter/pagination work on a 1000-row synthetic CSV in tests.
- [ ] No PII columns ever returned (allowlist enforced).
- [ ] `/api/dataset/info` returns exactly the spec §45 facts with attribution string.
- [ ] pytest covers: missing folder, malformed row, pagination math, allowlist enforcement.

### Deliverables
- Robust CSV explorer backend.
- VISEM attribution constants.

### Out of Scope
- Dataset UI (Phase 23).

### Stop Point
- Run on local synthetic CSVs; verify allowlist blocks fake PII columns.
- Wait for approval before Phase 14.

---

## Phase 14 — Frontend Foundation (Vite + React + TS + Tailwind + shadcn/ui)

**Purpose**: Spec §6, §53. Set up the frontend with the dark scientific research aesthetic.

### Scope
- Initialize Vite + React + TS in `frontend/`.
- Install: `tailwindcss`, `postcss`, `autoprefixer`, `@radix-ui/react-*`, `class-variance-authority`, `clsx`, `tailwind-merge`, `lucide-react`, `recharts`, `react-router-dom`, `zustand` (lightweight state), `axios`, `react-hook-form`, `zod`.
- Initialize shadcn/ui with `npx shadcn-ui@latest init`.
- Install shadcn components used later: `button`, `card`, `dialog`, `tabs`, `progress`, `badge`, `tooltip`, `table`, `select`, `slider`, `switch`, `input`, `textarea`, `dropdown-menu`, `separator`.
- Theme: dark-first with restrained accent palette (deep slate + single cyan/teal accent). Configure `tailwind.config.ts`.
- App shell:
  - Sidebar (collapsible) with main navigation (spec §7): Dashboard, Analysis, Video Explorer, Detection, Motility, Morphology, Metrics, Reports, Dataset, Settings, About.
  - Top bar with: project title, prototype status pill ("RESEARCH PROTOTYPE"), analysis selector (active analysis_id).
- `frontend/src/lib/api.ts` — typed axios client hitting `http://localhost:8000/api`.
- `frontend/src/lib/types.ts` — TS types mirroring backend schemas.
- Global error boundary + toast notifications.
- Routing: react-router with protected-route-free structure (local app).

### Files to create
```
frontend/  (initialized)
frontend/src/main.tsx
frontend/src/App.tsx
frontend/src/index.css                    # tailwind base + design tokens
frontend/tailwind.config.ts
frontend/postcss.config.js
frontend/tsconfig.json
frontend/vite.config.ts
frontend/src/components/layout/{Sidebar.tsx, TopBar.tsx, AppShell.tsx}
frontend/src/components/ui/...            # shadcn
frontend/src/lib/{api.ts, types.ts, utils.ts}
frontend/src/hooks/{useAnalysis.ts, useWebSocket.ts}
frontend/src/pages/{PlaceholderPage.tsx}  # every page initially renders name
```

### Definition of Done
- [ ] `npm run dev` starts Vite on port 5173; backend on 8000.
- [ ] All 11 navigation items appear in sidebar.
- [ ] Sidebar collapse toggle works.
- [ ] "RESEARCH PROTOTYPE — Demonstration / Simulation Mode" pill is visible in the top bar.
- [ ] Dark theme applied consistently; no Bootstrap-y gradients.
- [ ] API client typed; one placeholder call (e.g. `/health`) confirms CORS works.

### Deliverables
- Working frontend shell with theme and navigation.
- Typed API client.

### Out of Scope
- Page implementations (Phases 15–24).

### Stop Point
- Screenshot of empty shell.
- Wait for approval before Phase 15.

---

## Phase 15 — Dashboard Page

**Purpose**: Spec §8. The first impression of the product.

### Scope
- `frontend/src/pages/Dashboard.tsx`:
  - Hero: "SemenVision AI — Computational Semen Analysis Platform".
  - Subtitle: "Computer Vision • Tracking • Motility • Morphology • Automated Reporting".
  - Prototype banner (visible, elegant).
  - Six metric tiles (spec §8): Videos Analyzed, Sperm Objects Detected, Tracked Objects, Average Motility, Morphology Score, Reports Generated.
  - Each tile sourced from current analysis (or session) via `/api/analysis/{id}/*` — never presented as population stats.
  - "New Analysis" CTA → routes to `/analysis/new`.
  - "Recent Analyses" list (top 5) from `/api/analysis` (Phase 22 endpoint).
- Tiny inline SVG pipeline diagram (optional but encouraged).

### Files to create
```
frontend/src/pages/Dashboard.tsx
frontend/src/components/dashboard/{MetricTile.tsx, PrototypeBanner.tsx, RecentAnalyses.tsx}
```

### Definition of Done
- [ ] Six tiles render with real values from current analysis (or zero-state).
- [ ] Prototype banner is visible but not overwhelming.
- [ ] CTA navigates to upload.
- [ ] Recent analyses click → navigate to that analysis.
- [ ] Zero-state styling is clean (no "null" leak).

### Deliverables
- Polished landing page.

### Out of Scope
- Analysis page (Phase 16).

### Stop Point
- Screenshot dashboard with and without an active analysis.
- Wait for approval before Phase 16.

---

## Phase 16 — Analysis Page (Upload + Metadata + Pipeline Status)

**Purpose**: Spec §9, §10, §50. The core interaction surface.

### Scope
- `frontend/src/pages/AnalysisNew.tsx`:
  - Drag-and-drop upload (AVI/MP4/MOV), file size + format validation, beautiful empty state.
  - On upload success: shows metadata card (filename, size, duration, resolution, FPS, frame count, codec) — real values from `/api/videos/{id}`.
  - "Analysis Configuration" panel (spec §50): sampling FPS (1/2/5/10), max frames (slider 100–1000), detection threshold, tracking distance threshold, min track length, motility displacement threshold, morphology extraction toggle, LLM interpretation toggle, "Reset to defaults".
  - "START ANALYSIS" button → POST `/api/analysis` → navigate to live pipeline view.
- `frontend/src/pages/AnalysisRun.tsx`:
  - 11-stage pipeline with status (Queued/Processing/Completed/Warning) per stage.
  - Real progress via WebSocket (`/api/analysis/{id}/ws`) with polling fallback.
  - Per-stage timing (started/finished).
  - "Open Detection / Tracking / Motility / Morphology / Metrics / Report" links enabled as stages complete.
- `frontend/src/pages/AnalysisDetail.tsx` — shell that loads `/api/analysis/{id}` and provides tabs for sub-pages (Phase 17–21).

### Files to create
```
frontend/src/pages/{AnalysisNew.tsx, AnalysisRun.tsx, AnalysisDetail.tsx}
frontend/src/components/analysis/{UploadDropzone.tsx, MetadataCard.tsx,
                                   ConfigPanel.tsx, PipelineTimeline.tsx,
                                   StageRow.tsx}
frontend/src/hooks/{useAnalysisProgress.ts}
```

### Definition of Done
- [ ] Upload of a real `.avi` from the bundled zip works; metadata card shows real numbers.
- [ ] Config panel resets to documented defaults.
- [ ] "START ANALYSIS" navigates to live pipeline page within 200 ms.
- [ ] WebSocket drives stage transitions in real time.
- [ ] Polling fallback works when WS is closed.
- [ ] All buttons perform real backend calls (no fake buttons, spec §59).

### Deliverables
- Real upload + pipeline visualization.
- Configurable analysis flow.

### Out of Scope
- Detection/Tracking/Motility/Morphology/Metrics sub-pages (Phases 17–21).

### Stop Point
- Full run through Stages 1–7; screenshot pipeline UI mid-run.
- Wait for approval before Phase 17.

---

## Phase 17 — Detection Viewer Page

**Purpose**: Spec §13, §14, §52. Microscopy viewer with detection overlays.

### Scope
- `frontend/src/pages/DetectionPage.tsx`:
  - Microscopy viewer (frame + bboxes + IDs + confidence).
  - Frame slider (1..frames_processed) with Previous/Next/Play/Pause.
  - Overlays toggles: detection on/off, IDs on/off, confidence labels on/off, preprocessed view.
  - Detection engine selector: Demonstration CV / YOLO (YOLO disabled-with-reason if no weights; per spec §59 "Status: No trained weights configured").
  - Detection summary stats (Total Objects, Average Confidence, Objects/Frame, Min/Max confidence) sourced from `/api/analysis/{id}/detections`.
  - Detection table (ID, confidence, bbox) with pagination.
  - Confidence distribution chart (Recharts histogram).

### Files to create
```
frontend/src/pages/DetectionPage.tsx
frontend/src/components/detection/{MicroscopyViewer.tsx, FrameSlider.tsx,
                                     DetectionOverlay.tsx, DetectionStats.tsx,
                                     DetectionTable.tsx, EngineSelector.tsx}
frontend/src/components/charts/ConfidenceHistogram.tsx
```

### Definition of Done
- [ ] Frame navigation works (slider + buttons + keyboard arrows).
- [ ] Detection overlay PNGs render via `/api/analysis/{id}/frames?overlay=detection&frame=N`.
- [ ] Engine selector switches the displayed source_type label.
- [ ] YOLO option is disabled and shows "No trained weights configured" when absent (spec §59).
- [ ] Confidence values labeled "Demonstration confidence" (spec §13).
- [ ] Stats match the backend's `DetectionSummary`.

### Deliverables
- Polished detection visualization.

### Out of Scope
- Tracking viewer (Phase 18).

### Stop Point
- Screenshot with overlays on/off.
- Wait for approval before Phase 18.

---

## Phase 18 — Tracking Viewer Page

**Purpose**: Spec §15, §18. Trajectory visualization.

### Scope
- `frontend/src/pages/TrackingPage.tsx`:
  - Track list table (Track ID, Start Frame, End Frame, Track Length, Mean Speed, Max Speed, Path Length, Displacement, Straightness, Motility Class).
  - Trajectory overlay (SVG) over the current frame showing selected tracks' paths.
  - Per-track click → highlights in viewer + shows track detail.
  - Track length distribution chart (Recharts histogram).
  - Velocity distribution chart with units clearly "pixels/s" or "relative velocity" (spec §17).

### Files to create
```
frontend/src/pages/TrackingPage.tsx
frontend/src/components/tracking/{TrackTable.tsx, TrajectoryOverlay.tsx,
                                   TrackDetail.tsx}
frontend/src/components/charts/{TrackLengthHistogram.tsx, VelocityHistogram.tsx}
```

### Definition of Done
- [ ] Table renders all tracks.
- [ ] Selecting a track highlights its path on the microscopy viewer.
- [ ] Straightness always 0–1.
- [ ] Velocity units are correct (never µm/s).
- [ ] Sortable columns.

### Deliverables
- Track-level inspection experience.

### Out of Scope
- Motility (Phase 19).

### Stop Point
- Screenshot of trajectory overlay.
- Wait for approval before Phase 19.

---

## Phase 19 — Motility Page

**Purpose**: Spec §16, §17, §19.

### Scope
- `frontend/src/pages/MotilityPage.tsx`:
  - Big KPI tiles: Total sperm objects, Total Motile, Motility %, Progressive %, Non-progressive %, Immotile %.
  - Motility distribution donut chart (Recharts).
  - Motility classification thresholds panel (the actual thresholds used, spec §19).
  - Velocity distribution histogram.
  - Per-class breakdown table.
  - Explicit formula display (Motility % = (Motile/Total) × 100).
  - Note that velocity is pixels/s without calibration (spec §17).

### Files to create
```
frontend/src/pages/MotilityPage.tsx
frontend/src/components/motility/{MotilityTiles.tsx, MotilityDonut.tsx,
                                   ThresholdPanel.tsx, FormulaBlock.tsx}
```

### Definition of Done
- [ ] KPIs match backend `MotilityResult` exactly.
- [ ] Progressive + Non-progressive + Immotile ≈ 100% (displayed check).
- [ ] Threshold panel shows the actual values.
- [ ] Velocity labeled pixels/s or "relative velocity".
- [ ] Formula rendered as text/LaTeX-ish block.

### Deliverables
- Motility dashboard.

### Out of Scope
- Morphology (Phase 20).

### Stop Point
- Screenshot with example numbers.
- Wait for approval before Phase 20.

---

## Phase 20 — Morphology Page

**Purpose**: Spec §20–§22.

### Scope
- `frontend/src/pages/MorphologyPage.tsx`:
  - Donut chart of category distribution.
  - Histograms for Area, Aspect Ratio, Circularity, Solidity.
  - Object gallery: paginated grid of cropped candidates with category badge + numeric features.
  - "Image-derived morphology category" label everywhere (spec §21) — never "Clinical morphology diagnosis".
  - Disclaimer block: geometric heuristic ≠ WHO assessment.

### Files to create
```
frontend/src/pages/MorphologyPage.tsx
frontend/src/components/morphology/{CategoryDonut.tsx, FeatureHistogram.tsx,
                                     ObjectGallery.tsx, MorphologyDisclaimer.tsx}
```

### Definition of Done
- [ ] All four histograms render with axis labels and tooltips.
- [ ] Gallery crops load via `/api/analysis/{id}/morphology/gallery`.
- [ ] Categories labeled as image-derived.
- [ ] Disclaimer visible.

### Deliverables
- Morphology dashboard.

### Out of Scope
- Metrics (Phase 21).

### Stop Point
- Screenshot gallery.
- Wait for approval before Phase 21.

---

## Phase 21 — Metrics / Evaluation Page

**Purpose**: Spec §26–§30. Honest metric display with two modes.

### Scope
- `frontend/src/pages/MetricsPage.tsx`:
  - Two-mode banner: "Demonstration Metrics" (current default) vs "Experimental Evaluation" (only if GT provided).
  - Metric tiles (Accuracy, Precision, Recall, F1, Specificity, Sensitivity, IoU, mAP, MAE, RMSE, R²) with formula tooltips (spec §30).
  - Confusion matrix (3×3) for motility classes (spec §28); labeled "Illustrative confusion matrix" in demo mode.
  - Precision-Recall curve placeholder when no GT (spec §29): "Evaluation curve unavailable: ground-truth annotations not supplied."
  - Concentration card: "Not estimated in demonstration mode" unless reference CSV loaded.
  - Viability card: "Not directly estimated from current video modality" with reference if present.

### Files to create
```
frontend/src/pages/MetricsPage.tsx
frontend/src/components/metrics/{MetricTile.tsx, MetricFormulaTooltip.tsx,
                                  ConfusionMatrix.tsx, PRCurve.tsx,
                                  ConcentrationCard.tsx, ViabilityCard.tsx,
                                  ModeBanner.tsx}
```

### Definition of Done
- [ ] All formulas have tooltips with the spec definitions.
- [ ] Confusion matrix labeled "Illustrative" in demo mode.
- [ ] PR curve shows honest placeholder when no GT.
- [ ] Recall@1 has explanatory tooltip.
- [ ] Concentration + Viability cards reflect backend source_type.
- [ ] No fake "97.8% accuracy" anywhere unless GT-backed (spec §60).

### Deliverables
- Honest metrics page.

### Out of Scope
- Reports (Phase 22).

### Stop Point
- Screenshot of demo mode.
- Wait for approval before Phase 22.

---

## Phase 22 — Reports Page & Analysis History

**Purpose**: Spec §31–§38. Generate, view, export, and revisit analyses.

### Scope
- `frontend/src/pages/ReportsList.tsx`:
  - Table of past analyses (DEMO-001, video filename, status, created date).
  - Actions: View, Duplicate, Export, Delete (spec §38).
- `frontend/src/pages/ReportDetail.tsx`:
  - All 14 sections rendered with the medical-research layout (spec §31).
  - Inline charts (motility donut, morphology donut, detections/frame timeline).
  - "Generate PDF" / "Download JSON" / "Download CSV" buttons (spec §37).
  - "AI-Assisted Interpretation" panel with "Generate Interpretation" button → calls `/api/reports/{id}/interpret`; graceful disabled state when no API key.
  - Embedded sample images (detection overlay, tracking overlay, morphology crops).
  - "Limitations", "Research Disclaimer", "Dataset Attribution" sections always rendered.
- `frontend/src/components/reports/{SampleInfoCard.tsx, MetricSection.tsx,
                                     ChartSection.tsx, LLMPanel.tsx,
                                     ExportButtons.tsx, DisclaimerBlock.tsx,
                                     AttributionBlock.tsx}`

### Files to create
```
frontend/src/pages/{ReportsList.tsx, ReportDetail.tsx}
frontend/src/components/reports/...
```

### Definition of Done
- [ ] Report renders all 14 sections with real data.
- [ ] PDF download works (calls `/api/reports/{id}/pdf`).
- [ ] JSON + CSV downloads work.
- [ ] Duplicate creates a new analysis with same video + config; Delete removes from history.
- [ ] "AI-Assisted Interpretation" button disabled with explanatory text when no key; shows generated text + disclaimer when run.
- [ ] Prototype badge + validation status discoverable on the report page (spec §61).

### Deliverables
- End-to-end reporting UI.

### Out of Scope
- Dataset explorer UI (Phase 23).

### Stop Point
- Full report screenshot + downloaded PDF inspection.
- Wait for approval before Phase 23.

---

## Phase 23 — Dataset Explorer Page

**Purpose**: Spec §45, §46.

### Scope
- `frontend/src/pages/DatasetPage.tsx`:
  - VISEM info card (spec §45 facts) with attribution block and link to dataset paper.
  - Table selector (the 5 CSVs from spec §46).
  - Searchable, paginated table with column filtering.
  - Participant lookup form (PID → non-PII summary).
  - Video mapping lookup (filename → participant + semen analysis reference).
  - Explicit "Dataset usage restricted to research and educational purposes" banner.

### Files to create
```
frontend/src/pages/DatasetPage.tsx
frontend/src/components/dataset/{VisemInfoCard.tsx, TableExplorer.tsx,
                                  ParticipantLookup.tsx, VideoMappingLookup.tsx,
                                  AttributionBanner.tsx}
```

### Definition of Done
- [ ] VISEM facts match spec §45.
- [ ] Tables load from `/api/dataset/tables/{name}` with pagination.
- [ ] Search/filter work.
- [ ] Participant/video lookup returns non-PII only.
- [ ] Attribution banner present.

### Deliverables
- Dataset explorer UI.

### Out of Scope
- Settings (Phase 24).

### Stop Point
- Screenshot with synthetic CSVs.
- Wait for approval before Phase 24.

---

## Phase 24 — Settings, About, Limitations Pages

**Purpose**: Spec §47, §48, §50, §55.

### Scope
- `frontend/src/pages/SettingsPage.tsx`:
  - Global defaults for analysis config (sampling FPS, max frames, thresholds).
  - LLM configuration: API key status (NEVER display the key; show "configured" / "not configured").
  - Reset to defaults button.
  - Theme toggle (dark/light/system).
- `frontend/src/pages/AboutPage.tsx`:
  - Project title + description (spec §47).
  - Technology stack list.
  - Research pipeline diagram (inline SVG).
- `frontend/src/pages/LimitationsPage.tsx`:
  - Spec §48 verbatim limitations.
  - "Not clinically validated" badge.
  - Future work bullets (spec §63).

### Files to create
```
frontend/src/pages/{SettingsPage.tsx, AboutPage.tsx, LimitationsPage.tsx}
```

### Definition of Done
- [ ] Settings persist to backend (`/api/config` endpoint added if needed).
- [ ] API key is never sent to the frontend in plain text — only a boolean `llm_configured`.
- [ ] About + Limitations pages render spec content exactly.
- [ ] Theme toggle works.

### Deliverables
- Admin/lifecycle pages.

### Out of Scope
- Testing (Phase 25).

### Stop Point
- Screenshot all three pages.
- Wait for approval before Phase 25.

---

## Phase 25 — Backend Testing Suite

**Purpose**: Spec §57. Tests for formulas and edge cases.

### Scope
- `tests/test_schemas.py` — round-trip + required fields.
- `tests/test_video.py` — metadata extraction; corrupted file handling.
- `tests/test_preprocessing.py` — each op produces expected pixel statistics.
- `tests/test_detection.py` — empty, single component, NMS dedup, area filter.
- `tests/test_tracking.py` — single-frame, multi-frame, gap handling.
- `tests/test_trajectory_metrics.py` — straightness clamping, NaN safety.
- `tests/test_motility.py` — all formulas + invariant.
- `tests/test_morphology.py` — synthetic shapes; category rules.
- `tests/test_metrics.py` — accuracy/precision/recall/F1/specificity/sensitivity/IoU/MAE/RMSE/R²; division-by-zero.
- `tests/test_aggregation.py` — count summary.
- `tests/test_demo_engine.py` — determinism, per-video variation, source tagging.
- `tests/test_dataset.py` — missing folder, malformed CSV, allowlist.
- `tests/test_pipeline.py` — full orchestrator with stubbed services.
- `tests/test_reporting.py` — all 14 sections present; sample info synthetic.
- `tests/test_export.py` — JSON round-trip; CSV columns; PDF bytes non-empty.
- `tests/test_llm.py` — prompt shape; missing key behavior; failure fallback.
- `tests/test_api.py` — end-to-end upload → analysis → report flow.

### Files to create
```
tests/test_*.py (as listed)
tests/fixtures/{sample_video.avi, sample_frames/*.jpg, visem/*.csv}
tests/conftest.py   # shared fixtures, app test client
```

### Definition of Done
- [ ] `pytest` exits 0.
- [ ] Coverage ≥ 80% on `backend/app/services/`.
- [ ] Every spec §57 formula has a named test.
- [ ] Edge cases from spec §57 explicitly covered.

### Deliverables
- Pass test suite.

### Out of Scope
- Frontend testing (handled in Phase 26).

### Stop Point
- Green pytest output.
- Wait for approval before Phase 26.

---

## Phase 26 — Frontend Quality & Error Handling

**Purpose**: Spec §41, §53, §54. Polish and resilience.

### Scope
- Add React error boundaries per route.
- Add loading + empty + error states for every data fetch.
- Lazy-load heavy pages (Detection, Tracking, Morphology, Metrics, Reports).
- Memoize chart components (Recharts).
- Implement WebSocket reconnect with exponential backoff.
- Add skeleton loaders for pipeline stages.
- Add keyboard shortcuts in the microscopy viewer (←/→, Space).
- Responsive pass: layout works at 1280×800 and 1920×1080; tablet OK.
- Add accessibility passes: focus rings, ARIA labels for chart tooltips.

### Files to create / modify
```
frontend/src/components/{ErrorBoundary.tsx, Skeleton.tsx, EmptyState.tsx}
frontend/src/pages/*                   # add loading/error states
frontend/src/hooks/{useWebSocket.ts}   # reconnect logic
frontend/src/hooks/useKeyboardNav.ts
```

### Definition of Done
- [ ] Every page has loading + error + empty states.
- [ ] Lazy routes split chunks < 500 KB gzipped.
- [ ] WebSocket reconnects after server restart.
- [ ] Microscopy viewer responds to keyboard.
- [ ] Lighthouse a11y ≥ 90 on Dashboard, Analysis, Report pages.

### Deliverables
- Polished, resilient frontend.

### Out of Scope
- README/attribution polish (Phase 27).

### Stop Point
- Lighthouse scores recorded.
- Wait for approval before Phase 27.

---

## Phase 27 — Documentation, README, Final QA

**Purpose**: Spec §55, §62, §63. Final polish.

### Scope
- Replace skeleton README with full README (spec §63 sections exactly).
- Write `.env.example` documenting `GROQ_API_KEY` and any other env vars.
- Write `docs/ARCHITECTURE.md` with module diagram.
- Write `docs/LIMITATIONS.md` quoting spec §48.
- Write `docs/DATASET.md` with VISEM attribution and link to dataset paper.
- Final QA pass against spec §62 checklist:
  - [ ] Frontend starts
  - [ ] Backend starts
  - [ ] Video upload works
  - [ ] Video metadata works
  - [ ] Frame extraction works
  - [ ] Preprocessing works
  - [ ] Detection visualization works
  - [ ] Tracking visualization works
  - [ ] Motility calculations work
  - [ ] Morphology calculations work
  - [ ] Statistical calculations work
  - [ ] Metric formulas are implemented
  - [ ] Ground-truth absence is handled correctly
  - [ ] Report generation works
  - [ ] Groq integration works when API key exists
  - [ ] Groq failure is handled
  - [ ] PDF export works
  - [ ] JSON export works
  - [ ] CSV export works
  - [ ] Large videos do not crash
  - [ ] Empty detections do not crash
  - [ ] No API key is exposed
  - [ ] No fabricated validation claims
  - [ ] Prototype status is visible
  - [ ] Dataset attribution is present
  - [ ] README exists
  - [ ] Installation instructions exist
  - [ ] `.env.example` exists
  - [ ] Tests exist
  - [ ] Demo mode is deterministic
  - [ ] UI is polished

### Files to create
```
README.md                                  # full
docs/ARCHITECTURE.md
docs/LIMITATIONS.md
docs/DATASET.md
.env.example                               # already created in Phase 0; fleshed out
```

### Definition of Done
- [ ] Every checkbox in spec §62 verified and documented.
- [ ] README reproduces the spec §63 sections verbatim.
- [ ] `.env.example` documents every env var.
- [ ] Attribution string present in README + About + Reports + Dataset.
- [ ] No API key in any committed file.

### Deliverables
- Ship-ready documentation.
- Verification report against spec §62.

### Out of Scope
- New features.

### Stop Point
- Final verification report.

---

## Cross-Phase Conventions

- **Source tagging**: every measurement value emitted to the API carries `source_type` ∈ {REAL, DEMO, REFERENCE} (spec §44).
- **Determinism**: the demo engine is the only source of variability; same input → same output (spec §43).
- **No fake validation**: anything that would normally be a "validated metric" must either be computed from real GT or labeled "Illustrative / Simulated / Not experimentally validated" (spec §60).
- **Prototype status**: visible but elegant — never alarmist, never hidden (spec §61).
- **Error handling**: every spec §41 failure mode produces a typed error with a useful UI message (spec §41).
- **Streaming**: video processing never loads the full video into RAM (spec §42).
- **Security**: `GROQ_API_KEY` only in `.env`; frontend only ever sees a boolean (spec §55).

---

## Phase Dependency Graph

```
Phase 0 (Bootstrap)
   ↓
Phase 1 (Schemas) ──┬── Phase 2 (API) ──┬── Phase 3 (Video)
                    │                   ├── Phase 9 (Demo)
                    │                   └── Phase 10 (Pipeline)
                    │
                    └── Phase 4 (Detection) → Phase 5 (Tracking) → Phase 6 (Motility) → Phase 8 (Metrics)
                                                              ↘
                                                            Phase 7 (Morphology) ──→ Phase 8

Phase 8 + Phase 11 (Report) + Phase 12 (Groq)
Phase 13 (Dataset)  [independent]
Phase 14 (Frontend) → Phases 15–24 (frontend pages)
Phase 25 (Tests) → Phase 26 (Frontend QA) → Phase 27 (Docs)
```

Each phase has explicit stop points so you can delegate one phase at a time to a separate agent.
