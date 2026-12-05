# ReceiptIQ

**Smart Receipt & Expense Categorizer**

Rizwan Naveed · BCSF22M546 · Undergraduate Computer Vision project

ReceiptIQ is a local Windows application for turning receipt photos into reviewed expense records. OpenCV corrects perspective and prepares images for pretrained Tesseract OCR. A rule-based pipeline extracts fields, identifies line items and suggests categories. The default currency is Pakistani rupees (PKR).

[Technical report PDF](docs/final/ReceiptIQ_Technical_Report.pdf) · [Editable report](docs/final/ReceiptIQ_Technical_Report.docx) · [Installation](docs/INSTALLATION.md) · [User guide](docs/USER_GUIDE.md) · [Developer guide](docs/DEVELOPER_GUIDE.md) · [Classroom demo](docs/DEMO_GUIDE.md)

![ReceiptIQ analytics using fictional expenses](docs/examples/phase15-overview.png)

The application runs on Python 3.12 with OpenCV, NumPy, Pillow, Tesseract, Streamlit, SQLite and OpenPyXL. The [architecture diagrams](docs/diagrams/README.md) follow image acquisition through confirmed storage. The [requirements matrix](docs/REQUIREMENTS_TRACEABILITY.md) maps these capabilities to code and tests.

ReceiptIQ opens to a currency-aware dashboard. It supports guided image acquisition, preprocessing, boundary correction, local Tesseract OCR, structured review, categorization, and SQLite expense history. The [project roadmap](PROJECT_ROADMAP.md) tracks the remaining work.

