"""Unit + integration tests for the analysis services (spec §57 formulas and edge cases)."""

from __future__ import annotations

import math
from pathlib import Path

import cv2
import httpx
import numpy as np
import pytest

from trinetra.pipeline import metrics as M
from trinetra.pipeline.detection import DEFAULT_WEIGHTS, ClassicalCVDetector, OnnxSpermDetector, contour_features
from trinetra.pipeline.llm import DISCLAIMER, ReportInterpreter
from trinetra.pipeline.morphology import MorphologyConfig, classify, summarize_morphology
from trinetra.pipeline.motility import IMMOTILE, NON_PROGRESSIVE, PROGRESSIVE, MotilityConfig, classify_track, summarize_motility
from trinetra.pipeline.reporting import limitations
from trinetra.pipeline.runner import AnalysisConfig, GroundTruth, run_analysis
from trinetra.pipeline.tracking import CentroidTracker, Track, TrackPoint, compute_track_metrics
from trinetra.pipeline.video import VideoValidationError, iter_sampled_frames, probe_video

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "samples" / "visem_tracking_11_first30s.mp4"
SAMPLE_GT = ROOT / "samples" / "visem_tracking_11_gt.json"


# ------------------------------------------------------------------ fixtures
def _write_video(path: Path, frames: int = 40, fps: float = 25.0, blobs=((100, 100, 3.0, 0.0), (300, 200, 0.0, 0.0))) -> Path:
    """Synthetic phase-contrast-like clip: grey background, bright moving 'heads'."""
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (320, 240))
    for i in range(frames):
        img = np.full((240, 320, 3), 110, np.uint8)
        for x, y, vx, vy in blobs:
            cv2.ellipse(img, (int(x + vx * i) % 320, int(y + vy * i)), (4, 3), 0, 0, 360, (250, 250, 250), -1)
        w.write(img)
    w.release()
    return path


@pytest.fixture()
def synthetic_video(tmp_path):
    return _write_video(tmp_path / "synthetic.avi")


# ------------------------------------------------------------------ metric formulas
class TestMetricFormulas:
    def test_precision_recall_f1_accuracy(self):
        assert M.precision(8, 2) == pytest.approx(0.8)
        assert M.recall(8, 4) == pytest.approx(8 / 12)
        assert M.f1_score(0.8, 0.5) == pytest.approx(2 * 0.8 * 0.5 / 1.3)
        assert M.accuracy(8, 5, 2, 4) == pytest.approx(13 / 19)
        assert M.specificity(5, 2) == pytest.approx(5 / 7)

    def test_division_by_zero_returns_none(self):
        assert M.precision(0, 0) is None
        assert M.recall(0, 0) is None
        assert M.f1_score(None, 0.5) is None
        assert M.f1_score(0.0, 0.0) is None
        assert M.mae([], []) is None
        assert M.r2([1.0], [1.0]) is None
        assert M.r2([2.0, 2.0], [1.0, 3.0]) is None  # zero variance

    def test_iou(self):
        assert M.iou((0, 0, 10, 10), (0, 0, 10, 10)) == pytest.approx(1.0)
        assert M.iou((0, 0, 10, 10), (5, 0, 10, 10)) == pytest.approx(50 / 150)
        assert M.iou((0, 0, 10, 10), (20, 20, 5, 5)) == 0.0
        assert M.iou((0, 0, 0, 0), (0, 0, 0, 0)) == 0.0

    def test_mae_rmse_r2(self):
        t, p = [1.0, 2.0, 3.0], [1.0, 2.0, 5.0]
        assert M.mae(t, p) == pytest.approx(2 / 3)
        assert M.rmse(t, p) == pytest.approx(math.sqrt(4 / 3))
        assert M.r2(t, p) == pytest.approx(1 - 4 / 2)

    def test_detection_evaluation_and_duplicates(self):
        gts = {0: [(0, 0, 10, 10), (50, 50, 10, 10)]}
        preds = {0: [((0, 0, 10, 10), 0.9), ((1, 1, 10, 10), 0.8), ((100, 100, 5, 5), 0.1)]}
        r = M.evaluate_detections(preds, gts, iou_threshold=0.5)
        assert (r["tp"], r["fp"], r["fn"]) == (1, 2, 1)  # duplicate detection counts as FP
        assert r["precision"] == pytest.approx(1 / 3)
        assert r["recall"] == pytest.approx(1 / 2)
        assert 0 <= r["average_precision"] <= 1

    def test_detection_evaluation_empty(self):
        r = M.evaluate_detections({}, {0: []})
        assert r["tp"] == r["fp"] == r["fn"] == 0
        assert r["precision"] is None and r["f1"] is None

    def test_border_band_ignores_what_annotators_skipped(self):
        # 100×200 frame, 20 px band. GT: one interior head, one border head nobody detected.
        gts = {0: [(90, 40, 10, 10), (0, 40, 10, 10)]}
        preds = {0: [((90, 40, 10, 10), 0.9),    # TP
                     ((185, 80, 10, 10), 0.8),   # unlabelled object at the right edge: ignored
                     ((140, 40, 10, 10), 0.7)]}  # interior, unmatched: FP
        full = M.evaluate_detections(preds, gts, iou_threshold=0.5)
        inner = M.evaluate_detections(preds, gts, iou_threshold=0.5, border_margin=20, image_hw=(100, 200))
        assert (full["tp"], full["fp"], full["fn"]) == (1, 2, 1)
        assert (inner["tp"], inner["fp"], inner["fn"]) == (1, 1, 0)  # border GT is not a miss
        assert inner["count_mae"] == pytest.approx(1.0)  # 2 interior predictions vs 1 interior GT

    def test_border_band_needs_the_image_size(self):
        with pytest.raises(ValueError):
            M.evaluate_detections({}, {0: []}, border_margin=20)


