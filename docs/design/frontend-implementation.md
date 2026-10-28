# Trinetra frontend refactor: implementation summary

> Historical note: written before the 2026-10-28 layout refactor, so paths such as `backend/app/`, `app_pages/`, `ui/` and `frontend/` refer to the old tree. The current layout is in `README.md` and `docs/refactor-plan.md`.

Companion to `FRONTEND_AUDIT.md`. Branch `feat/premium-frontend`, 2026-10-21.

## What changed

The single 374-line Streamlit script became a three-page application with a shared shell and a small design system. The pipeline, its configuration semantics, the result schema, the report contents and the export formats are unchanged. Backend code was not modified.

| Route | File | Contents |
|---|---|---|
| `/` | `app_pages/workspace.py` | Compact page header and workflow stepper (Input → Configure → Analyse → Results). Input chosen with two selection cards (bundled sample or upload). The upload has a drop zone, validation, file summary, Replace and Remove. Settings show as a summary of chips, with changed values marked and a reset; all of them sit in one grouped **Advanced settings** disclosure. One primary **Analyse video** action, plus the run loader and a post-run panel with **View results**. |
| `/results?analysis=<id>` | `app_pages/results.py` | Header with status badge, analysis id, timestamp and sampled window; **New analysis** and **Export report** actions. A notice for steps that warned or were skipped. Seven summary metrics. Tabs: Overview (source video, detection overlay, frame viewer, detections over time, what is not measured), Tracking and motility, Morphology, Evaluation, Interpretation, Technical details. Limitations and disclaimer at the end. |
| `/reports` | `app_pages/reports.py` | This session's analyses, newest first: status, id, date and available outputs. Actions per row: **Open results**, **Preview** (dialog with all 14 sections), **Export** (PDF, JSON, CSV). Explicit empty state. |

### Architecture

- `streamlit_app.py` handles secrets, routing (`st.navigation(position="hidden")`), the theme and the header, then runs the page. Navigation uses `st.page_link`: client-side, with real URLs and working browser back and forward.
- `ui/theme.css` holds the tokens (colour, type scale, spacing 4–48 px, radii, shadow, focus) and every component style. `.streamlit/config.toml [theme]` mirrors the tokens for native widgets.
- `ui/components.py` provides the app header (inline links on wide screens, a **Menu** popover at 720 px and below), page and section headers, stepper, status badge, callout, empty/error state, button-styled page links, metric grid, metadata list and summary chips. All dynamic text is HTML-escaped.
- `ui/state.py` is the single source of truth: setting definitions and defaults, change detection, `AnalysisConfig` building, upload validation and storage, input resolution, the history store (newest first, capped at 10) and one-shot run gating.
- `ui/present.py` turns results into display values. Unmeasurable values become **Unavailable / Not measured** with a reason, never `0`. It also builds status labels, export filenames and interpretation-source text.
- `ui/loader.html` is the run loader, moved from `streamlit_loader.html`. Progress is now the count of finished pipeline steps (no time-based estimate), with `role="progressbar"`, a polite live region, no glass or sheen effects, and a fallback when the film can't load.

### Behaviour worth knowing

- **Run safety.** **Analyse video** sets a one-shot flag through `on_click`. While the run is going, every input, setting and header link is rendered disabled, because a rerun or a page switch would stop the pipeline. When the loader's film has caught up, it presses a hidden **Continue** button so the page re-runs and the controls come back. Without JavaScript that button is simply visible.
- **State across pages.** Settings use `persist_state="session"`. The upload is saved once (content-addressed in the OS temp folder) and described in session state, so both survive navigation. Only the selected source is ever analysed; a failed or missing upload can't be submitted.
- **Validation.** Format and size are checked before saving. Decodability is checked by `probe_video`. A start time beyond the video's end now blocks the run with an explanation; previously it failed at frame extraction.
- **Frame viewer.** It decodes the actual sampled source frames with OpenCV and redraws the run's own detections on them. AVI files have no browser preview, and the page says so. A source file removed from temp storage is reported rather than failing.

## Files

