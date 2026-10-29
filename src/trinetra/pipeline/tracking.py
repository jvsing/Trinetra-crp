"""Multi-object tracking and trajectory metrics (spec §15, §17, §18).

``CentroidTracker`` links detections frame-to-frame by greedy nearest-centroid
matching (globally sorted by distance) within ``max_distance`` pixels, and
tolerates up to ``max_missed`` missing frames before closing a track.

Velocities are in **pixels / second** — no microscope calibration is available,
so µm/s is never reported (spec §17).
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

from .detection import Detection


@dataclass
class TrackPoint:
    frame_index: int
    t: float
    x: float
    y: float
    det: int  # index into the flat detection list


@dataclass
class Track:
    id: int
    points: list[TrackPoint] = field(default_factory=list)
    missed: int = 0
    metrics: dict = field(default_factory=dict)
    motility_class: str | None = None

    @property
    def length(self) -> int:
        return len(self.points)

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("missed")
        return d


class CentroidTracker:
    def __init__(self, max_distance: float = 25.0, max_missed: int = 2) -> None:
        self.max_distance = max_distance
        self.max_missed = max_missed
        self._active: list[Track] = []
        self._closed: list[Track] = []
        self._next_id = 1

    def update(self, detections: list[tuple[int, Detection]], frame_index: int, t: float) -> None:
        """``detections`` is ``[(flat_index, Detection), ...]`` for one frame."""
        pairs = []
        for ti, tr in enumerate(self._active):
            last = tr.points[-1]
            for di, (_, d) in enumerate(detections):
                dist = math.hypot(d.cx - last.x, d.cy - last.y)
                if dist <= self.max_distance:
                    pairs.append((dist, ti, di))
        pairs.sort()
        used_t: set[int] = set()
        used_d: set[int] = set()
        for _, ti, di in pairs:
            if ti in used_t or di in used_d:
                continue
            used_t.add(ti)
            used_d.add(di)
            flat, d = detections[di]
            tr = self._active[ti]
            tr.points.append(TrackPoint(frame_index, t, d.cx, d.cy, flat))
            tr.missed = 0
        still_active = []
        for ti, tr in enumerate(self._active):
            if ti not in used_t:
                tr.missed += 1
            (still_active if tr.missed <= self.max_missed else self._closed).append(tr)
        self._active = still_active
        for di, (flat, d) in enumerate(detections):
            if di not in used_d:
                self._active.append(Track(id=self._next_id, points=[TrackPoint(frame_index, t, d.cx, d.cy, flat)]))
                self._next_id += 1

    def finish(self) -> list[Track]:
        tracks = self._closed + self._active
        self._closed, self._active = [], []
        return sorted(tracks, key=lambda tr: tr.id)


def _smooth(points: list[TrackPoint], window: int = 3) -> list[tuple[float, float]]:
    """Centred moving average to suppress centroid jitter before measuring path length."""
    if len(points) < window:
        return [(p.x, p.y) for p in points]
    half = window // 2
    out = [(points[0].x, points[0].y)]  # endpoints are kept fixed so the path is not shortened
    for i in range(1, len(points) - 1):
        lo, hi = max(0, i - half), min(len(points), i + half + 1)
        out.append((sum(p.x for p in points[lo:hi]) / (hi - lo), sum(p.y for p in points[lo:hi]) / (hi - lo)))
    out.append((points[-1].x, points[-1].y))
    return out


def compute_track_metrics(track: Track) -> dict:
    """CASA-style kinematics in pixel units.

    * path_length  (px)   — Σ distance along the smoothed trajectory
    * displacement (px)   — straight-line distance first → last point
    * straightness        — displacement / path_length, clamped to [0, 1]; 0 if path is 0
    * VCL (px/s)          — curvilinear velocity = path_length / duration
    * VSL (px/s)          — straight-line velocity = displacement / duration
    * max_speed (px/s)    — max per-step speed on the smoothed trajectory
    """
    pts = track.points
    if len(pts) < 2:
        return {
            "track_length": len(pts), "duration_s": 0.0, "path_length": 0.0, "displacement": 0.0,
            "straightness": 0.0, "vcl": 0.0, "vsl": 0.0, "max_speed": 0.0,
        }
    xy = _smooth(pts)
    path = sum(math.dist(xy[i - 1], xy[i]) for i in range(1, len(xy)))
    displacement = math.dist((pts[0].x, pts[0].y), (pts[-1].x, pts[-1].y))
    duration = pts[-1].t - pts[0].t
    max_speed = 0.0
    for i in range(1, len(xy)):
        dt = pts[i].t - pts[i - 1].t
        if dt > 0:
            max_speed = max(max_speed, math.dist(xy[i - 1], xy[i]) / dt)
    return {
        "track_length": len(pts),
        "duration_s": round(duration, 4),
        "path_length": round(path, 3),
        "displacement": round(displacement, 3),
        "straightness": round(min(1.0, max(0.0, displacement / path)) if path > 0 else 0.0, 4),
        "vcl": round(path / duration, 3) if duration > 0 else 0.0,
        "vsl": round(displacement / duration, 3) if duration > 0 else 0.0,
        "max_speed": round(max_speed, 3),
    }
