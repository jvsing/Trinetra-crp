"""Input/output plumbing of the trained detector: letterbox placement, box decoding, sidecar settings."""

from __future__ import annotations

import json
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from trinetra.pipeline.detection import OnnxSpermDetector, letterbox


def _frame(h: int = 480, w: int = 640) -> np.ndarray:
    return np.random.default_rng(0).integers(0, 255, (h, w, 3), dtype=np.uint8)


class TestLetterbox:
    def test_native_shape_needs_no_padding(self):
        blob, r, left, top = letterbox(_frame(), 480, 640)
        assert blob.shape == (1, 3, 480, 640) and blob.dtype == np.float32
        assert (r, left, top) == (1.0, 0, 0)

    def test_square_input_pads_above_the_frame(self):
        # All vertical padding above: the bottom edge stays where the model saw it in training.
        frame = _frame()
        blob, r, left, top = letterbox(frame, 640, 640)
        assert (r, left, top) == (1.0, 0, 160)
        assert np.allclose(blob[0, :, :160], 114 / 255)
        assert np.allclose(blob[0, :, 160:], frame[:, :, ::-1].transpose(2, 0, 1) / 255.0)


class _FakeSession:
    def __init__(self, out: np.ndarray) -> None:
        self.out = out

    def run(self, _names, _feeds):
        return [self.out]


def _detector_with_output(out: np.ndarray, in_h: int, in_w: int) -> OnnxSpermDetector:
    det = OnnxSpermDetector.__new__(OnnxSpermDetector)
    det.available, det.conf, det.iou, det.in_h, det.in_w = True, 0.25, 0.5, in_h, in_w
    det._session, det._input = _FakeSession(out), SimpleNamespace(name="images")
    det._tophat_se = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
    return det


class TestDecode:
    def test_boxes_map_back_to_frame_coordinates(self):
        # One 20×20 box at network (320, 400) in a 640×640 input = frame (320, 240) after the 160 px top pad.
        out = np.zeros((1, 5, 3), np.float32)
        out[0, :, 0] = (320, 400, 20, 20, 0.9)
        out[0, :, 1] = (100, 100, 20, 20, 0.1)  # below conf: dropped
        dets = _detector_with_output(out, 640, 640).detect(np.zeros((480, 640), np.uint8), 7)
        assert len(dets) == 1
        d = dets[0]
        assert (d.x, d.y, d.w, d.h) == (310, 230, 20, 20)
        assert d.frame_index == 7 and d.score == pytest.approx(0.9)


class TestSidecar:
    def test_settings_come_from_the_sidecar(self, tmp_path):
        (tmp_path / "m.json").write_text(json.dumps({"conf": 0.425, "iou": 0.6}))
        det = OnnxSpermDetector(tmp_path / "m.onnx")
        assert (det.conf, det.iou) == (0.425, 0.6)
        assert OnnxSpermDetector(tmp_path / "m.onnx", conf=0.3).conf == 0.3  # an explicit argument wins

    def test_defaults_without_a_sidecar(self, tmp_path):
        det = OnnxSpermDetector(tmp_path / "m.onnx")
        assert (det.conf, det.iou) == (0.25, 0.5) and det.settings == {}
