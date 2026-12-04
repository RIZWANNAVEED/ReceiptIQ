# Phase 5 preliminary synthetic OCR evaluation

Engine: Tesseract 5.5.3.20260724; English, LSTM OEM 1. Application default PSM 4. All results are genuine local CPU measurements.

The reference text comes from the receipt renderer, not OCR. Normalized metrics use NFC and whitespace collapse, preserving case, digits, currency and punctuation. Raw metrics and word boxes are in [the JSON evidence](phase5-results.json). WER splits on whitespace in both modes. OCR invocation times include PyTesseract temporary-file I/O, lock wait and TSV deserialization; they are not executable-only times.

## Page segmentation experiment

Five clean layouts, original RGB, one call per PSM/layout. Arithmetic means of per-image error rates:

| PSM | Mean CER | Mean WER |
| --- | ---: | ---: |
| 3 | 0.58% | 7.23% |
| 4 | 0.58% | 7.23% |
| 6 | 3.28% | 11.06% |
| 11 | 4.40% | 11.80% |

## Candidate comparison

Five candidates for each flat receipt/variation; six for the perspective scene. The app defaults to four and exposes up to six. Ground truth is used only to measure errors after heuristic selection.

| Fixture | Candidate | CER | WER | Mean confidence | Words | OCR ms | Selected |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| receipts/grocery.png | Original RGB | 1.23% | 14.81% | 81.40 | 25 | 199.20 |  |
| receipts/grocery.png | Grayscale | 1.85% | 22.22% | 87.66 | 24 | 186.96 |  |
| receipts/grocery.png | Standard printed receipt | 4.32% | 33.33% | 85.89 | 23 | 179.03 |  |
| receipts/grocery.png | Uneven lighting | 2.47% | 29.63% | 90.19 | 23 | 176.86 | Yes |
| receipts/grocery.png | Noisy receipt | 13.58% | 59.26% | 69.92 | 27 | 176.91 |  |
| receipts/restaurant.jpg | Original RGB | 0.62% | 8.00% | 86.17 | 24 | 199.77 |  |
| receipts/restaurant.jpg | Grayscale | 0.62% | 8.00% | 85.58 | 24 | 189.71 |  |
| receipts/restaurant.jpg | Standard printed receipt | 3.09% | 24.00% | 88.79 | 22 | 179.10 | Yes |
| receipts/restaurant.jpg | Uneven lighting | 2.47% | 24.00% | 86.15 | 22 | 176.33 |  |
| receipts/restaurant.jpg | Noisy receipt | 11.11% | 68.00% | 70.00 | 26 | 182.87 |  |
| receipts/transportation.jpeg | Original RGB | 0.00% | 0.00% | 87.42 | 21 | 205.46 |  |
| receipts/transportation.jpeg | Grayscale | 0.00% | 0.00% | 86.05 | 21 | 178.72 |  |
| receipts/transportation.jpeg | Standard printed receipt | 2.08% | 14.29% | 88.19 | 20 | 167.96 | Yes |
| receipts/transportation.jpeg | Uneven lighting | 3.47% | 28.57% | 81.49 | 20 | 185.02 |  |
| receipts/transportation.jpeg | Noisy receipt | 11.81% | 57.14% | 70.50 | 24 | 169.76 |  |
| receipts/education-stationery.png | Original RGB | 0.52% | 6.45% | 94.09 | 30 | 209.34 | Yes |
| receipts/education-stationery.png | Grayscale | 0.52% | 6.45% | 93.63 | 30 | 203.04 |  |
| receipts/education-stationery.png | Standard printed receipt | 1.55% | 9.68% | 91.97 | 30 | 199.69 |  |
| receipts/education-stationery.png | Uneven lighting | 0.52% | 6.45% | 89.99 | 30 | 202.14 |  |
| receipts/education-stationery.png | Noisy receipt | 8.25% | 32.26% | 77.44 | 34 | 197.84 |  |
| receipts/business-inventory.png | Original RGB | 0.56% | 6.90% | 92.72 | 28 | 200.41 | Yes |
| receipts/business-inventory.png | Grayscale | 0.56% | 6.90% | 92.66 | 28 | 196.25 |  |
| receipts/business-inventory.png | Standard printed receipt | 2.22% | 10.34% | 89.04 | 28 | 196.20 |  |
| receipts/business-inventory.png | Uneven lighting | 1.11% | 13.79% | 87.01 | 27 | 183.95 |  |
| receipts/business-inventory.png | Noisy receipt | 9.44% | 37.93% | 69.14 | 32 | 186.51 |  |
| variations/uneven-lighting.png | Original RGB | 95.06% | 96.30% | 95.87 | 1 | 158.31 |  |
| variations/uneven-lighting.png | Grayscale | 95.06% | 96.30% | 95.73 | 1 | 135.30 |  |
| variations/uneven-lighting.png | Standard printed receipt | 95.06% | 96.30% | 85.68 | 1 | 124.74 |  |
| variations/uneven-lighting.png | Uneven lighting | 1.85% | 22.22% | 81.95 | 24 | 179.19 | Yes |
| variations/uneven-lighting.png | Noisy receipt | 95.06% | 96.30% | 95.77 | 1 | 124.68 |  |
| variations/salt-and-pepper.png | Original RGB | 54.32% | 137.04% | 36.60 | 43 | 268.02 |  |
| variations/salt-and-pepper.png | Grayscale | 52.47% | 133.33% | 37.10 | 42 | 280.37 |  |
| variations/salt-and-pepper.png | Standard printed receipt | 9.26% | 44.44% | 70.39 | 27 | 176.08 | Yes |
| variations/salt-and-pepper.png | Uneven lighting | 30.86% | 92.59% | 40.66 | 32 | 241.17 |  |
| variations/salt-and-pepper.png | Noisy receipt | 12.35% | 59.26% | 66.56 | 27 | 179.17 |  |
| variations/low-resolution.png | Original RGB | 34.57% | 81.48% | 61.77 | 18 | 183.91 | Yes |
| variations/low-resolution.png | Grayscale | 33.95% | 70.37% | 60.37 | 17 | 169.91 |  |
| variations/low-resolution.png | Standard printed receipt | 50.62% | 85.19% | 51.32 | 19 | 158.80 |  |
| variations/low-resolution.png | Uneven lighting | 40.12% | 74.07% | 57.15 | 17 | 176.17 |  |
| variations/low-resolution.png | Noisy receipt | 80.25% | 92.59% | 67.43 | 7 | 138.38 |  |
| detection/perspective.png | Original RGB | 88.27% | 92.59% | 96.69 | 2 | 172.11 |  |
| detection/perspective.png | Corrected RGB | 9.88% | 37.04% | 63.90 | 31 | 253.09 |  |
| detection/perspective.png | Grayscale | 12.35% | 44.44% | 63.08 | 33 | 212.52 |  |
| detection/perspective.png | Standard printed receipt | 12.96% | 48.15% | 69.88 | 27 | 188.60 |  |
| detection/perspective.png | Uneven lighting | 29.01% | 92.59% | 72.02 | 41 | 196.38 | Yes |
| detection/perspective.png | Noisy receipt | 25.31% | 74.07% | 49.46 | 31 | 193.06 |  |

