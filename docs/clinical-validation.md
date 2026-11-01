# Motility and morphology against the laboratory

Scripts: `python scripts/validate_clinical.py` (writes `docs/clinical-validation.json`) and
`python scripts/calibrate_motility.py` (writes `docs/motility-calibration.json`). Measured 2026-11-01.

## Setup

* **App:** default settings, unchanged (trained detector, 10 fps, 300 frames, LLM off), run on each of
  the 20 VISEM-Tracking videos (`VISEM_Tracking_Train_v4/Train/<id>/<id>.mp4` from the Kaggle copy of
  the dataset, kept in git-ignored `data/raw/visem_videos/`).
* **Laboratory:** `semen_analysis_data_Train.csv` from the VISEM-Tracking release: WHO manual semen
  analysis of each participant's whole sample (progressive, non-progressive and immotile %, normal
  spermatozoa %). Kept in git-ignored `data/raw/visem_clinical/`.
* **Cautions:** the app sees one 30-second clip, the laboratory the whole sample. The detector trained
  on 17 of the 20 videos (all but 11, 14, 38); the motility and morphology rules were never fitted to
  them.

## Results (20 participants)

| Measure | Pearson r | Mean \|app − lab\| | Mean bias (app − lab) |
|---|---|---|---|
| Progressive motility (%) | 0.667 | 12.1 pp | +9.2 pp |
| Non-progressive motility (%) | 0.488 | 10.4 pp | −7.8 pp |
| Immotile (%) | 0.708 | 13.2 pp | −1.4 pp |
| Normal morphology (%) | 0.078 | 14.1 pp | +13.9 pp |

* **Motility follows the laboratory** in rank (r 0.67–0.71 for progressive and immotile) but is about
  10–13 percentage points off per class, calling more sperm progressive and fewer non-progressive.
  The largest gaps are videos with few usable tracks (23 and 29: 10 and 11 tracks) and videos 35 and
  47, where the clip shows many more progressive swimmers than the laboratory reported.
* **Detection and tracking are not the main source.** On the six videos with exported track IDs (11,
  13, 22, 52, 60, 82) the app agrees with the same rules applied to the expert tracks: progressive
  r 0.976, mean difference 2.2 pp (non-progressive 6.3 pp, immotile 6.8 pp).
* **Fitting the thresholds barely helps.** Each participant was scored with thresholds fitted on the
  other 19 (grid of 875 settings). Mean error over the three classes: default 11.9 pp, fitted and
  left-out 10.95 pp, fitted in sample 9.8 pp. A wider grid fitted better in sample (9.35) but did worse
  left-out (11.27). A gain under 1 pp on 20 participants is not distinguishable from chance, so **the
  app keeps its thresholds** (immotile VSL < 4 and VCL < 12 px/s; progressive VSL ≥ 20 px/s and
  straightness ≥ 0.5).
* **Morphology does not match**, as expected: the app's normal-like share averaged 16.3 % against the
  laboratory's 2.4 % normal, with no relationship (r 0.078). The laboratory grades stained smears at
  about 1000× by strict head, midpiece and tail criteria; a head in a 640×480 phase-contrast video is
  10–60 px and its tail is barely visible. The categories describe image shape only.
