# Trinetra frontend audit and refactor plan

> Historical note: written before the 2026-10-28 layout refactor, so paths such as `backend/app/`, `app_pages/`, `ui/` and `frontend/` refer to the old tree. The current layout is in `README.md` and `docs/refactor-plan.md`.

Audit date: 2026-10-21. Branch: `feat/premium-frontend`, taken from `docs/project-report`.

## 1. What the frontend is today

| Item | Finding |
|---|---|
| Framework | **Streamlit 1.64** (Python). There is no `package.json`, Node build, bundler or TypeScript. |
| Entry point | `streamlit_app.py`: one 374-line script that holds the header, hero, sidebar settings, input, run, results (7 tabs) and session history. |
| Routing | None. The app is a single page. The "Analyse a video" link is an `#analysis` anchor. |
| Styling | `streamlit_theme.css` (137 lines) is injected with `st.markdown(<style>)`, plus `[theme]` in `.streamlit/config.toml`. The fonts are Inter, Space Grotesk and JetBrains Mono, loaded with `@import`. |
| Run feedback | `streamlit_loader.html` is a video loader mounted once with `st.html(unsafe_allow_javascript=True)`. It polls a hidden `#tn-feed` element that `on_progress` rewrites, and serves `static/trinetra_loader.mp4` through `enableStaticServing`. |
| State | `st.session_state`: `upload_key`/`upload_path` (the saved upload), `output` (the last `AnalysisOutput`) and `history` (summary rows only, without exports). |
| Backend integration | **In-process.** The UI calls `app.services.pipeline.run_analysis()` directly with an `AnalysisConfig`. It does not call the FastAPI routes. |
| Other frontends | `frontend/index.html` + `app.js` is a legacy static demo with **simulated** detections; the README calls it "superseded, kept for reference". `frontend/advanced_frontend/` is the scroll-story marketing site that the app links to as "How it works". Both stay out of scope. |
| Tests | 74 pytest tests pass (baseline run on 2026-10-21). `tests/test_streamlit_app.py` runs the whole app headless with `streamlit.testing.AppTest`. |
| Lint | `ruff check backend tests streamlit_app.py scripts --select F,E9` passes. No type checker or production build is configured: Streamlit apps are not built. |

### Workflow traced end to end

1. **Input.** A radio button chooses between the bundled `samples/visem_tracking_11_first30s.mp4` (with ground truth `visem_tracking_11_gt.json`, scored on frames 0–1399) and an upload (`avi`/`mp4`/`mov`, 200 MB, `server.maxUploadSize = 200`). Uploads are written to `%TEMP%/trinetra_uploads/<hash>.<ext>`.
2. **Validation.** `probe_video()` raises `VideoValidationError(code, message)`. The metadata appears as six `st.metric` tiles.
3. **Configuration** lives in the sidebar. The settings are: sampling rate (5/10/15/25 fps, default 10); max frames (50–600 in steps of 10, default 300); start time (≥ 0 s, default 0); detector engine (Classical CV, or YOLO when weights exist); top-hat threshold (20–150, default 75); kernel (7–15 px, default 11); link distance (5–60 px/frame, default 25); minimum track length (3–30, default 5); immotile VSL < 4 px/s and VCL < 12 px/s; progressive VSL ≥ 20 px/s and straightness ≥ 0.5; morphology on/off; LLM on/off. The configured Groq model name is shown, but never the key.
4. **Run.** `run_analysis(video, name, cfg, ground_truth, interpreter, on_progress)` runs 11 stages, reports each stage's status as `StageRecord`, and returns an `AnalysisOutput(result, figures, detections, report_json, report_csv, report_pdf)`.
5. **Results.** Six KPI tiles and seven tabs, rendered from `output.result` and the PNG figures that the pipeline draws.
6. **Export.** Downloads for the PDF, JSON and CSV reports (generated inside the pipeline), plus a detections CSV.

### Result schema the UI relies on (`output.result`)

`analysis_id`, `created_at` (ISO UTC), `status` (`completed` | `warning` | `failed`), `config`, `video` (`filename, width, height, fps, fps_assumed, duration_s, frame_count, codec, size_bytes`), `stages[]` (`name, title, status, message, duration_s`), `frames` (`sampled, sampling_fps, start_s, window_s, source_indices`), `detection` (`method, total, per_frame, mean/min/max_per_frame, score_mean, params`), `tracking` (`total_tracks, valid_tracks, min_track_length, mean_track_length`), `motility` (counts, percentages, mean VCL/VSL/straightness, `config`), `tracks[]`, `morphology` (`null` when disabled), `aggregation`, `evaluation` (`mode`, `detection` = `null` without ground truth, `motility_comparison`), `interpretation` (`source` = `groq` | `fallback` | `disabled`, `text`, `model`, `reason`), `report` (14 sections), and `error` (only when the run failed).

**Empty-data semantics (important):** when no track is long enough, `summarize_motility` returns **0.0** for every percentage and mean, and `summarize_morphology` does the same for its means. Those zeros mean "nothing to measure", not "measured zero", so the UI must show them as unavailable.

## 2. Problems found

**Information architecture**
- Everything is on one scrolling page, and the results are pushed below the fold by the hero and input.
- The 52 px hero (`clamp(34px, 4vw, 52px)`) plus three badge pills crowds out the actual task.
- A fixed-width settings sidebar holds every advanced threshold. On mobile it becomes a hidden drawer, and settings are disconnected from the input they apply to.
- The input is a plain two-option radio with long labels. The sample's metadata is six large metric tiles of the same weight as the results.
- There is no Reports surface. Session history is a summary table hidden in the last results tab, with no way to re-export an earlier run.
- "API docs" (FastAPI on `:8000`, usually not running) is in the primary navigation.

