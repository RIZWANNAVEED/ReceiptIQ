# Computer Vision Lab

Explore how the same receipt changes as it moves through ReceiptIQ. The lab uses the existing OpenCV processing and local Tesseract OCR. It shows intermediate pixels, measurements and failure decisions so you can explain the result during a viva.

## Start and select an image

From the project folder in PowerShell, sync the lockfile and launch the app. Set up local English Tesseract first if you want to run OCR. The [Windows setup guide](../README.md#windows-setup) lists the executable lookup order.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD.Path '.uv-cache'
uv sync --locked --offline
uv run --locked --offline streamlit run app.py
```

Open the local URL Streamlit prints, then select **Computer Vision Lab** in the sidebar.

- **Bundled samples** includes fictional receipts, degraded variations, photo-like geometric scenes and synthetic skew lines.
- **Upload local image** accepts JPEG and PNG. The acquisition module validates content and dimensions and preserves the original bytes.
- **Scan Receipt handoff** takes an explicit snapshot of the acquired image. On Scan Receipt select **Make image available in Computer Vision Lab**, then choose **Load Scan Receipt image** in the lab. Lab results and settings stay separate from Scan Receipt.

Choose a **Lab experiment** and use **Run experiment** or the action specific to that experiment. Change settings and run again to observe the new output. **Reset experiment** clears results and restores parameter defaults for the current mode. **Clear lab image** clears the current lab selection or upload and its results. The Scan Receipt handoff is retained as an explicitly offered source within the same session so it can be loaded again.

## Experiments and controls

| Experiment | Try these controls | Inspect |
| --- | --- | --- |
| Image Fundamentals | Select RGB, R, G, B or grayscale. Choose X and Y within the acquired image. | The actual pixel, nearest-neighbor magnification, encoded and decoded sizes, and exact grayscale or RGB histograms of the working frames. |
| Resize | Choose area, nearest, bilinear or bicubic. Set a long side, or set width and height independently. | Compare pixel counts, dimensions, detail and elapsed time. |
| Noise Reduction | Select Gaussian or median, an odd 3–31 px kernel and Gaussian sigma. Add seeded Gaussian or salt-and-pepper noise. | Compare filters on the same input. Inspect Gaussian weights and small text in the zoom pair. |
| Contrast Enhancement | Select global equalization or CLAHE. Set clip limit and a square tile grid. | Compare position-aware contrast, before/after histograms and optional alternate enhancement. |
| Thresholding | Select Global, Otsu, Adaptive Mean or Adaptive Gaussian. Set cutoff, polarity, block size and C as available. | See the chosen Otsu threshold, histogram marker, binary image and foreground/background proportions. Adaptive methods include a global comparison. |
| Morphological Operations | Choose erosion, dilation, opening or closing, rectangle/cross/ellipse, kernel size, polarity and 1–5 iterations. | Compare the actual binary input, kernel, result and foreground pixel change. |
| Edges and Contours | Adjust the Canny threshold pair and Gaussian smoothing. Switch to contours for coverage, closing, epsilon and score controls. | Inspect the binary edge map, edge density, contour and candidate overlays, counts, areas, perimeters and rejection reasons. |
| Geometric Correction | Use detection defaults, adjust four corners, reset, bypass or run Hough deskew with an angle limit. | Compare the numbered original-space corners, destination corners, matrix and warp. For deskew inspect eligible segments, angles and the decision. |
| OCR Analysis | Select any two profiles and PSM 3, 4, 6 or 11. Select **Run real OCR comparison**. | Compare actual words, boxes, confidence, timing and reference-based CER/WER when available. |
| Algorithm Comparison | Try Gaussian vs median, equalization vs CLAHE, Otsu vs adaptive, erosion vs dilation, or original vs corrected. OCR is optional. | Compare real outputs, settings, synchronized relative crops, intensity statistics and times. |
| Complete Pipeline | Pick a production preset, toggle perspective and deskew, then run image processing. Run OCR explicitly, optionally with extraction and categories. | Choose from actual stage images and inspect the stage ledger. Extraction and category preview are read-only. |

Use **Guided viva demonstrations** to choose a topic and load its sample and starting controls. The expected observation describes what to inspect. Each experiment still needs a local run. [Viva walkthrough](computer-vision-viva.md)

## Evidence and exports

The stage tables report input and output dimensions, parameters, status and measured milliseconds. Time for detection image preparation is grouped on its Canny row. The total image pipeline time includes orchestration, with OCR, parsing and categorization shown separately. Skipped stages have no generated image. Automatic geometry can fall back to the upright input. Hough deskew can decline when eligible line evidence is weak.

Expand **Experiment downloads**. The histogram CSV is available with its chart. **Prepare experiment files** enables processed PNG, comparison PNG, timing CSV and configuration/evidence JSON. OCR panels also offer UTF-8 TXT. Evidence JSON includes real confidence, boxes and CER/WER when available. Reference text comes from the fixture renderer or an explicitly supplied checked transcription. Uploaded receipts have no reference by default. CER and WER use case-sensitive NFC text with whitespace collapsed. Insertions can produce rates above 100%.

![Phase 10 synthetic thresholding experiment in Chrome](examples/phase10-threshold.png)

[Perspective screenshot](examples/phase10-perspective.png) · [OCR screenshot](examples/phase10-ocr.png) · [1024 px layout](examples/phase10-lab-1024.png) · [768 px layout](examples/phase10-lab-768.png) · [390 px layout](examples/phase10-lab-390.png)

## Limits and privacy

Acquisition follows the shared validation limits of 15 MiB, 25 megapixels and at least 100 × 100 pixels. The full upright image is available for pixel coordinates and perspective mapping. Lab processing and corrected outputs are generally bounded to 1,600 pixels on the longest side. Display images are bounded to 1,000 pixels. Histogram plots count the experiment's actual working frames, which may be visually scaled for display. Interactive OCR runs at most two candidates with a 15-second timeout per candidate. Supplied OCR reference text is limited to 1,500 characters and edit-distance work is bounded. Evidence files use a 10 MiB per-file limit.

The lab keeps the active experiment and any prepared files in session state. It uses no shared private image cache and performs no SQLite writes. Source bytes, OCR text and downloads may contain private data. Keep user-generated evidence out of Git. Tesseract runs on the local CPU, and its temporary files are cleaned by the existing recognition module. Histogram plots use the Altair dependency already included in the lockfile. Hosted services and billing are unnecessary for the lab.
