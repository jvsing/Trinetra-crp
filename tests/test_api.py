"""API + persistence tests (spec §40) against the real pipeline."""

from __future__ import annotations

import tempfile
from pathlib import Path
from uuid import uuid4

import cv2
import numpy as np
import pytest

from trinetra.config import get_settings
from trinetra.api.jobs import PIPELINE_STAGE_NAMES

SPEC_40_PATHS = [
    ("POST", "/api/videos/upload"),
    ("GET", "/api/videos/{video_id}"),
    ("POST", "/api/analysis"),
    ("GET", "/api/analysis/{analysis_id}"),
    ("GET", "/api/analysis/{analysis_id}/status"),
    ("GET", "/api/analysis/{analysis_id}/frames"),
    ("GET", "/api/analysis/{analysis_id}/detections"),
    ("GET", "/api/analysis/{analysis_id}/tracks"),
    ("GET", "/api/analysis/{analysis_id}/motility"),
    ("GET", "/api/analysis/{analysis_id}/morphology"),
    ("GET", "/api/analysis/{analysis_id}/metrics"),
    ("POST", "/api/reports/{analysis_id}/generate"),
    ("POST", "/api/reports/{analysis_id}/interpret"),
    ("GET", "/api/reports/{report_id}"),
    ("GET", "/api/reports/{report_id}/pdf"),
]


def _video_bytes(frames: int = 30) -> bytes:
    """A small but real MJPG AVI with one moving and one still bright blob."""
    path = Path(tempfile.mkdtemp()) / "clip.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 25.0, (160, 120))
    for i in range(frames):
        img = np.full((120, 160, 3), 110, np.uint8)
        cv2.circle(img, (20 + 2 * i, 40), 3, (250, 250, 250), -1)
        cv2.circle(img, (100, 80), 3, (250, 250, 250), -1)
        writer.write(img)
    writer.release()
    return path.read_bytes()


VIDEO_BYTES = _video_bytes()


@pytest.fixture(autouse=True)
def _classical_detector(monkeypatch):
    """The synthetic clip is drawn dots, not sperm: run the API on the classical fallback
    (the trained model rightly ignores them)."""
    monkeypatch.setenv("SPERM_WEIGHTS", str(Path(tempfile.gettempdir()) / "no-such-weights.onnx"))


def _upload(client, name: str = "clip.avi", content: bytes | None = None) -> dict:
    content = VIDEO_BYTES if content is None else content
    response = client.post(
        "/api/videos/upload",
        files={"file": (name, content, "video/x-msvideo")},
    )
    assert response.status_code == 200, response.text
    return response.json()


class TestSwagger:
    def test_docs_available(self, client):
        response = client.get("/docs")
        assert response.status_code == 200

    def test_openapi_lists_spec_40_endpoints(self, client):
        spec = client.get("/openapi.json").json()
        paths = spec["paths"]
        for _method, path in SPEC_40_PATHS:
            assert path in paths, f"missing {path}"


class TestVideoUpload:
    def test_upload_persists_file_and_row(self, client):
        body = _upload(client, name="sample.avi")
        video_id = body["video_id"]
        metadata = body["metadata"]
        assert metadata["filename"] == "sample.avi"
        assert metadata["size_bytes"] == len(VIDEO_BYTES)
        assert metadata["id"] == video_id
        # Real OpenCV metadata, not placeholders.
        assert (metadata["width"], metadata["height"], metadata["frame_count"]) == (160, 120, 30)
        assert metadata["fps"] == 25.0

        stored = Path(get_settings().uploads_dir) / video_id / "sample.avi"
        assert stored.is_file()
        assert stored.read_bytes() == VIDEO_BYTES

        db = Path(get_settings().db_path)
        assert db.is_file()

        fetched = client.get(f"/api/videos/{video_id}")
        assert fetched.status_code == 200
        assert fetched.json()["video"]["filename"] == "sample.avi"
        assert fetched.json()["file_path"] == str(stored)

    def test_rejects_unsupported_extension(self, client):
        response = client.post(
            "/api/videos/upload",
            files={"file": ("notes.txt", b"hello", "text/plain")},
        )
        assert response.status_code == 415
        body = response.json()
        assert body["code"] == "unsupported_media_type"

    def test_rejects_undecodable_video(self, client):
        response = client.post("/api/videos/upload", files={"file": ("bad.avi", b"not a video", "video/x-msvideo")})
        assert response.status_code == 422
        assert response.json()["code"] in {"unreadable_video", "no_decodable_frames"}

    def test_rejects_empty_file(self, client):
        response = client.post(
            "/api/videos/upload",
            files={"file": ("empty.mp4", b"", "video/mp4")},
        )
        assert response.status_code == 400
        assert response.json()["code"] == "empty_upload"

    def test_unknown_video_404(self, client):
        response = client.get(f"/api/videos/{uuid4()}")
        assert response.status_code == 404
        assert response.json()["code"] == "not_found"


