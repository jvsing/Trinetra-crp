"""Schema round-trip and contract tests (Phase 1 DoD).

These tests do NOT exercise business logic (later phases). They verify
that every model from spec §39:

* imports cleanly,
* round-trips through ``model_dump`` / ``model_validate``,
* carries the required ``source_type`` field where applicable,
* clamps percentages to [0, 100] and straightness to [0, 1],
* rejects nonsense input.
"""

from __future__ import annotations

import hashlib
import json
from uuid import uuid4

import pytest

from trinetra.api.db import (
    Analysis,
    AnalysisMode,
    AnalysisStatus,
    Detection,
    DetectionSummary,
    EvaluationResult,
    FrameSample,
    MetricSet,
    MorphologyCategory,
    MorphologyResult,
    MotilityClass,
    MotilityConfig,
    MotilityResult,
    PipelineStage,
    PipelineStatus,
    Report,
    ReportSection,
    SourceType,
    StageStatus,
    Track,
    TrackPosition,
    VideoMetadata,
    demo_seed,
)
from trinetra.api.schemas import (
    AnalysisCreateRequest,
    AnalysisCreateResponse,
    AnalysisListItem,
    AnalysisReadResponse,
    DetectionsResponse,
    ErrorResponse,
    FramesResponse,
    HealthResponse,
    MetricsResponse,
    MorphologyResponse,
    MotilityResponse,
    ReportInterpretResponse,
    TracksResponse,
    VideoReadResponse,
    VideoUploadResponse,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _round_trip(model_cls, instance):
    """Dump → re-validate → equal-modulo-uncomparable."""
    dumped = instance.model_dump()
    raw = json.dumps(dumped, default=str)
    parsed = json.loads(raw)
    again = model_cls.model_validate(parsed)
    assert again.model_dump() == dumped


# ---------------------------------------------------------------------------
# Source-tagging contract (spec §44)
# ---------------------------------------------------------------------------


class TestSourceTagging:
    def test_every_aggregate_model_has_source_type(self):
        """Aggregate / emitted measurement models must carry ``source_type``.

        ``MorphologyFeature`` is a per-object feature vector — it's a
        building block, not an emitted aggregate — so it is intentionally
        exempt.
        """
        for cls in (
            Detection,
            DetectionSummary,
            Track,
            MorphologyResult,
            MotilityResult,
            MetricSet,
        ):
            assert "source_type" in cls.model_fields, cls.__name__

    def test_source_type_values(self):
        """The three documented enum values must exist."""
        assert {s.value for s in SourceType} == {"real", "demo", "reference"}


# ---------------------------------------------------------------------------
# demo_seed determinism (spec §43)
# ---------------------------------------------------------------------------


class TestDemoSeed:
    def test_same_inputs_same_seed(self):
        s1 = demo_seed("video.avi", "analysis-1")
        s2 = demo_seed("video.avi", "analysis-1")
        assert s1 == s2

    def test_different_inputs_different_seeds(self):
        s1 = demo_seed("video.avi", "analysis-1")
        s2 = demo_seed("video.avi", "analysis-2")
        s3 = demo_seed("other.avi", "analysis-1")
        assert len({s1, s2, s3}) == 3

    def test_seed_matches_documented_formula(self):
        """Pin the seed derivation: sha256(f"{video}:{analysis}")[:4]."""
        video_id, analysis_id = "v", "a"
        expected = int.from_bytes(
            hashlib.sha256(f"{video_id}:{analysis_id}".encode()).digest()[:4], "big"
        )
        assert demo_seed(video_id, analysis_id) == expected


# ---------------------------------------------------------------------------
# Per-model round-trip + invariants
# ---------------------------------------------------------------------------


class TestVideoMetadata:
    def test_round_trip(self):
        m = VideoMetadata(
            id=uuid4(),
            filename="clip.avi",
            size_bytes=12_345,
            duration_s=12.5,
            width=640,
            height=480,
            fps=50.0,
            frame_count=625,
            codec="MJPG",
        )
        _round_trip(VideoMetadata, m)


class TestFrameSample:
    def test_round_trip(self):
        f = FrameSample(
            index=0, timestamp_s=0.2, path="data/frames/x/frame_000000.jpg",
            width=640, height=480, preprocessing_applied=["grayscale", "clahe"],
        )
        _round_trip(FrameSample, f)


class TestDetection:
    def test_round_trip(self):
        d = Detection(
            id=uuid4(), frame_index=3, bbox=(10, 20, 30, 40),
            confidence=0.7, source_type=SourceType.DEMO,
        )
        _round_trip(Detection, d)

    def test_negative_bbox_rejected(self):
        with pytest.raises(Exception):
            Detection(
                id=uuid4(), frame_index=0, bbox=(-1, 0, 10, 10),
                confidence=0.5, source_type=SourceType.DEMO,
            )

    def test_confidence_out_of_range_rejected(self):
        with pytest.raises(Exception):
            Detection(
                id=uuid4(), frame_index=0, bbox=(0, 0, 10, 10),
                confidence=1.5, source_type=SourceType.DEMO,
            )


class TestTrack:
    def test_round_trip(self):
        t = Track(
            id=uuid4(), start_frame=0, end_frame=5, length=6,
            positions=[TrackPosition(frame_index=i, x=float(i), y=float(i)) for i in range(6)],
            mean_speed=5.0, max_speed=8.0,
            motility_class=MotilityClass.PROGRESSIVE,
        )
        _round_trip(Track, t)

    def test_straightness_clamped(self):
        """Straightness > 1 must be rejected on validation."""
        with pytest.raises(Exception):
            Track.model_validate({
                "id": uuid4(), "start_frame": 0, "end_frame": 0, "length": 1,
                "straightness": 2.0,
                "motility_class": MotilityClass.IMMOTILE,
            })


class TestMotilityResult:
    def test_round_trip_and_percent_pair(self):
        m = MotilityResult(
            total=100, progressive=40, non_progressive=20, immotile=40,
            motile=0.6, motile_percent=60.0,
            progressive_value=0.4, progressive_percent=40.0,
            non_progressive_value=0.2, non_progressive_percent=20.0,
            immotility_value=0.4, immotility_percent=40.0,
            mean_velocity_pixels_per_s=12.0, mean_straightness=0.7,
        )
        _round_trip(MotilityResult, m)

    def test_percent_out_of_range_rejected(self):
        with pytest.raises(Exception):
            MotilityResult(
                total=1, progressive=0, non_progressive=0, immotile=1,
                motile=0.0, motile_percent=200.0,
                progressive_value=0.0, progressive_percent=0.0,
                non_progressive_value=0.0, non_progressive_percent=0.0,
                immotility_value=1.0, immotility_percent=0.0,
            )


class TestMorphologyResult:
    def test_category_lookup(self):
        r = MorphologyResult(
            total=10, normal_like=5, elongated=2, rounded=1,
            irregular=1, small=1, large=0, low_solidity=0,
        )
        assert r.category_count(MorphologyCategory.NORMAL_LIKE) == 5

    def test_round_trip(self):
        r = MorphologyResult(total=2, normal_like=1, rounded=1)
        _round_trip(MorphologyResult, r)


class TestEvaluationResult:
    def test_demo_mode_default(self):
        e = EvaluationResult()
        assert e.mode == "demonstration_metrics"
        assert e.experimental_available is False

    def test_metric_set_alias(self):
        """``map`` is exposed as ``map_`` in Python but serialised as ``map``."""
        ms = MetricSet.model_validate({"map": 0.5})
        assert ms.map_ == 0.5
        assert ms.model_dump(by_alias=True)["map"] == 0.5


class TestReport:
    def test_disclaimer_present(self):
        r = Report(id=uuid4(), analysis_id=uuid4())
        assert "NOT clinically validated" in r.prototype_disclaimer

    def test_round_trip(self):
        r = Report(
            id=uuid4(),
            analysis_id=uuid4(),
            sections=[ReportSection(title="Summary", body="...")],
        )
        _round_trip(Report, r)


class TestPipeline:
    def test_round_trip(self):
        s = PipelineStage(
            name="detection", status=StageStatus.PROCESSING, progress=0.5,
        )
        ps = PipelineStatus(analysis_id=uuid4(), stages=[s])
        _round_trip(PipelineStatus, ps)


class TestAnalysis:
    def test_round_trip_with_defaults(self):
        a = Analysis(id=uuid4(), video_id=uuid4())
        assert a.status == AnalysisStatus.QUEUED
        assert a.mode == AnalysisMode.RESEARCH_DEMONSTRATION
        _round_trip(Analysis, a)


# ---------------------------------------------------------------------------
# HTTP schema round-trips
# ---------------------------------------------------------------------------


class TestHttpSchemas:
    def test_analysis_create_round_trip(self):
        req = AnalysisCreateRequest(video_id=uuid4())
        _round_trip(AnalysisCreateRequest, req)

    def test_analysis_create_response_round_trip(self):
        r = AnalysisCreateResponse(analysis_id=uuid4(), status="queued")
        _round_trip(AnalysisCreateResponse, r)

    def test_video_upload_response_round_trip(self):
        m = VideoMetadata(
            id=uuid4(), filename="x.avi", size_bytes=1, duration_s=1.0,
            width=10, height=10, fps=1.0, frame_count=1,
        )
        r = VideoUploadResponse(video_id=uuid4(), metadata=m)
        _round_trip(VideoUploadResponse, r)

    def test_video_read_response_round_trip(self):
        m = VideoMetadata(
            id=uuid4(), filename="x.avi", size_bytes=1, duration_s=1.0,
            width=10, height=10, fps=1.0, frame_count=1,
        )
        r = VideoReadResponse(video=m, file_path="data/uploads/x/x.avi")
        _round_trip(VideoReadResponse, r)

    def test_collection_responses_round_trip(self):
        FramesResponse(frames=[])
        DetectionsResponse(detections=[])
        TracksResponse(tracks=[])
        MotilityResponse(
            motility=MotilityResult(
                total=0, progressive=0, non_progressive=0, immotile=0,
                motile=0.0, motile_percent=0.0,
                progressive_value=0.0, progressive_percent=0.0,
                non_progressive_value=0.0, non_progressive_percent=0.0,
                immotility_value=0.0, immotility_percent=0.0,
            ),
            config=MotilityConfig(),
        )
        MorphologyResponse(morphology=MorphologyResult(total=0))
        MetricsResponse(evaluation=EvaluationResult())
        AnalysisReadResponse(analysis=Analysis(id=uuid4(), video_id=uuid4()))
        AnalysisListItem(
            analysis_id=uuid4(),
            video_filename="x.avi",
            status="completed",
            created_at=__import__("datetime").datetime.utcnow(),
        )
        ReportInterpretResponse(interpretation=None, reason="no key")

    def test_health_and_error_responses(self):
        HealthResponse()
        ErrorResponse(code="X", message="Y")


# ---------------------------------------------------------------------------
# Smoke import (Phase 1 DoD: `python -c "from trinetra.api.db import *"`)
# ---------------------------------------------------------------------------


def test_models_wildcard_import():
    """Phase 1 DoD: ``from trinetra.api.db import *`` imports cleanly."""
    ns = {}
    exec("from trinetra.api.db import *", ns)
    # Spot-check a handful of names exist.
    for name in (
        "Analysis", "Detection", "Track", "MotilityResult",
        "MorphologyResult", "EvaluationResult", "Report",
        "PipelineStage", "SourceType",
    ):
        assert name in ns
