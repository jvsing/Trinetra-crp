# Experiments

Val videos only; test scores stay sealed until the final session (docs/final plan.md §4). F1 at IoU 0.3, interior = objects centred >= 20 px from the edge.

## Session notes

**S1 notes (2026-10-30).** Recipe R1 = E1 (merged labels, v7 augmentation). Seed noise is small on the
macro score (0.0043) but up to 0.015 on video 52 alone, so a single video can move by more than g from
the seed alone. E3's class-aware recall on val: cluster 0.00 (202 GT), pinhead 0.11 (994 GT), so the
E3 fallback gate (cluster recall >= 0.3) also fails. Val video 13 is darker (grey mean 62) than every
training video (67-170); E4's wider brightness jitter did not change its score (+0.002).

**S2 notes.** E7 (YOLO11n) has 0.6x the CPU cost and is within 0.01 of E1 on the macro score, which is
its plan gate. It loses 0.034 on video 22, more than three times the per-video seed noise, and the app's
CPU budget is not tight (s runs at 88 ms per frame), so the s model stays. E6 (1024 px) trained for the
full schedule in S2 (1.40 h), then failed while predicting (the disk cache's .npy files were read as
images; fixed in 42a3111) and was rerun alone in S2b (2.03 h session). At
1024 it scores 0.900 against E1's 0.906 (1 of 3 videos better; the gate for a CPU-costing change is +0.02),
so resolution is not a lever: the app stays at 640, and the P2-head experiment (E10) is skipped.

**S3 notes (2026-10-31).** E9 (temporal input, grey frames t-5, t, t+5) scores 0.9075 against E1's 0.906:
+0.002, 1 of 3 videos better, gate +0.02. Its threshold sweep is flat (0.907-0.908 from conf 0.05 to 0.15;
0.05 wins on the tie rule by count error), so the low threshold does not hide a better score. Motion
helps the fastest third of sperm (recall 0.952 vs 0.940) and hurts the slowest third (0.873 vs 0.892),
since a still sperm looks like a still round cell. Interior background FP did not fall (603 vs 588).
The app keeps single-frame input.

**S4 notes (2026-10-31).** E11T, the teacher, retrained E1's recipe with the same seed and reproduced
E1's scores exactly on every video, so training is deterministic for a fixed seed and E11T adds no
seed-noise data. The teacher (conf 0.4, tau_hi 0.55) labelled 5,484 frames from 457 unlabelled clips in
21 min; 3,059 (56 %) were dropped as ambiguous and 2,425 kept, with 127,817 boxes (53 per image). The
student E11 scores 0.9111 against E1's 0.906: +0.005, 2 of 3 videos better (13 +0.015, 22 -0.006,
52 +0.008), below the gate of +0.01 and close to the seed effect (E2, +0.004). Recall rose in every speed
third (slow 0.918 vs 0.892, medium 0.950 vs 0.924, fast 0.944 vs 0.940) and misses with no candidate box
fell from 849 to 634, while interior background FP did not change (583 vs 588). The session took 2.37 h.
Because more than half the pseudo images were dropped, the plan calls for a rerun at max_ambiguous 0.3.

**S4b notes (2026-11-01).** The rerun at max_ambiguous 0.3 kept 4,176 of 5,484 pseudo images (24 % dropped,
247,729 boxes) against S4's 2,425. The student E11b scores 0.9042, -0.002 against E1 and 0.007 below E11:
1 of 3 videos better, and video 52 drops 0.012, more than g. Interior background FP rose (634 vs 588),
so the extra images carried label noise rather than new patients' variety. Self-training is not kept:
R4 = E1. The session took 3.04 h.

