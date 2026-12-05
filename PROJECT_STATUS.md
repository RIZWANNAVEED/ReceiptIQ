# ReceiptIQ project status

The stable submission snapshot is identified by the `v1.0.0` release tag. Phase 15 was approved at `2fb62c5`.

## Verified functionality

- Acquisition validates JPEG and PNG content and retains exact source bytes and SHA-256 in memory.
- The independent Phase 3 pipeline provides intensity processing and separate Canny maps.
- Receipt detection reuses the detection-oriented Phase 3 pipeline, scores convex quadrilaterals, maps corners to original resolution, and applies bounded perspective correction.
- Scan Receipt supports original, contour, candidate, numbered-corner, warped, and optional deskew views. Manual coordinates and bypass support unsuccessful or incorrect automatic results.
- Corrected RGB enters the existing preprocessing controls. Replacing an image or changing detection settings invalidates dependent results.
- Deterministic synthetic scene geometry, per-stage CPU timing, and failure cases are documented in [Phase 4 evaluation](docs/phase4-evaluation.md).
- Local Tesseract recognizes original, corrected, deskewed and preprocessed intensity images. It returns actual words, boxes, reading order, line groups, confidence and measured latency. Scan Receipt includes bounded candidate comparison, TXT download, error messages and stale-result invalidation.
- English, LSTM OEM 1 and PSM 4 are the defaults. PSM 3/4 tied on the five clean development layouts; all four supported PSMs remain selectable. Confidence and heuristic scores are explicitly distinct from measured accuracy.
- Renderer-derived references cover all five fictional receipt types. CER/WER utilities and the [Phase 5 preliminary evaluation](docs/phase5-evaluation.md) retain failure cases and worse preprocessing results.
- Local Phase 5 checks passed: 289 tests including all 210 approved tests, locked offline sync, Ruff, real Tesseract integration/smoke, Streamlit health and headless Chrome workflows. No physical webcam capture was performed.
- Hosted CI stays gated under the zero-cost policy. Verification uses the local locked environment. Physical webcam capture remains unverified.

- Structured extraction uses OCR geometry, regular expressions, source evidence and Decimal reconciliation. Receipt review supports editable fields and items, reset, confirmation and JSON export.
- Clean and OCR-input measurements are recorded separately in the [Phase 6 evaluation](docs/phase6-evaluation.md).

- Confirmed receipt reviews include explainable item categories, manual overrides, Decimal summaries, and augmented JSON export. Category settings persist explicitly saved literal rules in a local ignored file.
- [Phase 7 evaluation](docs/phase7-evaluation.md) records clean and real OCR results across all 15 categories.

- Confirmed reviews can be saved to SQLite with item categories and provenance. Expense History supports search, filters, sorting, paging, editing, duplicate acknowledgement and confirmed deletion.
- Local exports include CSV, Excel and JSON. SQLite snapshots can be downloaded and restored with the tested offline command. [Database guide](docs/sqlite-expense-management.md) · [Benchmark](docs/phase8-performance.md)

- The dashboard uses saved SQLite data and separates currencies. The guided scan, history and Settings pages share a responsive light theme. Filtered export supports a bounded all-matching option.

- The interactive Computer Vision Lab reuses the production algorithms for pixel and histogram inspection, preprocessing, geometry, OCR and pipeline visualization. It adds guided viva demonstrations, stage timings and evidence exports. Lab sessions are independent of Scan Receipt and do not write database records.
- [Phase 10 lab guide](docs/computer-vision-lab.md) · [Viva walkthrough](docs/computer-vision-viva.md) · [Measured experiments](docs/phase10-experiments.md)

- Analytics reads exact reviewed financial data from SQLite, separates currencies and shows trends, item categories, merchants, payment methods, period comparisons, inventory expenses and data-quality findings.
- Analytics exports CSV, OpenPyXL Excel, JSON and printable HTML. Its summary and detail scopes are explicit, and prepared reports are invalidated when the matching records change. [Analytics guide](docs/financial-analytics.md) · [Verification and benchmarks](docs/phase11-verification.md)

- The frozen Phase 12 corpus contains 176 verified images across development, held-out and controlled-robustness partitions. The 99 CORD v2 source images stay in the verified local archive. The new fictional receipts have independently specified field, item, category and geometry labels.
- [Dataset preparation and verification](docs/dataset-preparation.md) · [Coverage and statistics](docs/dataset-card.md) · [Phase 13 protocol](docs/phase13-evaluation-protocol.md)

- Phase 13 evaluated 13 OCR paths across all 176 frozen images. CORD, Pakistani-style synthetic and paired robustness results are separate. The report includes geometry, clean and OCR extraction, classification, timing, failure analysis and the measured charts. [Scientific evaluation](docs/scientific-evaluation.md) · [Measured tables](docs/phase13-measured-tables.md)
- Locked offline sync, 507 automated tests, Ruff lint and format, English Tesseract and Streamlit health HTTP 200 passed. The local browser verified the complete scan-to-report workflow on an isolated SQLite ledger. Hosted GitHub Actions remains gated by the zero-cost policy.

- Quick Scan compares up to three OCR inputs and uses the shared review editor. Batch supports up to ten sequential receipts with independent status and explicit saves. Monthly budgets use SQLite schema v3 and exact Decimal calculations. University Demonstration runs on synthetic receipts and an isolated ledger. [Phase 14 guide](docs/phase14-improvements.md)
- Phase 14 retains the original evidence and publishes [repeated and fresh synthetic measurements](docs/phase14-evaluation.md), including slower Quick Scan processing and weak CORD structured extraction. The original detector and original OCR ranking are still in use.

- Phase 15 documents the verified Phase 14 application in [the 33-page technical report](docs/final/ReceiptIQ_Technical_Report.pdf), editable Word, and the [user and developer guides](docs/DEVELOPER_GUIDE.md). The original Phase 13 and repeated/fresh Phase 14 results remain archived separately.
- Local regression passed 524 tests, locked offline sync, Ruff lint and format, English Tesseract, Streamlit health and a new local browser run on fictional receipts. [Testing summary](docs/TESTING_SUMMARY.md) · [Screenshot catalog](docs/SCREENSHOT_CATALOG.md)

- The v1.0.0 submission package includes [release verification](docs/final/RELEASE_VERIFICATION.md), the [submission checklist](docs/final/SUBMISSION_CHECKLIST.md), and the [viva handoff](docs/final/VIVA_HANDOFF.md).

Phase 17 requires explicit approval.