# ------------------------------------------------------------------ trajectory + motility
def _track(points, fps=10.0):
    return Track(id=1, points=[TrackPoint(i, i / fps, x, y, i) for i, (x, y) in enumerate(points)])


class TestTrajectory:
    def test_straight_line(self):
        m = compute_track_metrics(_track([(i * 3.0, 0.0) for i in range(11)]))
        assert m["displacement"] == pytest.approx(30.0)
        assert m["path_length"] == pytest.approx(30.0)
        assert m["straightness"] == pytest.approx(1.0)
        assert m["vsl"] == pytest.approx(30.0)  # 30 px in 1.0 s
        assert m["vcl"] == pytest.approx(30.0)

    def test_one_frame_track_and_stationary(self):
        assert compute_track_metrics(_track([(5.0, 5.0)]))["vcl"] == 0.0
        m = compute_track_metrics(_track([(5.0, 5.0)] * 6))
        assert m["straightness"] == 0.0 and m["vsl"] == 0.0  # zero path → straightness 0, no NaN

    def test_straightness_clamped(self):
        m = compute_track_metrics(_track([(0, 0), (10, 0), (0, 0), (10, 0), (20, 0)]))
        assert 0.0 <= m["straightness"] <= 1.0


class TestMotility:
    def test_classes(self):
        cfg = MotilityConfig()
        assert classify_track({"vsl": 1.0, "vcl": 5.0, "straightness": 0.2}, cfg) == IMMOTILE
        assert classify_track({"vsl": 30.0, "vcl": 40.0, "straightness": 0.9}, cfg) == PROGRESSIVE
        assert classify_track({"vsl": 8.0, "vcl": 40.0, "straightness": 0.2}, cfg) == NON_PROGRESSIVE

    def test_percentages(self):
        classes = [PROGRESSIVE] * 2 + [NON_PROGRESSIVE] + [IMMOTILE] * 1
        ms = [{"vcl": 1.0, "vsl": 1.0, "straightness": 0.5}] * 4
        s = summarize_motility(classes, ms)
        assert s["motile_percent"] == 75.0
        assert s["progressive_percent"] == 50.0
        assert s["non_progressive_percent"] == 25.0
        assert s["immotile_percent"] == 25.0
        assert s["progressive_percent"] + s["non_progressive_percent"] + s["immotile_percent"] == pytest.approx(100, abs=0.5)

    def test_zero_tracks(self):
        s = summarize_motility([], [])
        assert s["total"] == 0 and s["motile_percent"] == 0.0 and s["mean_vcl_px_s"] == 0.0


