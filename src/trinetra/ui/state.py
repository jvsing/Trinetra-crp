"""Shared UI state: input selection, analysis settings, run gating and the saved analysis history.

Every value more than one page needs lives here, so each exists exactly once. Functions that take plain
values are pure and unit-tested in tests/test_ui_logic.py; the few that touch ``st.session_state`` are
thin wrappers around them.
"""

from __future__ import annotations

import hashlib
import math
import pickle
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import streamlit as st
from trinetra.pipeline.detection import DetectorParams
from trinetra.pipeline.morphology import MorphologyConfig
from trinetra.pipeline.motility import MotilityConfig
from trinetra.pipeline.runner import AnalysisConfig, AnalysisOutput
from trinetra.config import ROOT_DIR

ROOT = ROOT_DIR

SAMPLE_VIDEO = ROOT / "samples" / "visem_tracking_11_first30s.mp4"
SAMPLE_GT = ROOT / "samples" / "visem_tracking_11_gt.json"
SAMPLE_TITLE = "VISEM-Tracking video 11"
GT_VERIFIED_FRAMES = 1400  # MP4 ↔ annotation frame alignment verified for source frames 0–1399


@dataclass(frozen=True)
class Sample:
    """A bundled test video with expert boxes. ``seen_in_training`` is said plainly in the UI: accuracy measured on a
    video the shipped model was trained on is optimistic."""

    key: str
    title: str
    video: Path
    gt: Path
    gt_max_frame: int | None  # source frames at or beyond this are not scored (None: all annotated frames)
    annotation: str
    seen_in_training: bool
    note: str


# The improvement study's test split (videos 11, 60, 82; scripts/make_test_samples.py bundles 60 and 82).
SAMPLES: dict[str, Sample] = {s.key: s for s in [
    Sample("11", SAMPLE_TITLE, SAMPLE_VIDEO, SAMPLE_GT, GT_VERIFIED_FRAMES,
           f"expert boxes on every frame 0–{GT_VERIFIED_FRAMES - 1:,}", False,
           "Held out: the shipped model was never trained on this video. Its confidence threshold was tuned on frames "
           "0–695, so the rest of the clip is fully unseen."),
    Sample("60", "VISEM-Tracking video 60", ROOT / "samples" / "visem_tracking_60.mp4",
           ROOT / "samples" / "visem_tracking_60_gt.json", None, "expert boxes on every 5th frame", True,
           "A test video of the improvement study, but the shipped model (v7) was trained on it, so accuracy measured "
           "here is optimistic."),
    Sample("82", "VISEM-Tracking video 82", ROOT / "samples" / "visem_tracking_82.mp4",
           ROOT / "samples" / "visem_tracking_82_gt.json", None, "expert boxes on every 5th frame", True,
           "A test video of the improvement study, but the shipped model (v7) was trained on it, so accuracy measured "
           "here is optimistic."),
]}
DEFAULT_SAMPLE = "11"

MAX_UPLOAD_MB = 200  # matches server.maxUploadSize in .streamlit/config.toml
ALLOWED_EXTENSIONS = ("avi", "mp4", "mov")
UPLOAD_DIR = Path(tempfile.gettempdir()) / "trinetra_uploads"
HISTORY_DIR = ROOT / "data" / "history"  # every finished analysis is saved here and listed until deleted
HISTORY_LIMIT = 50  # the newest this many are listed (and kept loaded); older files stay on disk

SOURCE_SAMPLE, SOURCE_UPLOAD = "sample", "upload"
ENGINE_CLASSICAL, ENGINE_YOLO = "classical_cv", "yolo"

SAMPLING_OPTIONS = [5, 10, 15, 25]
TOPHAT_OPTIONS = [7, 9, 11, 13, 15]


# ------------------------------------------------------------------ settings

@dataclass(frozen=True)
class Setting:
    key: str  # session-state / widget key
    label: str
    default: object
    unit: str = ""


_DET, _MOT = DetectorParams(), MotilityConfig()

