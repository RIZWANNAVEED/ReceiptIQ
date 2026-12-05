# Phase 6 synthetic field evaluation

Six deterministic local development receipts, including one detailed receipt. Clean text comes from the renderer. End-to-end tests use original normalized RGB, local English LSTM OCR and PSM 4. Each image is processed once.

Exact match means the observed field equals the reference as serialized. Inferred defaults do not count. Item fields are compared in printed row order. Extra item counts are shown separately. Blank reference fields are reported independently.

| Field | Clean exact / present | OCR exact / present | Clean absent / absent expected | OCR absent / absent expected |
| --- | ---: | ---: | ---: | ---: |
| merchant | 6/6 | 6/6 | 0/0 | 0/0 |
| transaction_date | 6/6 | 6/6 | 0/0 | 0/0 |
| transaction_time | 1/1 | 1/1 | 5/5 | 5/5 |
| receipt_number | 1/1 | 1/1 | 5/5 | 5/5 |
| currency | 6/6 | 6/6 | 0/0 | 0/0 |
| subtotal | 1/1 | 1/1 | 5/5 | 5/5 |
| tax | 1/1 | 1/1 | 5/5 | 5/5 |
| discount | 1/1 | 1/1 | 5/5 | 5/5 |
| service_charge | 1/1 | 1/1 | 5/5 | 5/5 |
| grand_total | 6/6 | 6/6 | 0/0 | 0/0 |
| payment_method | 1/1 | 1/1 | 5/5 | 5/5 |
| description | 17/17 | 14/17 | 0/0 | 0/0 |
| quantity | 9/9 | 8/9 | 8/8 | 8/8 |
| unit_price | 2/2 | 2/2 | 15/15 | 15/15 |
| line_total | 17/17 | 17/17 | 0/0 | 0/0 |

| Fixture | Item rows expected / clean / OCR | Acquire ms | OCR ms | Parse ms | End-to-end ms |
| --- | --- | ---: | ---: | ---: | ---: |
| grocery.png | 3 / 3 / 3 | 12.70 | 243.79 | 1.25 | 257.76 |
| restaurant.jpg | 3 / 3 / 3 | 7.79 | 207.64 | 0.68 | 216.13 |
| transportation.jpeg | 2 / 2 / 2 | 9.48 | 196.00 | 0.70 | 206.21 |
| education-stationery.png | 4 / 4 / 4 | 7.19 | 217.53 | 0.90 | 225.65 |
| business-inventory.png | 3 / 3 / 3 | 5.74 | 222.05 | 0.86 | 228.68 |
| phase6-detailed.png | 2 / 2 / 2 | 13.80 | 281.45 | 0.98 | 296.26 |

| Parser stage | Clean median ms | OCR-input median ms |
| --- | ---: | ---: |
| normalization | 0.031 | 0.116 |
| candidate_generation | 0.124 | 0.241 |
| items | 0.148 | 0.343 |
| summary | 0.036 | 0.060 |
| validation | 0.025 | 0.029 |
| total | 0.357 | 0.883 |

## Observed extraction errors

- grocery.png / ocr / description expected 'Basmati rice 2 kg', got 'Basmatirice 2 kg' (extracted).
- grocery.png / ocr / description expected 'Milk 1 L', got 'Milk 1L' (extracted).
- restaurant.jpg / ocr / description expected 'Naan', got 'Naanx 3' (extracted).
- restaurant.jpg / ocr / quantity expected '3', got None (missing).

The structured [JSON example](phase6-example.json) is the actual automatic result for the detailed receipt. The [raw measurements](phase6-results.json) retain field outcomes, OCR text and stage timings. These observations cover rendered synthetic layouts. Phone camera, thermal fading and real-world accuracy require separate evaluation.
