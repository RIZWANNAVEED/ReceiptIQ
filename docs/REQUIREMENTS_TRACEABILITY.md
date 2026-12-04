# Requirements traceability

| ID | Requirement | Implementation | Verification | Status |
| --- | --- | --- | --- | --- |
| R01 | JPEG/PNG, original bytes, EXIF, limits | acquisition.py, scan_page.py | tests/test_acquisition.py | Verified |
| R02 | Resize through Canny, warp and fallback | preprocessing.py, detection.py, geometry.py | Phase 13 geometry and tests/test_detection.py | Verified |
| R03 | Real OCR, boxes, bounded comparisons | recognition.py, ocr_candidates.py | scripts/check_ocr.py, tests/test_recognition.py | Verified |
| R04 | Structured fields and line items | receipt_parser.py, receipt_review.py | tests/test_receipt_parser.py, Phase 14 report | Verified with measured errors |
| R05 | Configurable categories and overrides | categorization.py, category_view.py | tests/test_categorization.py, Phase 14 report | Verified with measured errors |
| R06 | SQLite CRUD, duplicates, backup | storage.py, storage_backup.py | tests/test_storage.py, restore checks | Verified |
| R07 | Trends and exact reports | analytics.py, analytics_report.py | tests/test_analytics.py, tests/test_analytics_report.py | Verified |
| R08 | Lab and offline classroom mode | lab_view.py, demo_view.py | tests/test_lab_view.py, Phase 14 browser | Verified |
| R09 | Quick Scan and independent batch | scan_automation.py | tests/test_phase14.py, Phase 14 browser | Verified |
| R10 | Dated category and overall budgets | budgets.py, storage_schema.py | tests/test_phase14.py, Phase 14 browser | Verified |
| R11 | Physical camera input | scan_page.py | camera widget tests | Widget verified; physical capture unverified |
| R12 | Language generalization | recognition.py | English and CORD stress evaluation | English tested; Urdu and other language targets unverified |
| R13 | Preserve evidence and cost constraints | .gitignore, AGENTS.md | frozen digests, Actions gate and synthetic fixtures | Verified |

[Testing details](TESTING_SUMMARY.md) · [Phase 13](scientific-evaluation.md) · [Phase 14](phase14-evaluation.md)