SETTINGS: dict[str, Setting] = {s.key: s for s in [
    Setting("cfg_sampling_fps", "Sampling rate", 10, "frames/s"),
    Setting("cfg_max_frames", "Maximum frames analysed", 300, "frames"),
    Setting("cfg_start_s", "Start time", 0.0, "s"),
    Setting("cfg_engine", "Detector", ENGINE_YOLO),
    Setting("cfg_threshold", "Top-hat threshold", _DET.threshold),
    Setting("cfg_tophat", "Top-hat kernel", _DET.tophat_kernel, "px"),
    Setting("cfg_max_dist", "Maximum link distance", 25, "px/frame"),
    Setting("cfg_min_len", "Minimum track length", _MOT.min_track_length, "frames"),
    Setting("cfg_imm_vsl", "Immotile: VSL below", _MOT.immotile_max_vsl, "px/s"),
    Setting("cfg_imm_vcl", "Immotile: VCL below", _MOT.immotile_max_vcl, "px/s"),
    Setting("cfg_prog_vsl", "Progressive: VSL from", _MOT.progressive_min_vsl, "px/s"),
    Setting("cfg_prog_str", "Progressive: straightness from", _MOT.progressive_min_straightness),
    Setting("cfg_morphology", "Morphology analysis", True),
    Setting("cfg_llm", "AI interpretation", True),
]}


def settings_values(source: Mapping) -> dict:
    """Current value of every setting, falling back to its default."""
    return {k: source.get(k, s.default) for k, s in SETTINGS.items()}