**Created:** `app_pages/workspace.py`, `app_pages/results.py`, `app_pages/reports.py`, `ui/__init__.py`, `ui/theme.css`, `ui/components.py`, `ui/state.py`, `ui/present.py`, `ui/loader.html`, `tests/test_ui_logic.py`, `FRONTEND_AUDIT.md`, this file.
**Rewritten:** `streamlit_app.py` (entry and routing only), `tests/test_streamlit_app.py` (1 → 7 multipage end-to-end tests).
**Changed:** `.streamlit/config.toml` (full theme tokens, minimal toolbar), `Makefile` (lint covers `ui/` and `app_pages/`), `README.md` (layout and test count), `scripts/report/capture_ui.py` (element-based screenshots of the new layout instead of fixed pixel crops).
**Removed:** `streamlit_theme.css` and `streamlit_loader.html` (both untracked, unreferenced, and replaced by `ui/theme.css` and `ui/loader.html`).
**Untouched:** `backend/`, the FastAPI API, `frontend/` (legacy demo and story site), and the report and its assets.

## Verification (all run on 2026-10-21)

| Check | Command | Result |
|---|---|---|
| Baseline before changes | `pytest` | 74 passed |
| Test suite | `pytest -o addopts=""` | **100 passed** (73 unchanged + 20 UI-logic unit + 7 multipage end-to-end) |
| Project lint | `ruff check backend tests streamlit_app.py ui app_pages scripts --select F,E9` | All checks passed |
| Stricter lint, new code | `ruff check ui app_pages streamlit_app.py tests/test_ui_logic.py tests/test_streamlit_app.py --select E,W,F,I,B --line-length 130` | All checks passed |
| Type check / production build | — | Not configured: the project has no type checker, and Streamlit apps have no build step |
| Browser, desktop (Chrome, 1226 px viewport) | manual + scripted | Sample run end to end, uploaded MP4 run (F1 shown as "Not measured"), corrupt-file error, settings kept across page switch and browser back, reset, preview dialog (Escape closes, focus moves in), stale `?analysis=` link, post-run control re-enable, visible focus ring, no console errors in a full run |
| Responsive (same-origin iframes) | scripted | 1024, 768, 390, 320 px: no horizontal page scroll on Workspace and Results; menu replaces links at ≤ 720 px; metrics two per row on phones |
| Contrast | computed in browser | Small text 5.3:1 to 7.2:1 after removing Streamlit's 0.6 caption opacity |
| Report screenshot tool | `python scripts/report/capture_ui.py http://localhost:8517 <scratch dir>` | Both screenshots produced; the report's own assets were not overwritten |

Export downloads were not clicked in the browser (that would save files on the machine). The end-to-end test asserts that the three report download buttons and the detections CSV are rendered and that the PDF bytes start with `%PDF`; `export_filename` is unit-tested.

## Known limitations

- **History is per browser session** (latest 10, in memory). Reloading the tab clears it, and the Results and Reports pages say so. This is the honest limit of the current in-process architecture.
- **Accessibility gaps tied to Streamlit:** the active nav link is shown visually but Streamlit doesn't expose `aria-current` on `st.page_link`; disabled page links are blocked and dimmed but carry no `aria-disabled`; the header announces "Navigation is paused" to screen readers instead.
- **Development reloads:** Streamlit re-executes page files but keeps imported `ui/` modules, so after editing `ui/*.py`, restart the server.
- The loader film is AI-generated and carries the generator's corner mark. Its stage timings are hard-coded in `ui/loader.html` and must be updated if the clip changes.

## Decisions that need your approval

1. **Durable report history.** Persisting each Streamlit run would make Reports survive reloads and share history with the FastAPI app. It could use `app.services.persistence` (the same SQLite store), or `POST /api/videos` plus `POST /api/analysis`. It means keeping uploaded videos and results on disk, which changes data retention, so it isn't implemented.
2. **Loader styling.** The film, step toasts and the shallow 3D progress tube stay because you asked for them earlier. Under the new "no unnecessary animation" direction they could be reduced to the step list and bar.
3. **Legacy `frontend/` demo** (simulated detections) is still in the repository and the Makefile. Removing it is a separate clean-up.