**Visual**
- `--tn-dim #7d8896` on white is about 3.6:1, below WCAG AA for body text, and it's used for captions and metric labels.
- Teal `#0d9488` is used for text (3.7:1), which also fails AA.
- The primary button is navy while the accent is teal, so the primary-action colour is inconsistent.
- There are three font families, pill-shaped tabs with inverted fill, shadows on every card, image, table and expander, and nested borders (cards inside expanders inside the sidebar).
- The `.tn-section` headers repeat a border-top plus a 28 px heading on every step.

**State and behaviour**
- Pressing "Run" while a run is in progress, or changing any sidebar widget, starts a rerun that interrupts the pipeline. Nothing prevents duplicate submissions.
- Switching from upload back to the sample keeps `upload_path` in session state, but that is harmless because each rerun derives `video_path` from the radio. However, there is no way to remove an upload or see that it was saved.
- A start time beyond the video's end only warns, and the run then fails at frame extraction.
- `history` keeps only summary rows, so earlier analyses can't be reopened or exported.
- Empty motility is shown as `0.0%` (see the semantics above).

**Loader (added earlier in this session)**
- The percentage blends finished stages with a time-based estimate for the running stage. That is an estimate presented as progress, so it conflicts with "no fake progress".
- It uses a blurred glass caption (glassmorphism) and a looping sheen animation.
- It has no live region announcing step changes and no `progressbar` semantics.

## 3. Target architecture

Three real pages, routed with Streamlit's native multipage router (`st.navigation(position="hidden")` plus a custom header of `st.page_link`s). This gives client-side navigation, real URLs and browser back/forward, with no new dependency.

| Route | File | Purpose |
|---|---|---|
| `/` | `app_pages/workspace.py` | Input selection, configuration, analysis run |
| `/results?analysis=<id>` | `app_pages/results.py` | One analysis, rendered from its real `result` dict |
| `/reports` | `app_pages/reports.py` | This session's analyses, report preview and exports |

Supporting modules (`ui/` package):

- `ui/theme.css`: design tokens (colour, type, spacing 4/8/12/16/24/32/48, radii, shadow, focus) and the component styling. It replaces `streamlit_theme.css`.
- `ui/state.py`: the single source of truth for input selection, configuration defaults and changes, run gating, and the analysis history store. Pure functions, unit-tested.
- `ui/present.py`: formatting, "unavailable" handling, metric definitions and export filenames. Pure and unit-tested.
- `ui/components.py`: the application shell (header, navigation, mobile menu), page header, workflow stepper, status badge, metric grid, and empty, error and notice states.
- `ui/loader.html`: the run loader, now with honest step-based progress, a live region and no glass or sheen effects.

Widget values survive page switches through `persist_state="session"`. The upload is saved to disk once and described in session state, so it survives navigation even though `st.file_uploader` cannot persist. A run is started through an `on_click` callback that sets a one-shot flag. The script consumes that flag at the top of the run, so every input and the button render as disabled for the whole run. An interrupted run cannot leave a stuck flag.

### History and Reports: backend dependency

The Streamlit app does not write to the FastAPI SQLite store, so the only truthful history is **this browser session's**. The Reports page lists those analyses (newest first, capped at 10 to bound memory, because each holds its figures and PDF in RAM) and says so on the page. Durable, cross-session history would need the Streamlit run to persist through `app.services.persistence` (or through `POST /api/videos` + `POST /api/analysis`). That changes data retention for uploaded videos, so it is listed under decisions needing approval, not implemented silently.

Reports are produced by the pipeline's own `report_generation` stage, so an export is an immediate download of bytes that already exist. There is no separate generation step to show progress for. A failed run has no report, and the Reports page says which stage failed.

## 4. Risks

| Risk | Mitigation |
|---|---|
| Multipage widget state is lost when switching pages | `persist_state="session"` on every settings widget; a test covers navigating away and back. |
| A rerun during a run interrupts the pipeline | All inputs are disabled while running; the run starts through a one-shot callback flag. |
| `AppTest` cannot drive `st.file_uploader` | Upload validation lives in pure functions with unit tests; the end-to-end run uses the bundled sample. |
| `scripts/report/capture_ui.py` clicks a button labelled "Run analysis" for the report screenshots | Update its selector to "Analyse video" and its crops note; the figures in the report are not regenerated. |
| Uploaded AVI can't play in the browser | The video preview falls back to the decoded-frame viewer and explains why. |
| Temporary upload files disappear (OS temp cleanup) | The Results frame viewer handles a missing source file with an explicit message. |

## 5. Implementation sequence

1. Audit (this document) and baseline tests/lint.
2. Tokens, theme, shell, shared components, `ui/state.py`, `ui/present.py`.
3. Workspace page and its input/config/run workflow; loader made honest and accessible.
4. Results page built on the real result schema, with unavailable states, frame viewer, tabs and limitations.
5. Reports page from session history, report preview dialog and exports.
6. Responsive and accessibility pass (1440 / 1024 / 768 / 390 / 320 px, keyboard, focus, contrast, live regions).
7. Remove `streamlit_theme.css`, `streamlit_loader.html` and the old single-page script; update tests, README and `capture_ui.py`; run pytest, ruff and a browser check.

The outcome of each step is recorded in `FRONTEND_IMPLEMENTATION.md`.
