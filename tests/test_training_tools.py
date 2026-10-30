"""The training-side tools: dataset helpers in kaggle_train.py and the scorer in score_runs.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pytest

from trinetra.pipeline import metrics as M
from trinetra.pipeline.preprocessing import stack_temporal

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "training" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


kt = _load("kaggle_train")
sr = _load("score_runs")


class TestTemporalInput:
    def test_training_and_app_build_the_same_stack(self):
        rng = np.random.default_rng(1)
        prev, cur, nxt = (rng.integers(0, 255, (48, 64), dtype=np.uint8) for _ in range(3))
        a, b = kt.stack_temporal(prev, cur, nxt), stack_temporal(prev, cur, nxt)
        assert a.shape == (48, 64, 3) and np.array_equal(a, b)
        assert np.array_equal(a[:, :, 0], prev) and np.array_equal(a[:, :, 2], nxt)  # B = t-k, R = t+k

    def test_app_accepts_colour_frames(self):
        frame = np.full((8, 8, 3), 100, np.uint8)
        assert np.array_equal(stack_temporal(frame, frame, frame), np.full((8, 8, 3), 100, np.uint8))


class TestPseudoLabels:
    HW = (480, 640)

    def test_keeps_confident_consistent_interior_boxes(self):
        good = [100, 100, 120, 120, 0.9, 0]
        cur = [good, [300, 300, 320, 320, 0.9, 0],   # confident but seen in no neighbour: ambiguous
               [400, 200, 420, 220, 0.45, 0],         # between conf and tau_hi: ambiguous
               [0, 200, 15, 220, 0.9, 0]]             # centred in the border band: ignored
        prev = [[104, 100, 124, 120, 0.8, 0]]         # 4 px away: consistent
        kept, drop = kt.keep_pseudo_boxes(cur, prev, [], conf=0.4, tau_hi=0.55, image_hw=self.HW)
        assert kept == [good]
        assert drop  # 2 of 3 interior candidates are ambiguous (> 20 %)

    def test_fast_swimmers_within_ten_px_count_as_consistent(self):
        cur, nxt = [[100, 100, 120, 120, 0.9, 0]], [[108, 100, 128, 120, 0.9, 0]]  # moved 8 px
        kept, drop = kt.keep_pseudo_boxes(cur, [], nxt, conf=0.4, tau_hi=0.55, image_hw=self.HW)
        assert len(kept) == 1 and not drop
        kept, _ = kt.keep_pseudo_boxes(cur, [], nxt, conf=0.4, tau_hi=0.55, image_hw=self.HW, radius=6)
        assert kept == []

    def test_clip_sampling_stays_clear_of_the_ends(self):
        idx = kt.clip_sample_indices(1500, 12, 10)
        assert len(idx) == 12 and idx[0] == 10 and idx[-1] == 1489
        assert kt.clip_sample_indices(15, 12, 10) == []

    def test_patients_come_from_clip_names(self):
        assert kt.clip_patient("16_0_30.mp4") == "16"


class TestDatasetHelpers:
    def test_native_onnx_shape(self):
        assert kt.native_hw(640) == (480, 640)
        assert kt.native_hw(1024) == (768, 1024)
        with pytest.raises(ValueError):
            kt.native_hw(960)  # 720 px is not a multiple of the stride

    def test_label_files_with_and_without_track_ids(self, tmp_path):
        f = tmp_path / "x.txt"
        f.write_text("ckz3v 1 0.5 0.5 0.1 0.1\n0 0.2 0.2 0.05 0.05\nbad line\n")
        rows = kt.read_labels(f)
        assert rows[0] == (1, 0.5, 0.5, 0.1, 0.1, "ckz3v") and rows[1][5] is None and len(rows) == 2

    def test_frame_numbers_from_any_label_name(self):
        assert kt.frame_of("11_frame_700_with_ftid") == 700 and kt.frame_of("11_frame_5.jpg") == 5

    def test_brightness_check_flags_and_clamps(self):
        vid = lambda split, mean: {"split": split, "grey": {"mean": mean, "std": 20.0}}  # noqa: E731
        check = kt.brightness_check({"a": vid("train", 100.0), "b": vid("train", 120.0), "c": vid("val", 150.0)})
        assert check["outside_train_range"] == {"c": ["mean"]}
        assert check["hsv_v_auto"] == 0.3  # 9 % spread, raised to the floor


class TestScorer:
    def _random_frames(self, n=6, seed=0):
        rng = np.random.default_rng(seed)
        boxes, gts = {}, {}
        for f in range(n):
            g = [[float(x), float(y), 18.0, 18.0, 0, f"t{i}"] for i, (x, y) in enumerate(rng.uniform(0, 600, (12, 2)))]
            p = [((int(r[0] + rng.normal(0, 3)), int(r[1] + rng.normal(0, 3)), 18, 18), float(rng.uniform(0.05, 1)), 0)
                 for r in g[:10]]
            p += [((int(x), int(y), 18, 18), float(rng.uniform(0.05, 1)), 0) for x, y in rng.uniform(0, 600, (4, 2))]
            boxes[str(f)], gts[str(f)] = p, g
        return boxes, gts

    @pytest.mark.parametrize("margin", [0, 20])
    def test_fast_sweep_equals_the_app_metric(self, margin):
        boxes, gts = self._random_frames()
        table = sr.outcome_table(boxes, gts, (480, 640), margin)
        for conf in (0.05, 0.3, 0.6, 0.9):
            fast = sr.at_threshold(table, conf)
            ref = M.evaluate_detections({f: [(b, s) for b, s, _ in bs if s >= conf] for f, bs in boxes.items()},
                                        {f: [g[:4] for g in rows] for f, rows in gts.items()}, 0.3,
                                        border_margin=margin, image_hw=(480, 640))
            assert fast["f1"] == pytest.approx(ref["f1"] or 0.0)
            assert fast["count_mae"] == pytest.approx(ref["count_mae"])

    def test_decision_rule(self, monkeypatch):
        monkeypatch.setattr(sr, "seed_noise", lambda: None)  # independent of any recorded E1/E2 runs

        def val(*f1s):
            return {"macro": {"f1_interior": float(np.mean(f1s))},
                    "per_video": {v: {"interior": {"f1": x}} for v, x in zip(("13", "22", "52"), f1s)}}

        ref = val(0.80, 0.80, 0.80)
        assert sr.decide(val(0.83, 0.82, 0.80), ref, costly=False)["keep"]       # +0.017, 2 of 3 better
        assert not sr.decide(val(0.83, 0.82, 0.80), ref, costly=True)["keep"]    # below the 0.02 gate
        assert not sr.decide(val(0.86, 0.80, 0.79), ref, costly=False)["keep"]   # only 1 of 3 better


def test_valtest_images_skip_disk_cache_files(tmp_path):
    for split in ("val", "test", "train"):
        d = tmp_path / split / "images"
        d.mkdir(parents=True)
        for name in (f"{split}_frame_0.jpg", f"{split}_frame_0.npy", f"{split}_frame_5.png"):
            (d / name).write_bytes(b"")
    names = [p.name for p in kt.valtest_images(tmp_path)]
    assert names == ["test_frame_0.jpg", "test_frame_5.png", "val_frame_0.jpg", "val_frame_5.png"]
