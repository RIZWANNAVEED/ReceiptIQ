# Phase 14 quality and performance measurements

Phase 13 was verified at `62e9c316d1b3d936137d02136837c079e5b04d7c`, with 507 baseline tests, the original aggregate and the unchanged `phase12-v1` manifest. The detector, OCR configurations, original recognition scoring, and frozen Phase 13 artifacts remain available. The before-and-after report compares the Phase 13 fixed single-candidate path with Phase 14 Quick Scan.

[Experimental method](phase14-method.md) · [Repeated evaluation JSON](../evaluation/results/phase14-repeat-v1.json) · [Fresh validation JSON](../evaluation/results/phase14-fresh-v1.json)

## Measured quality

| Dataset | OCR-eligible images | Macro CER before → after | Macro WER before → after | Item F1 before → after | Category exact end-to-end |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development | 26 | 16.87% → 9.56% | 39.28% → 32.16% | 49.48% → 49.74% | 31/34 → 31/34 |
| CORD, repeated | 99 | 64.69% → 58.95% | 85.51% → 79.66% | 5.61% → 5.65% | Unsupported |
| Pakistani-style, repeated | 24 | 10.51% → 2.62% | 47.17% → 23.84% | 31.54% → 80.54% | 7/150 → 34/150 |
| Robustness, repeated | 23 | 27.67% → 16.26% | 58.85% → 36.52% | 22.31% → 67.64% | 6/152 → 36/152 |
| Fresh synthetic validation | 6 | 17.11% → 0.07% | 25.90% → 0.39% | 58.82% → 94.44% | 2/18 → 16/18 |

The repeat uses all 176 frozen images. The CORD and fictional results retain independent original roles for reporting, but the Phase 14 measurements reuse receipts examined during Phase 13. The fresh set has six separately authored synthetic documents. Both application versions were executed on the new set with the same local dependencies. The earlier application was unpacked from its evaluated Git commit into a disposable directory. The [new manifest](../evaluation/manifests/phase14-fresh-v1.json) fixes the source and references.

### OCR, geometry, and field failures

- On the repeated Pakistani-style set, CER and WER improved on all 24 inputs relative to the old fixed preset. The Quick Scan candidate choices were 14 corrected RGB and 10 grayscale. Original image OCR can still win. It won on 41 CORD images, 10 development images and four robustness images.
- On CORD, CER improved on 57, tied on 13 and worsened on 29. No-text results fell from 27 to 13. CORD item precision fell from 11.39% to 8.93% while recall rose from 3.72% to 4.13%. Grand total was correct on 12/94 versus 10/94. CORD is an Indonesian annotated-region scope evaluated with English OCR.
- Pakistani-style merchant/date/total accuracy changed from 23/24, 14/24, 8/24 to 24/24, 24/24, 22/24. Receipt number rose from 8/20 to 15/20. Item precision/recall rose from 32.41%/30.72% to 82.76%/78.43%. The parser keeps native OCR lines, merges horizontally separated and vertically aligned fragments, handles the explicit Total Amount label and marks possible glued quantity/price cells as unreadable without inventing their values.
- Clean classification improved from 37/150 to 53/150 on the Pakistani-style set and from 43/152 to 67/152 on robustness. Macro end-to-end F1 moved from 6.33% to 28.75% and 5.33% to 27.46% respectively. Coverage remains limited, with many genuine Other decisions. Newly authored catalog terms use bounded literal matching. Default broad supermarket and grocer fallbacks were removed. Custom rules, the optional fuzzy mode and manually assigned categories remain available.
- Geometry was the same in both runs. It correctly detected 24/24 Pakistani-style positives and 23/23 robustness positives (mean IoU 1.000 and 0.999). The partial robustness scene fell back. All six fresh boundaries passed (mean IoU 0.9989). The old detector and discretionary manual correction were retained because the measured positive-set results did not support a change.
- The experimental candidate score tied both metrics on all 26 eligible development inputs. It was not enabled. On repeated CORD, it picked a result with better CER on four images and worse CER on four relative to the deployed score. The JSON retains the comparison.

## End-to-end timing

| Dataset | Phase 13 fixed median / P95 | Phase 14 Quick median / P95 |
| --- | ---: | ---: |
| Development | 207 / 297 ms | 1,098 / 1,653 ms |
| CORD | 250 / 488 ms | 1,760 / 3,841 ms |
| Pakistani-style | 310 / 344 ms | 1,553 / 1,688 ms |
| Robustness | 313 / 382 ms | 1,545 / 1,835 ms |
| Fresh synthetic | 431 / 553 ms | 1,361 / 1,494 ms |

The repeated rows compare historical Phase 13 timing with the Phase 14 repeat on the same Windows 11 Intel Core i7-10750H host using Python 3.12.15, OpenCV 5.1.0 and Tesseract 5.5.3.20260724. Separate sessions and system load can affect timing. The fresh baseline and Quick measurements used the same comparison session. Quick Scan samples up to three candidate paths. Its accuracy gains came with a higher processing-time cost. A single explicit OCR source remains available in Advanced Scan.

### Workflow benchmark

Three warmed local repeats per operation gave medians of **1.31 s** for one Quick Scan, **3.97 s** for three batch images and **7.77 s** for six. On 1,000 fictional saved records, exact duplicate lookup was **0.97 ms**, budget calculation **14.61 ms**, Dashboard calculation **36.91 ms**, and the Analytics summary **165.83 ms**. After narrowing the detail scope to January 1–15, 2025, CSV/Excel/JSON/printable generation measured **0.42/259.60/6.47/0.93 ms**. These are local processing timings, excluding UI rendering and file download. The larger unfiltered detail report triggered the configured 250-receipt/5,000-item/8 MiB safety limit, while the summary remained available. [Performance and image-hash probe JSON](../evaluation/results/phase14-performance-v1.json)

## Reproduce

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD.Path '.uv-cache'
uv sync --locked --offline
uv run --locked --offline python -m scripts.evaluate_phase14 --group development
uv run --locked --offline python -m scripts.evaluate_phase14
uv run --locked --offline python -m scripts.evaluate_phase14_fresh
uv run --locked --offline python -m scripts.benchmark_phase14
```

The repeated evaluation reads the existing private Phase 13 checkpoints. If needed, reproduce those checkpoints from the original Phase 13 commit and copy the ignored evidence directory on the project drive. Local per-receipt outputs contain recognition evidence and are excluded from Git. The committed results contain only aggregate metrics. The synthetic validation set was frozen before scoring and is too small to establish generalization. The CORD language mismatch, weak boundaries in unknown scenes, invalid OCR digits, dark shadows and missing receipt context still require review.
