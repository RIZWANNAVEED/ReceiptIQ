# Classroom demonstration

## Preparation

Verify English Tesseract with scripts.check_ocr and start the app locally. In a fresh PowerShell session choose a new receipt database by setting $env:RECEIPTIQ_DB_PATH = Join-Path $PWD.Path 'data/demo/classroom.db' before launch. The built-in University Demonstration manages its own synthetic ledger. Avoid opening personal records during the presentation.

## Short version, 3–5 minutes

1. Open Scan Receipt and choose Sample receipts. Select Grocery or the perspective fixture. Start Quick Scan.
2. Show the accepted correction or fallback and the text source. Point to one OCR-derived field and one item. Explain how a corrected value differs from recognized evidence.
3. Confirm the review, show suggested categories, and explicitly save the fictional receipt. Open Expense History and Analytics. Select the correct currency and date range.
4. Explain in one sentence why some receipts require manual input. Show one measured CER comparison.

## Extended version, 10–15 minutes

1. Introduce the problem and follow the [architecture diagram](diagrams/system.svg) from original image to reviewed record.
2. Choose Advanced Scan, load the perspective receipt, run detection and inspect corners. See how clipping causes fallback and how manual coordinates can be adjusted.
3. In the Lab, use the uneven-light fixture to contrast grayscale, Otsu and adaptive output. Show word boxes and discuss why confidence and true accuracy differ.
4. Review and save a bundled expense into the test ledger. Show item categories, report export, budget comparison and the demonstration’s isolation.
5. Compare original Phase 13 results with Phase 14 repeats and the six fresh fictional examples. Mention the CORD language mismatch, OCR failures and slower candidate search.

## When a demonstration step fails

For failed boundaries use Bypass or a known perspective fixture. If OCR is unavailable, show saved fictional evidence from [the OCR examples](SCREENSHOT_CATALOG.md), then inspect Lab pixels and the [structured example](phase6-example.json) offline. Use University Demonstration when no classroom ledger is available. Keep the prepared report PDF open for metrics and diagrams.
