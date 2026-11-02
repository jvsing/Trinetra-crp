"""Unit tests for the UI's pure logic: input validation, settings, history and display values."""

from __future__ import annotations


import pytest

pytest.importorskip("streamlit")

from trinetra.pipeline.runner import AnalysisConfig, AnalysisOutput  # noqa: E402

from trinetra.ui import present as P  # noqa: E402
from trinetra.ui import state as S  # noqa: E402

# ------------------------------------------------------------------ input validation


@pytest.mark.parametrize("name", ["clip.mp4", "CLIP.AVI", "a.b.mov"])
def test_validate_upload_accepts_supported_formats(name):
    assert S.validate_upload(name, 10_000) is None


@pytest.mark.parametrize("name", ["clip.mkv", "notes.txt", "noextension"])
def test_validate_upload_rejects_unsupported_formats(name):
    error = S.validate_upload(name, 10_000)
    assert error and "not a supported format" in error and "AVI, MP4, MOV" in error


def test_validate_upload_rejects_empty_and_oversized_files():
    assert "empty" in S.validate_upload("clip.mp4", 0)
    limit = S.MAX_UPLOAD_MB * 1024 * 1024
    assert S.validate_upload("clip.mp4", limit) is None
    assert f"limit is {S.MAX_UPLOAD_MB} MB" in S.validate_upload("clip.mp4", limit + 1)


def test_validate_start_time_against_duration():
    assert S.validate_start(0.0, 30.0) is None
    assert S.validate_start(29.0, 30.0) is None
    assert "beyond the end" in S.validate_start(30.0, 30.0)
    assert "negative" in S.validate_start(-1.0, 30.0)
    assert S.validate_start(100.0, None) is None  # unknown duration: no claim either way


def test_save_upload_is_content_addressed(tmp_path):
    a = S.save_upload("one.MP4", b"same bytes", tmp_path)
    b = S.save_upload("two.mp4", b"same bytes", tmp_path)
    c = S.save_upload("three.mp4", b"other bytes", tmp_path)
    assert a == b and a.suffix == ".mp4" and a.read_bytes() == b"same bytes"
    assert c != a


def test_resolve_input_only_returns_the_selected_source(tmp_path):
    video = tmp_path / "x.mp4"
    video.write_bytes(b"0")
    upload = {"name": "x.mp4", "path": str(video)}
    sample = S.resolve_input(S.SOURCE_SAMPLE, upload)
    assert sample.source == S.SOURCE_SAMPLE and sample.path == S.SAMPLE_VIDEO and sample.has_ground_truth
    chosen = S.resolve_input(S.SOURCE_UPLOAD, upload)
    assert chosen.path == video and not chosen.has_ground_truth and chosen.key != sample.key
    # A stale or failed upload is never analysed.
    assert S.resolve_input(S.SOURCE_UPLOAD, None) is None
    assert S.resolve_input(S.SOURCE_UPLOAD, {**upload, "error": "bad"}) is None
    assert S.resolve_input(S.SOURCE_UPLOAD, {"name": "gone.mp4", "path": str(tmp_path / "gone.mp4")}) is None


# ------------------------------------------------------------------ settings


def test_settings_defaults_match_the_original_ui():
    v = S.settings_values({})
    assert (v["cfg_sampling_fps"], v["cfg_max_frames"], v["cfg_start_s"]) == (10, 300, 0.0)
    assert (v["cfg_threshold"], v["cfg_tophat"], v["cfg_max_dist"], v["cfg_min_len"]) == (75, 11, 25, 5)
    assert (v["cfg_imm_vsl"], v["cfg_imm_vcl"], v["cfg_prog_vsl"], v["cfg_prog_str"]) == (4.0, 12.0, 20.0, 0.5)
    assert v["cfg_engine"] == S.ENGINE_YOLO and v["cfg_morphology"] and v["cfg_llm"]
    assert S.changed_settings(v) == []


def test_changed_settings_lists_only_real_changes():
    v = S.settings_values({"cfg_max_frames": 320, "cfg_prog_str": 0.5000000000001, "cfg_llm": False})
    assert [s.key for s in S.changed_settings(v)] == ["cfg_max_frames", "cfg_llm"]


def test_build_config_maps_every_setting():
    cfg = S.build_config({"cfg_sampling_fps": 15, "cfg_max_frames": 120, "cfg_start_s": 2.0, "cfg_threshold": 90,
                          "cfg_tophat": 13, "cfg_max_dist": 30, "cfg_min_len": 8, "cfg_imm_vsl": 3.0,
                          "cfg_imm_vcl": 10.0, "cfg_prog_vsl": 25.0, "cfg_prog_str": 0.6,
                          "cfg_morphology": False, "cfg_llm": False}, yolo_available=False)
    assert isinstance(cfg, AnalysisConfig)
    assert (cfg.sampling_fps, cfg.max_frames, cfg.start_s) == (15.0, 120, 2.0)
    assert (cfg.detector_params.threshold, cfg.detector_params.tophat_kernel, cfg.tracking_max_distance) == (90, 13, 30.0)
    m = cfg.motility
    assert (m.min_track_length, m.immotile_max_vsl, m.immotile_max_vcl, m.progressive_min_vsl,
            m.progressive_min_straightness) == (8, 3.0, 10.0, 25.0, 0.6)
    assert not cfg.enable_morphology and not cfg.enable_llm


def test_build_config_falls_back_to_classical_when_yolo_is_unavailable():
    assert S.build_config({"cfg_engine": S.ENGINE_YOLO}, yolo_available=False).detector == S.ENGINE_CLASSICAL
    assert S.build_config({"cfg_engine": S.ENGINE_YOLO}, yolo_available=True).detector == S.ENGINE_YOLO


# ------------------------------------------------------------------ history


