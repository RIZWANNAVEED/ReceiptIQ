# ReceiptIQ dataset card · phase12-v1

The frozen corpus is for independent evaluation of ReceiptIQ’s local image processing, pretrained Tesseract and rule-based extraction and categorization. ReceiptIQ does not train its own recognition model on these images. Development fixtures are used for implementation and readiness tests. Evaluation outcomes are reserved for Phase 13.

## Composition

| Group | Images | Independent families or scene groups | Source and use |
| --- | ---: | ---: | --- |
| Existing development | 29 | 10 | Fictional receipts, related variations and negative scenes |
| CORD v2 held-out | 99 | 99 | Official publisher test shard, after acquisition validation |
| New fictional held-out | 24 | 24 | Independent, complete Pakistan-style receipts |
| Controlled robustness | 24 | 12 | Clean and perturbed image for each new receipt |
| **Total** | **176** | **145** | **99 real images and 77 synthetic images** |

There are **123 held-out images**, and **135 independent families** across the held-out and robustness evaluation partitions. The robustness pairs count once per underlying receipt. The inherited development partition includes a scene containing no receipt.

The corpus contains 174 PNG and 2 JPEG images. Upright widths span 228–2,304 px and heights span 336–4,096 px. There are 48 images below 0.5 MP, 111 in 0.5 to under 2 MP, and 17 at 2 MP or above. Language metadata records 76 English, 99 Indonesian-corpus and one no-document/unknown image. The corpus records 73 explicit PKR labels and 103 unknown currency labels. Indonesian identifies the publisher corpus and can include mixed-language text.

## Evaluation-task coverage (images)

| Task | Development | CORD held-out | Fictional held-out | Robustness |
| --- | ---: | ---: | ---: | ---: |
| CER / WER | 26 | 99 | 24 | 23 |
| Merchant extraction | 26 | 0 | 24 | 23 |
| Date extraction | 23 | 0 | 24 | 23 |
| Grand total extraction | 23 | 94 | 24 | 23 |
| Receipt number extraction | 1 | 0 | 20 | 19 |
| Currency identification | 26 | 0 | 24 | 23 |
| Line-item description extraction | 26 | 99 | 24 | 23 |
| Quantity extraction | 4 | 86 | 24 | 23 |
| Unit price extraction | 1 | 34 | 24 | 23 |
| Line-total extraction | 23 | 97 | 24 | 23 |
| Expense category classification | 3 | 0 | 24 | 23 |
| Receipt boundary target / fallback | 12 | 0 | 24 | 24 |
| Corner error / polygon IoU | 9 | 0 | 24 | 23 |
| Processing latency | 29 | 99 | 24 | 24 |

An eligible image can have missing fields or item attributes. There are **687 labeled line items**, including 278 CORD items with nested provenance retained where present. Across the corpus, 544 items have quantities, 376 have unit prices, and 628 have line totals. There are **336 category label instances from independent references**, including 150 in the fictional held-out group and 152 in the robustness images. The latter count includes clean/transformed pairs of the same items. Category labels span all 15 classes, with five ambiguous category instances in the new synthetic groups kept outside scoring. Source annotation status counts are retained in the frozen statistics.

## Integrity and limitations

- **1 official source exclusion.** `cord-test-000059` was a valid 3024 × 4032 PNG at 17,240,894 bytes, above ReceiptIQ’s 15 MiB acquisition limit. The original stays in the verified archive. No sample was excluded based on recognition, extraction or detection results.
- **0 exact image duplicates** and **0 exact normalized reference overlaps across partitions**. Perceptual triage found 228 pairs, including 117 cross-partition candidates. All 117 had distinct independently specified fictional content under the same or similar layouts. One caution left by the automatic check is inside development: the fictional Juniper Cafe and Meadow Supermarket templates look similar at 9 × 8 pixels. Their authored merchants and item lists differ. There are **0 unresolved cross-partition candidates**.
- CORD provides text boxes and ROI annotations. Three unusable text polygons were omitted while keeping their reference text. Physical corner accuracy and ReceiptIQ category accuracy use independently authored synthetic labels. CORD supports an Indonesian-domain stress test with the installed English OCR model.
- The new Pakistani-style receipts are fictional and English-language. Authorized real Pakistani receipts were unavailable in this phase. Real sources from additional regions, handwriting, and Urdu recognition remain coverage gaps.

[Frozen metadata](../evaluation/manifests/phase12-v1.json) · [Machine-readable statistics](../evaluation/manifests/phase12-v1.stats.json) · [Source terms](dataset-sources.md) · [Evaluation protocol](phase13-evaluation-protocol.md)
