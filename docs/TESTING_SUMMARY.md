# Testing summary

Application baseline 3b552d8cc235cd441b69075a000ea164aead5463. Phase 15 reran the complete 524-test automated suite. It includes unit, integration, AppTest, genuine OCR, transaction, migration and scientific metric cases, so 524 is the overall count. Phase 13 recorded 507 passing tests. Locked offline synchronization, Ruff lint and format passed. The English smoke recognized TOTAL 1250 PKR. Frozen dataset validation decoded 176 images with zero errors, zero exact duplicates and one known within-partition perceptual warning.

| Area | Evidence |
| --- | --- |
| CV and OCR | Acquisition limits and EXIF, preprocessing profiles, geometry and fallback, word boxes, English smoke, candidate scoring. |
| Structured data | Parser evidence, item columns, Decimal validation, categories and review state. |
| Database and privacy | Isolated SQLite transactions, duplicate confirmation, export safety, revisions, backup and offline restore. |
| Financial reporting | Currency separation, budget date eligibility, known versus missing amounts and detail limits. |
| Scientific metrics | Frozen manifests, independent references, grouping, CER/WER, geometry, item and category metrics and privacy-safe aggregates. |
| Browser and startup | Streamlit health HTTP 200. Local Chrome exercises a synthetic scan-to-report workflow. Phase 14 adds separate Quick Scan, mixed batch, budget, demo and restart checks. |
| Responsive | Local browser evidence at 1440, 1024, 768 and 390 px. |
| Hardware and hosted | Physical webcam and manual screen-reader testing remain unverified. Hosted CI is gated under the zero-cost policy. |

[Regression test locations](../tests) · [Phase 14 evidence](phase14-evaluation.md) · [Screenshot catalog](SCREENSHOT_CATALOG.md)
