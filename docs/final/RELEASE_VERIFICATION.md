# ReceiptIQ v1.0.0 release verification

The approved documentation baseline was `2fb62c500e716734eb20a4ff2cac49819971906a` on `dev`. The release updates project version metadata and adds submission material and synthetic evidence. The application source and historical scientific results match the approved baseline.

| Check | Result |
| --- | --- |
| Offline dependencies | Locked synchronization passed. A new virtual environment in a disposable local clone installed from the project cache, recognized English text and served HTTP 200 without the external dataset. |
| Tests | All 524 tests passed, including schema v2-to-v3 migration, rollback, backups, custom rules, formula safety, duplicates and reporting. |
| Lint and OCR | Ruff lint and format checks passed. Tesseract 5.5.3.20260724 recognized `TOTAL 1250 PKR`. |
| Data integrity | Frozen dataset validation decoded 176 images with zero errors, zero exact duplicates and one known within-partition perceptual warning. |
| Browser | Local Chrome verified the upload, correction, preprocessing, OCR, extraction, categorization, explicit save, history, analytics and export path. It also exercised Quick Scan, mixed batch and separate save, budgets, the Lab and the isolated demo. Viewport checks covered 1440, 1024, 768 and 390 px. |
| SQLite | The synthetic ledger passed integrity and foreign-key checks. An offline restore retained 10 receipts and the PKR 400.00 budget, and the restored ledger was verified after HTTP 200 on restart. |
| Documents | The 33-page report PDF, editable report and three-page manual are available with diagrams, scientific evaluation and setup guides. Word-specific pagination remains unverified. |
| Security and privacy | Tracked paths and credential patterns were audited. Uploads, SQLite ledgers, private checkpoints and external receipt data stay local. Source review covered escaped HTML output, bound query parameters, spreadsheet exports and scoped OCR temporary directories. This was a code and artifact review with regression tests. |

## Final browser evidence

[Dashboard](../examples/phase16-dashboard.png) · [Quick Scan](../examples/phase16-quick.png) · [Batch results](../examples/phase16-batch.png) · [Reports](../examples/phase16-reports.png) · [Analytics at 390 px](../examples/phase16-analytics-390.png) · [Budgets at 390 px](../examples/phase16-budgets-390.png)

The screenshots and test databases use fictional records. Physical webcam and manual screen-reader testing remain unverified. The original Phase 13 and repeated and fresh Phase 14 metrics are available in the [scientific report](../scientific-evaluation.md) and [Phase 14 comparison](../phase14-evaluation.md). Hosted CI stays gated. Additional service cost was PKR 0.