def _same(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return math.isclose(float(a), float(b), rel_tol=0, abs_tol=1e-9)
    return a == b


def changed_settings(values: Mapping) -> list[Setting]:
    """Settings whose value differs from the default, in display order."""
    return [s for k, s in SETTINGS.items() if not _same(values.get(k, s.default), s.default)]


def build_config(values: Mapping, yolo_available: bool) -> AnalysisConfig:
    """Translate UI settings into the pipeline's AnalysisConfig. The trained model falls back to the classical baseline when unavailable."""
    v = settings_values(values)
    return AnalysisConfig(
        sampling_fps=float(v["cfg_sampling_fps"]),
        max_frames=int(v["cfg_max_frames"]),
        start_s=float(v["cfg_start_s"]),
        detector=ENGINE_YOLO if v["cfg_engine"] == ENGINE_YOLO and yolo_available else ENGINE_CLASSICAL,
        detector_params=DetectorParams(threshold=int(v["cfg_threshold"]), tophat_kernel=int(v["cfg_tophat"])),
        tracking_max_distance=float(v["cfg_max_dist"]),
        motility=MotilityConfig(
            min_track_length=int(v["cfg_min_len"]),
            immotile_max_vsl=float(v["cfg_imm_vsl"]),
            immotile_max_vcl=float(v["cfg_imm_vcl"]),
            progressive_min_vsl=float(v["cfg_prog_vsl"]),
            progressive_min_straightness=float(v["cfg_prog_str"]),
        ),
        morphology=MorphologyConfig(),
        enable_morphology=bool(v["cfg_morphology"]),
        enable_llm=bool(v["cfg_llm"]),
    )


def reset_settings() -> None:
    """Widget callback: restore every setting to its default."""
    for k, s in SETTINGS.items():
        st.session_state[k] = s.default


# ------------------------------------------------------------------ input selection

@dataclass(frozen=True)
class InputSelection:
    source: str  # SOURCE_SAMPLE | SOURCE_UPLOAD
    path: Path
    name: str
    has_ground_truth: bool
    sample: str | None = None  # key into SAMPLES for a bundled test video

    @property
    def key(self) -> str:
        """Identifies this exact input, so results can be matched to what is selected now."""
        return f"{self.source}:{self.path}"


def validate_upload(name: str, size_bytes: int) -> str | None:
    """Return a user-facing error for an unsupported upload, or None when it can be accepted."""
    ext = Path(name).suffix.lower().lstrip(".")
    if ext not in ALLOWED_EXTENSIONS:
        return f"“{name}” is not a supported format. Use {', '.join(e.upper() for e in ALLOWED_EXTENSIONS)}."
    if size_bytes <= 0:
        return f"“{name}” is empty."
    if size_bytes > MAX_UPLOAD_MB * 1024 * 1024:
        return f"“{name}” is {size_bytes / 1e6:.0f} MB; the limit is {MAX_UPLOAD_MB} MB. Trim the clip and try again."
    return None


def validate_start(start_s: float, duration_s: float | None) -> str | None:
    if start_s < 0:
        return "Start time cannot be negative."
    if duration_s and start_s >= duration_s:
        return f"Start time ({start_s:g} s) is at or beyond the end of the video ({duration_s:.1f} s)."
    return None


def save_upload(name: str, data: bytes, directory: Path = UPLOAD_DIR) -> Path:
    """Write an upload to disk under a content hash, so re-selecting the same file reuses it."""
    directory.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(data).hexdigest()[:20]
    dest = directory / f"{digest}{Path(name).suffix.lower()}"
    if not dest.exists():
        dest.write_bytes(data)
    return dest


def resolve_input(source: str, upload: Mapping | None, sample: str = DEFAULT_SAMPLE) -> InputSelection | None:
    """The input that would be analysed now. Only the selected source is ever returned."""
    if source == SOURCE_SAMPLE:
        chosen = SAMPLES.get(sample, SAMPLES[DEFAULT_SAMPLE])
        return InputSelection(SOURCE_SAMPLE, chosen.video, chosen.video.name, True, chosen.key)
    if source == SOURCE_UPLOAD and upload and not upload.get("error") and Path(upload["path"]).exists():
        return InputSelection(SOURCE_UPLOAD, Path(upload["path"]), upload["name"], False)
    return None


# ------------------------------------------------------------------ history

@dataclass
class HistoryEntry:
    output: AnalysisOutput
    video_name: str
    video_path: str
    source: str
    input_key: str

    @property
    def analysis_id(self) -> str:
        return self.output.result["analysis_id"]

    @property
    def result(self) -> dict:
        return self.output.result


def add_entry(history: list[HistoryEntry], entry: HistoryEntry, limit: int = HISTORY_LIMIT) -> list[HistoryEntry]:
    """Newest first, at most ``limit`` entries."""
    return [entry, *[h for h in history if h.analysis_id != entry.analysis_id]][:limit]


def find_entry(history: list[HistoryEntry], analysis_id: str | None) -> HistoryEntry | None:
    if not analysis_id:
        return None
    return next((h for h in history if h.analysis_id == analysis_id), None)


# Saved history: one pickle per analysis in HISTORY_DIR, written only by this app (record) and read back on every
# page, so analyses and their reports survive reloads and restarts. Files that no longer load (e.g. after a code
# change) are skipped, never fatal.

def save_entry(entry: HistoryEntry, directory: Path | None = None) -> Path:
    directory = directory or HISTORY_DIR
    directory.mkdir(parents=True, exist_ok=True)
    dest = directory / f"{entry.analysis_id}.pkl"
    tmp = dest.with_suffix(".tmp")
    tmp.write_bytes(pickle.dumps(entry, protocol=pickle.HIGHEST_PROTOCOL))
    tmp.replace(dest)
    return dest


@st.cache_resource(max_entries=HISTORY_LIMIT + 10, show_spinner=False)
def _load_entry(path: str, _mtime: float) -> HistoryEntry | None:
    try:
        entry = pickle.loads(Path(path).read_bytes())
    except Exception:  # noqa: BLE001 — an unreadable file must not break the page
        return None
    return entry if isinstance(entry, HistoryEntry) else None


def load_history(directory: Path | None = None, limit: int = HISTORY_LIMIT) -> list[HistoryEntry]:
    """Saved analyses, newest first (HISTORY_DIR is read at call time, so tests can point it elsewhere)."""
    directory = directory or HISTORY_DIR
    if not directory.is_dir():
        return []
    files = sorted(directory.glob("*.pkl"), key=lambda f: f.stat().st_mtime, reverse=True)[:limit]
    return [e for f in files if (e := _load_entry(str(f), f.stat().st_mtime)) is not None]


def history() -> list[HistoryEntry]:
    return load_history()


def record(entry: HistoryEntry) -> None:
    save_entry(entry)


# ------------------------------------------------------------------ run gating

def request_run() -> None:
    """Button callback. Consumed once at the top of the next script run (see ``take_run_request``)."""
    st.session_state["run_requested"] = True


def take_run_request() -> bool:
    """True exactly once per click; an interrupted run cannot leave the flag set."""
    return bool(st.session_state.pop("run_requested", False))


def request_results(analysis_id: str) -> None:
    """Callback of the loader's hand-back button: open this analysis's results on the next script run."""
    st.session_state["open_results"] = analysis_id


def take_results_request() -> str | None:
    """The analysis to open, exactly once after a finished run (see ``request_results``)."""
    return st.session_state.pop("open_results", None)
