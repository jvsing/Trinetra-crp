"""The tracking measures in scripts/eval_tracking.py, checked on hand-worked cases."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("eval_tracking", ROOT / "scripts" / "eval_tracking.py")
et = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(et)

A, B = (0, 0, 10, 10), (50, 50, 10, 10)


def test_perfect_tracking():
    frames = [([("g1", A), ("g2", B)], [(1, A), (2, B)])] * 4
    assert et.clear_mot(frames) == {"mota": 1.0, "id_switches": 0, "fn": 0, "fp": 0, "gt": 8}
    assert et.idf1(frames) == 1.0


def test_one_id_switch():
    # g1 is followed by hypothesis 1 for two frames, then by hypothesis 3 for two frames.
    frames = [([("g1", A)], [(1, A)])] * 2 + [([("g1", A)], [(3, A)])] * 2
    r = et.clear_mot(frames)
    assert (r["id_switches"], r["fn"], r["fp"]) == (1, 0, 0)
    assert r["mota"] == pytest.approx(1 - 1 / 4)
    assert et.idf1(frames) == pytest.approx(2 * 2 / (4 + 4))  # g1 pairs with one hypothesis for 2 of 4 frames


def test_misses_and_false_positives():
    frames = [([("g1", A)], [(1, B)]), ([("g1", A)], [(1, A)])]
    r = et.clear_mot(frames)
    assert (r["fn"], r["fp"], r["id_switches"]) == (1, 1, 0)
    assert r["mota"] == pytest.approx(1 - 2 / 2)


def test_existing_match_kept_over_a_better_newcomer():
    # g1 matched to 1 keeps it while IoU >= 0.3, even when hypothesis 2 overlaps it exactly.
    shifted = (2, 0, 10, 10)
    frames = [([("g1", A)], [(1, A)]), ([("g1", A)], [(1, shifted), (2, A)])]
    r = et.clear_mot(frames)
    assert (r["id_switches"], r["fp"]) == (0, 1)


def test_oracle_input_tracks_a_static_object_without_switches():
    boxes = {f: [(10, 10, 8, 8)] for f in range(0, 50, 5)}
    for model in et.MODELS:
        tracks = et.run_tracker(boxes, model, 25)
        assert len(tracks) == 1 and tracks[0].length == 10