class TestTracker:
    def test_links_moving_object_and_keeps_ids(self):
        from trinetra.pipeline.detection import Detection

        tr = CentroidTracker(max_distance=10)
        for f in range(5):
            dets = [(f * 2, Detection(f, 0, 0, 1, 1, 10.0 + 3 * f, 10.0, 4, 0.5)),
                    (f * 2 + 1, Detection(f, 0, 0, 1, 1, 100.0, 100.0, 4, 0.5))]
            tr.update(dets, f, f / 10)
        tracks = tr.finish()
        assert sorted(t.length for t in tracks) == [5, 5]

    def test_gap_beyond_distance_starts_new_track(self):
        from trinetra.pipeline.detection import Detection

        tr = CentroidTracker(max_distance=5)
        tr.update([(0, Detection(0, 0, 0, 1, 1, 0.0, 0.0, 4, 0.5))], 0, 0.0)
        tr.update([(1, Detection(1, 0, 0, 1, 1, 50.0, 0.0, 4, 0.5))], 1, 0.1)
        assert len(tr.finish()) == 2

    @staticmethod
    def _crossing(motion_model):
        """Two heads 4 px apart in y pass each other at 8 px per frame; returns {start y: end y}."""
        from trinetra.pipeline.detection import Detection

        tr = CentroidTracker(max_distance=15, motion_model=motion_model)
        for f in range(13):
            dets = [(2 * f, Detection(f, 0, 0, 1, 1, 8.0 * f, 50.0, 4, 0.5)),
                    (2 * f + 1, Detection(f, 0, 0, 1, 1, 100.0 - 8.0 * f, 54.0, 4, 0.5))]
            tr.update(dets, f, f / 10)
        return {t.points[0].y: t.points[-1].y for t in tr.finish()}

    def test_crossing_tracks_swap_without_motion_model(self):
        assert self._crossing("none") == {50.0: 54.0, 54.0: 50.0}

    def test_crossing_tracks_keep_ids_with_constant_velocity(self):
        assert self._crossing("constant_velocity") == {50.0: 50.0, 54.0: 54.0}

    def test_constant_velocity_bridges_a_missed_frame(self):
        from trinetra.pipeline.detection import Detection

        tr = CentroidTracker(max_distance=5, motion_model="constant_velocity")
        for f in (0, 1, 2, 4):  # frame 3 missed; the head is 8 px further on at frame 4 than at frame 3
            tr.update([(f, Detection(f, 0, 0, 1, 1, 4.0 * f, 0.0, 4, 0.5))], f, f / 10)
        assert [t.length for t in tr.finish()] == [4]

    def test_unknown_motion_model_rejected(self):
        with pytest.raises(ValueError):
            CentroidTracker(motion_model="kalman")


