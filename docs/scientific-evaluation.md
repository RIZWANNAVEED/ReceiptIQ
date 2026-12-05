# ReceiptIQ scientific evaluation

Phase 13 measures the approved ReceiptIQ application on the frozen Phase 12 corpus. The evaluated production commit is `dfe085a90ff9143282f0b650ff21e8190052ade7`. Each held-out result is reported within its own group. [Measured tables](phase13-measured-tables.md) · [Public JSON](../evaluation/results/phase13-v1.json) · [Ablation CSV](../evaluation/results/phase13-ocr-ablation.csv) · [Failure analysis](phase13-failure-analysis.md) · [Viva guide](phase13-viva.md)

## Dataset integrity and coverage

| Group | Images | Independent families | Purpose |
| --- | ---: | ---: | --- |
| Development | 29 | 10 | Regression and warm-up |
| CORD v2 | 99 | 99 | External real held-out receipts |
| Pakistan-style | 24 | 24 | Independent synthetic held-out documents |
| Robustness | 24 | 12 | Twelve controlled clean-to-perturbed comparisons |
| Evaluation groups | 147 | 135 | Group counts for coverage reporting |

The manifest SHA-256 is `654d7439c6087147befefb93f9f25d119b216397a29dfded8793558e60791fda`. The local rebuild and verification decoded 176 images with zero errors and zero exact duplicate images. One known near-template warning belongs to development. There were zero unresolved cross-partition near matches. The preparation exclusion for one oversized CORD image preceded evaluation and is separate from runtime results. CORD images, text and per-receipt predictions stay local. [Dataset card](dataset-card.md) · [Verification and licensing](dataset-preparation.md) · [Source register](dataset-sources.md)

## Experimental design

The benchmark uses a single worker and one internal OpenCV and OCR thread. Tesseract uses English data, OEM 1, PSM 4 and a 15-second call cap. Candidate search allows up to four attempts within a 45-second search cap. The runtime preflight checks the frozen manifest and annotation digests and verifies that the approved application code and lockfile have no changes. The resolved parameters, SHA-256 fingerprints, package versions, language and Tesseract hashes are in the public aggregate. [Frozen Phase 12 protocol](phase13-evaluation-protocol.md) · [Pre-run operational choices](phase13-method-lock.md)

1. **OCR.** Original RGB includes acquisition and EXIF orientation. The nine grayscale-based arms share the 1600 px limit and other defaults. Comparing Gaussian with grayscale isolates the filter. Comparing an enhanced arm with original RGB can also vary input size and the channel representation. Geometry-only permits the detector’s fallback. The fixed production arm applies standard Otsu preprocessing to corrected or fallback pixels. The search arm runs the existing candidate selector using only inference evidence. For diagnosis, an oracle ranks only the attempted candidates by CER, then WER, then request order.
2. **Geometry.** An annotated positive must meet both IoU ≥ 0.90 and mean corner distance divided by image diagonal ≤ 0.02. Accepted incorrect quadrilaterals contribute to accepted IoU/error. Fallback and runtime failures stay visible. Partial, ambiguous and no-document scenes are evaluated separately. CORD text boxes supply OCR evidence only. Deskew is an independent angle-limit experiment on the +11° control pair. Its residual is calculated from the known applied transform and correction angle.
3. **Structured data.** Parse independent reference text and, separately, fixed production OCR. Count exact normalized field matches only where annotated. Use ISO date/time and exact Decimal equality for amounts. Match item rows one-to-one by normalized description, consuming duplicate names in source order. Preserve punctuation. CORD uses top-level rows and reports nested rows separately. Unmatched items count toward missed labeled attributes. Category metrics use independent item labels, default merchant-aware rules, and separate clean, matched OCR and end-to-end tracks.
4. **Timing and uncertainty.** Use a monotonic timer. Measure the acquired-bytes-to-categorization path and stage distributions. Repeat the full warmed production path three times on a predetermined 12-image panel with three distinct families per group. Measure the actual candidate-search latency independently. Use 2,000 bootstrap draws at seed 130426 over independent families for paired mean CER changes. The bootstrap intervals are descriptive and come from the tested families.

## Metric definitions

CER and WER are substitutions plus deletions plus insertions divided by the count of reference characters or words. Collapse whitespace and use NFC. Keep case and punctuation. Words are whitespace tokens. An empty prediction on an annotated nonempty reference incurs deletions for all units. A missing or unusable reference contributes to coverage and outcome counts but has no error rate. Macro means average per-image rates. Pooled rates divide total edits by total reference units. Insertions can yield rates above 100%.

