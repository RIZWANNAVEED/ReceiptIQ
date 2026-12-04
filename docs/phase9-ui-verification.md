# Phase 9 UI verification

Local headless Chrome used an isolated SQLite database with 30 generated Phase 8 fixtures in PKR, USD, and EUR. The integrated scan added a real OCR result from a synthetic perspective image. No private receipt data appears in these screenshots.

## Browser measurements

Single observed local run. Startup measures process launch to the first successful local health response. The first dashboard load starts from a fresh Chrome tab. Action measurements end when the expected result becomes visible to the browser harness, which polls at about 35 ms intervals. They include interaction and rendering overhead.

| Action | Observed ms |
| --- | ---: |
| Streamlit launch to HTTP 200 | 2,241 |
| First dashboard render | 4,575.41 |
| Navigate from Dashboard to Expense History | 196.65 |
| Apply a merchant search | 112.47 |
| Navigate to Settings | 305.13 |
| Detect a boundary and render success | 246.64 |
| Enhance the selected image and render success | 209.94 |
| OCR to visible extracted review | 930.85 |

## Responsive and workflow checks

| Viewport | Observed result |
| --- | --- |
| 1440 px | Dashboard, currency switch, history search and reset, actual 30-record JSON export, Settings, and full perspective-image upload through OCR, review, categorization, save and stored edit. |
| 1024 px | Dashboard, Scan Receipt, Expense History and Settings navigation and page-width checks passed. |
| 768 px | Dashboard action labels and content became readable after panels stacked earlier. Navigation and page-width checks passed for all four working pages. |
| 390 px | Navigation drawer opened and closed, a Transportation sample fit its available width, and genuine OCR reached the stacked receipt review. Dashboard, Scan Receipt, Expense History and Settings passed page-width checks. Wide data grids still scroll internally. |

The browser also checked an invalid image, a keyboard-activated workflow link, and the actual saved stage. Existing tests cover camera widget rendering, duplicate warnings, category overrides, editing, confirmed deletion, and offline restore. Physical camera capture and manual screen-reader testing remain unverified.

## Actual application captures

![Desktop dashboard with currency-specific spending and recent synthetic receipts](examples/phase9-dashboard.png)

- [Scan with image and workflow stages](examples/phase9-scan.png)
- [OCR text and word locations](examples/phase9-ocr.png)
- [Structured review and arithmetic warning](examples/phase9-review.png)
- [Expense History filters and saved records](examples/phase9-history.png)
- [Settings and backup controls](examples/phase9-settings.png)
- [390 px dashboard](examples/phase9-dashboard-390.png)
- [390 px receipt review](examples/phase9-mobile-review.png)