class TestAnalysisFlow:
    def test_create_requires_existing_video(self, client):
        response = client.post("/api/analysis", json={"video_id": str(uuid4())})
        assert response.status_code == 404

    def test_create_returns_id_and_queued(self, client):
        video_id = _upload(client)["video_id"]
        response = client.post("/api/analysis", json={"video_id": video_id})
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["status"] == "queued"
        assert body["analysis_id"]

    def test_status_has_eleven_stages(self, client):
        video_id = _upload(client)["video_id"]
        analysis_id = client.post(
            "/api/analysis", json={"video_id": video_id}
        ).json()["analysis_id"]
        status = client.get(f"/api/analysis/{analysis_id}/status")
        assert status.status_code == 200
        pipeline = status.json()["pipeline"]
        names = [s["name"] for s in pipeline["stages"]]
        assert names == PIPELINE_STAGE_NAMES
        # TestClient drains BackgroundTasks before returning the POST, so the
        # real pipeline has finished. No stage may be left queued/processing.
        assert all(s["status"] in {"completed", "warning", "skipped"} for s in pipeline["stages"])
        assert pipeline["overall_progress"] == 1.0

    def test_status_queued_when_stub_disabled(self, client, monkeypatch):
        settings = get_settings()
        monkeypatch.setattr(settings, "run_pipeline_on_create", False)
        video_id = _upload(client)["video_id"]
        analysis_id = client.post(
            "/api/analysis", json={"video_id": video_id}
        ).json()["analysis_id"]
        pipeline = client.get(f"/api/analysis/{analysis_id}/status").json()["pipeline"]
        assert [s["status"] for s in pipeline["stages"]] == ["queued"] * 11
        assert pipeline["overall_progress"] == 0.0

    def test_get_analysis_and_real_subresources(self, client):
        video_id = _upload(client)["video_id"]
        analysis_id = client.post(
            "/api/analysis", json={"video_id": video_id}
        ).json()["analysis_id"]

        read = client.get(f"/api/analysis/{analysis_id}")
        assert read.status_code == 200
        assert read.json()["analysis"]["video_id"] == video_id

        assert read.json()["analysis"]["status"] in {"completed", "warning"}

        # 30 frames @25 fps sampled at the default 5 fps → 6 frames.
        assert len(client.get(f"/api/analysis/{analysis_id}/frames").json()["frames"]) == 6
        det = client.get(f"/api/analysis/{analysis_id}/detections").json()
        assert len(det["detections"]) >= 10
        assert det["summary"]["source_type"] == "real"
        assert det["detections"][0]["source_type"] == "real"
        assert client.get(f"/api/analysis/{analysis_id}/tracks").json()["tracks"]

        motility = client.get(f"/api/analysis/{analysis_id}/motility").json()
        assert motility["motility"]["total"] >= 1
        assert motility["motility"]["source_type"] == "real"

        morphology = client.get(f"/api/analysis/{analysis_id}/morphology").json()
        assert morphology["morphology"]["total"] >= 1

        metrics = client.get(f"/api/analysis/{analysis_id}/metrics").json()
        # No ground truth for uploads → no fabricated accuracy numbers.
        assert metrics["evaluation"]["mode"] == "demonstration_metrics"
        assert metrics["evaluation"]["experimental_available"] is False
        assert metrics["evaluation"]["metrics"]["precision"] is None

        history = client.get("/api/analysis").json()
        assert any(item["analysis_id"] == analysis_id for item in history)

    def test_unknown_analysis_404(self, client):
        missing = uuid4()
        assert client.get(f"/api/analysis/{missing}").status_code == 404
        assert client.get(f"/api/analysis/{missing}/status").status_code == 404


class TestReports:
    def test_generate_read_pdf_interpret(self, client):
        video_id = _upload(client)["video_id"]
        analysis_id = client.post(
            "/api/analysis", json={"video_id": video_id}
        ).json()["analysis_id"]

        generated = client.post(f"/api/reports/{analysis_id}/generate")
        assert generated.status_code == 200, generated.text
        report = generated.json()["report"]
        assert report["analysis_id"] == analysis_id
        assert "NOT clinically validated" in report["prototype_disclaimer"]
        assert len(report["sections"]) == 14

        csv = client.get(f"/api/reports/{analysis_id}/csv")
        assert csv.status_code == 200 and csv.text.startswith("section,field,value,source")

        fetched = client.get(f"/api/reports/{analysis_id}")
        assert fetched.status_code == 200
        assert fetched.json()["report"]["id"] == report["id"]

        pdf = client.get(f"/api/reports/{analysis_id}/pdf")
        assert pdf.status_code == 200
        assert pdf.headers["content-type"].startswith("application/pdf")
        assert pdf.content[:4] == b"%PDF"

        interpreted = client.post(f"/api/reports/{analysis_id}/interpret")
        assert interpreted.status_code == 200
        body = interpreted.json()
        assert body["interpretation"] is None
        assert "GROQ_API_KEY" in (body["reason"] or "")

    def test_interpret_without_report_404(self, client, monkeypatch):
        monkeypatch.setattr(get_settings(), "run_pipeline_on_create", False)
        video_id = _upload(client)["video_id"]
        analysis_id = client.post(
            "/api/analysis", json={"video_id": video_id}
        ).json()["analysis_id"]
        response = client.post(f"/api/reports/{analysis_id}/interpret")
        assert response.status_code == 404
