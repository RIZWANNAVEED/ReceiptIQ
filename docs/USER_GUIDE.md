# ReceiptIQ user guide

## Start and find your way

Run uv run --locked streamlit run app.py and open http://127.0.0.1:8501. Dashboard shows spending and outstanding review issues. Use the sidebar to move among Scan Receipt, Expense History, Analytics, Monthly Budgets, Computer Vision Lab, University Demonstration and Settings.

## Scan and review

1. Select Scan Receipt and upload a JPEG or PNG, or use Sample receipts. The upload is limited to 15 MiB, 25 megapixels and at least 100 × 100 px. Camera capture requires browser permission and a working camera.
2. Quick Scan runs automatic preparation and OCR. In Advanced Scan choose Detect receipt, review the colored corner markers, and adjust original-image coordinates when needed. Bypass correction to preserve the original upright image if the crop is unreliable.
3. Choose an enhancement preset or adjust Algorithm settings, then Process image. Examine the intermediate output. In Text recognition choose Original RGB, Corrected RGB or a generated source and Run OCR. Use the word boxes to trace suspicious words.
4. In Review Extracted Receipt compare the text and values. Correct dates as YYYY-MM-DD, check the grand total and currency, and add, edit or remove missing item rows. Use exact decimal values. Confirm reviewed receipt to inspect categories or download JSON.
5. Adjust suggested categories if needed, then Save confirmed receipt. When shown duplicate matches, compare the earlier records before deciding whether to save a separate copy.

![Actual advanced OCR screen and word boxes](examples/phase9-ocr.png)

<!-- page -->
# History, research and reports

Use Expense History to filter by currency, dates and other available criteria. Open a stored receipt to edit fields and items. Select the confirmation checkbox before deleting a record. Export receipt or item CSV, Excel or JSON; wider selections can exceed the detail cap.

In Analytics select a currency and transaction date range. Inspect totals, trends, categories, merchants, payment methods and data-quality warnings. Prepare the desired report under Reports. Printable HTML can be printed through the browser. Detail downloads allow up to 250 receipts, 5,000 items and 8 MiB.

In Computer Vision Lab select a fictional sample or explicitly hand off your current scan. Use guided experiments to compare grayscale, histogram, edges, perspective or OCR. Results stay outside the personal ledger. In Settings test a category rule before saving it locally. Keep rules specific and review ambiguous matches.

![Analytics with a verified fictional ledger](examples/phase15-overview.png)

<!-- page -->
# Batch, budgets and demonstration

Choose Batch in Scan Receipt to process up to ten images and 40 MiB combined. Choose a result, finish its review and save separately. Unsaved batch edits reopen with the automated extraction. In Monthly Budgets choose month, currency and an overall or category scope. Disabled budgets remain recorded. Undated and missing figures are disclosed. University Demonstration is an offline walkthrough of fictional data using an isolated ledger.

![Actual mixed batch results](examples/phase14-batch.png)

## Backups and recovery

In Settings download a database backup and keep it in a protected location. To restore, stop Streamlit, check the intended configured database path, then run uv run --locked python -m scripts.restore_database PATH_TO_BACKUP --confirm-replace. Restore validates the file and creates a safety backup. If OCR returns nothing, check English data and try a sharp, well-lit photo or Original RGB. If automatic detection declines, use manual corners or bypass. If report details exceed a limit, narrow the filters or use a summary. SQLite and backups are local unencrypted files.
