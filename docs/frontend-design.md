# ReceiptIQ frontend design

ReceiptIQ uses Streamlit for the interface, OpenCV and Tesseract for image and text processing, and a local SQLite repository for saved expenses. The dashboard offers a quick scan action and an expense overview. Scan Receipt is the guided workflow for new receipts. Expense History is for finding and maintaining saved records. Settings contains local diagnostics, rule management, backup and privacy. Analytics and Computer Vision Lab identify their planned phases and link to the currently available tools.

## Design system

| Element | Design |
| --- | --- |
| Color | Cobalt blue `#2448c5` for primary actions, navy `#17274c` for the dashboard hero, slate `#182842` for text, teal `#176b60` for completed steps, white surfaces and a pale background `#f4f6fb`. |
| Typography | Streamlit’s local sans-serif stack, strong headings, numbered workflow labels and tabular figures for amounts. |
| Shape and spacing | A shared 8, 16, 24 and 32 px spacing scale, soft borders, rounded cards and a compact receipt logo. |
| Feedback | Native labeled controls and alert messages. Steps pair color with text. Focus outlines remain visible. Loading indicators reflect actual processing calls. |
| Layout | The main region has a maximum readable width. Dashboard cards wrap, scan steps move from seven to four to two columns and small-screen form columns stack. Tables scroll internally when necessary. |

The Streamlit theme lives in `.streamlit/config.toml`. CSS and shared helpers live in `receiptiq/frontend.css` and `receiptiq/frontend.py`. The locally drawn receipt decoration uses CSS. The styles use Streamlit’s theme options and named widget wrappers instead of generated class names. Text passed to HTML components is escaped, and native Streamlit controls handle receipt inputs, forms and tables.

## Guided scan and history

The scan page reports seven stages. Boundary correction and enhancement can be skipped, and the indicator describes them as optional. OCR, review confirmation, categorization, and saving show completion only when the corresponding result exists. A failed operation has a review state and a nearby message. Step links jump to visible controls. Existing presets, manual corners, candidate comparison, bounding boxes, provenance, and correction tools are available from the same workflow.

The review shows the OCR text beside structured fields on larger screens. The editor and evidence stack on narrow screens. Financial inconsistencies appear outside the provenance expander. Category assignments, override controls and a save confirmation appear after review. The table on a narrow screen may require horizontal scrolling to reach prices or totals.

History filters retain their values while switching pages within a session. Reset restores the defaults. The export panel offers two scopes. Current page exports up to 25 receipts. All matching exports the complete selection if it fits within 250 receipts, 5,000 items and 8 MiB of stored evidence. The repository applies the filters and sort inside one SQLite read transaction. An oversized selection reports an error and can be narrowed. The existing CSV protections and exact decimal exports apply to both scopes.

## Dashboard, state and privacy

Dashboard metrics come from read-only aggregates on the configured SQLite file. They return grouped currency summaries and at most six recent receipts and six attention records. Decimal sums preserve amounts, and currency selection prevents combining different currencies. Periods use printed transaction dates. Category spending excludes inferred, missing and conflicting item amounts. Attention counts include missing totals, incomplete details, checks that disagree, or Other items.

Streamlit reruns the page code when a user changes a widget. Session state retains active scan, review, and filter data between reruns. OCR, save, restore, and export actions require deliberate input. There is no shared financial cache on the dashboard. Reopening it queries current saved data. Prepared exports and backup downloads are snapshots made when requested.

The server binds to localhost with usage statistics disabled. Images are processed locally and stay in session memory. Confirmed saved receipts, OCR evidence and categories live in the configured SQLite file. Exports and backups contain private data. Restore remains an offline command and should be run with Streamlit stopped.

## Screens and measurements

See [local UI verification and timings](phase9-ui-verification.md) for measured results and captured screens using synthetic receipt data.

## Viva questions

- **What is a frontend?** It presents receipts and accepts user actions. The backend performs recognition, parsing and storage.
- **What does Streamlit provide?** Python widgets render a browser interface and communicate state changes to the local app.
- **What is a reactive rerun?** Changing a widget runs the script again. Existing session state supplies the active receipt and settings.
- **Why is there a separate component for workflow progress?** A component reuses the same layout and derives state from actual completed operations.
- **What makes the interface responsive?** Cards wrap, columns stack and media queries change step layouts as the viewport narrows.
- **How does the app communicate status without relying on color?** Completed, optional, current and review labels are visible, and errors use explicit text.
- **How do UI and UX differ?** UI describes what people interact with. UX includes how clearly they can finish a workflow, recover from errors, and trust a saved result.