def _entry(i: int) -> S.HistoryEntry:
    out = AnalysisOutput(result={"analysis_id": f"id-{i}", "status": "completed"}, figures={}, detections=[])
    return S.HistoryEntry(out, f"v{i}.mp4", f"/tmp/v{i}.mp4", S.SOURCE_UPLOAD, f"upload:/tmp/v{i}.mp4")


def test_history_is_newest_first_capped_and_deduplicated():
    history: list[S.HistoryEntry] = []
    for i in range(S.HISTORY_LIMIT + 3):
        history = S.add_entry(history, _entry(i))
    assert len(history) == S.HISTORY_LIMIT
    assert history[0].analysis_id == f"id-{S.HISTORY_LIMIT + 2}"
    assert S.find_entry(history, "id-0") is None  # oldest dropped
    history = S.add_entry(history, _entry(S.HISTORY_LIMIT + 2))
    assert [h.analysis_id for h in history].count(f"id-{S.HISTORY_LIMIT + 2}") == 1
    assert S.find_entry(history, None) is None


def test_saved_history_survives_and_lists_newest_first(tmp_path):
    import os
    import time

    for i in range(3):
        path = S.save_entry(_entry(i), tmp_path)
        os.utime(path, (time.time() + i, time.time() + i))  # distinct, increasing modification times
    (tmp_path / "broken.pkl").write_bytes(b"not a pickle")  # skipped, never fatal
    loaded = S.load_history(tmp_path)
    assert [h.analysis_id for h in loaded] == ["id-2", "id-1", "id-0"]
    assert loaded[0].video_name == "v2.mp4"
    assert S.load_history(tmp_path, limit=2)[-1].analysis_id == "id-1"
    assert S.load_history(tmp_path / "missing") == []


def test_each_bundled_test_video_is_selectable_and_says_whether_it_was_seen_in_training():
    for key, sample in S.SAMPLES.items():
        chosen = S.resolve_input(S.SOURCE_SAMPLE, None, key)
        assert chosen.sample == key and chosen.path == sample.video and chosen.has_ground_truth
        assert sample.video.exists() and sample.gt.exists()
    assert not S.SAMPLES["11"].seen_in_training  # held out from the shipped model
    assert S.SAMPLES["60"].seen_in_training and S.SAMPLES["82"].seen_in_training
    assert S.resolve_input(S.SOURCE_SAMPLE, None, "no-such-video").sample == S.DEFAULT_SAMPLE


# ------------------------------------------------------------------ display values


def _result(total_tracks: int, with_gt: bool) -> dict:
    mot = {"total": total_tracks, "progressive": 0, "non_progressive": 0, "immotile": 0, "motile": 0,
           "motile_percent": 0.0, "progressive_percent": 0.0, "non_progressive_percent": 0.0,
           "immotile_percent": 0.0, "mean_vcl_px_s": 0.0, "mean_vsl_px_s": 0.0, "mean_straightness": 0.0}
    if total_tracks:
        mot.update(motile_percent=28.57, progressive_percent=20.5, mean_vcl_px_s=14.62)
    ev = {"detection": {"f1": 0.7301, "frames_evaluated": 282, "iou_threshold": 0.3}} if with_gt else \
        {"mode": "not_available", "detection": None}
    return {"frames": {"sampled": 300, "sampling_fps": 10.0, "window_s": 29.9},
            "detection": {"mean_per_frame": 44.34}, "tracking": {"min_track_length": 5},
            "motility": mot, "evaluation": ev}


def test_summary_metrics_use_real_values_when_measured():
    m = {x.label: x for x in P.summary_metrics(_result(161, with_gt=True))}
    assert m["Motile"].value == "28.6%" and m["Progressive"].value == "20.5%"
    assert m["Mean VCL"].value == "14.6 px/s" and m["Detection F1"].value == "0.730"
    assert all(x.available for x in m.values())


def test_summary_metrics_never_show_zero_for_unmeasured_values():
    m = {x.label: x for x in P.summary_metrics(_result(0, with_gt=False))}
    for label in ("Motile", "Progressive", "Mean VCL"):
        assert m[label].value == P.UNAVAILABLE and not m[label].available
        assert "No track reached 5 frames" in m[label].help
    assert m["Tracks analysed"].value == "0"  # a real count of zero is still shown
    assert m["Detection F1"].value == "Not measured" and "ground-truth" in m["Detection F1"].help


def test_formatting_helpers():
    assert P.fmt_number(None) == P.UNAVAILABLE and P.fmt_number(1494) == "1,494" and P.fmt_number(0.5) == "0.50"
    assert P.fmt_bytes(3_600_000) == "3.6 MB" and P.fmt_bytes(None) == P.UNAVAILABLE
    assert P.fmt_seconds(30.0) == "30.0 s" and P.fmt_seconds(75.5) == "1 min 15.5 s"
    assert P.fmt_timestamp("2026-10-21T05:12:09+00:00") == "21 Oct 2026, 05:12 UTC"
    assert P.fmt_timestamp(None) == P.UNAVAILABLE


def test_export_filename_is_safe_and_identifies_the_analysis():
    name = P.export_filename("VISEM tracking 11 (first 30s).MP4", "ab12cd34-ffff", "pdf")
    assert name == "trinetra_visem-tracking-11-first-30s_ab12cd34.pdf"
    assert P.export_filename("..mp4", "ab12cd34", "csv") == "trinetra_video_ab12cd34.csv"


def test_interpretation_source_labels_the_origin():
    assert P.interpretation_source({"source": "groq", "model": "m"})[0] == "info"
    tone, text = P.interpretation_source({"source": "fallback", "reason": "401"})
    assert tone == "warning" and "template" in text and "401" in text
    assert "turned off" in P.interpretation_source({"source": "disabled"})[1]