## Aggregate observations

Across nine images, original mean CER/WER: 30.57%/49.29%; heuristic-selected mean CER/WER: 9.27%/35.78%.

Empty outputs: 0/46 candidate calls. Separate blank-image check: 0 words, success=False, no confidence invented. Selected-source frequencies: {'Uneven lighting': 3, 'Standard printed receipt': 3, 'Original RGB': 3}.

First OCR call in this experiment process: 232.98 ms. Three later original-grocery repetitions averaged 194.61 ms. This is not a cold OS-cache benchmark: earlier regression checks may have warmed files.

| Fixture | Candidate generation ms | Total comparison ms | Geometry ms (separate) |
| --- | ---: | ---: | ---: |
| receipts/grocery.png | 8.91 | 931.10 | Not run |
| receipts/restaurant.jpg | 4.37 | 935.15 | Not run |
| receipts/transportation.jpeg | 3.53 | 913.08 | Not run |
| receipts/education-stationery.png | 5.95 | 1021.20 | Not run |
| receipts/business-inventory.png | 4.49 | 970.84 | Not run |
| variations/uneven-lighting.png | 4.07 | 728.41 | Not run |
| variations/salt-and-pepper.png | 4.02 | 1152.23 | Not run |
| variations/low-resolution.png | 1.65 | 830.66 | Not run |
| detection/perspective.png | 4.25 | 1224.60 | 34.2821 |

