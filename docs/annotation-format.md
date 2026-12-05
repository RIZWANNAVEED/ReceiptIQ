# Ground truth and manifest format

The committed manifest `evaluation/manifests/phase12-v1.json` has schema **1**. Each entry includes a stable `sample_id`, source edition, `original_id`, publisher `source_split` where available, corpus split, related `group_id`, image metadata and original-byte SHA-256. A CORD image uses an archive locator and zero-based `parquet_row`. Every reference has a local relative path and its own SHA-256. Eligibility lists are computed from reference statuses and checked on every validation run.

## Annotation objects

| Key | Meaning |
| --- | --- |
| `sample_id` and `schema` | Match the manifest entry and schema. |
| `ocr` | Original reference text, normalized reference, reading-order description and optional text polygons. |
| `receipt` | Merchant, transaction date/time, receipt number, currency, subtotal, tax, discount, service charge, grand total and payment method. |
| `items` and `items_status` | Item IDs, optional parent links, and a collection status. Item fields are description, quantity, unit price, line total and category. |
| `geometry` | Target type, physical receipt corners when independently known, and an optional publisher ROI. |
| `notes` | Source or annotation limitations. |

A field has `value`, `status`, `raw` and `origin`. For example an annotated amount can be `{"value":"1250.50","status":"annotated","raw":"1.250,50","origin":"gt_parse.total.total_price"}`. A structured value is available for scoring only when the status is **annotated**.

| Status | Meaning |
| --- | --- |
| `annotated` | Independent evidence supports the value. |
| `absent` | The source specification explicitly establishes that the value is absent. |
| `unannotated` | A supported field has no annotation for this record or the view clips required evidence. |
| `illegible` | The source explicitly marks the value as unreadable. |
| `unsupported` | The dataset or annotation scheme does not provide the label. |
| `unknown` | Annotation evidence cannot establish the value or presence. |
| `ambiguous` | More than one interpretation is defensible, or source formatting cannot support a unique normalized value. |

Money and quantities use finite decimal strings. Dates use calendar-validated ISO YYYY-MM-DD, and time uses ISO local time. Currency is explicit and represented by a three-letter code. Unknown currency stays null.

## Publisher mapping

- **CORD OCR** groups annotated words by source `row_id` in ascending order. Within a row, it sorts by the leftmost x-coordinate when all polygons are usable and otherwise retains source order for the row. If row IDs are unavailable, publisher line and word order are used. Reference words, punctuation and case stay as authored. The normalized copy uses ReceiptIQ’s NFC and whitespace-collapse policy. Some visible text can be outside the publisher’s transcription.
- **CORD fields** use `total.total_price` and the publisher `sub_total` monetary keys. Menu fields map `nm`, `cnt`, `unitprice` and `price` to description, quantity, unit price and line total. Nested menus retain a parent ID and parse-path origin. Publisher group IDs and sub-group IDs remain on normalized OCR word records. The source Parquet retains the entire original hierarchy.
- **CORD amounts** accept standard decimal separators, either three-digit grouping convention and mixed separators when group structure is unambiguous. Values with a list of possible amounts or unresolved OCR-like characters preserve the source form and receive no numeric value. The adapter leaves merchant, date, receipt number, structured currency and classification unsupported. A payment amount annotation does not establish a payment-method label.
- **Geometry** stores top-left-origin upright pixel coordinates. Receipt corner points are convex and in perimeter order with four distinct vertices. CORD word quads are text regions. Its published ROI is contextual and does not enter physical corner metrics. Text quads with invalid coordinates are suppressed while their independently supplied transcription remains available.

The public manifest and statistics contain image and annotation hashes, technical identifiers and counts. They omit original publisher text, item descriptions, and financial content.