# ------------------------------------------------------------------ morphology + detection
class TestMorphology:
    def test_circle_features(self):
        img = np.zeros((200, 200), np.uint8)
        cv2.circle(img, (100, 100), 40, 255, -1)
        c = max(cv2.findContours(img, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=cv2.contourArea)
        f = contour_features(c)
        assert f["circularity"] == pytest.approx(1.0, abs=0.12)
        assert f["solidity"] == pytest.approx(1.0, abs=0.02)
        assert f["aspect_ratio"] == pytest.approx(1.0, abs=0.05)

    def test_rotated_ellipse_aspect_invariant(self):
        ars = []
        for angle in (0, 45):
            img = np.zeros((200, 200), np.uint8)
            cv2.ellipse(img, (100, 100), (60, 20), angle, 0, 360, 255, -1)
            c = max(cv2.findContours(img, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=cv2.contourArea)
            ars.append(contour_features(c)["aspect_ratio"])
        assert ars[0] == pytest.approx(3.0, rel=0.08)
        assert ars[0] == pytest.approx(ars[1], rel=0.05)

    def test_classification_and_summary(self):
        cfg = MorphologyConfig()
        assert classify({}, cfg) == "small"
        assert classify({"area": 30, "solidity": 0.9, "aspect_ratio": 3.0, "circularity": 0.6}, cfg) == "elongated"
        objs = [{"category": "rounded", "features": {"area": 20}}, {"category": "small", "features": {"area": 5}}]
        s = summarize_morphology(objs)
        assert sum(s["percent"].values()) == pytest.approx(100, abs=0.5)
        assert summarize_morphology([])["total"] == 0


class TestDetector:
    def test_blank_frame_has_no_detections(self):
        assert ClassicalCVDetector().detect(np.full((240, 320, 3), 110, np.uint8), 0) == []

    def test_bright_blobs_detected_within_bounds(self):
        img = np.full((240, 320, 3), 110, np.uint8)
        for x, y in ((50, 50), (200, 150)):
            cv2.ellipse(img, (x, y), (4, 3), 0, 0, 360, (250, 250, 250), -1)
        dets = ClassicalCVDetector().detect(img, 0)
        assert len(dets) == 2
        for d in dets:
            assert d.x >= 0 and d.y >= 0 and d.x + d.w <= 320 and d.y + d.h <= 240
            assert 0 <= d.score <= 1


class TestTrainedDetector:
    def test_missing_weights_reported_not_faked(self, tmp_path):
        det = OnnxSpermDetector(tmp_path / "missing.onnx")
        assert not det.available and "not found" in det.unavailable_reason
        with pytest.raises(RuntimeError):
            det.detect(np.zeros((48, 64), np.uint8), 0)

    def test_pipeline_falls_back_to_classical_and_says_so(self, synthetic_video, tmp_path, monkeypatch):
        monkeypatch.setenv("SPERM_WEIGHTS", str(tmp_path / "missing.onnx"))
        r = run_analysis(synthetic_video, config=AnalysisConfig(sampling_fps=25, max_frames=20, enable_llm=False)).result
        assert r["detection"]["detector"] == "classical_cv"
        assert "not found" in r["detection"]["fallback_reason"]
        assert {s["name"]: s["status"] for s in r["stages"]}["detection"] == "warning"

    @pytest.mark.skipif(not (DEFAULT_WEIGHTS.is_file() and SAMPLE.exists()), reason="trained weights or sample missing")
    def test_runs_on_a_real_frame(self):
        cap = cv2.VideoCapture(str(SAMPLE))
        ok, frame = cap.read()
        cap.release()
        assert ok
        dets = OnnxSpermDetector().detect(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), 0)
        assert len(dets) > 10  # ~38 annotated sperm per frame in this clip
        h, w = frame.shape[:2]
        for d in dets:
            assert 0 <= d.x and 0 <= d.y and d.x + d.w <= w and d.y + d.h <= h
            assert 0 < d.score <= 1

    def test_limitations_name_the_detector_that_ran(self):
        assert any("YOLO11s" in t for t in limitations("yolo"))
        assert any("not a trained model" in t for t in limitations("classical_cv"))
        assert not any("Detection uses" in t for t in limitations(None))  # detection never ran: claim neither


# ------------------------------------------------------------------ video
class TestVideo:
    def test_probe_real_metadata(self, synthetic_video):
        info = probe_video(synthetic_video)
        assert (info.width, info.height, info.frame_count) == (320, 240, 40)
        assert info.fps == pytest.approx(25.0) and not info.fps_assumed

    def test_corrupt_and_unsupported(self, tmp_path):
        bad = tmp_path / "bad.avi"
        bad.write_bytes(b"not a video")
        with pytest.raises(VideoValidationError):
            probe_video(bad)
        with pytest.raises(VideoValidationError) as e:
            probe_video(tmp_path / "x.txt")
        assert e.value.code == "unsupported_format"
        empty = tmp_path / "empty.mp4"
        empty.write_bytes(b"")
        with pytest.raises(VideoValidationError):
            probe_video(empty)

    def test_sampling_is_contiguous_and_capped(self, synthetic_video):
        frames = list(iter_sampled_frames(synthetic_video, 25.0, 5.0, max_frames=4))
        assert [f.source_index for f in frames] == [0, 5, 10, 15]


# ------------------------------------------------------------------ LLM
class TestLLM:
    RESULT = {"video": {"duration_s": 30, "fps": 50, "width": 640, "height": 480}, "frames": {"window_s": 29.9},
              "detection": {"method": "x", "total": 10, "mean_per_frame": 1.0},
              "motility": {"total": 3, "motile_percent": 66.67, "progressive_percent": 33.33, "non_progressive_percent": 33.33,
                           "immotile_percent": 33.33, "mean_vcl_px_s": 1.0, "mean_vsl_px_s": 1.0, "mean_straightness": 0.5},
              "morphology": {"percent": {"small": 100.0}}, "evaluation": {}}

    def test_missing_key_falls_back(self):
        r = ReportInterpreter("", "openai/gpt-oss-20b", "https://example.invalid").generate(self.RESULT)
        assert r.source == "fallback" and "not configured" in r.reason and DISCLAIMER in r.text

    def test_http_error_falls_back_without_leaking_key(self):
        def handler(request):
            assert request.headers["Authorization"] == "Bearer secret-test-key"
            return httpx.Response(500, json={"error": {"message": "boom"}})

        client = httpx.Client(transport=httpx.MockTransport(handler))
        r = ReportInterpreter("secret-test-key", "openai/gpt-oss-20b", "https://api.test/v1").generate(self.RESULT, client)
        assert r.source == "fallback" and "500" in r.reason
        assert "secret-test-key" not in r.text + (r.reason or "")

    def test_success_payload_and_disclaimer(self):
        seen = {}

        def handler(request):
            import json

            seen.update(json.loads(request.content))
            return httpx.Response(200, json={"choices": [{"message": {"content": "Numbers look consistent."}}]})

        client = httpx.Client(transport=httpx.MockTransport(handler))
        r = ReportInterpreter("k", "openai/gpt-oss-20b", "https://api.test/v1").generate(self.RESULT, client)
        assert r.source == "groq" and r.text.endswith(DISCLAIMER)
        assert seen["model"] == "openai/gpt-oss-20b" and seen["reasoning_effort"] == "low"
        user_msg = seen["messages"][1]["content"]
        assert "motile_percent" in user_msg and "path" not in user_msg.lower()


# ------------------------------------------------------------------ full pipeline
class TestPipeline:
    def test_synthetic_video_end_to_end(self, synthetic_video):
        cfg = AnalysisConfig(sampling_fps=25, max_frames=40, detector="classical_cv", enable_llm=False)
        out = run_analysis(synthetic_video, config=cfg)
        r = out.result
        assert r["status"] in ("completed", "warning"), r.get("error")
        statuses = {s["name"]: s["status"] for s in r["stages"]}
        assert statuses["llm_interpretation"] == "skipped"
        assert all(v in ("completed", "skipped", "warning") for v in statuses.values())
        assert r["detection"]["mean_per_frame"] == pytest.approx(2.0, abs=0.2)
        assert r["motility"]["total"] >= 1
        assert r["evaluation"]["detection"] is None  # no GT → no fabricated metrics
        assert out.report_pdf[:4] == b"%PDF" and "section,field,value,source" in out.report_csv
        assert len(r["report"]["sections"]) == 14

    def test_corrupt_video_fails_honestly(self, tmp_path):
        bad = tmp_path / "bad.avi"
        bad.write_bytes(b"garbage")
        r = run_analysis(bad, config=AnalysisConfig(enable_llm=False)).result
        assert r["status"] == "failed"
        st = {s["name"]: s["status"] for s in r["stages"]}
        assert st["ingestion"] == "failed"
        assert all(v == "skipped" for k, v in st.items() if k != "ingestion")

    def test_blank_video_zero_detections_does_not_crash(self, tmp_path):
        path = _write_video(tmp_path / "blank.avi", blobs=())
        r = run_analysis(path, config=AnalysisConfig(sampling_fps=25, detector="classical_cv", enable_llm=False)).result
        assert r["status"] == "warning"
        st = {s["name"]: s["status"] for s in r["stages"]}
        assert st["detection"] == "warning" and st["report_generation"] == "completed"
        assert r["motility"]["total"] == 0

    @pytest.mark.skipif(not SAMPLE.exists(), reason="bundled sample missing")
    def test_bundled_sample_against_ground_truth(self):
        gt = GroundTruth.load(SAMPLE_GT, max_frame=1400)
        r = run_analysis(SAMPLE, config=AnalysisConfig(max_frames=100, enable_llm=False), ground_truth=gt).result
        d = r["evaluation"]["detection"]
        assert r["evaluation"]["mode"] == "experimental_evaluation"
        assert d["frames_evaluated"] == 100
        assert d["f1"] > 0.6 and d["mean_iou_matched"] > 0.5
