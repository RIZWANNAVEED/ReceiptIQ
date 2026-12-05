# ReceiptIQ viva handoff

Rizwan Naveed, BCSF22M546. Release v1.0.0 documents the Phase 14 application and Phase 15 report. Start with the [technical report](ReceiptIQ_Technical_Report.pdf), [demo guide](../DEMO_GUIDE.md) and [system diagrams](../diagrams/README.md).

## Architecture and implementation

| Stage | Source | What to explain |
| --- | --- | --- |
| Acquisition | `receiptiq/acquisition.py`, `scan_session.py` | Pillow validates JPEG/PNG, EXIF orientation, sizes and dimensions. Original bytes and SHA-256 stay in memory while normalized RGB enters processing. |
| Vision | `preprocessing.py`, `detection.py`, `geometry.py` | NumPy arrays and OpenCV. Area downsampling, grayscale, Gaussian and median filters, global equalization and CLAHE, global/Otsu/adaptive thresholds, morphology, Canny, convex contours, polygon approximation, planar warp and optional Hough deskew. The original upright image is the fallback. |
| OCR | `recognition.py`, `ocr_candidates.py` | Local pretrained Tesseract 5 through PyTesseract. English and PSM 4 are defaults. Word boxes and engine confidence support evidence review. Quick Scan tries up to three original/corrected/processed candidates. |
| Parsing and categorization | `receipt_parser.py`, `receipt_review.py`, `categorization.py` | Group OCR rows, parse labeled values and infer spatial roles, preserve missing amounts and ambiguous evidence, reconcile with Decimal, and suggest literal/contextual categories with user override. |
| Persistence and reports | `storage_schema.py`, `storage.py`, `analytics.py`, `analytics_report.py`, `budgets.py` | SQLite v3 has `receipts`, one-to-many `receipt_items`, and independent `monthly_budgets` keyed by month/currency/category. Explicit saves, revision checks, exact Decimal amounts, duplicate warnings and bounded exports. |
| UI and demonstration | `app.py`, `scan_automation.py`, `lab_view.py`, `demo_view.py` | Streamlit Advanced/Quick/Batch, history, analytics and reports. Lab shows intermediate pixels, timings and OCR evidence. The demo uses an isolated fictional ledger. |

Processing flow: upload → validate → detect corners → correct perspective or fall back → enhance → recognize → parse → classify → review → confirm/save → history → analytics/report. Discuss the separate EXIF, projective and deskew stages and the boundary between the temporary session and the saved ledger.

## Equations to explain

- Grayscale uses Y = 0.299R + 0.587G + 0.114B. Gaussian smoothing weights neighboring pixels by distance. Otsu maximizes between-class variance σ² = ω₀ω₁(μ₀−μ₁)². Adaptive methods use a local mean (or weighted mean) minus a constant.
- Homography maps homogeneous points by x′ ∼ Hx, followed by division by the last coordinate. Four ordered corner correspondences determine a valid planar transform.
- CER and WER use (substitutions + deletions + insertions) / reference units. IoU is polygon intersection area divided by union area. Item F1 is 2PR/(P+R), with one-to-one normalized description matching.

## Scientific evidence and viva topics

Phase 13 used frozen phase12-v1 (176 images, 147 evaluation images, 135 independent evaluation families). Real CORD, fictional Pakistan-style and paired robustness outcomes are separate. Phase 14 repeated the examined corpus and separately froze six new fictional receipts. On the repeated Pakistan-style set, fixed-to-Quick macro CER changed from **10.51% to 2.62%**, item F1 from **31.54% to 80.54%**, and exact totals from **8/24 to 22/24**. CORD item F1 stayed near 5.6%. Quick Scan cost more time, and 29 CORD receipts had worse CER. [Phase 13 evidence](../scientific-evaluation.md) · [Phase 14 measurements](../phase14-evaluation.md)

Discuss why aggressive thresholding can erase small digits, why confidence is not a measured error rate, why geometry cannot fix curled receipts, why a total is preserved as missing instead of guessed, and why one-to-one matching and independent validation matter. Explain the observed drop in CORD item precision, the out-of-domain English OCR, small synthetic sample and lack of calibrated generalization. Discuss local unencrypted storage and the decision to keep perceptual duplicate matching experimental after a false match.

Recommended demonstrations: Grocery or perspective fixture in Quick Scan, perspective in Advanced Scan with manual/fallback inspection, uneven lighting in the Lab, and the offline University Demonstration. Use an isolated ledger when demonstrating save, categories, budgets and reports.