IoU divides polygon intersection area by union area. Corner error reports the accepted quadrilateral’s four Euclidean distances in upright image pixels after cyclic alignment, averaged per image. Normalized distance divides by image diagonal. The aggregate includes distribution and worst-corner diagnostics. Accepted-only errors are conditional on acceptance, alongside the all-positive correctness and fallback denominators.

Field accuracy divides correct predictions by annotated references, including missing predictions in the denominator. Line-item precision is matched rows over predicted rows in eligible images. Recall is matched rows over annotated rows. F1 is their harmonic mean. Category end-to-end accuracy divides correctly labeled matches by all independently labeled item references. Extra predictions contribute false positives to precision. Macro F1 averages supported categories with equal weight. Weighted F1 weights by label support. The confusion matrix shows actual emitted categories, including Other, a missing-prediction column and an extra-input row. The ambiguous rate flags a property of emitted decisions.

## Main findings

| Group | OCR references | Original CER / WER | Fixed production CER / WER | Heuristic CER / WER | Fixed path median / P95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| CORD | 99 | 65.30% / 88.82% | 64.69% / 85.51% | 56.79% / 76.09% | 250.49 / 487.97 ms |
| Pakistan-style | 24 | 2.55% / 23.45% | 10.51% / 47.17% | 2.62% / 23.84% | 310.02 / 344.48 ms |
| Robustness | 23 | 21.47% / 38.97% | 27.67% / 58.85% | 16.26% / 36.52% | 312.59 / 382.06 ms |