**Phase 6: test scores unsealed (2026-11-01).** No Kaggle run was needed: the final recipe is E1, and its
seed replicate (plan E12) is E2. Test videos 11, 60, 82, macro interior F1 at each run's val threshold:
E1 0.864 (11: 0.863, 60: 0.863, 82: 0.867), E2 0.870, E3 0.864, E4 0.864, E6 0.872, E7 0.867, E9 0.868,
**E11 0.893** (11: 0.896, 60: 0.891, 82: 0.894), E11b 0.882. The E1-E2 gap (0.005) puts E11's +0.029 at
about five times the seed noise, with all three test videos better, while on val E11 was +0.005 and
failed the gate. Val (three videos) was too noisy to see a gain that the test videos show. Because E11
was rejected on val, picking it now would choose on test, so its test score is optimistic.
App benchmark (video 11 frames 700-1399 through the app's ONNX path, `eval_video11.json`), interior F1:
shipped v7 0.885 (conf 0.425, tuned on frames 0-695 of the same video, trained on 17 videos), E1 0.848
(conf 0.1 from val, 14 videos), E11 0.872 (conf 0.075 from val). E1 would make the app worse, so
`weights/` was not replaced; the choice is left to the user.

## Results

New rows are appended below by `training/score_runs.py`.

| ID | Change | Val macro F1 (interior) | Full frame | Per video (interior) | conf / NMS | Δ vs ref | Verdict |
|---|---|---|---|---|---|---|---|
| E1 | baseline: v7 recipe, fixed 60 epochs, new split | 0.9057 | 0.8651 | 13: 0.963, 22: 0.966, 52: 0.788 | 0.1 / 0.5 | — | reference |
| E2 | E1 with seed 1 (run-to-run noise) | 0.9100 | 0.8769 | 13: 0.966, 22: 0.961, 52: 0.803 | 0.15 / 0.6 | +0.0043 | seed replicate: δ_seed = 0.0043, so g = 0.010 |
| E3 | original 3 classes | 0.8995 | 0.8667 | 13: 0.966, 22: 0.956, 52: 0.776 | 0.15 / 0.6 | -0.0062 (g 0.010, 1/3 better) | drop |
| E4 | wider scale and brightness jitter | 0.9082 | 0.8711 | 13: 0.965, 22: 0.965, 52: 0.795 | 0.275 / 0.7 | +0.0025 (g 0.010, 2/3 better) | drop |
| E7 | YOLO11n (3.5x cheaper) | 0.8991 | 0.8688 | 13: 0.976, 22: 0.932, 52: 0.790 | 0.325 / 0.7 | -0.0066 (g 0.010, 2/3 better) | meets its own gate (macro >= E1 - 0.01) but video 22 drops 0.034; s stays the app default |
| E6 | train and infer at 1024 (768x1024 ONNX) | 0.8997 | 0.8669 | 13: 0.966, 22: 0.952, 52: 0.781 | 0.125 / 0.5 | -0.0060 (g 0.020, 1/3 better) | drop |
| E9 | temporal input: grey frames t-5, t, t+5 as B, G, R | 0.9075 | 0.8742 | 13: 0.961, 22: 0.961, 52: 0.801 | 0.05 / 0.5 | +0.0018 (g 0.020, 1/3 better) | drop |
| E11T | teacher: R3 (= E1) retrained in this session | 0.9057 | 0.8651 | 13: 0.963, 22: 0.966, 52: 0.788 | 0.1 / 0.5 | +0.0000 (g 0.010, 0/3 better) | exact replicate of E1 (same seed, identical scores); used as E11's teacher |
| E11 | student: human labels + pseudo-labels from ~5,500 unlabelled clip frames | 0.9111 | 0.8725 | 13: 0.978, 22: 0.960, 52: 0.796 | 0.075 / 0.5 | +0.0054 (g 0.010, 2/3 better) | drop (below g); 56 % of pseudo images dropped, so the plan's rerun at max_ambiguous 0.3 applies |
| E11b | student: E11 with the looser ambiguity filter (max_ambiguous 0.3) | 0.9042 | 0.8743 | 13: 0.973, 22: 0.964, 52: 0.776 | 0.15 / 0.6 | -0.0015 (g 0.010, 1/3 better) | drop: more pseudo images, noisier labels; video 52 -0.012 |