## Actual before/after text

The original and selected candidate use the same reference. All candidate results above are retained, including worse preprocessing outputs.

### receipts/grocery.png

Reference:

```text
Fern Basket Grocers
SYNTHETIC RECEIPT
Sample 01    2026-10-03
ITEM PKR
Basmati rice 2 kg 780.00
Milk 1 L 295.00
Apples 1 kg 380.00
TOTAL 1,455.00
Development fixture
```

Original RGB: CER 1.23%, WER 14.81%, mean confidence 81.40432836, OCR 199.20 ms.

```text
Fern Basket Grocers
SYNTHETIC RECEIPT
Sample 01 2026-10-03
ITEM PKR
Basmatirice 2 kg 780.00
Milk 1L 295.00
Apples 1 kg 380.00
TOTAL 1,455.00
Development fixture
```

Uneven lighting: CER 2.47%, WER 29.63%, mean confidence 90.1926122173913, OCR 176.86 ms.

```text
Fern Basket Grocers
SYNTHETIC RECEIPT
Sample01 2026-10-03
ITEM PKR
Basmatirice 2 kg 780.00
Milk 1L 295.00
Apples 1kg 380.00
TOTAL 1,455.00
Development fixture
```

![Actual OCR bounding boxes](examples/phase5-grocery.png)

### variations/salt-and-pepper.png

Reference:

```text
Fern Basket Grocers
SYNTHETIC RECEIPT
Sample 01    2026-10-03
ITEM PKR
Basmati rice 2 kg 780.00
Milk 1 L 295.00
Apples 1 kg 380.00
TOTAL 1,455.00
Development fixture
```

Original RGB: CER 54.32%, WER 137.04%, mean confidence 36.60120951162791, OCR 268.02 ms.

```text
Fern:Basket Grocers
. SYNTHETIC RECEIPT:
_ Sample 61: 2026-10-03
ITEM. : ehaes 2. ae wa PKE.
Be ematirice 2kg: * ; _ “780.00. *:
NIK EL 3 Paoe ahs 295.00".
Apples Pkg! in ony ea ee 8 380,00
TOTAL 28 a8.00°
Development fixtute
```

Standard printed receipt: CER 9.26%, WER 44.44%, mean confidence 70.38987418518518, OCR 176.08 ms.

```text
Fern Basket Grocers
_ SYNTHETIC RECEIPT
Sample 01 2026-10-03
TEM . PKR
Basmatirice 2 kg 780.00
Milk 1L 295.00
Apples tkg 380.00
~ FOTAL 1,455.00
Development hxtute
```

![Actual OCR bounding boxes](examples/phase5-salt-and-pepper.png)

### detection/perspective.png

Reference:

```text
Fern Basket Grocers
SYNTHETIC RECEIPT
Sample 01    2026-10-03
ITEM PKR
Basmati rice 2 kg 780.00
Milk 1 L 295.00
Apples 1 kg 380.00
TOTAL 1,455.00
Development fixture
```

Original RGB: CER 88.27%, WER 92.59%, mean confidence 96.6890105, OCR 172.11 ms.

```text
Development fixture
```

Uneven lighting: CER 29.01%, WER 92.59%, mean confidence 72.01549665853659, OCR 196.38 ms.

```text
Fern Basket Grocers !
SYNTHETIC RECEIPT |
SampieQ1 2026-10-03
ITEM PKA |
|
| Basmatirice 2 kg 780.00 |
|
| Milk TL 2965.00 —
|
| Apptes tkg 380.00 |
| |
| |
| TOTAL 1,455.00 _
Development fixture
```

![Actual OCR bounding boxes](examples/phase5-perspective.png)

## Limits

This small synthetic development set is not a real-world test set. Layouts and fonts are limited; candidate selection has no access to ground truth and may prefer a worse CER/WER. A high engine confidence is not an accuracy probability. Timings are local observations, not real-time guarantees. Formal evaluation belongs to Phase 13.
