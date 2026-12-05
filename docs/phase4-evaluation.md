# Phase 4 synthetic geometric verification

Correct automatic detections on fully visible single-receipt cases: 8/9 (88.9%). A correct detection requires IoU ≥ 0.90 and mean corner error ≤ 2% of the image diagonal. Full-frame and partial receipts, ambiguity, and empty scenes are reported separately and fallbacks never count as successful detections.

Corner error averages four Euclidean distances after cyclic corner alignment. Normalized error divides that value by the original diagonal. IoU is the continuous intersection area divided by the union area. Timings use perf_counter_ns and are single observed local CPU runs, including cold-start effects. Manual correction is excluded from the automatic metrics.

| Fixture | Outcome | Corner error px | Diagonal % | IoU | Detection ms | Warp ms | Total ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| straight | success | 5.000 | 0.454 | 0.982 | 47.01 | 3.78 | 51.96 |
| rotated | success | 0.750 | 0.068 | 0.996 | 32.93 | 4.39 | 39.15 |
| perspective | success | 3.102 | 0.282 | 0.990 | 34.81 | 2.57 | 38.60 |
| long-narrow | success | 0.354 | 0.032 | 0.997 | 31.91 | 1.88 | 34.89 |
| textured | success | 0.604 | 0.055 | 0.997 | 34.61 | 2.15 | 39.15 |
| uneven-lighting | success | 3.102 | 0.282 | 0.990 | 36.51 | 2.75 | 40.45 |
| shadow | success | 5.000 | 0.454 | 0.982 | 36.11 | 2.17 | 39.44 |
| partial | fallback | — | — | — | 3.37 | 0.00 | 4.42 |
| weak-contrast | fallback | — | — | — | 2.98 | 0.00 | 4.17 |
| distractors | success | 5.262 | 0.478 | 0.979 | 63.63 | 2.17 | 67.18 |
| fills-frame | fallback | — | — | — | 5.81 | 0.00 | 7.35 |
| no-receipt | fallback | — | — | — | 4.33 | 0.00 | 5.94 |
| ambiguous | fallback | — | — | — | 68.14 | 0.00 | 69.57 |

Across the 8 successful automatic detections, mean corner error was 2.897 px (0.263% of image diagonal), and mean IoU was 0.9890.

A separate 600 × 400 controlled line image with 4° slope produced a 3.960° deskew estimate. Correction applied = True. The second estimate was 0.000°. The first deskew operation took 85.046 ms.

The raw JSON records all stage timings, scores, and warnings. Deskew is disabled for these automatic geometry runs and tested separately on controlled line images. These fixtures are development examples. Their results cannot establish real-world accuracy.

![Actual detection stages and fallback examples](examples/phase4-detection.png)
