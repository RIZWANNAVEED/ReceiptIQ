# Phase 7 synthetic evaluation

Three generated receipts contain 34 independently labeled items. The benchmark compares the same examples in every mode and retains deliberate ambiguity and OCR-like spelling errors. The fixtures are development evidence. No rules were tuned from measured failures.

The OCR arm uses original upright RGB, local English Tesseract and the Phase 6 parser and review model without manual edits. Printed line totals uniquely align rows within each receipt. Missing rows count as wrong predictions. Extra or duplicate rows are recorded separately in the raw results. Manual corrections were zero in these experiments.

| Input / rules | Accuracy | Macro F1 | Weighted F1 | Other | Ambiguous | Missing | Mean category ms per receipt |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| clean/basic | 88.24% | 0.904 | 0.883 | 20.59% | 5.88% | 0.00% | 0.99 |
| clean/priority | 91.18% | 0.931 | 0.909 | 17.65% | 2.94% | 0.00% | 1.07 |
| clean/merchant | 94.12% | 0.955 | 0.940 | 8.82% | 2.94% | 0.00% | 1.03 |
| clean/fuzzy | 97.06% | 0.977 | 0.970 | 5.88% | 2.94% | 0.00% | 3.58 |
| ocr/basic | 88.24% | 0.904 | 0.883 | 20.59% | 5.88% | 0.00% | 1.04 |
| ocr/priority | 91.18% | 0.931 | 0.909 | 17.65% | 2.94% | 0.00% | 1.05 |
| ocr/merchant | 94.12% | 0.955 | 0.940 | 8.82% | 2.94% | 0.00% | 1.12 |
| ocr/fuzzy | 97.06% | 0.977 | 0.970 | 5.88% | 2.94% | 0.00% | 3.85 |

## OCR with default merchant policy

| Category | Support | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: |
| Groceries | 3 | 75.00% | 100.00% | 0.857 |
| Food & Dining | 3 | 100.00% | 100.00% | 1.000 |
| Transportation | 2 | 100.00% | 100.00% | 1.000 |
| Education | 2 | 100.00% | 100.00% | 1.000 |
| Inventory | 2 | 100.00% | 100.00% | 1.000 |
| Utilities | 2 | 100.00% | 100.00% | 1.000 |
| Healthcare | 2 | 100.00% | 100.00% | 1.000 |
| Office Supplies | 2 | 100.00% | 100.00% | 1.000 |
| Software & Subscriptions | 2 | 100.00% | 100.00% | 1.000 |
| Clothing & Footwear | 2 | 100.00% | 100.00% | 1.000 |
| Household | 3 | 100.00% | 66.67% | 0.800 |
| Entertainment | 2 | 100.00% | 100.00% | 1.000 |
| Personal Care | 2 | 100.00% | 100.00% | 1.000 |
| Travel | 2 | 100.00% | 100.00% | 1.000 |
| Other | 3 | 66.67% | 66.67% | 0.667 |

Macro F1 averages supported categories equally. Weighted F1 weights them by the number of printed items. Undefined precision or recall is recorded as zero.

| Receipt | OCR ms | Parse ms | Category ms | Acquisition through category ms |
| --- | ---: | ---: | ---: | ---: |
| grocer.png | 285.57 | 1.11 | 1.07 | 295.87 |
| cafe.png | 258.99 | 1.06 | 0.92 | 269.34 |
| outlet.png | 333.76 | 1.82 | 1.36 | 346.08 |

## Errors

- clean/basic, grocer.png, 'Sneakers for resale'. Expected inventory, got other from 'Sneakers for resale'.
- clean/basic, cafe.png, 'Chef special'. Expected food_dining, got other from 'Chef special'.
- clean/basic, cafe.png, 'Mogul X2'. Expected food_dining, got other from 'Mogul'.
- clean/basic, outlet.png, 'Detergemt refill'. Expected household, got other from 'Detergemt refill'.
- clean/priority, cafe.png, 'Chef special'. Expected food_dining, got other from 'Chef special'.
- clean/priority, cafe.png, 'Mogul X2'. Expected food_dining, got other from 'Mogul'.
- clean/priority, outlet.png, 'Detergemt refill'. Expected household, got other from 'Detergemt refill'.
- clean/merchant, grocer.png, 'Atlas X9'. Expected other, got groceries from 'Atlas'.
- clean/merchant, outlet.png, 'Detergemt refill'. Expected household, got other from 'Detergemt refill'.
- clean/fuzzy, grocer.png, 'Atlas X9'. Expected other, got groceries from 'Atlas'.
- ocr/basic, grocer.png, 'Sneakers for resale'. Expected inventory, got other from 'Sneakers for resale'.
- ocr/basic, cafe.png, 'Chef special'. Expected food_dining, got other from 'Chef special'.
- ocr/basic, cafe.png, 'Mogul X2'. Expected food_dining, got other from 'Mogul'.
- ocr/basic, outlet.png, 'Detergemt refill'. Expected household, got other from 'Detergemt refill'.
- ocr/priority, cafe.png, 'Chef special'. Expected food_dining, got other from 'Chef special'.
- ocr/priority, cafe.png, 'Mogul X2'. Expected food_dining, got other from 'Mogul'.
- ocr/priority, outlet.png, 'Detergemt refill'. Expected household, got other from 'Detergemt refill'.
- ocr/merchant, grocer.png, 'Atlas X9'. Expected other, got groceries from 'Atlas'.
- ocr/merchant, outlet.png, 'Detergemt refill'. Expected household, got other from 'Detergemt refill'.
- ocr/fuzzy, grocer.png, 'Atlas X9'. Expected other, got groceries from 'Atlas'.

Detailed prediction rows and per-stage timings are in [raw results](phase7-results.json). See the [count confusion matrix](phase7-confusion.md) and [actual categorized receipt](phase7-example.json).
