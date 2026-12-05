# Phase 13 failure analysis

The evaluation preserves errors from the approved application. The measured results keep CORD, Pakistani-style synthetic and robustness cases separate. Real-receipt evidence is summarized in counts and associations. Individual examples are fictional. [Scientific report](scientific-evaluation.md) · [Measured tables](phase13-measured-tables.md)

## How examples were selected

The pre-run lock chose the first fictional sample by identifier meeting each failure condition. For the worst OCR preprocessing change, it chose the largest production-minus-original CER delta, breaking ties by identifier. Geometry results retain incorrect acceptances and fallback. Parser input comparisons provide evidence about OCR and rules separately. Their differences can include lost geometry/reading-order information and cannot be attributed to a single cause by subtraction.

CORD’s annotation scope is orthogonal to language and OCR performance. The aggregate tracks unsupported fields, exact amount mismatches, missing predictions, detector behavior on unlabeled images and candidate failures. Its annotated regions can omit visible text, so extra text and sequence differences can add edit operations even when individual words are readable. The source geometry lacks document-corner truth. [CORD mapping and limitations](dataset-card.md)

## Observed cases

| Issue | Fictional or aggregate evidence |
| --- | --- |
| Uneven lighting | `pk-r003-uneven-lighting` had 2.45% original CER and 71.27% fixed production CER, the largest production-minus-original change across the fictional evaluation images. Its boundary was correct, while production missed all seven reference items. The heuristic returned 2.45% CER. |
| Reduced resolution and blur | Reduced resolution raised fixed CER from 14.68% to 97.02%, and motion blur raised it from 4.55% to 81.59%. Both damaged the text while their boundaries still passed. |
| Clipped boundary | Automatic detection declined `pk-r012-partial` and kept the upright input. This is a fallback over one negative robustness scene. Its OCR transcript is ineligible for accuracy. The annotated positives had no incorrect acceptances. CORD had three accepted geometries without annotated document corners, so their correctness is unknown. |
| Date and amounts | On `pk-h002`, the OCR date was `06-07-2026` for printed `05-07-2026`. It also lost the decimal separator in `12,280.82`, and the structured total was missing. On `pk-h005`, the structured total was `19508.19` against `19569.19`. |
| Item association and quantities | `pk-h001` missed five of seven reference descriptions. OCR merged quantity and price tokens, reading the fictional row `Arcade tokens 2 @ 214.23 428.46` with the middle tokens as `2621423`. On `pk-h007`, one matched quantity was 40 for a printed 4. |
| Class rules and merchant context | `pk-h001` labeled an independently annotated Education item as Other even on the clean authored description with merchant context. On the Pakistan-style cohort, 81.33% of clean label instances emitted Other. This points to rule coverage before OCR is involved. |
| Candidate ranking | `pk-h002` rose from 4.02% original CER to 4.22% with heuristic selection despite improving on the fixed arm’s 13.05%. |
| Real-domain and sequence coverage | CORD had 27 empty fixed OCR outputs. CORD annotated-text item F1 was already 15.58% with clean parser input. Source language, reference ordering and unsupported formatting are plausible contributors. This corpus does not independently label errors by cause. |

## Phase 14 backlog

| Priority | Candidate work | Evidence to retain and verification to add |
| --- | --- | --- |
| P1 | Improve receipt boundary acceptance safeguards and evaluate cropping damage. | Investigate misses, incorrect accepts and geometry-only OCR losses. Establish a development gate and report correct accepts, negative acceptance and fallback separately on new data. |
| P1 | Diagnose OCR ordering and numeric field loss. | Use localized word-alignment traces on development fixtures to separate substituted characters, block order, printed-value loss and field rules. Recheck amount and receipt field accuracy as separate metrics. |
| P1 | Reassess when to use fixed preprocessing or candidate search. | Gate costly comparisons on evidence available during inference. Compare with untouched data, retain timeout and worsened counts, and quantify accuracy and runtime together. |
| P2 | Improve line-item recall and price-column association. | Add unit tests for OCR row fragmentation, duplicate descriptions, quantity placement and separated prices. Track matched-item attributes and false positives. |
| P2 | Verify merchant-context ambiguity and sparsely supported categories. | Add independently labeled development cases and preserve Other, missing and extra outcomes. Compare clean, matched and end-to-end category metrics. |
| P2 | Measure generalization and operational robustness. | Obtain appropriately licensed real Pakistani receipts and assess script/language scope, shadows, motion and low-resolution capture. Keep independent families distinct and get separate approval before implementing enhancements. |

Phase 14 awaits approval. Comparisons on the now-examined fixtures are repeat measurements. A new independent corpus is required for fresh held-out claims.