- **Ablations.** Among the isolated arms, CLAHE had the lowest macro CER on Pakistan-style receipts (2.48%), and Gaussian had the lowest macro WER (21.85%). Median filtering raised synthetic CER to 38.42%. On CORD, adaptive mean raised CER to 111.36% and WER to 177.46%. Fixed production worsened CER and WER on all 24 Pakistan-style images. Its macro CER change was +7.97 percentage points (family bootstrap 95% interval +6.09 to +9.69). CORD fixed production reduced macro CER by 0.61 points (interval −6.44 to +5.14), while pooled CER rose from 61.80% to 62.41%.
- **Candidate selection.** Compared with original CER, the heuristic improved 35/99 CORD, 5/24 Pakistan-style and 7/23 robustness images. It worsened 15, 7 and 6 respectively. Median searches took 1,020, 1,102 and 1,087 ms. Mean CER gaps to the attempted-candidate oracle were 4.12, 0.26 and 2.49 percentage points. Heuristic OCR returned no text on 17/99 CORD images. Fixed production returned no text on 27/99 CORD images and 1/29 development images. The matrix recorded no OCR timeouts or engine errors.
- **Confidence.** The fixed arm’s CER Pearson/Spearman correlations were −0.674/−0.665 on CORD, −0.893/−0.839 on Pakistan-style and −0.923/−0.921 on robustness, over 72, 24 and 23 scored images with confidence. The low-confidence word shares were 44.67%, 25.36% and 33.83%. One fictional Gaussian-noise image had confidence 81.90 and CER 12.60%, while another fictional held-out image had confidence 72.13 and CER 5.25%. The [confidence table](phase13-measured-tables.md#candidate-selection-and-confidence) also reports WER associations.
- **Geometry and deskew.** The detector correctly accepted 24/24 Pakistan-style positives and 23/23 robustness positives. Accepted mean IoU was 1.000 and 0.999 respectively. Mean normalized corner error was 0 and 0.00021 (mean distances 0 and 0.20 px). The clipped robustness scene fell back. The three CORD acceptances out of 99 are unlabeled for geometry. In robustness, the perspective-only path lowered CER from 21.47% to 17.46% while WER rose from 38.97% to 40.07%. The +11° fixture yielded a 10.82° estimate. The 8° cap declined correction and the 15° cap applied it, with a 0.18° affine-model residual.
- **Extraction and classification.** On Pakistan-style data, OCR-input merchant/date/total were correct on 23/24, 14/24 and 8/24, against 24/24 for each with clean text. CORD total accuracy was 10/94 from OCR and 50/94 from clean reference text. Pakistan-style OCR item precision/recall/F1 were 32.41%/30.72%/31.54%, versus 97.66% clean item F1. CORD item F1 was 5.61% from OCR and 15.58% from clean annotations. Pakistan-style category accuracy was 37/150 on authored inputs, 7/47 on matched OCR items and 7/150 end to end. End-to-end category macro/weighted F1 were 6.33%/5.95%. Robustness end-to-end category accuracy was 6/152. CORD has no eligible reference categories.
- **Robustness.** Across the 11 pairs with comparable OCR labels, degradation added 36.22 CER points on average (95% family bootstrap interval +16.39 to +54.13). Reduced resolution raised CER from 14.68% to 97.02%. One partial case is represented in geometry and timing only. All 176 images acquired successfully, and 120/147 evaluation images completed the fixed pipeline; the other 27 returned empty OCR.

The [measured tables](phase13-measured-tables.md) include all arms, mode-specific denominators, per-category results, candidate frequencies, accepted geometry distributions and timing percentiles. JSON also retains measurement counts and rates at full precision.

## Measured figures

![OCR preprocessing ablations](examples/phase13-ablation.png)

![OCR word confidence and error](examples/phase13-confidence.png)

![Automatic detection and accepted geometry](examples/phase13-geometry.png)

![Field accuracy and item matching](examples/phase13-extraction.png)

![Category confusion and F1](examples/phase13-categories.png)

![Controlled robustness pairs](examples/phase13-robustness.png)

![Local stage and total latency](examples/phase13-latency.png)

## Timing interpretation and resource boundaries

The run spanned December 4–5, 2026 (Pakistan time) on Windows 11 build 26300 and an Intel Core i7-10750H (6 physical cores, 12 logical processors). Local software included Python 3.12.15, OpenCV 5.1.0, NumPy 2.5.5, PyTesseract 0.3.13 and Tesseract 5.5.3.20260724. The installed data files were English and orientation/script detection (OSD). The latter has no recognition arm. The run recorded 824.21 s wall time, 171.77 s Python-only CPU time, approximately 966 MiB peak Python working set, and approximately 4.73 MiB private result storage. Physical RAM was 15.87 GiB, and approximately 5.62 GiB was available at the start. There were 176 completed sample checkpoints, 2,288 arm outcomes and 704 candidate attempts inside the heuristic arm. The repeated panel completed all 36 measurements.

Acquisition includes validation, decoding, EXIF normalization and the original-image hash. Media archive reads sit outside the per-image pipeline timer. Detection preparation, boundary search and warp have separate timing. Tesseract is launched locally per request. Its measured invocation includes PNG/TSV working-file handling. The full OCR wrapper separately records setup where applicable. The runner records parser and classifier times, in-process wall time and full pipeline status. A pipeline completion indicates that the stages ran and returned data. It says nothing about agreement with reference fields. The browser workflow and SQLite operations are excluded from measured CV pipeline latency.

The runtime ledger reports Python process CPU time and peak working set. Both exclude Tesseract child processes. Available physical RAM is a host snapshot. They are useful local indicators with limited scope. The checkpoint cap is 256 MiB with a 1 GiB free-space floor. The verified application writes transient OCR files under the project directory and cleans the temporary directories. Checkpoint data is retained by design. The local run uses no GPU, hosted runner, API or paid resource.

## Limitations and threats to validity

CORD tests Indonesian receipts with English recognition and the source’s annotated regions. Layout diversity, reading-order disagreement, coverage gaps and foreign amount formatting affect interpretation. Independent Pakistani-style content is fictional and relatively legible, so it is a test of this generation process and these particular variations. The one-source real corpus and the small number of independent synthetic families limit transfer claims. Rare category precision and recall may move substantially with a single observation. Deskew has one independently transformed family, and the model-based residual does not measure the post-deskew baseline direction of actual text.

The fixture-scale bootstrap summarizes uncertainty across the tested families. There was no confirmatory significance test. Local timings are tied to the tested hardware, process limits, storage and system load. There was no cold system or browser latency experiment. Subsequent runs on these examined receipts are repeated evaluations. New independent receipts are needed to validate any future improvements. [Failure analysis and next-phase backlog](phase13-failure-analysis.md)

## Reproduce locally

Run PowerShell from the repository root after following the [Phase 12 preparation guide](dataset-preparation.md) to make the verified corpus available.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD.Path '.uv-cache'
$env:PYTHONUTF8 = '1'
uv sync --locked --offline
uv run --locked --offline python -m scripts.validate_datasets
uv run --locked --offline python -m scripts.run_scientific_evaluation --run-id phase13-v1
uv run --locked --offline python -m scripts.render_scientific_evaluation --run-id phase13-v1
uv run --locked --offline python -m scripts.write_scientific_tables
```

A single group can be run by passing `--group development`, `--group cord`, `--group synthetic` or `--group robustness` with the same run ID. Rerunning an interruption resumes matching checkpoints. Use a new run ID on a different runtime or configuration. The renderer requires all arms, groups and the repeated panel before writing public summaries. To regenerate charts from published numbers without the source dataset, pass `--from-aggregate evaluation/results/phase13-v1.json` to the renderer. Run `python -m scripts.write_scientific_tables` to regenerate the Markdown tables from that aggregate.

Private evidence lives in the ignored `data/evaluation/<run-id>/` tree. Nobody needs a real ledger for this benchmark. Application regression uses a separate temporary synthetic SQLite database.
