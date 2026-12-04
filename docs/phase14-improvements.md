# ReceiptIQ Phase 14 guide

## Quick Scan and Advanced Scan

Open **Scan Receipt** and choose **Quick Scan**. Upload or select a receipt, then select **Run Quick Scan**. The app validates the image, detects its boundary, prepares OCR candidates, recognizes text locally and presents the ordinary receipt review editor. Processing evidence includes the geometry result, OCR input and attempted candidates. A fallback warning identifies cases where the detector kept the original image. Review the fields, item rows and categories, then confirm and save explicitly. Selecting a new image or clearing it invalidates the Quick Scan result. A result stays in the current browser session until replaced or cleared.

**Advanced Scan** preserves the boundary editor, preprocessing controls, individual OCR sources and the full guided workflow. It is the default for compatibility with existing workflows. It also provides the single-candidate path when scan speed matters.

## Batch receipts

On **Scan Receipt**, choose **Batch** and select up to ten images, with a combined limit of 40 MiB and the existing per-image size and dimension limits. **Process batch** validates and processes one image at a time. A corrupt file or no-text result is listed while other files continue. An exact copy of an already recognized image in the batch links back to the first entry without running duplicate OCR. The per-receipt selector opens the source transcript and structured review. Finish and save a review before switching entries. An unsaved editor reopens with the automatic extraction. A saved batch entry displays its receipt ID and cannot be saved again from that batch.

The duplicate preview can use exact SHA-256 and stored transaction evidence. The database repeats duplicate checks within the save transaction. A separate intentional-duplicate confirmation remains available for distinct receipt entries when appropriate. Batch results keep structured evidence in memory. They release full-size decoded images after each file. Clear the batch to remove upload and batch result state.

## Monthly Budgets

Choose **Monthly Budgets**, enter a month as YYYY-MM, and choose a currency and scope. **Overall** compares with dated receipt grand totals. A category compares with dated known line totals. Add or edit the amount, toggle **Budget enabled**, and use the explicit confirmation to delete. The view discloses undated receipts and incomplete spending. Remaining and percentage calculations use Decimal. When a budget is zero, the percentage is undefined. When amounts are missing, the app distinguishes the known total from unavailable spending and shows a warning. Taxes, discounts and other receipt-level differences remain unallocated in category totals.

Budget data uses a new SQLite schema v3 table keyed by month, currency and category. The atomic migration keeps the prior receipt and item schema intact. Restoration accepts verified v1–v3 ReceiptIQ snapshots. Earlier schemas are validated at their original version and upgraded in an isolated memory snapshot before the target is replaced. A safety copy preserves the pre-restore database, including budgets when present.

## University Demonstration

Open **University Demonstration** and choose a perspective, lighting or structured receipt example. Select **Run demonstration** to inspect the original image, Canny edges, contours, perspective-corrected pixels, thresholding, recognized text, extracted fields and categories. The analytics example uses a temporary synthetic SQLite file under the project’s ignored tooling directory. The file is closed and removed once its summary has been calculated. The demonstration has no financial recording controls. **Exit demonstration** returns to Dashboard and releases the example state.

## Reliability, security, and privacy

- Recognition and geometry run locally. Streamlit binds to loopback with optional telemetry disabled. OCR working files are automatically cleaned under the project drive. Clearing an image removes dependent scan output and its unconsumed Lab handoff.
- Receipt bytes, OCR evidence, saved expense data and evaluation checkpoints remain local. Receipt images are validated by format and decoded dimensions. Filename display never selects a server path for uploads. Batch input uses the same limits.
- SQLite writes use bound values and atomic transactions. Stale budget writes produce an explicit refresh message. Backup and restore validate the expected schema, integrity, relationships and budget decimals. Tests use isolated synthetic databases.
- CSV exports escape formula-like text, spreadsheet exports use safe text cells where appropriate, and printable HTML escapes data. Streamlit receipt displays that support Markdown now escape dynamic text in filename, merchant, OCR evidence and category explanation cells. Category rule previews render as plain text. Browser tests use a local profile with external name resolution disabled.
- SQLite and downloaded backups are local, **unencrypted files**. Keep them under the operating system’s user and disk protections. Private exports, databases, raw datasets and per-sample predictions remain excluded from Git. No production diagnostics or data were sent to external security scanners.

The installed language data supports English recognition and orientation/script detection. Additional locally installed languages remain selectable in Advanced Scan. Urdu receipt recognition and parsing were outside the verified workflow. Physical webcam capture and manual screen-reader testing were not performed.

The perceptual-hash probe matched all 12 same-image transformations at distance ≤4 and also flagged one of 15 different synthetic receipts. The application keeps exact SHA-256 and transaction-based duplicate detection. The two kinds of evidence require review before an intentional duplicate is saved.

### Browser captures

[Quick Scan](examples/phase14-quick.png) · [Mixed batch](examples/phase14-batch.png) · [Budgets](examples/phase14-budgets.png) · [Budgets at 390 px](examples/phase14-budgets-390.png) · [University Demonstration](examples/phase14-demo.png)

[Phase 14 measurements](phase14-evaluation.md) · [Phase 13 evidence](scientific-evaluation.md)
