# ReceiptIQ

**Smart Receipt & Expense Categorizer**

Rizwan Naveed · BCSF22M546 · Undergraduate Computer Vision project

ReceiptIQ is a Windows local web application for turning receipt images into expense records. The planned workflow uses OpenCV for image processing, Tesseract for text recognition, and configurable rules for parsing and categorization. The default currency is Pakistani Rupees (PKR).

ReceiptIQ provides image acquisition, validation, and OpenCV preprocessing in Scan Receipt, plus an English OCR setup check on Home. The [project roadmap](PROJECT_ROADMAP.md) tracks the remaining work.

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

Supported inputs are single still JPEG and PNG images. Animated PNG, PDF, and HEIC are outside this phase's format support. Camera capture depends on browser permission and working hardware. Phase 2 can validate that a file is a supported image. The geometric correction section handles planar boundaries and conservative skew. Recognizing receipt text and extracting expenses are later phases.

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
