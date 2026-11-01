
# Final plan: a better sperm detector, measured honestly

Date: 2026-10-29 · Branch: `refactor/real-model-clean-layout` · Status: **proposal; nothing in it has been run yet**

This plan turns three research reports into one sequence of work. The user reads it first and
decides whether to start. An implementing agent then follows it phase by phase and **stops for
the user's approval at the end of every phase**.

**How numbers are labelled.**
- *Measured* numbers come from a file in the repo, a script in the research folder, or a cited paper. The source is given next to them.
- *Estimate* means my own reasoning or arithmetic. Targets in §11 are goals, not results.
- Research files are in `…\scratchpad\research\` (session scratchpad), shortened here as
  - **R0** `00_context.md`
  - **R1** `01_dataset.md`: dataset facts and error analysis; scripts in `dataset_work\scripts\`
  - **R2** `02_paper.md`: DeepSperm
  - **R3** `03_related_work.md`: VISEM-Tracking literature and small-object detection

Jargon, defined once:
- **F1@0.3**: the app's metric. Predictions and annotations are paired one-to-one when their boxes overlap with IoU ≥ 0.3; F1 is the harmonic mean of precision and recall.
- **IoU**: intersection-over-union of two boxes.
- **AP50**: average precision at IoU 0.5.
- **mAP50-95**: AP averaged over IoU 0.5–0.95.
- **Count MAE**: mean absolute error of the per-frame count.
- **Letterbox**: fitting a frame into the network's input rectangle with grey padding.
- **DDP**: PyTorch distributed data-parallel, here one process per GPU.
- **conf**: the confidence threshold.

---

## 1. Executive summary

### Where we are

The shipped detector is YOLO11s v7 (`weights/sperm_yolo11s.onnx`). On held-out frames 700–1399 of
video 11 (every 5th frame), `weights/evaluation.json` gives:

| P | R | F1@0.3 | AP | Count MAE | CPU |
|---|---|---|---|---|---|
| 0.744 | 0.861 | **0.798** | 0.752 | 5.86 | 162 ms/frame |

- On the same frames the classical baseline scores F1 0.712.
- The Ultralytics validator on the whole of video 11 gives mAP50 0.635 and mAP50-95 0.180 (`training/runs/v7/metrics.json`).

### What limits us, ranked by measured effect

All rows are on the video-11 held-out frames, from R1 §3 and §5.

| # | Limit | Evidence | Fixable without retraining? |
|---|---|---|---|
| 1 | **Inference bug.** The app centres the 640×480 frame in a 640×640 tensor. Sperm within 20 px of the bottom edge are then found 33 % of the time, against 98 % when the frame sits flush with the bottom. | Bottom-edge recall 0.330 → 0.982; F1 0.798 → 0.821 (R1 §3a) | **Yes** |
| 2 | **Wrong operating point.** conf 0.25 over-counts. | With fix 1: F1 0.847 and count MAE 2.61 at conf 0.45 (R1 §3a table) | **Yes** |
| 3 | **Border labelling convention.** Annotators mostly skipped half-visible objects. | 545–778 false positives (FP) at the border, about half of the remaining errors. F1 0.881 if a 20 px band is ignored in both annotations and predictions (R1 §3b–c) | Scoring policy (see §4.5) |
| 4 | **Class merge broke clusters.** One big "cluster" box and the single heads inside it are both labelled `sperm`. | Cluster recall 0.000 (280 false negatives (FN)), plus 119–221 FP on heads inside clusters (R1 §3b–c) | No: retrain with 3 classes |
| 5 | **Round cells and debris.** | 234–457 interior FP from 17 fixed locations. Their scores overlap true sperm, so no threshold removes them (R1 §3b) | No: data, temporal input, pseudo-labels |
| 6 | **Model selection on noise.** | Val = 2 sparse videos. Early stopping fired on a val spike at 73 % of peak learning rate (LR), and the no-mosaic phase never ran (R1 §4) | No: new protocol + fixed schedule |

**Measured not to matter:**
- NMS IoU: ≤ 0.004 F1 (R1 §3d).
- MP4 compression, colour, ONNX numerics (R1 §3a).
- Object size: < 1 % of boxes have a side under 8 px (R1 §2).

**Open question:** whether higher input resolution helps. The sources disagree (see §2); one decisive run (E6) settles it.

### End state and decisions

**Expected end state (targets, not results):**
- **Phase 0 (no training):** about F1 0.84–0.85 and count MAE about 2.6 on the continuity benchmark. These targets rest on direct measurements.
- **After retraining:** a model selected on a proper 3-video validation set and reported on 3 locked test videos. Continuity-benchmark target: F1 0.86–0.89. Clusters are detected as clusters.

**GPU budget (estimate):**
- About 11 GPU-hours on the central path, at most about 17 h if high resolution wins, plus about 4 h of optional runs.
- That is 5 Kaggle sessions of 2–4 h each. It fits easily in the quota: 28.5 h left this week, and 30 h from 2026-10-31 (§6).

**Decisions the user must make before Phase 1:**
1. Accept the **new split** (§4). Training drops from 17 to 14 videos. Only video 11 stays comparable with v7.
2. Accept the **border policy** (§4.5). The primary metric ignores a 20 px edge band, and the app reports an interior count next to the raw count.
3. Set the **CPU latency budget** (§7). I propose ≤ 300 ms/frame, about 90 s for a 300-frame analysis. This decides whether a 1024-px model or a 3-frame (temporal) model may ship.

---

## 2. Evidence map

| # | Finding | Source | What it means for us | Plan step |
|---|---|---|---|---|
| 1 | The centred letterbox loses bottom-edge objects. Bottom recall: 0.330 centred, 0.430 top-flush, 0.982 bottom-flush, 1.000 Torch rect. | R1 §3a table | Pipeline bug; no retraining needed | P0.1, P0.2 |
| 2 | `OnnxSpermDetector` reads only `shape[2]` as the input size, so it assumes a square input. | `detection.py` l.188 | A (480, 640) export would be letterboxed wrongly (scale 0.75) unless the code reads H and W | P0.1 |
| 3 | conf 0.40–0.45 beats 0.25 for F1 and count. The best conf for count transfers from frames 0–695 to 700–1395. | R1 §3d | Calibrate conf on held-out *calibration* data for every model | P0.3, §4.4 |
| 4 | NMS IoU 0.3–0.7 changes F1 ≤ 0.004. | R1 §3d | Keep 0.5. **Conflict:** R3 §3 suggests 0.7 for touching sperm; the measurement wins, but the free sweep stays | §4.4 |
| 5 | 778 border FP; 495 of 498 tiny FP are clipped edge boxes. Ignoring 20 px gives F1 0.881. | R1 §3b–c, §5.3; Huynh [S3] border/tail filter Det_Pr +0.07 | Labels are unreliable at the border. Score the interior as primary, and report full-frame too | §4.5, P0.4 |
| 6 | Cluster recall 0.000; F1 0.847 → 0.869 if cluster GT is excluded. | R1 §3c | Merging classes hurts. Test 3 classes | E3 |
| 7 | About 400 interior FP from 17 static spots; 15 of 20 videos are mostly immotile (median motion ≤ 0.25 px over 5 frames). | R1 §2, §3b | A "drop static objects" filter would delete real immotile sperm. Use data or temporal input instead | E9, E11, E13 |
| 8 | mAP50-95 is capped by label noise (2 px jitter, box conventions 17–31 px). Box biases are worth +0.01. | R1 §3e | Never decide on mAP50-95 | §4.3 |
| 9 | **Conflict on resolution.** R1 §3f: ×1.5 upscale *at inference* on the 640 model gives no F1 gain. R3 [S3]: training *and* testing at 1280 lifts Det_AP 0.743 → 0.794 on unseen VISEM videos. | R1 §3f vs R3 §2 | The probe used a model never trained at that scale, so it does not refute [S3]. Settle it with one run trained at 1024 | E6 |
| 10 | Val videos 14 and 38 carry 3.9 and 11.4 boxes/frame (test: 38.5). Val mAP50 0.89 at epoch 2; epoch-to-epoch swings up to 0.453. | R1 §2, §4; `results.csv` | Val cannot rank models. Build a new val set | §4.1 |
| 11 | Time-capped schedule: `time=3.0` stretches the LR over ~156 epochs; the run stopped at 73 % of peak LR, and `close_mosaic` never ran. | R1 §4; my check of `results.csv` (lr/pg0 peak 0.0295 at epoch 3, 0.0215 at the end) | Use fixed epochs, no `time`, no early stopping | E1 |
| 12 | `optimizer=auto` picks **MuSGD** (lr 0.01, momentum 0.9) above 10,000 iterations, but **AdamW** (lr 0.002 for 1 class) below. v7 had about 23,400 planned iterations, hence MuSGD (8 LR groups in `results.csv`). | Ultralytics `trainer.py` `build_optimizer` (R3 download `trainer.py.txt` l.1180–1190) | A 60-epoch run has about 3,900 iterations and would silently switch to AdamW. **Set the optimizer explicitly** | E1 |
| 13 | Most published VISEM-Tracking scores leak frames between splits. By video: mAP50 about 0.14; by time inside each video: 0.91; every 5th frame: 0.995. | R3 §1 [S2] | Compare only with video-disjoint results | §4, §11 |
| 14 | Video-to-video variance is large: precision 0.918 on video 82 vs 0.451 on video 60 [S10]; ours 0.870 val vs 0.635 test. | R3 §0, [S10] | One test video cannot resolve gains of a few points. Use 3 val + 3 test videos and a decision rule | §4 |
| 15 | 3-frame input in the RGB channels: AP50 51.2 → 76.9 on tiny objects [S12]; +0.044 mAP50 on YOLOv7-tiny [S15]; 3 frames best for sperm [S14]. | R3 §2 | The strongest untested lever; can also tell round cells from sperm | E9 |
| 16 | P2 head: +0.045 mAP50-95 on VISEM, but on a leaky split [S7]; +3.2 AP50 on VisDrone [S16]. There is no official `yolo11-p2.yaml`. | R3 §2, §4 | Same mechanism as higher resolution, at lower CPU cost. Run only if E6 wins | E10 |
| 17 | 336 + 166 unlabelled 30 s clips are in the same zip; self-training gives +1.3 to +3.4 AP on COCO [S24]. | R1 §1, R3 §2; Zenodo file list (`dl_zenodo\namelist.txt`) | More patients, which is our biggest data gap. Exclude clips from val/test patients | E11 |
| 18 | **Conflict on model size:** n ≈ l for sperm heads [S8]; v8x best for the sperm class [S5]. | R3 §4 | Measure n (for CPU) and, optionally, m | E7, E8 |
| 19 | DeepSperm: wide brightness/saturation augmentation (×0.5–1.5); 2-video training worst; validation leaks frames; Table 10 has copy errors. | R2 §2–4 | Try a stronger brightness and scale augmentation. Keep many training videos. Do not compare our mAP with theirs | E4, §10 |
| 20 | DDP works from a script with `device=[0,1]`. `rect` is forced off, batch must divide by the GPU count, and AutoBatch is refused. | R3 §4 [S20] | Use both T4s; measure the speed-up in the first run | §6 |
| 21 | Constant-velocity / mean-angle prediction for missed detections (DeepSperm follow-up). | R2 §5 tracking, §6 | `CentroidTracker` matches to the last position only | §8 |
| 22 | `copy_paste` is a no-op for box datasets; NWD loss gives no gain on sperm; RT-DETR has lower recall on unseen sperm videos. | R3 §0.7, §3, [S7], [S11], [S20] | Do not use | §10 |
| 23 | JPG vs MP4 frames: F1 0.822 vs 0.821. | R1 §3a | Training on the dataset JPGs and running the app on MP4 is fine | — |
| 24 | Touching pairs have recall 0.575 (n = 560). | R1 §3c | Not targeted directly; tracked in the error report | §9 T8 |
| 25 | DeepSperm plots a grey-level histogram per video (mean, std, skew; Fig. 1) and picks test videos spanning dark, middle and bright footage (§2.1). Our split was chosen by density, box size and class mix only. | DeepSperm paper (`r1_deep_sperm.pdf`) §2.1, Fig. 1 | Measure per-video brightness/contrast; check that val and test sit inside the train range; set E4's `hsv_v` from the measured spread | §4.1, E4, T7 |
| 26 | DeepSperm's annotators labelled a border sperm only if ≥ 50 % of its head was visible (§2.2). VISEM-Tracking states no rule. | DeepSperm §2.2 | A written border rule exists in the literature; our 20 px centre margin approximates it | §4.5 |
| 27 | DeepSperm's failure cases are occlusion, sperm-like artifacts and **blurry fast sperm** (§3.6, Fig. 12). | DeepSperm §3.6 | Temporal input could help or hurt fast sperm, which move between t−5 and t+5. Report recall by GT speed | E9, T8 |

**Kaggle facts I checked today (2026-10-29):**
- **Quota:** from the Kaggle API (`get_accelerator_quota`): 108,000 s allowed (30 h), 5,238 s used (1.46 h), refresh **2026-10-31 00:00 UTC**.
- **Inputs:** the Kaggle dataset `vlbthambawita/visemtracking` contains `VISEM_Tracking_Train_v4` *and* both unlabelled-clip folders (Kaggle API `list_dataset_tree_files`).
- **Session limit:** 12 h for GPU sessions, but only from secondary sources. Kaggle's own docs page did not render for my fetch. This plan keeps every session under 5 h, so the limit does not bind.
- **RAM:** no reliable figure. Secondary sources say about 29–30 GB. Session 1 logs it (§6.4).

---

## 3. Phase 0: fixes without retraining (local, 0 GPU-hours)

Do this first: it is cheap, and every number in it was measured on our data.

### P0.1 Correct letterbox placement and read the real input shape

File `src/trinetra/pipeline/detection.py`:

1. **Move the letterbox into a pure module-level function** so it can be tested without an ONNX session:
   `letterbox(bgr, in_h, in_w) -> (blob, r, left, top)`.
   - `r = min(in_h / h, in_w / w)`.
   - Put **all vertical padding above the image**: `top = in_h - nh`. This is the measured-safe placement for v7: bottom recall 0.982 against 0.330 centred (R1 §3a).
   - Keep horizontal padding centred. It is not measured, and VISEM frames need none.
   - Leave a comment that cites R1 §3a and explains why.
2. **Read both input dimensions** in `OnnxSpermDetector.__init__`:
   `self.in_h, self.in_w = int(shape[2]), int(shape[3])`.
   - If either is symbolic (a dynamic export), fall back to the `imgsz` entry in the ONNX metadata, or else to 480×640.
   - Replace `self.imgsz` everywhere.
3. `detect()` already subtracts `left`/`top` and divides by `r`, so the decode needs no change.

**Done when:**
- With the current square ONNX, the code reproduces R1's bottom-flush row: held-out P 0.753, R 0.904, F1 0.821 at conf 0.25.
- Tolerance ±0.003, because the MP4 decode path is identical.

### P0.2 Re-export v7 at the native 480×640 shape (the proper fix)

1. **Save the checkpoint first.**
   - `sperm_yolo11s.pt` currently exists only in the session scratchpad (`…\scratchpad\kaggle_v7\`).
   - Copy it to `data/work/v7/sperm_yolo11s.pt`, which is git-ignored. Alternatively, re-download it from the Kaggle v7 run output.
2. **Add `training/export_onnx.py`.** It runs on CPU anywhere Ultralytics is installed: a throwaway local venv, or a Kaggle CPU session (no GPU quota). It calls:
   `YOLO(pt).export(format="onnx", imgsz=(480, 640), opset=12, simplify=True, dynamic=False)`.
   Ultralytics accepts `imgsz` as (height, width) (export docs [U2]). 480 and 640 are both multiples of the stride, 32.
3. **Check parity before replacing anything.** Score the new ONNX with `training/evaluate.py`. Expectation (estimate):
   - about F1 0.818–0.822 at conf 0.25;
   - Torch rect on JPGs scored 0.818, and bottom-flush on JPGs 0.822 (R1 §3a);
   - bottom-edge recall ≥ 0.95.
   - Only then replace `weights/sperm_yolo11s.onnx`.
4. Static (480, 640) beats `dynamic=True`: it is simpler and needs no shape logic. Any upload with a different aspect ratio is letterboxed into it by P0.1.

**Done when:**
- The new ONNX has input `[1, 3, 480, 640]`.
- Its held-out F1 at conf 0.25 is ≥ 0.815.
- Bottom-edge recall is ≥ 0.95, printed by the diagnostic in P0.5.

### P0.3 Calibrate the confidence threshold on calibration frames, never on the scored frames

1. Add `--conf` and `--calibrate` to `training/evaluate.py`.
   - `--calibrate` sweeps conf from 0.05 to 0.80 in steps of 0.025 on **frames 0–695 (early split)** only.
   - It picks the conf with the highest F1. If two are within 0.003, it takes the one with the lower count MAE.
   - It then scores frames 700–1399 at that conf.
2. Early frames are the same video, but they are already the repo's tuning split for the classical baseline. R1 §3d shows the count-optimal conf transfers: on frames 0–695, conf 0.45 gives MAE 1.66 vs 4.60 at 0.25. This is the honest option until the new val videos exist.
3. Store the calibrated conf in a **sidecar file** `weights/sperm_yolo11s.json`:
   `{"conf": …, "iou": 0.5, "input_hw": [480, 640], "classes": ["sperm"], "temporal_offset_s": null, "border_margin_px": 20, "calibrated_on": "video 11 frames 0-695"}`.
   - `OnnxSpermDetector` reads it, falling back to its constructor defaults.
   - From then on, a new model brings its own settings.

**Expected** (measured with bottom-flush placement, R1 §3a; the rect export should match within about 0.005, estimate):

| Setting | P | R | F1 | Count MAE |
|---|---|---|---|---|
| Shipped (centred, 0.25) | 0.744 | 0.861 | 0.798 | 5.86 |
| Fixed placement, 0.25 | 0.753 | 0.904 | 0.821 | 7.47 |
| Fixed placement, 0.40 | 0.804 | 0.886 | 0.843 | 3.81 |
| Fixed placement, 0.45 | 0.822 | 0.873 | **0.847** | **2.61** |

Note that the placement fix *raises* the count error at conf 0.25 (7.47), because more objects are found. **Ship the two fixes together.**

### P0.4 Border policy in the metric (scoring, not a model change)

Add an optional border policy to `evaluate_detections` in `src/trinetra/pipeline/metrics.py`:
`border_margin: float = 0`, `image_size: tuple[int, int] | None = None`.

The rule is **match first, then ignore**, the same idea as COCO's "ignore" regions:
1. Match predictions to *all* GT as now.
2. A GT box whose centre lies within `border_margin` px of an edge is a *border GT*. It counts as neither a TP nor an FN, and a prediction matched to it is ignored.
3. An unmatched prediction counts as an FP only if its centre is in the interior.

This differs slightly from R1's "filter both lists first" rule, which produced the measured **0.881** at conf 0.45 (`q_bottom.py`). Expect a similar value, but record the new measurement. Do not copy 0.881.

`training/evaluate.py` writes **both** blocks to `weights/evaluation.json`:
- `"full_frame"`, the old metric, for continuity;
- `"interior_20px"`.

### P0.5 Diagnostics and tests

- **`evaluate.py --diagnostics`** prints GT recall for objects within 20 px of each side: top, bottom, left, right. That catches any future placement regression.
- **Tests:**
  - New `tests/test_detection_io.py`:
    - `letterbox` of a 480×640 frame into (480, 640) returns `r == 1`, `left == top == 0`, blob shape `(1, 3, 480, 640)`;
    - into (640, 640) it returns `top == 160`, `left == 0`;
    - decoding a fake `(1, 5, N)` output maps boxes back to frame coordinates exactly.
  - In `tests/test_pipeline_services.py`:
    - border policy: a prediction on an unlabelled border object is not an FP, an interior one is;
    - border GT does not count as an FN;
    - the sidecar JSON is read when present and ignored when absent.
- **Command:** `.venv\Scripts\python.exe -m pytest tests -q`.

### Phase 0 is done when

- `python training/evaluate.py --calibrate` reports full-frame held-out F1 ≥ 0.84 and count MAE ≤ 3.0 at the calibrated conf.
- `weights/evaluation.json`, `weights/MODEL_CARD.md` and `README.md` quote **only these newly measured numbers**, and say the model weights did not change.

---

## 4. Evaluation protocol redesign (the most important methodological fix)

### 4.1 New split, chosen from per-video statistics

Source: R1 §2 table and `training/runs/v7/data_summary.json`. Box counts are at stride 5, computed from `data_summary.json`.

| Role | Videos | Images | Boxes | Why these |
|---|---|---|---|---|
| **Test (locked)** | **11, 60, 82** | 888 | 24,590 (cluster 542, pinhead 786) | **11**: continuity with every past number; dense (38.5/frame), smallest boxes (17×18), the only clusters available for test. **60**: hard. Tariq & Prasad measured precision 0.451 on it [S10]; large boxes (27×28), pinheads 4.9 %. **82**: dense (30.6/frame), small boxes (19×19), easy in [S10] (0.918). 60 and 82 are also Tariq & Prasad's test videos, the closest published video-disjoint 1-class setup [S10], so a rough literature check becomes possible |
| **Val (selection + calibration)** | **13, 22, 52** | 876 | 19,321 (cluster 202, pinhead 994) | **13**: dense (42.6/frame), 78 tracks. **22**: small boxes (17×16, 58 % with a side under 16 px), like video 11. **52**: the most pinheads (19.5 %) plus clusters (5.6 %). Together: 163 tracks and 4.3× the boxes of the old val (4,517) |
| **Train** | the other 14: 12, 14, 15, 19, 21, 23, 24, 29, 30, 35, 36, 38, 47, 54 | 4,110 | 87,396 (cluster 3,625, pinhead 2,643) | Keeps the densest video (24: 66/frame, 49 % overlap), the main cluster sources (19, 24, 54) and the motile videos (12, 47) |

**Brightness check (evidence #25).** The split above was chosen by density, box size and class mix. Before Session S1 trains anything, the dataset builder records each video's grey-level mean, standard deviation and skew over its used frames, and writes them to `data_summary.json`. Then:
- If a val or test video lies outside the train videos' range of means (or of standard deviations), say so in `EXPERIMENTS.md`. Swap it with a train video of similar density and class mix only if that keeps the §4.1 reasons intact; otherwise keep it and flag it as a lighting-shift test.
- E4's brightness jitter is set from the measured spread (below), not guessed.

**Costs and accepted limits:**
- Training falls from 17 videos (115,472 boxes) to 14 (87,396). That is the price of trustworthy selection.
- v7 trained on 60, 82, 13, 22 and 52. **v7 can therefore only be compared on video 11.**
  - Experiment E1 (v7 settings on the new split) becomes the baseline for every decision.
  - A 3-video test set is still small. Per-video numbers are always shown; an optional second split (E14) can confirm the final gain.

### 4.2 What each set is used for

- **Train** fits the weights.
- **Val** is used for three things only:
  1. choosing the conf threshold for each model;
  2. deciding whether an experiment is kept;
  3. setting pseudo-label thresholds.

  Ultralytics' per-epoch val curve is shown for monitoring only, **never for early stopping or checkpoint choice**. We take `last.pt` after a fixed schedule.
- **Test** is computed for every run (it costs nothing). `training/score_runs.py` writes it to a separate `test_scores_sealed.json`, which nobody reads until Phase 6. The final report then shows test results for the E1 baseline, the final model and v7 (video 11 only).
- **Continuity benchmark:** video 11, frames 700–1399 every 5th, from the bundled MP4 through the app's ONNX path (`training/evaluate.py`). It is reported full-frame (old metric) *and* interior. The classical baseline is scored on the same frames.

### 4.3 Metrics

- **Primary:** **val macro F1@0.3, interior (20 px)**, at the model's own calibrated conf.
  - *Macro* means F1 is computed per video and then averaged, so dense video 13 does not dominate.
  - IoU 0.3 because box-size conventions differ by video (17–31 px, R1 §2). At IoU 0.5 a convention mismatch alone fails a match.
- **Secondary:**
  - interior AP50, threshold-free (our own evaluator);
  - count MAE at the calibrated conf;
  - per-class recall for clusters and pinheads (class-aware matching, 3-class models only);
  - full-frame F1;
  - recall of touching pairs.
- **Reported but never used for decisions:** Ultralytics mAP50 and mAP50-95. mAP50-95 is label-noise-bound (R1 §3e).

### 4.4 Threshold calibration

For each model:
1. Raw predictions on all val and test frames are exported from Kaggle (conf ≥ 0.05, class-agnostic NMS at IoU 0.5).
2. Locally, `score_runs.py` sweeps conf over 0.05–0.80 (step 0.025) and NMS IoU over {0.5, 0.6, 0.7} **on val**. It picks the pair with the highest val macro F1, breaking ties within 0.003 by lower count MAE.
3. That pair is frozen, then applied to the test videos and the continuity benchmark, and written into the model's sidecar JSON.

### 4.5 Border policy, and whether 0.881 is a real gain

**It is not a better detector.** The 0.881 figure removes border objects that annotators mostly did not label, together with the model's correct-but-unlabelled detections of them. It makes the score measure what the labels can support. Rules:

- **Applied the same way everywhere** by one function: GT and predictions, val and test, every model. Margin 20 px from the box centre (R1 §5.3).
- **Precedent (evidence #26).** DeepSperm's annotators labelled an edge sperm only if at least half its head was visible. A head is ~17–31 px wide, so a centre at least 20 px inside the frame means the head is essentially fully visible: our rule is a slightly stricter version of that written convention. Cite it in the report when justifying the policy.
- **Primary metric = interior.** Full-frame is always reported next to it, so the user can see the policy's effect separately from model gains. **A gain from the policy is never reported as a model improvement.**
- **In the app, tracking and motility keep every detection**, because sperm enter and leave through the edges. The runner (`runner.py`, count block near line 210) adds `interior_per_frame` next to `per_frame`. The report labels it "objects whose centre is ≥ 20 px from the edge", which is the count to compare with clinical counting. The raw count stays visible.
- **Training is unchanged.** Ultralytics has no ignore regions. Painting the band grey would create artificial edges.

### 4.6 Decision rule

Run-to-run noise is measured, not assumed. E1 and E2 differ only in the seed, so δ_seed = |val macro F1(E1) − val macro F1(E2)|.

A candidate is **kept** only if **all** of these hold:
1. Δ(val macro F1) ≥ **g**, where
   - **g = max(0.01, 2·δ_seed)** for changes that cost nothing in the app (classes, augmentation, pseudo-labels);
   - **g = max(0.02, 2·δ_seed)** for changes that cost CPU time or code complexity (1024 px, P2, temporal input, model m).
2. It improves at least **2 of the 3** val videos.
3. No val video gets worse by more than g.

**If δ_seed > 0.02**, single-seed comparisons cannot resolve the gains we expect. The finalists then get a second seed (+0.6–1.5 h each), and the decision uses the mean.

---

## 5. Experiment plan (staged greedy ablation)

**Why not a grid?** The factors below are classes (2) × augmentation (2) × resolution (2–3) × size (3) × temporal (2) × P2 (2) × pseudo-labels (2). That is 288 combinations, about 170 GPU-hours at 0.6 h each. Instead, each session tests one factor at a time against the current best recipe and carries the winners forward. The order is: cheapest and most certain first, the expensive and app-changing ones later, and the ones that build on a winner (P2 after resolution, the pseudo-label teacher after everything else) last.

### Common recipe for every run

Changes to `training/kaggle_train.py` (see T7):
- `ultralytics==8.4.191` pinned, the same as v7.
- `epochs=60`, **no `time`**, `patience=0`. In Ultralytics `EarlyStopping`, `patience or float("inf")` means 0 disables it ([U3], verified in source).
- `close_mosaic=10`.
- `optimizer="MuSGD", lr0=0.01, momentum=0.9, warmup_bias_lr=0.0`: exactly what `auto` chose for v7, now fixed (evidence #12). Linear LR to `lrf=0.01`.
- `batch=32` (16 per GPU), `device=[0,1]`, `cache="ram"`, `seed=0`.
- v7's augmentation: flips 0.5/0.5, hsv_h 0, hsv_s 0.2, hsv_v 0.3, scale 0.3, mosaic 1.0.
- **Keep `last.pt`.**
- Export raw predictions for val and test, then export ONNX at the native shape: (480, 640) for 640 models, (768, 1024) for 1024.

**Why 60 epochs:**
- v7's val stopped rising at about epochs 16–33, still at high LR (R1 §4). Training loss was still falling at epoch 46.
- 60 epochs with decay to 1 % of the LR, plus 10 no-mosaic epochs, completes the schedule at about 0.6 h per run (§6).
- All runs use the same 60 epochs, so comparisons are fair.

### Session S1: baseline, noise floor, labels, augmentation

| ID | Hypothesis | Exact change | Compared against | Cost (est.) | Gate |
|---|---|---|---|---|---|
| **E1** | Baseline on the new protocol, with a complete schedule | Common recipe, 1 class (merged, as in v7), new split | v7 on video 11 (continuity only) | 0.60 h | None. Reference for everything. Also expected to show whether the schedule fix alone helps on video 11, though fewer training videos confound that |
| **E2** | How noisy is one run? | E1 with `seed=1` | E1 | 0.60 h | Gives δ_seed and g (§4.6) |
| **E3** | Original 3 classes remove the cluster contradiction | Labels keep classes 0/1/2; `names: {0: sperm, 1: cluster, 2: pinhead}`; prediction and scoring stay class-agnostic for the primary metric | E1 | 0.60 h | Keep if the val gate passes, **or** if val macro F1 is within −0.005 of E1 *and* cluster recall (class-aware) is ≥ 0.3 on val (clusters are a functional need for counting) |
| **E4** | Wider scale and brightness jitter covers per-video box conventions and lighting | `scale=0.5`; `hsv_v` = the measured spread of per-video mean brightness relative to the overall mean (§4.1 brightness check), clamped to 0.3–0.5. 0.5 matches DeepSperm's exposure ×0.5–1.5 (R2 §2) | E1 | 0.60 h | g (zero-cost change) |

**How a 3-class model maps back to a sperm count in the app** (if E3 wins):
- Count `sperm` + `pinhead` as one sperm each.
- Report each `cluster` separately, as "K clusters (≥ 2 sperm each)".
- Optionally show an *estimated* number of heads per cluster: cluster box area ÷ the frame's median sperm-box area, clearly labelled as an estimate. A cluster's median box is 61×50 px against 17×18 px for a head in video 11 (`video_stats.json`).
- Never silently add clusters to the count.

**Session S1 total: 0.55 h overhead + 4 × 0.60 h = 2.95 h (estimate).**

**Recipe R1** = E1 plus every S1 change that passed its gate.

**S1 result (measured, 2026-10-30; `training/runs/EXPERIMENTS.md`).** No S1 change passed, so **R1 = E1**
(merged labels, v7 augmentation).
- E1 val macro interior F1 **0.906** (13: 0.963, 22: 0.966, 52: 0.788). Video 52 is the hard one.
- δ_seed = 0.0043, so g stays at the floor (0.01 / 0.02). Per video the seed alone moved video 52 by 0.015,
  more than g, so rule 3 can reject a real gain on one video by chance. Rule 3 stays as written; a
  candidate that fails only rule 3 on video 52 gets a second seed before it is dropped.
- E3 (three classes): −0.006, and cluster recall 0.00 on val, so both of its gates fail. Labels stay merged.
- E4 (scale 0.5, hsv_v 0.5): +0.0025, within noise. Dropped.
- The calibrated confidence ranged 0.10–0.275 across runs. The F1 curve is flat there, so the
  threshold choice costs little.

### Session S2: resolution (decisive) and model size

| ID | Hypothesis | Exact change | Compared against | Cost (est.) | Gate |
|---|---|---|---|---|---|
| **E5** | Control for R1 | R1 at 640 (skip it if R1 equals a single S1 run, which is already the control) | — | 0.60 h | — |
| **E6** | **Training and inference at higher resolution help on unseen videos** [S3] | R1 with `imgsz=1024`, exported at (768, 1024); `cache="disk"` (RAM, §6.4) | E5 | 1.52 h | **g for CPU-costing changes.** If Δ ≥ 0.03, also consider 1280 (E6b, 2.38 h) only for a YOLO11n student, since s at 1280 costs about 430 ms/frame (§7). If Δ < g, resolution is settled as *not a lever*, and P2 (E10) is skipped |
| **E7** | A 3.5× cheaper model is nearly as good [S8] | R1 with `yolo11n.pt` | E5 | 0.36 h | Make it the app default if val macro F1 ≥ E5 − 0.01 (CPU 0.6×) |
| **E8** *(optional)* | A bigger backbone tells round cells from heads better (estimate, R1 §5.5) | R1 with `yolo11m.pt` | E5 | 1.49 h | Needs ≥ +0.02 **and** fewer interior FP on val, to justify about 2× CPU |

**Why 1024 and not 960:** the app should feed frames unpadded.
- At 960 the native frame becomes 960×720, and 720 is not a multiple of the stride 32, so padding (and the placement problem) would return.
- 1024×768 and 1280×960 divide cleanly.
- Kalanidhi & Saini also used 1024 on VISEM [S9].

**Session S2 total: 0.55 + 0.60 + 1.52 + 0.36 = 3.03 h (+1.49 h if E8 runs).**

**Recipe R2** = winner of E5/E6 (and n vs s decided).

**S2 result (measured, 2026-10-31; `training/runs/EXPERIMENTS.md`).** R2 = R1 = E1 (YOLO11s at 640).
- E7 (YOLO11n): 0.899, −0.007. It is inside its own gate (≥ E1 − 0.01) but loses 0.034 on video 22, and the
  CPU budget is not tight (88 ms per frame for s), so s stays the default.
- E6 (1024): 0.900, −0.006, 1 of 3 videos better, against a gate of +0.02. Resolution is not a lever,
  so **E10 (P2 head) is skipped**, as planned.
- Cost: E6 needs about 2.1 h end to end (1.4–1.5 h training plus building the disk cache and validating at 1024),
  not 1.52 h. The first E6 run crashed after training (`.npy` cache files were read as images; fixed in
  42a3111) and was rerun in S2b. The Zenodo download took 239 s in S1 and 1,766 s in S2b, so plan with
  0.1–0.5 h of overhead per session.

### Session S3: temporal input; P2 only if resolution won

| ID | Hypothesis | Exact change | Compared against | Cost (est.) | Gate |
|---|---|---|---|---|---|
| **E9** | Motion separates sperm from static round cells and debris, and helps on small objects [S12, S15, S14] | 3-channel input (B, G, R) = grey frames (t−5, t, t+5), i.e. ±0.1 s at about 50 fps. Built offline as **PNG** (JPEG chroma subsampling would mix the channels). `hsv_h=0, hsv_s=0`; keep hsv_v. Ends of a clip repeat the edge frame. Same split and settings as R2 | R2 | 0.60 h at 640 / 1.52 h at 1024, plus about 0.1 h to build | g for CPU/complexity-costing changes, **and** interior FP on val must fall, **and** recall on the fastest third of GT objects (by track speed, evidence #27) must not drop by more than g |
| **E10** *(only if E6 won)* | Stride-4 features give the resolution gain at 640 cost | Custom `yolo11s-p2.yaml`: `yolo11.yaml` plus the extra upsample/concat with backbone layer 2 and a 4th Detect input, modelled on the official `yolov8-p2.yaml`. Built with `YOLO("yolo11s-p2.yaml").load("yolo11s.pt")` | E6 at 1024 and E5 at 640 | 0.80 h | Ship P2@640 instead of 1024 if it keeps ≥ 70 % of E6's gain over E5 |

**Why ±5 frames:**
- The training frames are already every 5th frame, so the neighbours are already extracted.
- The app samples at 10 fps (`runner.py` `sampling_fps = 10.0`), so for a 50 fps video the previous and next *sampled* frames are exactly t∓5.
- The app therefore needs no extra decoding.
- The offset is stored in the sidecar as `temporal_offset_s: 0.1`.

**Channel order must be identical in training and in the app.**
- Training stores (t−5, t, t+5) as the file's B, G, R. Ultralytics reverses BGR to RGB.
- The app builds the same BGR stack and applies its existing `[:, :, ::-1]`.
- One shared function (`stack_temporal`) and a unit test guard this.

**Session S3 total: 0.55 + 0.1 + 0.60…1.52 + (0.80) = 1.25–2.97 h.**

**Recipe R3** = R2 plus E9 or E10 if they won.

**S3 result (measured, 2026-10-31).** R3 = R2 = E1. E9 (temporal) scored 0.9075, +0.002 against a gate of
+0.02; interior background FP did not fall (603 vs 588). Recall rose on the fastest third of sperm
(0.952 vs 0.940) and fell on the slowest third (0.873 vs 0.892). The session took 1.02 h.

### Session S4: self-training on unlabelled clips

**E11.** Hypothesis: more patients, even pseudo-labelled, reduce patient-specific false positives and false negatives [S24, S29, S30].

**1. Pool of clips.**
- All 336 clips in `visem-extracted-30s-excluding-selected-20` (other participants).
- The 166 clips in `…selected-20-videos-excluding-first-30s`, **minus the 45 from val/test patients**:
  - 11 (7), 13 (10), 22 (13), 52 (5), 60 (5) and 82 (5), counted from the zip's file names;
  - this leaves **121**.
- Total 457 clips.

**2. Frames.** About 12 frames per clip, evenly spaced (avoid the first and last 5 frames), so about 5,500 images. The ±5 neighbours are decoded too.

**3. Teacher and keep rules.** The teacher is the R3 model. A pseudo box is kept only if:
- its score is ≥ τ_hi = val-calibrated conf + 0.15 (capped at 0.7);
- the teacher also finds a box within **10 px** of its centre, with score ≥ the calibrated conf, at t−5 or t+5 (temporal consistency). *Changed from 6 px in Phase 1:* with the v7 teacher at conf 0.4 on 30 video-11 frames, 6 px marked 5.4 % of candidates inconsistent (5 of 30 images dropped), 10 px marked 1.0 % (none dropped). The difference is mostly sperm swimming 6–10 px in 0.1 s, which 6 px would teach as background;
- its centre is ≥ 20 px from the edge, which mimics the annotators' habit.

**4. Drop ambiguous images.** Drop an image if more than 20 % of its candidate boxes are ambiguous: scored between the calibrated conf and τ_hi, or inconsistent over time. Ultralytics cannot ignore boxes, so such objects would otherwise be taught as background.
- *Measured in Phase 1 (v7 teacher, conf 0.4):* the share of candidates scored between conf and τ_hi was 10 % on video-11 frames 100–1300 but 18–21 % on frames 10–69. The 20 % cut is therefore close to the typical value and may drop whole clips. `pseudo_stats.json` records the drop rate; if more than half the images are dropped, rerun with `max_ambiguous=0.3` rather than accept a tiny pseudo set.
- *Teacher:* datasets cannot be attached to API-started Kaggle sessions, so a teacher from an earlier session cannot be loaded. S4 retrains the R3 recipe as its first experiment and uses it as the teacher in the same session (+0.6–1.5 h; budget below excludes this).

**5. Train the student.** Start from COCO weights. Train on the 4,110 human-labelled images plus the pseudo images, using R3's settings. Only one round.

**Compared against:** R3. **Gate:** g for zero-cost changes.

**Cost:**

| | Teacher inference (est.) | Training (est.) | Overhead | Session total |
|---|---|---|---|---|
| 640 | 0.25 h | 1.31 h | 0.55 h | 2.11 h |
| 1024 | 0.25 h | 3.34 h | 0.55 h | 4.14 h |

If R3 is temporal, the pseudo images are temporal stacks too, built from the same decoded neighbours.

**S4 result (measured, 2026-10-31).** The teacher E11T reproduced E1 exactly (same seed, identical
scores). Pseudo-labelling kept 2,425 of 5,484 frames (56 % dropped as ambiguous; 127,817 boxes) in 21 min.
The student E11 scored 0.9111, +0.005 against a gate of +0.01, with 2 of 3 videos better: not kept, so
R4 = E1 for now. Recall rose in every speed third and misses with no candidate fell by a quarter (849 to
634); interior background FP did not fall (583 vs 588). The drop rate is above half, so step 4's rerun at
`max_ambiguous=0.3` applies (about 2.5 h, needs approval). The session took 2.37 h.

**S4b result (measured, 2026-11-01).** At `max_ambiguous=0.3` the filter kept 4,176 pseudo images (24 %
dropped; 247,729 boxes). The student E11b scored 0.9042 (-0.002 vs E1, -0.007 vs E11; video 52 -0.012) and
interior background FP rose (634 vs 588). Self-training is not kept: **R4 = E1**, the final recipe for S5.
The session took 3.04 h.

### Session S5: confirm, export, unseal

| ID | Purpose | Change | Cost (est.) |
|---|---|---|---|
| **E12** | Replicate the final recipe with `seed=1`. The decision "final vs E1" then uses two seeds on each side (E1+E2 vs final+E12) | Final recipe | 0.6–3.3 h, depending on resolution and pseudo-labels |
| **E13** *(optional)* | Hard-negative oversampling: only if interior FP are still the largest error class on val after E9/E11 | Run the final model on the *training* images at the calibrated conf. Frames with the most unmatched interior predictions (IoU < 0.1 with every GT; top 300) are added again as renamed copies (`*_hn.jpg`, same labels), i.e. oversampled 2×. Gate: interior FP on val −15 % with recall loss ≤ 0.01 | 0.60 h |
| **E14** *(optional)* | Is the gain real on other videos? Second split: test {24, 35, 47}, val {12, 19, 54}, train the remaining 14. Train E1's recipe and the final recipe, and compare per-video | 2 runs | 1.2–3.0 h |

**Session S5 total: 0.55 h + E12, plus optional E13 and E14.**

**Not run by default: frame stride 2 vs 5.**
- In 15 of 20 videos the median object moves ≤ 0.25 px over 5 frames (R1 §2), so stride 2 adds near-duplicate images.
- Stride 2 also needs 2.5× the cache RAM: 11.5 GB at 640, too much for DDP's two copies.
- If the user wants it answered anyway, run it at **equal compute**: stride 2 for 24 epochs vs stride 5 for 60. Cost 0.56 h (DDP), `cache="disk"`, gate g.
- Expected gain: about zero (estimate). The temporal experiment (E9) is the better use of neighbouring frames.

---

## 6. Compute budget (my calculations)

### 6.1 Base rate, measured from `training/runs/v7/results.csv`

- 46 epochs ended at 3,171.85 s.
- Epoch 1 took 89.6 s (warm-up and caching). Later epochs: median **68.39 s**, range 68.09–72.10.
- One epoch = 4,992 training images + validation on 588 images.
- **Assumption:** validating an image costs about ⅓ of a training step (forward only, no backward).
- **Rate:** 68.39 / (4,992 + 588/3) = **13.18 ms per training image per epoch** (YOLO11s, 640, one T4, AMP).

### 6.2 Scaling assumptions, all estimates

| Factor | Multiplier | Basis |
|---|---|---|
| Image size | (imgsz/640)²: 1024 → 2.56×, 1280 → 4.0× | Convolution compute ∝ pixels. The data loader also scales with pixels |
| YOLO11n vs s | 0.6× | Ultralytics COCO table [U1]: FLOPs 6.5 vs 21.6 G (0.30×), CPU-ONNX 56.1 vs 90.0 ms (0.62×). Small models are loader-bound, so latency is the better guide |
| YOLO11m vs s | 2.5× | FLOPs 68.1 vs 21.6 G (3.15×); T4-TensorRT 4.7 vs 2.5 ms (1.88×) [U1]. Training includes the backward pass, so I take the middle |
| P2 head | 1.35× | +33 % FLOPs for `yolo26s-p2` vs `yolo26s` [S20, S21b]; +29 % on VisDrone [S16] |
| Temporal input | 1.0× | Only the input data changes; first-conv cost is the same |
| DDP on 2×T4 | 1.7× on the training part only (validation runs on rank 0) | R3 §4 estimates 1.6–1.9×. **Measured in S1:** DDP ran on both GPUs, 36–37 s per epoch at 640 (estimate 35.7 s) |

**Formula:**
`s/epoch = N_train × 13.18 ms × size × model ÷ 1.7 + N_val × 4.39 ms × size × model`,
with N_train = 4,110 and N_val = 876.

### 6.3 Per-experiment cost (60 epochs; estimates)

| Run | s/epoch (DDP) | Hours (DDP) | Hours (1 GPU, if DDP fails) |
|---|---|---|---|
| E1–E5, E9 (s@640) | 35.7 | **0.60** | 0.97 |
| E6 (s@1024) | 91.4 | 1.52 | 2.48 |
| E6b (s@1280, conditional) | 142.9 | 2.38 | 3.87 |
| E7 (n@640) | 21.4 | 0.36 | 0.58 |
| E8 (m@640, optional) | 89.3 | 1.49 | 2.42 |
| E10 (P2 s@640) | 48.2 | 0.80 | 1.31 |
| E11 (+5,500 pseudo, s@640 / s@1024) | 78.4 / 200.6 | 1.31 / 3.34 | 2.18 / 5.57 |
| Stride 2, 24 epochs (not default) | 83.5 | 0.56 | 0.93 |

### 6.4 Fixed overhead per session, RAM and disk

**Download and extraction (measured).**
- `metrics.json` `train_seconds` (5,121) includes everything since script start. Training itself ended at 3,171.85 s.
- So download + extraction + dataset build = **1,949 s ≈ 32.5 min**.
- Pip install runs before the timer: +1–2 min (estimate).
- **Plan with 0.55 h per session.** Kaggle counts session time, so this overhead uses quota.
- **Measured in S1:** download 6.32 GB in 239 s, dataset build 2 s; the first run started at 292 s. Overhead is
  **≈ 0.1 h per session**, not 0.55 h (Zenodo was much faster than during v7). Each s@640 run took
  0.65 h including export and prediction (estimate 0.60). S1 took 2.68 h in total (estimate 2.95).
- **Quota is charged per session hour, not per GPU:** S1 used 9,655 s of quota for a 2.68 h (9,648 s) session
  on two T4s.

**Saving that overhead.**
- If the session is started from the Kaggle **website** with the dataset `vlbthambawita/visemtracking` added as input, the existing `video_root_under("/kaggle/input")` finds it and skips the download.
- The dataset includes the unlabelled clips (Kaggle API listing, checked today).
- `kaggle kernels push` with `dataset_sources` in `kernel-metadata.json` may also work (verify).
- This saves about 0.45 h per session, about 2.3 h over the plan.
- Either way, **several experiments run in one session**, so the download is paid once per session, not once per run.

**RAM for `cache="ram"`.**
- Ultralytics caches uint8 BGR images resized so the long side equals `imgsz`.
- `check_cache_ram` needs **2× the cache size free** (safety margin 1.0). Otherwise it silently falls back to reading from disk ([U4], `data/base.py`).
- Under DDP each rank builds its own training dataset (two copies) unless the `/dev/shm` sharing applies.

| imgsz | Bytes/image | Train+val cache (4,986 images) | Needs free | With +5,500 pseudo |
|---|---|---|---|---|
| 640 | 0.92 MB | **4.6 GB** | 9.2 GB (×2 ranks: fits in about 29 GB, estimate) | 9.7 GB |
| 1024 | 2.36 MB | 11.8 GB | 23.5 GB per rank: **does not fit** under DDP | 24.7 GB |
| 1280 | 3.69 MB | 18.4 GB | 36.8 GB: does not fit | 38.7 GB |

**Decision:** `cache="ram"` at 640; `cache="disk"` (`.npy` next to the images in `/tmp`) at 1024 and 1280.

**Session log.** Session S1 writes `export/env.json` with `nproc`, `free -g`, `df -h /tmp /kaggle/working` and the size of `/dev/shm`, so that RAM, disk and CPU are measured rather than assumed. If DDP's "DDP:" log line is missing, or the epoch time is not below about 45 s at 640, switch to `device=0` and use the single-GPU column.

### 6.5 Session schedule

| Session | Runs | Hours (est., DDP) | Suggested window | Quota week |
|---|---|---|---|---|
| — | Phase 0 and Phase 1 (local code) | 0 | 29–30 Oct | — |
| S1 | E1, E2, E3, E4 | 2.95 (**measured 2.68**) | 30 Oct (done) | Current week: 4.14 of 30 h used after S1 |
| S2 | E5, E6, E7 (+E8) | 3.03 (4.52) | 31 Oct – 1 Nov | New week (30 h) |
| S3 | E9 (+E10) | 1.25–2.97 | 1–2 Nov | New week |
| S4 | Teacher + E11 | 2.11–4.14 | 2–3 Nov | New week |
| S5 | E12 (+E13, E14) | 1.15–3.89 (+0.6, +1.2–3.0) | 3–5 Nov | New week |

**Totals:**

| Path | Assumptions | Total |
|---|---|---|
| Central | 640 throughout, temporal and pseudo-labels win, no optionals | 2.95 + 3.03 + 1.25 + 2.11 + (0.55 + 1.31) = **≈ 11.2 GPU-h** |
| High | 1024 wins, P2 run, pseudo at 1024 | ≈ **17 h** |
| Optional extras | E8, E13, E14 | Up to about +5 h |

- Even if DDP fails (×1.6 on training time), the central path is about 17 h.
- The new week's sessions stay below about 21 h of the 30 h quota on every path.
- Every session is under 5 h, far below the 12 h session limit (secondary sources).
- Each experiment writes its outputs to `/kaggle/working/export/<ID>/` **as soon as it ends**, so a crash late in a session loses at most one run.

---

## 7. App and inference constraints

**Measured today (2026-10-29), this laptop (12 logical CPUs, onnxruntime 1.31.1, v7 ONNX, 30 frames):**
- `session.run` on 640×640 takes **86.2 ms**;
- the full `detect()` takes **103.8 ms**: decoding, NMS and per-box head-contour features add 17.6 ms.
- The 162 ms in `evaluation.json` came from the same laptop on an earlier day, so latency varies about 1.5× with load or power state.

Estimates below scale the forward pass with input pixels (the 17.6 ms post-processing stays fixed) and model ratios from the Ultralytics CPU-ONNX column [U1]. The "evaluation.json basis" multiplies by 162/103.8.

| Candidate (input fed to ONNX) | ms/frame, today's basis | ms/frame, evaluation.json basis | 300 frames |
|---|---|---|---|
| v7 s, 640×640 (now) | 104 (measured) | 162 (measured) | 31–49 s |
| s, 640×480 rect (P0.2) | 82 | 128 | 25–39 s |
| n, 640×480 | 58 | 90 | 17–27 s |
| s + P2, 640×480 | 104 | 162 | 31–48 s |
| m, 640×480 | 149 | 233 | 45–70 s |
| s, 1024×768 | 183 | 286 | 55–86 s |
| n, 1024×768 | 121 | 188 | 36–57 s |
| s, 1280×960 | 276 | 431 | 83–129 s |
| Temporal (any of the above) | about the same | about the same | about the same, plus stacking 3 grey frames (< 1 ms, estimate) |

**Proposed budget (decision 3): ≤ 300 ms/frame on the evaluation.json basis**, about 90 s for a 300-frame analysis.
- Everything above fits except s@1280. The app processes uploaded videos offline, not live.
- If the budget is tighter, say ≤ 150 ms, only 640 models qualify.

**ONNX export settings for every candidate:**
- `format="onnx"`, `opset=12`, `simplify=True`, `dynamic=False`.
- `imgsz` = native (H, W): (480, 640) or (768, 1024).
- No embedded NMS: the app's decoder expects raw `(1, 4+nc, N)` output and runs class-agnostic NMS.
- Ultralytics writes `names`, `imgsz` and `stride` into the ONNX metadata; the app reads class names from it.
- The sidecar JSON holds conf, iou, `temporal_offset_s` and `border_margin_px`.

**Temporal model in the app:**
- The runner already holds all sampled frames in a list (`runner.py`, around line 168). The detector gets (previous, current, next), clamped at the ends.
- If the sidecar sets `temporal_offset_s`, the runner must sample at 1/offset fps (10 fps). If the source fps or sampling differs, it decodes the exact neighbours instead.
- A frame-difference check (e.g. mean absolute difference above a threshold) detects a stage move or cut. At a cut, the current frame is repeated in place of the broken neighbour (Huynh et al. report stage moves in VISEM [S3]).

---

## 8. Tracking and motility (separate, optional track; local only, no GPU)

### The change

In `CentroidTracker.update` (`src/trinetra/pipeline/tracking.py`), match against a **predicted** position instead of the last one:
- velocity v = (p₋₁ − p₋₂) / (f₋₁ − f₋₂) in px per sampled frame, smoothed with an exponential moving average (α = 0.5);
- predicted position = p₋₁ + v·(frame_index − f₋₁), so it also bridges missed frames;
- |v| is capped at `max_distance` to stop a runaway prediction.

New constructor argument `motion_model: Literal["none", "constant_velocity"] = "none"`. The default switches only if the evaluation below shows it helps.

This is the constant-velocity simplification of the DeepSperm follow-up's mean-angle prediction (R2 §5–6). Its 5 % fewer ID switches than Deep SORT were measured on bull sperm at 15 fps; at our 10 fps sampling of 50 fps video the gain is probably smaller (estimate).

### How to evaluate it with ground-truth track IDs

**Data:**
- **Video 11:** local. `samples/visem_tracking_11_gt.json` boxes are `[x, y, w, h, class_id, track_id]`. But video 11 is almost static (median motion 0.10 px over 5 frames), so it barely tests association.
- **Motile videos** 12 (median 2.24 px/frame, 117 tracks), 14 (8 tracks, fast) and 47: the Zenodo zip has `labels_ftid/` per video, so track IDs are available.
  - Fetch only those videos' `labels_ftid` files and MP4 by HTTP range requests, as the research script `k_zenodo_range.py` did.
  - Check the line format on first use.
  - The tracker is not trained, so using training videos here is fine.

**Script `scripts/eval_tracking.py`:**
1. **Oracle detections:** feed the GT boxes, sampled at 10 fps, to the tracker. This isolates association.
2. **Model detections:** feed the detector's boxes.
3. Compute MOTA, IDF1 and the number of ID switches with `motmetrics` (dev dependency), for `none` vs `constant_velocity`, across `max_distance` ∈ {15, 25, 35}.
4. Also compare the VCL/VSL distributions from GT tracks and from tracker output, which is what the motility stage consumes.

**Decision:** switch the default only if ID switches fall and IDF1 does not drop on any of the three videos. Report the numbers; there is no fixed target.

---

## 9. Implementation tasks (ordered; each small and verifiable)

Stop for user approval at the end of each phase.

### Phase 0: inference fixes, local

| # | Task | Done when |
|---|---|---|
| T0 | Copy `…\scratchpad\kaggle_v7\sperm_yolo11s.pt` to `data/work/v7/` (git-ignored) | The file exists and its SHA-256 is recorded in `training/runs/v7/README` or the model card |
| T1 | `letterbox()` pure function with top padding; `in_h`/`in_w` from the ONNX shape (P0.1) | New tests pass. Current ONNX reproduces held-out F1 0.821 ± 0.003 at conf 0.25 |
| T2 | Sidecar JSON loader (`weights/<name>.json`): conf, iou, input_hw, classes, temporal_offset_s, border_margin_px | The test reads it; the app falls back to defaults when it is absent |
| T3 | Border policy in `evaluate_detections` (match then ignore) | Unit tests for border GT and border FP pass |
| T4 | `training/evaluate.py`: `--conf`, `--calibrate` (early frames), `--diagnostics` (per-side edge recall), writes full-frame and interior blocks plus `confidence_threshold`, `input_shape` and `calibrated_on` | Running it prints both blocks and the edge recalls |
| T5 | `training/export_onnx.py` (CPU export at native (H, W)); re-export v7 at (480, 640) | Input `[1,3,480,640]`; held-out F1 ≥ 0.815 at 0.25; bottom recall ≥ 0.95; then it replaces `weights/sperm_yolo11s.onnx` and the sidecar gets the calibrated conf |
| T6 | Update `weights/evaluation.json`, `weights/MODEL_CARD.md` (input 480×640, conf, border note) and `README.md`, with **only** T4/T5 measurements | Numbers match `evaluation.json` exactly; the "same weights, fixed preprocessing" note is present |

### Phase 1: training and evaluation tooling, local code, no GPU

**T7. Make `training/kaggle_train.py` v2 configurable (still one file, because Kaggle script kernels are single-file).** It must:
- set a `SESSION` constant mapping to a list of experiment dicts;
- use the new split constants (§4.1);
- support `classes` ∈ {merged, three};
- apply the common recipe (§5): pinned `ultralytics==8.4.191`, explicit MuSGD, `patience=0`, no `time`, `device=[0,1]` with a single-GPU fallback;
- write `env.json` (§6.4);
- record per-video grey-level mean, std and skew in `data_summary.json` (§4.1 brightness check);
- for every experiment, export:
  - `last.pt`;
  - ONNX at the native (H, W);
  - `results.csv`, `args.yaml`;
  - `preds_valtest.json.gz`: `{video: {frame: [[x1,y1,x2,y2,conf,cls], …]}}` at conf ≥ 0.05, agnostic NMS 0.5, Torch rect predict;
- export once per session `gt_valtest.json.gz` (val and test GT with class and track id, from `labels_ftid`);
- skip an experiment when the remaining session time (5 h cap) is shorter than its estimate.

Done when it runs a one-epoch smoke version on Kaggle CPU, or locally with a 2-video mock folder, and produces every export file.

**T8.** `training/score_runs.py`:
- loads `preds_valtest` + `gt_valtest`;
- calibrates conf and NMS on val (§4.4);
- writes `training/runs/<ID>/scores.json` (val per-video and macro, interior and full) and `test_scores_sealed.json`;
- appends a row to `training/runs/EXPERIMENTS.md` (ID, change, val macro F1, Δ vs reference, per-video, gate verdict);
- also prints an error breakdown (border / interior / cluster / localisation FP; FN causes), porting the logic of R1's `f_errors.py`;
- reports recall by speed tercile (slow / medium / fast), with speed taken from the GT track IDs as centre displacement between neighbouring labelled frames (evidence #27).

Done when, applied to the v7 bench predictions for video 11, it reproduces R1's numbers for those frames within 0.003.

**T9.** Data builders in the v7 script:
- `stack_temporal(prev, cur, nxt)` (PNG output) and the pseudo-label builder (§5 E11), each with the same function mirrored in `src/trinetra/pipeline/` for the app;
- a test checks that both produce identical arrays and channel order.

Done when the unit test passes and a sample stack, viewed as RGB, shows colour fringes only on moving objects.

### Phases 2–6: Kaggle sessions S1–S5 (§5)

**T10.** For each session: push, run, download exports to `data/work/<session>/` (git-ignored), then run `score_runs.py`.
- Commit only the small files: `results.csv`, `args.yaml`, `scores.json`, the `EXPERIMENTS.md` row.
- Apply the gate and record the verdict.

Done when `EXPERIMENTS.md` has a row per run and a stated winner per session.

**T11.** Model-format changes in the app, only when a winner needs them:
- **3 classes:** `Detection.label` (default `"sperm"`); check the API schemas and tests for serialisation; cluster reporting as in §5.
- **Temporal:** runner passes neighbours (§7).
- **P2:** none (same output format).

Done when the existing tests plus new ones pass, and `evaluate.py` scores the new ONNX.

**T12.** Phase 6: unseal the test scores.
- Write the final table: E1, the final model, v7 (video 11 only), classical baseline (video 11).
- Report per video and macro, interior and full-frame, count MAE and latency.
- Replace `weights/` (ONNX + sidecar), and create `training/runs/v8/` (a copy of the final run record).

Done when `weights/evaluation.json` regenerates from the shipped ONNX with exactly the numbers in the model card.

**T13.** Docs:
- `weights/MODEL_CARD.md`: data, new split, recipe, all measured results, limitations including the 3-video test.
- `README.md`.
- `training/README.md`: new protocol and how to run a session.
- Report inputs.

**Only measured numbers.** Targets from this plan must not appear as results.

**Phase 6 result (measured, 2026-11-01).** No Kaggle session: the final recipe is E1 and its seed replicate
(E12) is E2. Test macro interior F1: E1 0.864, E2 0.870, E11 0.893 (all three videos better), E11b 0.882.
On the video-11 benchmark the shipped v7 scores 0.885 interior, E11 0.872, E1 0.848, so replacing `weights/`
would not improve the app. Decision (user, 2026-11-01): keep v7; no `training/runs/v8/`. The model card
reports the study, with E11's test score marked as read after it was rejected on val.

### Phase 7 (optional): tracking

**T14.** Constant-velocity motion model + `scripts/eval_tracking.py` + tests: two crossing tracks keep their IDs with `constant_velocity`, and swap with `none`.

Done when the evaluation table (§8) is written to `docs/` and the default is decided by it.

**Phase 7 result (measured, 2026-11-01).** `docs/tracking-evaluation.md`. On the six exported val/test
videos (12, 14 and 47 are not on disk), at 25 px constant velocity had more ID switches (oracle 47 vs 35,
E1 detections 307 vs 259) and lower mean IDF1 (0.961 vs 0.966, 0.748 vs 0.768), with IDF1 down on the
motile video 22. The default stays `motion_model="none"`, `max_distance` 25.

---

## 10. Risks, mitigations, and what we will not do

### Risks

| Risk | Mitigation |
|---|---|
| DDP fails or is loader-bound on Kaggle's few vCPUs | E1 measures it. Fall back to `device=0`. Costs ×1.6; the central path is still ≈ 17 h, within quota |
| `cache="ram"` silently falls back (more than 2× RAM needed) | Use `cache="disk"` at ≥ 1024. `env.json` logs memory. Check the "Caching images" log line |
| Ultralytics version drift changes defaults | Pin 8.4.191, the same as v7 |
| Silent optimizer switch to AdamW in short runs | Explicit `optimizer="MuSGD"`, lr0, momentum (evidence #12) |
| Single-seed noise masquerades as gains | E2 noise floor, the gate g, the per-video rule, the final seed replicate (E12) |
| Overfitting the 3 val videos through many comparisons | About 10 decisions only; test sealed until Phase 6; optional second split (E14) |
| 3 test videos are still a small sample | Report per video, never only pooled. Say so in the model card |
| Few cluster boxes (3,625 train; 202 val), so cluster AP stays low (3-class cluster AP 0.03–0.14 in [S5]) | E3's gate requires cluster recall ≥ 0.3. Otherwise clusters remain a known limitation |
| Temporal model breaks at stage moves, or when the app samples at a different fps | Cut detection with edge-frame repetition; sidecar `temporal_offset_s`; runner enforces the spacing |
| Immotile sperm get no motion cue | Corsel et al. found static-object recall unchanged (70.8 vs 71.0 AR_static [S12]). Check recall on val video 13 (mostly static) |
| Pseudo-labels reinforce teacher errors (confirmation bias) or a different border convention | High threshold + temporal consistency + border drop + ambiguous-image drop; one round only; gated on val |
| Kaggle session dies mid-run | Per-experiment export written immediately; sessions ≤ 5 h |
| Latency differs across user laptops (measured 104 vs 162 ms on one machine) | Budget on the slower basis; YOLO11n fallback (E7) |
| The scratchpad copy of v7 `.pt` disappears | T0 first |
| Licences | VISEM-Tracking (including the unlabelled clips in its record) is CC BY 4.0; raw VISEM is CC BY-NC 4.0. Cite both in the model card |

### What we will not do, and why

| Not doing | Evidence |
|---|---|
| RT-DETR as the app model | Lower recall than YOLOv8n on unseen sperm videos (78.56 vs 83.23 [S11]). R3 recalls about 32 M params / 110 GFLOPs, roughly 5× YOLO11s (not re-verified) |
| YOLO12 | Ultralytics flags training instability and slower CPU throughput [S21c] |
| SAHI / tiling | 640×480 frames make slicing about equal to a larger `imgsz`, which E6 tests more cleanly. On VISEM, SAHI added FPs (3,035 → 4,061) and worsened MOTA on video 60 [S10]. R1's ×1.5 tiling probe gave no gain (R1 §3f) |
| NWD / Inner-MPDIoU losses | mAP50 +0.007, mAP50-95 −0.006 on sperm [S7]; needs custom code |
| SPDConv, attention stacks, DyHead | Gains measured only on a leaky split [S7]; custom modules complicate the ONNX export |
| Ultralytics `copy_paste` | No effect on box-only datasets [S20] |
| DeepSperm's stride-8-only head, dropout, anchors | No ablation in the paper (R2 §4). Clusters need P4/P5. Ultralytics `dropout` affects only classifier heads. YOLO11 is anchor-free (R2 §5) |
| DeepSperm's bull data | Different species, optics (100×) and box convention; no licence (R2 §5.9) |
| A "static object" filter in the tracker | Most VISEM sperm are immotile: 15/20 videos have median motion ≤ 0.25 px over 5 frames (R1 §2). It would delete real sperm |
| Optimising box tightness / mAP50-95 | Box biases are worth about +0.01 AP50-95; the rest is label noise (R1 §3e) |
| Ensembles or test-time augmentation (TTA) in the app | 2× CPU; only useful as a pseudo-label teacher, which is optional |
| YOLO26 or knowledge distillation this round | Plausible [S21b, S20], but there is no sperm evidence. YOLO26's NMS-free output would need a new app decoder, and `distill_model` support in 8.4.191 is unverified. A good follow-up once the protocol exists |
| Full grid search | 288 combinations, about 170 GPU-h (§5) |
| Comparing with published VISEM numbers of 0.9+ | They leak frames across splits [S2]. Only video-disjoint results are compared |

---

## 11. Success criteria (targets, not results)

| Stage | Metric | Target | Basis |
|---|---|---|---|
| Phase 0 | Continuity benchmark, full-frame F1@0.3 at calibrated conf | **0.84–0.85** | Measured 0.843–0.847 with bottom-flush placement at conf 0.40–0.45 (R1 §3a) |
| Phase 0 | Count MAE on the same frames | **≤ 3.0** | Measured 2.61–3.81 (R1 §3a) |
| Phase 0 | Bottom-edge recall | **≥ 0.95** | Measured 0.982 (bottom-flush), 1.000 (Torch rect) |
| Phase 0 | Interior (20 px) F1 | **≈ 0.87–0.89** | Measured 0.881 with the simpler filter rule; the new rule may differ slightly |
| Final model | Val macro interior F1 vs E1 | **+0.02 to +0.06** | Cluster ceiling +0.022 (R1 §3c); temporal input +0.04 to +0.26 AP50 elsewhere [S12, S15]; self-training +1.3 to +3.4 AP [S24]. The gains overlap, so the sum is discounted (estimate) |
| Final model | Continuity benchmark full-frame F1 | **0.86–0.89** | Phase 0 level plus part of the val gain (estimate) |
| Final model | Cluster recall, class-aware IoU ≥ 0.3 (if 3 classes) | **≥ 0.5** (from 0.000) | No direct evidence; cluster AP in [S5] is low, so this target is uncertain |
| Final model | Count MAE on video 11 held-out | **≤ 2.5** | Phase 0 level 2.61 (R1 §3a) |
| Final model | Test macro F1 (3 videos) | **Reported as measured; ≥ E1's test macro F1** | Test is for honest reporting, not for chasing a number |
| Final model | CPU latency | **≤ 300 ms/frame** (evaluation.json basis) | §7 |
| Tracking | ID switches on oracle detections, videos 12/14/47 | **Fewer than `none`, with IDF1 not lower** | §8 |
| Process | Every number in README, model card and report | Traces to `evaluation.json`, `scores.json` or `EXPERIMENTS.md` | House rule |

No mAP50-95 target is set, because R1 §3e shows it is capped by label noise.

---

## 12. Sources

**Research reports (session scratchpad `…\scratchpad\research\`):**
- R0 `00_context.md`
- R1 `01_dataset.md`, with scripts `dataset_work\scripts\{a..q}_*.py`, outputs `dataset_work\out\` (`video_stats.json`, `preds_held.csv`, contact sheets) and the zip file list `dataset_work\dl_zenodo\namelist.txt`
- R2 `02_paper.md`
- R3 `03_related_work.md`, with downloads in `related_dl\` (including Ultralytics `trainer.py.txt`)

**Repo files:**
- `training/kaggle_train.py`, `training/evaluate.py`, `training/README.md`
- `training/runs/v7/{results.csv, args.yaml, data_summary.json, metrics.json}`
- `src/trinetra/pipeline/{detection.py, tracking.py, runner.py, metrics.py}`
- `weights/{MODEL_CARD.md, evaluation.json}`, `samples/visem_tracking_11_gt.json`, `docs/refactor-plan.md`

**Measurements made for this plan (2026-10-29):**
- Seconds/epoch and LR peak from `results.csv`.
- Split box counts from `data_summary.json`.
- ONNX forward 86.2 ms and `detect()` 103.8 ms on the laptop.
- Kaggle quota via the Kaggle API (`get_accelerator_quota`).
- Kaggle dataset contents via the Kaggle API (`list_dataset_tree_files`, `vlbthambawita/visemtracking`).

**Papers and web sources:**
- Thambawita et al., "VISEM-Tracking, a human spermatozoa tracking dataset", *Sci Data* 10:260 (2023). https://doi.org/10.1038/s41597-023-02173-4 · https://arxiv.org/abs/2212.02842 · Zenodo https://zenodo.org/records/7293726 · Kaggle https://www.kaggle.com/datasets/vlbthambawita/visemtracking · HF https://huggingface.co/datasets/sperm-net/VISEM-Tracking · GitHub https://github.com/simulamet-host/visem-tracking
- Hidayatullah et al., "DeepSperm", *CMPB* 209:106302 (2021), PMID 34390937. https://pubmed.ncbi.nlm.nih.gov/34390937/ · https://arxiv.org/abs/2003.01395 · https://github.com/pHidayatullah/DeepSperm
- Hidayatullah et al., "Bull Sperm Tracking and Machine Learning-Based Motility Classification", *IEEE Access* 9:61159 (2021). https://informatika.stei.itb.ac.id/~rinaldi.munir/Penelitian/Makalah_Jurnal_S3_Priyanto.pdf
- [S2] Kosela et al., MediaEval 2022. https://ceur-ws.org/Vol-3583/paper41.pdf
- [S3] Huynh et al., "Tail-Aware Sperm Analysis…", MediaEval 2022. https://ceur-ws.org/Vol-3583/paper33.pdf
- [S4] Nguyen et al., MediaEval 2023. https://ceur-ws.org/Vol-3658/paper21.pdf
- [S5] Nguyen-Mau et al., MediaEval 2023. https://ceur-ws.org/Vol-3658/paper16.pdf
- [S6] Thambawita et al., Medico task overview 2023. https://ceur-ws.org/Vol-3658/paper1.pdf
- [S7] Zhang et al., "Sperm YOLOv8E-TrackEVD", *Sensors* 24:3493 (2024). https://pmc.ncbi.nlm.nih.gov/articles/PMC11175353/
- [S8] Marques, MSc thesis, FEUP (2025). https://repositorio-aberto.up.pt/bitstream/10216/170175/2/746803.pdf
- [S9] Kalanidhi & Saini, *NMI* 6(3) (2026). https://journals.uio.no/NMI/article/view/13364
- [S10] Tariq & Prasad, *NMI* 6(3) (2026). https://journals.uio.no/NMI/article/download/13365/10989
- [S11] Aktas et al., "Hi-LabSpermTracking", *Adv. Intell. Syst.* (2025). https://advanced.onlinelibrary.wiley.com/doi/full/10.1002/aisy.202500115
- [S12] Corsel et al., "Exploiting Temporal Context for Tiny Object Detection", WACVW 2023. https://openaccess.thecvf.com/content/WACV2023W/RWS/papers/Corsel_Exploiting_Temporal_Context_for_Tiny_Object_Detection_WACVW_2023_paper.pdf
- [S14] Mohammadi/Rahimzadeh et al. (2020). https://arxiv.org/abs/2002.04034
- [S15] "Lightweight Multi-Frame Integration for Robust YOLO Object Detection in Videos" (2025). https://arxiv.org/html/2506.20550v1
- [S16] HierLight-YOLO (2025). https://arxiv.org/pdf/2509.22365
- [S17] Akyon et al., SAHI (2022). https://arxiv.org/abs/2202.06934
- [S19] Wang et al., NWD (2021). https://arxiv.org/abs/2110.13389
- [S20] Ultralytics source (`cfg/models`, `cfg/default.yaml`, `engine/trainer.py`, `utils/dist.py`). https://github.com/ultralytics/ultralytics
- [S21b] YOLO26 docs. https://docs.ultralytics.com/models/yolo26/
- [S21c] YOLO12 docs. https://docs.ultralytics.com/models/yolo12/
- [S24] Zoph et al., "Rethinking Pre-training and Self-training" (2020). https://arxiv.org/abs/2006.06882
- [S28] RT-DETR (2023). https://arxiv.org/abs/2304.08069
- [S29] Efficient Teacher. https://arxiv.org/abs/2302.07577
- [S30] Nishimura et al., MICCAI 2021. https://arxiv.org/abs/2107.08639
- [U1] Ultralytics YOLO11 docs, COCO performance table (FLOPs, CPU-ONNX and T4 speeds). https://docs.ultralytics.com/models/yolo11/
- [U2] Ultralytics export docs (`imgsz` as (height, width), `dynamic`, `nms`, `opset`). https://docs.ultralytics.com/modes/export/
- [U3] Ultralytics `utils/torch_utils.py`, `EarlyStopping` (`patience or float("inf")`). https://raw.githubusercontent.com/ultralytics/ultralytics/main/ultralytics/utils/torch_utils.py
- [U4] Ultralytics `data/base.py`, `check_cache_ram` (2× safety margin, silent fallback). https://raw.githubusercontent.com/ultralytics/ultralytics/main/ultralytics/data/base.py
- Kaggle limits, secondary sources: 12 h GPU session, 30 h/week. https://towardsdatascience.com/free-gpus-for-training-your-deep-learning-models-c1ce47863350 · https://pypi.org/p/kgz · Kaggle docs (did not render for automated fetch): https://www.kaggle.com/docs/notebooks
