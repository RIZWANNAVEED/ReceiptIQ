# Phase 10 preliminary lab experiments

These are measured synthetic development cases from one Windows CPU run with Tesseract 5.5.3.20260724, English, OEM 1 and PSM 4. Every row compares Original RGB with one actual processing profile on the same fixture. Processing is the sum of recorded image-stage times for the selected profile. The detector profile includes detection and any warp. The OCR column measures the original and selected profile separately. Neither column includes browser rendering.

Reproduce from the project directory after setting the project-local uv cache as shown in the [Windows setup guide](../README.md#windows-setup).

```powershell
uv run --locked --offline python -m scripts.evaluate_lab --output .tools/phase10-experiments.json --examples docs/examples/phase10-comparisons.png
```

CER is character edits per reference character and WER is word edits per reference word. Both keep punctuation and case and normalize Unicode and whitespace. The reference comes from the synthetic renderer. The ambiguous scene has no single reference. Higher Tesseract confidence by itself cannot establish improvement. Rows are a development demonstration with one image per condition.

| Synthetic input | Compared profile | CER original → profile | WER original → profile | Processing (ms) | OCR original → profile (ms) |
| --- | --- | ---: | ---: | ---: | ---: |
| Grocery | Otsu | 1.23% → 2.47% | 14.81% → 25.93% | 2.19 | 337.59 → 326.64 |
| Uneven lighting | Adaptive Gaussian | 95.06% → 2.47% | 96.30% → 29.63% | 4.70 | 281.07 → 315.69 |
| Low contrast | CLAHE | 1.23% → 1.23% | 14.81% → 14.81% | 1.11 | 244.16 → 229.86 |
| Gaussian noise | Gaussian 5 × 5 | 2.47% → 1.85% | 29.63% → 22.22% | 0.56 | 309.26 → 242.11 |
| Salt-and-pepper noise | Median 5 × 5 | 54.32% → 60.49% | 137.04% → 85.19% | 1.32 | 327.97 → 269.55 |
| Mild blur | Otsu | 1.23% → 6.17% | 14.81% → 25.93% | 0.52 | 250.51 → 215.79 |
| Low resolution | Otsu | 34.57% → 36.42% | 81.48% → 77.78% | 0.17 | 206.29 → 188.13 |
| Perspective | Perspective correction | 88.27% → 9.88% | 92.59% → 37.04% | 36.83 | 204.91 → 304.08 |
| Weak contrast boundary | Geometry fallback | 2.47% → 2.47% | 29.63% → 29.63% | 3.08 | 261.37 → 245.31 |
| Ambiguous scene | Geometry fallback | Unavailable | Unavailable | 60.38 | 248.45 → 227.70 |

Otsu raised both error rates on the clean Grocery and mildly blurred examples. Median reduced word error but increased character error on the impulse-noise fixture. Weak edges prevented a usable boundary in the Weak Contrast scene. Ambiguous produced 12 candidates and the detector declined to choose between similarly ranked boundaries. The separate deskew fixture contributed 28 eligible segments. The applied correction was 4.09° in 98.17 ms, consistent with the rendered slope.

![Synthetic originals and actual adaptive threshold, geometry correction and fallback results](examples/phase10-comparisons.png)

The passing local headless Chrome run measured 595.36 ms from the real two-profile OCR button click to visible results. On the isolated production perspective sample it measured 92.83 ms for detection feedback, 185.32 ms for preprocessing feedback and 469.05 ms from OCR click to recognized text and review feedback. These UI measurements include the request and rendering work and are separate from the image-stage and Tesseract times above.