[v1.0.0 release](https://github.com/RIZWANNAVEED/ReceiptIQ/releases/tag/v1.0.0) · [Submission checklist](docs/final/SUBMISSION_CHECKLIST.md) · [Final verification](docs/final/RELEASE_VERIFICATION.md)

## Windows setup

Run the following in PowerShell from the repository root. Use an existing Python 3.12 installation if you have one. To install Python on the project drive, set the local uv directories shown below and run `uv python install --no-bin 3.12` before syncing.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD.Path '.uv-cache'
$env:UV_PYTHON_INSTALL_DIR = Join-Path $PWD.Path '.tools\python'
uv sync --locked
```

Install [Tesseract for Windows](https://github.com/tesseract-ocr/tesseract/releases/tag/5.5.3) with the English language data. ReceiptIQ checks these executable locations in order:

1. A file path in the `TESSERACT_CMD` environment variable.
2. `.tools/tesseract/tesseract.exe` relative to the project root.
3. `tesseract` on `PATH`.

For a custom installation, set the variable in the same PowerShell session before opening the app. Replace the example path with the location of your executable.

```powershell
$env:TESSERACT_CMD = 'E:\Tools\Tesseract-OCR\tesseract.exe'
```

## Run and verify

Run the app and select **Check OCR setup** on **Home** to verify that the executable and English data are available.

```powershell
uv run --locked streamlit run app.py
```

Run the standalone smoke check to render a synthetic text line with OpenCV and verify that PyTesseract recognizes it as `TOTAL 1250 PKR`.

```powershell
uv run --locked python -m scripts.check_ocr
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest
```

## Scan a receipt

1. Start the application and choose **Scan Receipt** in the sidebar.
2. Choose **Upload** to browse for a JPG, JPEG, or PNG, or drag the image into the uploader. Choose **Camera** to grant the browser camera permission and capture an image. Choose **Sample receipts** to open a bundled fixture.
3. Review the validation status, preview, dimensions, image mode, orientation, and SHA-256 hash. Choose **Clear image** to reset the active input.

The defaults are a maximum file size of 15 MiB (15,728,640 bytes), at most 25,000,000 decoded pixels, and at least 100 × 100 pixels. These defaults are defined in `ImageLimits` in [receiptiq/acquisition.py](receiptiq/acquisition.py). The app uses the detected format and shows a warning if the extension differs. Grayscale and transparent PNG images are converted to RGB for processing, with transparency composited on white. The original bytes stay in session memory.

Supported inputs are single still JPEG and PNG images. Camera capture depends on browser permission and working hardware. Geometric correction handles planar boundaries and conservative skew.

### Synthetic samples

The `samples/receipts` directory contains fictional grocery, restaurant, transportation, education/stationery, and inventory receipts with PKR amounts. They are generated development fixtures. Use the Transportation sample to see a source image stored sideways and corrected using its EXIF orientation. To regenerate the fixtures with the locked environment, run:

```powershell
uv run --locked python -m scripts.generate_samples
```

See the [image acquisition guide](docs/image-acquisition.md) for how validation and image representations work. The [project status](PROJECT_STATUS.md) records the current phase.

## Preview preprocessing

1. Acquire a valid receipt in **Scan Receipt**.
2. Choose **Original**, **Standard printed receipt**, **Uneven lighting**, **Noisy receipt**, or **Edge detection**.
3. Open **Algorithm settings** to adjust sizing, grayscale, filtering, contrast, thresholding, polarity, morphology, or Canny. Select **Process image**.
4. Use **Intermediate stage** to compare executed stages with the original normalized image. Open **Applied algorithms and timings** to see the settings and times for each stage.
5. Use **Reset preprocessing settings** to restore the selected preset defaults, or **Clear image** to remove the receipt. Replacing the receipt or changing settings invalidates its previous output.

The sample selector also lists seven synthetic variations for experimenting with illumination, contrast, noise, blur, and resolution. The default longest side is 1,600 pixels in the processing presets. The Original preset keeps the input dimensions. The edge map is displayed separately from the final receipt image. See the [algorithm and viva guide](docs/image-preprocessing.md) and [local measurement results](docs/phase3-measurements.md).

To regenerate the variations, educational comparison images, and measured timing table on the local CPU, run:

```powershell
uv run --locked --offline python -m scripts.generate_variations
uv run --locked --offline python -m scripts.check_preprocessing
```

## Detect and correct receipt boundaries

After acquiring a receipt, select **Detect receipt**. Use **Detection visualization** to inspect Canny edges, connected edges, contours, candidates, and selected numbered corners. The geometric score describes image geometry. Fallback keeps the original normalized image and reports unsuccessful detection.

Open **Manual corner correction** to edit corners in original-image coordinates and select **Apply manual corners**. **Reset to automatic corners** restores the detected values. **Bypass boundary correction** sends the original RGB image into the existing preprocessing section. **Reset boundary correction** clears correction settings and dependent results.

**Detection settings** includes the detection dimension limit, Canny thresholds, minimum coverage, edge closing, and optional conservative deskew. The default detector uses a 1,000-pixel maximum dimension and warps the original RGB image. Corrected output is limited to 4,000 pixels per side and 12 million pixels. The Phase 3 controls operate on the corrected image after a successful correction.

The sample selector includes 13 labeled detection fixtures with ground-truth coordinates. Regenerate and evaluate them locally with:

```powershell
uv run --locked --offline python -m scripts.generate_detection_samples
uv run --locked --offline python -m scripts.evaluate_detection
```

See the [boundary detection guide](docs/receipt-detection.md), [synthetic evaluation](docs/phase4-evaluation.md), and [actual stage examples](docs/examples/phase4-detection.png). Weak edges, ambiguous rectangles, partial frames, and curved documents can defeat this detector. The fallback and manual controls support these cases. The fixtures represent a small synthetic development set.

## Recognize receipt text

1. Acquire a receipt, optionally correct its boundaries and run preprocessing.
2. In **Text recognition**, select **Original RGB**, **Corrected RGB** when available, a preset, or **Selected preprocessing** after processing an image. Boxes will use that candidate's coordinate system.
3. Choose the installed language and page segmentation mode. Defaults are English, PSM 4 (variable-size column), and the LSTM engine (OEM 1). PSM 3, 6 and 11 are also available.
4. Select **Run OCR** for actual local recognition. Optional **Compare OCR candidates** evaluates a bounded set and displays individual scores. The selected source is a heuristic preference, not guaranteed to be the most accurate text.
5. Review recognized text, word count, mean/median confidence, low-confidence count and bounding boxes. Expand the structured data for words, lines, configuration and timings. Use **Download recognized text** for a UTF-8 TXT copy.
6. **Reset OCR result** removes recognition output. Image, geometry, preprocessing and OCR-setting changes invalidate stale results. Preview changes and TXT downloads do not rerun recognition.

Defaults are a 60-point low-confidence threshold, 15 seconds per OCR candidate, four comparison candidates and a 45-second comparison budget. Controls permit at most six candidates, 60 seconds per call and a 120-second comparison budget. OCR inputs accept uint8 RGB, grayscale or binary intensity arrays, up to 25 megapixels and 10,000 pixels per side. There is no OCR on the Canny edge map by default. Confidence is not a probability of correctness.

Original bytes remain in session memory. Recognition uses automatically cleaned temporary files under `.tools/tmp/ocr` on the project drive; it does not permanently save uploaded receipts or OCR text. Only synthetic development fixtures and their generated evidence belong in Git. All computation is local and CPU-based, and hosted CI remains gated by the zero-cost policy.

Generate renderer-derived reference text and repeat the bounded synthetic OCR experiment:

```powershell
uv run --locked --offline python -m scripts.generate_samples
uv run --locked --offline python -m scripts.evaluate_ocr
```

See the [OCR concepts and viva guide](docs/ocr-recognition.md), [preliminary OCR evaluation](docs/phase5-evaluation.md), and [raw measured results](docs/phase5-results.json). Preprocessing and heuristic selection can worsen OCR, and low-resolution text remains difficult. Multi-column reading order, handwriting, Urdu recognition and physical webcam capture remain unverified.

## Review extracted receipts

After running OCR, open **Review Extracted Receipt**. Compare fields and item rows with the original recognized text. Enter dates as YYYY-MM-DD and use decimal amounts such as 1250.50. Edit prices or quantities directly in the table, use its blank row to add items, and check **Remove** to omit a row.

Select **Validate edits** to review arithmetic and field provenance, then **Confirm reviewed receipt** to enable the JSON download. Download includes the original OCR evidence and distinctions between extracted, inferred, missing and edited fields. **Reset extracted receipt** restores automatic values. A new receipt or OCR run clears the previous review.

The review stays in session memory until you explicitly save the confirmed receipt. To regenerate structured synthetic fixtures and evaluate clean text and real OCR locally, run:

```powershell
uv run --locked --offline python -m scripts.evaluate_extraction
```

See the [extraction and viva guide](docs/receipt-information-extraction.md), [measured field results](docs/phase6-evaluation.md), and [actual extracted JSON](docs/phase6-example.json).

## Categorize items and manage rules

Confirm the receipt review to see item categories, explanations, and known category totals. Use an item's selector to override its category or return it to **Automatic**. **Reapply category rules** loads the latest local rules. **Reset manual category overrides** restores all automatic assignments for that receipt. The reviewed JSON download includes categories and the unallocated difference from the grand total.

In **Settings**, add, test, edit, disable or delete literal rules. Choose a category, match type and priority, then explicitly save the rule. A correction can also suggest an exact rule. Custom rules are saved locally in the ignored `data/category-rules.json` file. **Reset rules to defaults** removes the custom rules after confirmation.

Use the category samples in **Scan Receipt** to try mixed receipts. To regenerate the synthetic examples and evaluate the clean-text and OCR workflows locally, run `uv run --locked --offline python -m scripts.evaluate_categories`. [Category rules and viva guide](docs/expense-categorization.md) · [Measured results](docs/phase7-evaluation.md)

## Save and manage expenses

Confirm a receipt review and select **Save confirmed receipt**. If an exact image or possible transaction duplicate appears, inspect the matched receipt IDs and cancel or explicitly save another copy. **Expense History** supports merchant, receipt number and item search, category/date/amount/currency/payment/status filters, sorting, and 25 receipts per page.

Open a receipt to edit fields, items, categories and notes, or confirm deletion of that one record. Previous OCR evidence stays available. Browser export offers receipt and item CSV files, a two-sheet Excel workbook, and detailed JSON for the current page or all matching records within 250 receipts, 5,000 items and 8 MiB of stored evidence.

The private SQLite file defaults to `data/private/receiptiq.db`. Set `RECEIPTIQ_DB_PATH` before launching to use another location. The backup download snapshots the whole configured database. For restore, stop Streamlit before running the documented offline command. It checks compatibility and creates a safety backup before replacing records. [SQLite and restore guide](docs/sqlite-expense-management.md) · [Measured database performance](docs/phase8-performance.md)

The Dashboard reports saved spending per selected currency, lists recent receipts, and highlights receipts that need review. Scan Receipt displays optional correction and enhancement steps alongside review and save progress. Settings provides OCR diagnostics, category rules and backup access. [Frontend design and usage](docs/frontend-design.md)

## Explore the Computer Vision Lab

Open **Computer Vision Lab** in the sidebar. Choose a synthetic sample, upload a local JPEG or PNG, or explicitly offer your current image from **Scan Receipt**. Inspect pixels and histograms, change preprocessing and geometric parameters, compare actual results, and run local Tesseract on up to two profiles. **Complete Pipeline** shows the actual stages, failures and fallbacks. It offers optional OCR, extraction and category previews without saving records.

Use **Guided viva demonstrations** for suggested samples and settings. The lab can export processed and comparison PNGs, histogram and timing CSVs, evidence JSON and recognized text. CER and WER require independently verified reference text. Lab state stays separate from Scan Receipt and the database. [Lab user guide and screenshots](docs/computer-vision-lab.md) · [Viva guide](docs/computer-vision-viva.md) · [Measured examples](docs/phase10-experiments.md)

## Analyze and report saved spending

Open **Analytics**, choose one currency and a transaction-date preset, then refine the selection under **More filters**. View daily through yearly trends, item categories, merchants, payment methods, comparisons, inventory expenses, and missing or inconsistent data. Category filters limit category spending to matching item lines. Receipt grand totals and tax, discounts, service charges, and unallocated amounts remain visible separately.

In **Reports**, prepare and download a CSV, Excel workbook, JSON, or printable HTML summary. Use your browser's Print dialog to save the HTML as a PDF. All matching records contribute to summaries. Detailed Analytics exports allow up to 250 receipts, 5,000 items and 8 MiB. [Analytics guide and viva questions](docs/financial-analytics.md) · [Measured correctness, performance and screenshots](docs/phase11-verification.md)

## Prepare the evaluation dataset

The frozen `phase12-v1` manifest covers 176 images across development, held-out evaluation and paired robustness partitions. Raw CORD v2 images and source annotations stay in the ignored local dataset directory. New fictional Pakistan-style receipts and their labels can be generated from the same seed.

```powershell
uv run --locked --offline python -m scripts.prepare_datasets --download-cord
uv run --locked --offline python -m scripts.validate_datasets
```

Use the project-local uv cache from the Windows setup section. The optional dataset download fetches the verified public CORD test shard. The scripts use the installed dependencies. [Preparation guide](docs/dataset-preparation.md) · [Dataset card and coverage](docs/dataset-card.md) · [Source and license register](docs/dataset-sources.md) · [Phase 13 protocol](docs/phase13-evaluation-protocol.md)

## Scientific evaluation

The Phase 13 results cover 13 preprocessing and OCR paths, receipt geometry, exact field and item extraction, classification, paired robustness and local CPU latency. CORD, Pakistani-style synthetic and robustness results are reported separately. The public aggregate excludes real images, source annotations and OCR text.

[Scientific report](docs/scientific-evaluation.md) · [Measured tables](docs/phase13-measured-tables.md) · [Ablation CSV](evaluation/results/phase13-ocr-ablation.csv) · [Viva guide](docs/phase13-viva.md)

## Quick Scan, batch, budgets, and demonstration

Choose **Quick Scan** on the Scan Receipt page for automatic preparation and OCR. Choose **Advanced Scan** for the existing CV controls or **Batch** for up to ten receipts, each reviewed and saved separately. Use **Monthly Budgets** to compare PKR or other currency budgets with dated spending. **University Demonstration** uses fictional receipts and an isolated synthetic ledger.

[Phase 14 user guide](docs/phase14-improvements.md) · [Before-and-after measurements](docs/phase14-evaluation.md)
