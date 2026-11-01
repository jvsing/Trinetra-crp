# Tracking evaluation: does a constant-velocity motion model help?

Plan: `docs/final plan.md` §8 (Phase 7). Script: `python scripts/eval_tracking.py`, which writes every
number below to `docs/tracking-evaluation.json`. Measured 2026-11-01.

## Setup

* **Change tested:** `CentroidTracker(motion_model="constant_velocity")` matches each track against
  its predicted position (last position plus a velocity smoothed with α = 0.5, capped at
  `max_distance`) instead of its last position. The default is `"none"`.
* **Data:** the six VISEM-Tracking videos whose ground truth, with track IDs, every Kaggle session
  exports: 11, 13, 22, 52, 60, 82 (every 5th frame, the app's 10 fps sampling; 1,764 frames, 343 GT
  tracks). The plan named the motile videos 12, 14 and 47, but they are not on disk and Zenodo serves
  no byte ranges. Video 22 is the motile one here (a quarter of its steps move more than 6 px).
* **Inputs:** *oracle*, the GT boxes themselves, which isolates association; and *model*, E1's
  detections at its val threshold (conf 0.1, NMS 0.5). E1 never trained on these videos.
* **Measures:** MOTA, IDF1 and ID switches, boxes matched at IoU ≥ 0.3 (the detection metric's
  threshold). `max_missed` = 2, as in the app. motmetrics 1.4.0 does not run on NumPy 2, so the
  measures are computed in the script and checked by `tests/test_tracking_eval.py`.

## Results at the app's setting (`max_distance` 25 px)

| Input | Motion model | ID switches (6 videos) | Mean IDF1 | Mean MOTA |
|---|---|---|---|---|
| oracle | none | **35** | **0.966** | 0.999 |
| oracle | constant velocity | 47 | 0.961 | 0.999 |
| model (E1) | none | **259** | **0.768** | 0.697 |
| model (E1) | constant velocity | 307 | 0.748 | 0.696 |

IDF1 per video (11 / 13 / 22 / 52 / 60 / 82):

| Input | none | constant velocity |
|---|---|---|
| oracle | 0.986 / 0.983 / 0.994 / 0.985 / 0.905 / 0.944 | 0.975 / 0.997 / 0.951 / 0.985 / 0.905 / 0.952 |
| model | 0.743 / 0.827 / 0.844 / 0.687 / 0.733 / 0.776 | 0.688 / 0.818 / 0.802 / 0.672 / 0.737 / 0.769 |

At 15 px and 35 px the picture is the same. Constant velocity has more ID switches on model boxes
(521 vs 425 at 15 px, 293 vs 252 at 35 px) and on oracle boxes at 15 px (300 vs 235); only oracle at
35 px has fewer (21 vs 26). Its IDF1 on the motile video 22 is lower at every distance.
It helps on video 13 with oracle input, where IDF1 rises from 0.983 to 0.997.

## Decision

The rule was: switch the default only if ID switches fall **and** IDF1 does not drop on any video.
Both fail, so **the default stays `"none"`** and `max_distance` stays 25 px. The motion model stays
in the code as an option.

A likely reason: at 10 fps most VISEM heads wobble or swim in curves, so the last step's velocity
points the wrong way about as often as the right way, and centroid jitter on near-static sperm
(15 of 20 videos) turns into a spurious velocity.

## What the motility stage sees

Median VCL / VSL (px/s) of tracks with ≥ 5 points, `max_distance` 25, motion model `none`:

| Video | GT tracks | Tracker on oracle boxes | Tracker on model boxes |
|---|---|---|---|
| 11 | 2.2 / 2.1 | 2.3 / 2.3 | 4.3 / 2.0 |
| 13 | 15.7 / 8.6 | 14.1 / 8.5 | 13.2 / 7.7 |
| 22 | 69.3 / 30.7 | 68.7 / 33.6 | 56.6 / 14.4 |
| 52 | 2.4 / 1.3 | 2.2 / 1.1 | 5.1 / 1.2 |
| 60 | 10.3 / 5.1 | 11.4 / 6.5 | 22.2 / 10.9 |
| 82 | 1.8 / 1.3 | 1.8 / 1.5 | 5.4 / 2.4 |

On oracle boxes the tracker reproduces the GT motion closely. On model boxes, box jitter inflates
VCL for slow sperm (videos 11, 52, 82: about 2–3× GT) and broken tracks shorten VSL on the fast
video 22 (14 vs 31). The motility thresholds in px/s should be read with that bias in mind; it comes
from detection, not from the choice of motion model.
