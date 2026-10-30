# Experiments

Val videos only; test scores stay sealed until the final session (docs/final plan.md §4). F1 at IoU 0.3, interior = objects centred >= 20 px from the edge.

| ID | Change | Val macro F1 (interior) | Full frame | Per video (interior) | conf / NMS | Δ vs ref | Verdict |
|---|---|---|---|---|---|---|---|
| E1 | baseline: v7 recipe, fixed 60 epochs, new split | 0.9057 | 0.8651 | 13: 0.963, 22: 0.966, 52: 0.788 | 0.1 / 0.5 | — | reference |
| E2 | E1 with seed 1 (run-to-run noise) | 0.9100 | 0.8769 | 13: 0.966, 22: 0.961, 52: 0.803 | 0.15 / 0.6 | +0.0043 | seed replicate: δ_seed = 0.0043, so g = 0.010 |
| E3 | original 3 classes | 0.8995 | 0.8667 | 13: 0.966, 22: 0.956, 52: 0.776 | 0.15 / 0.6 | -0.0062 (g 0.010, 1/3 better) | drop |
| E4 | wider scale and brightness jitter | 0.9082 | 0.8711 | 13: 0.965, 22: 0.965, 52: 0.795 | 0.275 / 0.7 | +0.0025 (g 0.010, 2/3 better) | drop |

**S1 notes (2026-10-30).** Recipe R1 = E1 (merged labels, v7 augmentation). Seed noise is small on the
macro score (0.0043) but up to 0.015 on video 52 alone, so a single video can move by more than g from
the seed alone. E3's class-aware recall on val: cluster 0.00 (202 GT), pinhead 0.11 (994 GT), so the
E3 fallback gate (cluster recall >= 0.3) also fails. Val video 13 is darker (grey mean 62) than every
training video (67-170); E4's wider brightness jitter did not change its score (+0.002).
