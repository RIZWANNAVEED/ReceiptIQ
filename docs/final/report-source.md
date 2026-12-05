# Smart Receipt & Expense Categorizer

ReceiptIQ

Submitted by Rizwan Naveed

Roll number BCSF22M546

Undergraduate Computer Vision Project

Verified application baseline: 3b552d8cc235cd441b69075a000ea164aead5463

<!-- page -->
# Abstract

Receipt photographs contain useful transaction information, but perspective, shadows, clutter and inconsistent layouts make manual transcription and automatic recognition unreliable. ReceiptIQ runs a classical computer vision pipeline on a local CPU, recognizes text with pretrained Tesseract, and uses text and word geometry to assemble editable receipt records. Users confirm records before SQLite persistence. The application provides expense history, analytics, reporting, budgets and an interactive Computer Vision Lab.

The original experiment evaluated 176 images with 147 non-development images across 135 document families. Results were reported separately for real CORD v2 receipts, fictional Pakistan-style receipts and controlled robustness pairs. On CORD, the original-image OCR baseline reached 65.30% macro character error rate (CER), and the Phase 13 fixed pipeline reached 64.69%. The Phase 14 repeated experiment achieved 2.62% CER on 24 Pakistan-style fixtures, compared with 10.51% for the fixed baseline, and raised item F1 from 31.54% to 80.54%. On six fresh fictional receipts, item F1 rose from 58.82% to 94.44%.

These results establish verification on the tested inputs. CORD language and annotation mismatches, missing or wrong amounts, limited real-world coverage and the higher latency of candidate comparison constrain interpretation. A 524-test regression suite passed on the documented baseline.

<!-- page -->
# Contents

@contents

<!-- page -->
# 1. Introduction

## Problem and intended users

Paper receipts provide evidence of purchases but usually lack a machine-readable structure. A receipt image may contain a readable grand total and still have an unreadable date or ambiguous category. Entering all fields by hand is laborious for a student tracking travel, a freelancer separating office purchases, or a small business operator checking stock expenses.

## Objectives and scope

The project separates acquisition, image correction, recognition, extraction, human review and reporting. The first objective is to preserve image evidence while preparing it for OCR. The second is to link candidate values to traces such as line position, text and confidence. The third is to retain only explicitly saved receipt records and report dated, currency-specific spending.

An undergraduate project benefits from visible intermediate images. The Computer Vision Lab shows grayscale, histogram, edges, candidate geometry and word rectangles, letting a student explain why an algorithm worked on a specific fixture or failed on another. User-controlled parameters enable comparison without changing the saved ledger.

<!-- page -->
# 2. Literature review

## Classical preprocessing and geometry

Canny formulates edge detection in terms of detection, localization and single responses to edges [1]. ReceiptIQ uses OpenCV’s Canny operator to build an edge map in a bounded detection image. Otsu chooses a global threshold by maximizing between-class variance [2]. It is most useful when image intensities separate into two classes, a condition glare and shadows can violate. CLAHE applies local histogram adjustment and limits amplification in each neighborhood [3]. OpenCV provides the project’s thresholding and geometric transform primitives [4], [5].

## Recognition and structured evidence

Smith describes the historical Tesseract OCR engine [6]. ReceiptIQ uses current Tesseract 5 with its pretrained LSTM mode through PyTesseract. Engine modes and segmentation control are documented separately [7]. The OCR stage returns text and coordinates while the parser assigns contextual roles such as item description or grand total. CORD exposes the difference between reading text and extracting a structured receipt [8]. ReceiptIQ uses the CORD labels only where the project’s task has a valid mapping.

## Engineering choice

The project uses interpretable, local heuristics because noisy printed text and financial precision must be inspected by the reviewer. It favors a bounded CPU workflow and visible evidence. Held-out and repeated evaluations make weaknesses in OCR order, numeric recognition and rule coverage measurable.

<!-- page -->
# 3. Requirements analysis

| Area | Requirement and acceptance evidence |
| --- | --- |
| Acquisition | Decode JPEG or PNG, retain original bytes and SHA-256, validate content and reset dependent state. |
| CV and OCR | Show real intermediate stages, preserve fallback pixels, compare bounded OCR candidates and maintain word coordinates. |
| Structured data | Extract fields and items, flag missing or conflicting evidence, support review and manual corrections. |
| Ledger | Require save confirmation, search and filter records, confirm deletion, detect duplicates and verify backups. |
| Analytics | Separate currencies, reconcile receipt and item amounts, and bound detail exports. |
| Bonus workflows | Quick Scan, ten-file sequential batch, monthly budgets and isolated offline demonstration. |

The verified host used Windows 11, a six-core Intel Core i7-10750H and approximately 16 GiB physical RAM. The app uses Python 3.12 with a locked environment and a locally installed Tesseract executable with English trained data. It needs CPU, disk space and a browser. The benchmark hardware describes the test system rather than a minimum hardware certification. Ordinary use requires neither CORD data nor a hosted service.

Input defaults are 15 MiB, 25 megapixels and at least 100 × 100 pixels per image. The app binds the Streamlit server to loopback. Finance operations use exact decimals, with explicit review and bounded exports.

<!-- page -->
# 4. System design and architecture

![System architecture](../diagrams/system.png)

The Streamlit session coordinates acquisition, OpenCV, Tesseract, parsing and classification. The in-memory review is the boundary between recognition output and persistent expenses. SQLite supplies confirmed records to the dashboard, expense history, analytics and budget comparisons. The module and workflow diagrams in Appendix A show the same paths at a different level of detail.

<!-- page -->
# 4.1 Data flow and failure handling

## Image evidence and state

acquisition.py retains the original payload and its hash and returns upright RGB. scan_session.py manages the active image and an explicit Lab handoff. The geometry, preprocessing, OCR and review views carry identities or invalidate dependent state when an image or setting changes. scan_automation.py reuses the same functions for Quick Scan and batch. The batch result retains OCR and structured evidence while releasing per-file decoded arrays after processing.

Streamlit reruns its script on interactions. Session State keeps active evidence within the current session [11]. Processing is initiated by explicit user actions. A successful OCR run creates review data, but save confirmation is a separate user action. The Lab and University Demonstration retain their own experiment state.

## Failure paths

Invalid files fail validation before entering the main pipeline. Failed geometric detection returns the original normalized image, together with a warning. An OCR subprocess can time out or return no text. The reviewer can try another source or correct the captured information. Storage and exports have explicit errors and bounds. The project does not use the user’s live database for regression tests.

<!-- page -->
# 5. Computer vision methodology

## Pixels, resolution and color conversion

A decoded image is a grid of samples. In the normalized input, NumPy stores height × width × 3 unsigned 8-bit values in RGB order. Pixel coordinates measure horizontal position from left and vertical position from the top. The byte values range from 0 to 255. OpenCV commonly uses BGR when reading files itself. ReceiptIQ controls its channel order through Pillow acquisition and passes RGB-aware conversion flags. For standard RGB grayscale, the conceptual conversion is Y = 0.299R + 0.587G + 0.114B, rounded into an eight-bit intensity.

## Resizing and interpolation

For a maximum dimension M, use s = min(1, M / max(W, H)) and independently round sW and sH. This bounds pixels while approximately preserving aspect ratio. Nearest-neighbor adopts a single sample and can alias strokes. Bilinear uses a 2 × 2 neighborhood and smooth transitions. Bicubic uses a larger neighborhood and can introduce ringing. Area-based resampling aggregates contributing pixel areas and is useful for shrinking. ReceiptIQ uses OpenCV’s area interpolation for downsampling, while interpolation in projective warping serves a different purpose [5]. Reduction speeds processing but can delete small letters and punctuation.

![Actual preprocessing outputs on fictional images](../examples/phase3-clean.png)

<!-- page -->
# 5.1 Filtering and contrast

## Gaussian smoothing

With pixel offset (u,v) and standard deviation σ, a Gaussian weight is proportional to exp(−(u² + v²)/(2σ²)). The sampled kernel is normalized so weights sum to one. Convolution computes an output by adding each neighboring intensity multiplied by its weight. A larger neighborhood or σ suppresses more high-frequency fluctuations and can blur thin text. preprocessing.py applies the configured OpenCV filter after grayscale; the detector also uses light smoothing in its own preparation.

## Median filter

For a neighborhood N, output intensity is median{I(q): q ∈ N}. Sorting or selecting a middle value suppresses isolated salt-and-pepper values without averaging them into surrounding pixels. It is nonlinear and can erase narrow character strokes. The benchmark found median filtering degraded the tested Pakistan-style receipts.

## Equalization and CLAHE

For an intensity level k, the cumulative distribution is F(k) = Σ(j≤k) p(j). Global equalization maps values using the normalized cumulative distribution, after accounting for the first nonempty level. It can stretch foreground differences but can also amplify noisy areas. CLAHE builds local tile histograms, clips excessive bin counts, redistributes the excess and interpolates neighboring tile mappings. Clip limit and grid size are configurable. CLAHE can improve uneven illumination, but texture and noise still affect results [3].

<!-- page -->
# 5.2 Thresholding and morphology

For standard binary polarity the thresholded value is 255 when I(x,y) > T and 0 otherwise. Inverting this interpretation changes what counts as foreground. The configured OpenCV call determines output polarity.

Otsu tests global thresholds by maximizing σ²_B(t) = ω₀(t)ω₁(t)[μ₀(t) − μ₁(t)]², where ω is class probability and μ is mean intensity. Its implicit two-class assumption becomes unreliable under shadows. Adaptive mean or Gaussian uses T(x,y) = M(x,y) − C, where M is the local flat or Gaussian-weighted neighborhood mean, the window is odd, and C shifts the threshold [2], [4]. A small window can follow noise; a large window can miss a sharp lighting change.

A structuring element defines the neighborhood for morphology. With white foreground, dilation expands regions and erosion shrinks them. Opening applies erosion then dilation and can remove small islands. Closing applies dilation then erosion and can reconnect gaps. The application handles binary polarity before applying morphology. Large kernels can join letters or erase punctuation. All these image transforms are options in preprocessing.py.

![Measured processing examples with differently degraded fictional input](../examples/phase3-variations.png)

<!-- page -->
# 5.3 Edges, contours and boundary hypotheses

1. Smooth before computing an intensity gradient. A gradient vector represents local intensity change and the gradient magnitude indicates a likely edge.
2. Non-maximum suppression retains local peaks along the gradient direction. Low and high thresholds separate weak and strong responses. Hysteresis keeps connected weak responses supported by strong edges [1].
3. detection.py can close small gaps, finds contours with RETR_LIST and CHAIN_APPROX_SIMPLE, and filters measured area and other geometry. A contour is a path around connected regions. Its perimeter scales the approximation tolerance.
4. The convex hull encloses a candidate contour. Douglas–Peucker approximation simplifies the hull using ε times its perimeter. The detector evaluates quadrilaterals for geometry and edge evidence, and compares competing scores before accepting a boundary.

The result is an ordered, convex set of four corners or an explicit fallback. An accepted candidate can still be wrong, so the user can correct corners. CORD’s text regions do not provide document-corner truth.

![Actual contour and selected-corner examples on synthetic scenes](../examples/phase4-detection.png)

<!-- page -->
# 5.4 Perspective correction and deskew

A planar homography maps homogeneous coordinates by λ[u, v, 1]ᵀ = H[x, y, 1]ᵀ. In ordinary coordinates, u = (h₁₁x + h₁₂y + h₁₃)/(h₃₁x + h₃₂y + h₃₃) and v uses the second numerator row with the same denominator. Four ordered correspondences determine the eight independent coefficients when the geometry is valid. geometry.py maps working-image corners to original-image coordinates before calling OpenCV’s perspective transform. The implementation bounds output side lengths and pixel count [5].

Deskew addresses residual in-plane rotation. HoughLinesP finds short line segments in an edge map. The angle of a segment is atan2(Δy, Δx), interpreted around the expected near-horizontal direction. The implementation uses interior line evidence, consensus and configured limits. Weak evidence causes the angle to be left alone. This is distinct from EXIF orientation and perspective warp. A folded receipt is not a single plane.

![Computer vision sequence and fallback paths](../diagrams/vision.png)

<!-- page -->
# 6. OCR and receipt extraction

Tesseract 5 is a pretrained recognition engine. In OEM 1 its LSTM recognition recognizes character sequences conditioned on neighboring context. Project defaults are English and PSM 4. Advanced Scan supports PSM 3 for automatic segmentation, 6 for a single block and 11 for sparse text, in addition to 4 [6], [7]. recognition.py controls subprocess timeouts, requests word-level output and records word boxes, confidence, reading-order groups and elapsed times.

Candidate images come from original RGB, corrected RGB when geometry is accepted, or configured enhancement. ocr_candidates.py scores recognition quality, bounded coverage and word yield, and includes repetition handling. The benchmark oracle uses the reference only after recognition, as an upper-level diagnostic. The app never has that reference while making a selection. Confidence scores describe the engine's preference rather than measured accuracy.

![Genuine synthetic OCR and word localization in the Computer Vision Lab](../examples/phase10-ocr.png)

<!-- page -->
# 6.1 Parser and human review

receipt_parser.py normalizes whitespace and punctuation for matching while preserving raw evidence. It identifies merchant candidates near the top, parses explicit dates and receipt identifiers, and handles ambiguous date formats. Numeric rules distinguish quantities, unit prices and line totals when delimiters or spatial alignment support them. The parser retains native OCR lines and can join fragments that align horizontally in the same row. It records unreadable fused numeric cells rather than inventing quantity or price.

Summary recognition distinguishes subtotal, tax, total, discounts, currency and payment method where evidence permits. Decimal totals are checked for reconciliation [12]. A missing amount remains missing, and a discrepancy is shown for review. Word boxes and rule provenance connect displayed values back to evidence. Users may edit fields and items, confirm the review and export JSON before deciding to save.

The project’s synthetic Phase 6 example extracted the merchant Crescent Paper Shop from the upper receipt heading on source line 1. The result records raw text, word identifiers, word boxes, the extraction rule and field status in docs/phase6-example.json. The repository also keeps the original example OCR and per-field provenance. Appendix C links the corresponding assets.

![OCR through reviewed structured data](../diagrams/ocr.png)

<!-- page -->
# 7. Expense categorization

The classifier uses normalized literal item descriptions, exact matches, words and multiword phrases. User rules and specific item evidence receive deliberate priority. Merchant-specific rules can supply context when item evidence is scarce. Exclusions avoid applying a literal match in a mismatched context, and uncertainty remains visible as Other or an ambiguous suggestion. Optional fuzzy matching is bounded and can introduce false positives. Personal use and inventory depend on item context, merchant and review, not the overall receipt total alone.

The 15 categories cover groceries, dining, transportation, education, inventory, utilities, healthcare, office supplies, software and subscriptions, clothing and footwear, household, entertainment, personal care, travel and Other. The taxonomy is declared in category_defaults.json. Phase 14 adds literal rules through category_quality_rules.json and removes broad grocery merchant defaults. Manual overrides stay attached to the saved items with their provenance. Item-level analytics uses available, valid amounts without silently allocating taxes, refunds or other report differences across categories.

![Categorization decision flow](../diagrams/categories.png)

<!-- page -->
# 8. Database and expense management

![SQLite entity relationships](../diagrams/er.png)

receipts stores transaction fields, original-image SHA-256, confirmation status, revision and reviewed evidence. receipt_items links each item to receipts.id using receipt_id, with cascading deletion and a unique position within each receipt. monthly_budgets stores a separate month/currency/category tuple. It does not have a receipt foreign key because a budget compares with a calculated aggregate spanning many receipts.

<!-- page -->
# 8.1 Storage correctness and safety

storage.py supports create, read, update and delete using bound parameters, repository transactions and revisions. A revision check detects stale edits. Atomic commit handles the grouped receipt and items writes, backed by SQLite’s transaction model [10]. Money is stored as exact decimal text for comparison and aggregation within the application instead of binary floating-point storage.

Schema migration v1 introduced receipts and items. v2 added notes. v3 added monthly_budgets. On restore, the backup is verified against its known schema and integrity requirements. An earlier supported snapshot is upgraded in memory before replacement. A safety backup protects the previous ledger. The review UI handles exact SHA-256 and possible transaction matches before intentional duplicate saves.

Date and currency determine overall budget scope. Category budgets sum known amounts for dated item lines. Undated spending remains disclosed and excluded from monthly comparisons. A zero budget has no defined percentage used. Missing or unverified amounts remain visible. The SQLite database and backups use local unencrypted files.

<!-- page -->
# 9. Application implementation

Dashboard shows spending and outstanding review issues. Scan Receipt supports image uploads, bundled samples and browser camera input where available. Advanced Scan exposes boundary controls, enhancement and OCR stage selection. Quick Scan performs automatic recognition with up to three candidate inputs. In Batch, up to ten files and 40 MiB total are processed sequentially; a corrupt input does not block other files. Each receipt still requires review and explicit save.

Expense History exposes record filters, edits, duplicate checks, deletion confirmation and downloads. Analytics adds currency/date filtering, category and merchant totals, charts and prepared reports. Monthly Budgets uses stored data without mixing currencies. Computer Vision Lab exposes intermediate evidence. Settings provides local rule tests and backups. University Demonstration opens fictional images and computes example analytics from its isolated synthetic ledger.

![Verified review interface with editable fictional receipt fields and item rows](../examples/phase15-review.png)

<!-- page -->
# 10. Dataset preparation and licensing

| Partition | Images | Independent families | Role |
| --- | ---: | ---: | --- |
| Development | 29 | 10 | Development fixtures and warm-up |
| CORD v2 | 99 | 99 | Real Indonesian held-out documents |
| Pakistan-style | 24 | 24 | Fictional held-out layouts |
| Robustness | 24 | 12 | Matched clean and degraded pairs |
| Evaluation subtotal | 147 | 135 | Evaluated separately by group |

NAVER Clova AI publishes CORD v2 [8], [9]. The project uses the publisher’s test split under CC BY 4.0 and preserves required attribution [13]. It retained 99 of 100 rows after one exceeded the image size limit. The adapter preserves independent labels and maps source hierarchy to supported expense tasks. Raw CORD images, source annotations and OCR predictions remain in local ignored data. SROIE was considered but yielded zero selected records.

Synthetic ground truth comes from authored fixture specifications, not predictions. The frozen manifest records dataset identity, grouping, image digests and task eligibility. Related robustness views remain paired. Validation decoded 176 images with no errors or exact duplicates and one known within-partition perceptual warning. Phase 14 additionally froze six fresh fictional receipts.

<!-- page -->
# 11. Scientific evaluation design and metrics

Phase 13 evaluated commit dfe085a90ff9143282f0b650ff21e8190052ade7 on phase12-v1. A local CPU worker called English Tesseract using OEM 1 and PSM 4. The same reference normalization, presets and time limits were applied across paths. The environment was Windows 11, i7-10750H, Python 3.12.15, OpenCV 5.1.0, NumPy 2.5.5 and Tesseract 5.5.3.20260724.

CER = (S + D + I) / N uses substitution, deletion and insertion counts at character level and reference character count N. WER uses words. Both can exceed 100%. Macro rates average per-receipt rates. Pooled rates divide summed edits by summed reference units. Empty predictions on supported nonempty references incur deletions. Unsupported references are excluded.

IoU = area(P ∩ G) / area(P ∪ G), where P is the predicted polygon and G is the reference. Corner error is the mean Euclidean distance after cyclic alignment. Normalize it by the upright image diagonal. Positives must meet IoU ≥ 0.90 and normalized error ≤ 0.02. Accuracy is correct outcomes divided by eligible labeled outcomes. Precision = TP/(TP + FP), recall = TP/(TP + FN), and F1 = 2PR/(P + R). A missing denominator yields N/A.

<!-- page -->
# 11.1 Phase 13 recognition and ablation

| Group | Eligible | Original CER / WER | Fixed CER / WER | Selected CER / WER |
| --- | ---: | --- | --- | --- |
| CORD | 99 | 65.30% / 88.82% | 64.69% / 85.51% | 56.79% / 76.09% |
| Pakistan-style | 24 | 2.55% / 23.45% | 10.51% / 47.17% | 2.62% / 23.84% |
| Robustness | 23 | 21.47% / 38.97% | 27.67% / 58.85% | 16.26% / 36.52% |

![Measured macro CER and WER across the controlled and full pipeline arms](../examples/phase13-ablation.png)

CLAHE reached 2.48% macro CER on the Pakistan-style subset. Median filtering raised it to 38.42%. On CORD, adaptive mean reached 111.36% CER, illustrating the effect of insertion-heavy outputs. The heuristic improved CORD CER on 35 and worsened it on 15 relative to original OCR. Correlation and per-arm distributions are retained in the measured tables.

<!-- page -->
# 11.2 Geometry, extraction and expenses

The Phase 13 detector correctly accepted 24/24 annotated Pakistan-style positives and 23/23 robustness positives. Mean accepted IoU was 1.000 and 0.999, respectively. The clipped scene fell back. There were three CORD acceptances without true corner labels. In the rotation case the system estimated 10.82° for a known 11° transform. The 8° cap declined it; the 15° cap allowed a 0.18° affine-model residual.

For Pakistani-style receipts the fixed path extracted merchant, date and grand total correctly on 23/24, 14/24 and 8/24. Item precision, recall and F1 were 32.41%, 30.72% and 31.54%. End-to-end category accuracy was 7/150 and macro F1 6.33%. CORD total accuracy was 10/94, while CORD item F1 was 5.61%. Category ground truth and structured merchant/date labels were unavailable for CORD.

![Phase 13 field and item outcomes with unsupported quantities treated as ineligible](../examples/phase13-extraction.png)

<!-- page -->
# 11.3 Robustness, uncertainty and timing

Paired CER increased by 36.22 percentage points on average across the 11 eligible robustness families. A family bootstrap gave a descriptive 95% interval from +16.39 to +54.13 points. The partial case lacked comparable OCR truth and was included in geometry and latency coverage. The controlled resolution reduction raised CER from 14.68% to 97.02% on its paired fixture.

Fixed pipeline median/P95 was 250/488 ms on CORD, 310/344 ms on Pakistan-style and 313/382 ms on robustness. These measurements cover local acquisition through categorization. Candidate search took roughly one second at the median. The experiment retained 36 repeat measurements to characterize local variance. Dataset access and report-browser time have different measurement scopes.

![Measured latency by stage and end-to-end path](../examples/phase13-latency.png)

<!-- page -->
# 12. Quality improvements and bonus features

| Dataset | CER before → after | Item F1 before → after | Categories before → after |
| --- | --- | --- | --- |
| CORD repeated | 64.69% → 58.95% | 5.61% → 5.65% | N/A |
| Pakistan-style repeated | 10.51% → 2.62% | 31.54% → 80.54% | 7/150 → 34/150 |
| Robustness repeated | 27.67% → 16.26% | 22.31% → 67.64% | 6/152 → 36/152 |
| Six fresh fictional receipts | 17.11% → 0.07% | 58.82% → 94.44% | 2/18 → 16/18 |

Phase 14 retained the original scorer after the experimental formula tied on development data. Quick Scan changed the candidate inputs, and parser improvements preserved geometry and ambiguous numeric evidence. Revised literal categories expanded coverage without forcing unknown items into Groceries. The repeated runs use the previously examined phase12-v1 corpus, while the six fresh documents were frozen separately. Both versions ran on the fresh images.

29 CORD cases had worse CER despite improvements in the mean, and CORD item precision fell from 11.39% to 8.93%. Pakistan-style median latency rose from 310 ms to 1,553 ms. In the workload benchmark, one Quick Scan took 1.31 s at the median, and batches of three and six took 3.97 s and 7.77 s. Perceptual similarity matched all 12 transformations and incorrectly flagged one distinct pair, so it remained experimental. Urdu support remains unverified.

<!-- page -->
# 13. Testing and verification

The locked offline environment passed 524 tests. Phase 13 reported 507 tests before Phase 14 added coverage for candidate decisions, parser edge cases, literal category rules, batch flow, Decimal budgets, safe migration and restore. The suite also covers image limits, EXIF orientation, perspective fallback, OCR format parsing, scientific metrics, app state, reporting totals, CSV safety and private storage.

The real local smoke test recognized TOTAL 1250 PKR using Tesseract 5.5.3.20260724. Streamlit returned HTTP 200. Synthetic browser regression exercised advanced scan, OCR, review, category assignment, save, edit, deletion, analytics, the Lab and export paths. Phase 14 separately verified mixed batch, budgets, demo isolation, restart and restore. Responsive checks covered 1440, 1024, 768 and 390 px. User data was not used for testing. Hosted Actions jobs were skipped.

![Verified mobile budget page populated only with synthetic fixture data](../examples/phase14-budgets-390.png)

<!-- page -->
# 14. Limitations and future work

Low resolution, shadows, motion blur and heavily folded paper can remove text detail. Edge competition or clipping can prevent reliable automatic crop. OCR reading order and numeric punctuation can fail even when bounding boxes look plausible. Some merchant descriptions remain ambiguous and genuine records may require line-level edits. English recognition on Indonesian CORD receipts tests a mixed-domain, partly annotated setting.

The real corpus provides limited transfer evidence to Pakistani receipts. Synthetic results represent the authored conditions, including only six fresh Phase 14 receipts, and should be complemented by independently annotated real samples. Future work can evaluate additional language packs and corpus coverage, improve parsing of columns and damaged amounts, and expand independent robustness tests. A new dataset with related variants kept together would help assess generalization.

Quick Scan’s extra recognition calls cost more time. Privacy relies on local host access controls for unencrypted SQLite and downloaded backups. Audio or visual accessibility evaluation and physical webcam testing were not performed.

<!-- page -->
# 15. Conclusion

ReceiptIQ links visible computer vision stages with local OCR and human-reviewed financial records. It preserves source payloads, shows how geometric correction and contrast processing affect recognizability, and provides structured and categorized outputs that can be inspected before storage. The app can recover from an unsuccessful crop by retaining normalized pixels. It keeps review, editing and confirmed deletion as separate actions.

The measured results show why preprocessing needs evaluation at receipt level. The fixed threshold-oriented path damaged some simple documents, while original and corrected sources competed successfully in the revised workflow. Phase 14 substantially improved line-item F1 in controlled Pakistan-style fixtures and robustness pairs, but real CORD accuracy and category coverage remain limited. The original experiments, repeated measurements and fresh fictional validation are archived separately to make those boundaries clear.

<!-- page -->
# Appendix A. Workflows and module boundaries

![User workflow with explicit review, storage and reporting](../diagrams/workflow.png)

![Application modules and dependency directions](../diagrams/modules.png)

<!-- page -->
# Appendix B. Evaluation and use cases

![Evaluation workflow and data separation](../diagrams/evaluation.png)

![Implemented user use cases](../diagrams/use-cases.png)

<!-- page -->
# Appendix C. Reproducibility and evidence

- Setup and local run: see docs/INSTALLATION.md and execute uv sync --locked, then uv run --locked streamlit run app.py.
- Local regression: uv run --locked python -m scripts.check_ocr, uv run --locked pytest, uv run --locked ruff check ., and uv run --locked ruff format --check .
- Dataset: docs/dataset-sources.md, docs/dataset-card.md, evaluation/manifests/phase12-v1.json and evaluation/manifests/phase14-fresh-v1.json.
- Results: evaluation/results/phase13-v1.json, phase14-repeat-v1.json, phase14-fresh-v1.json and phase14-performance-v1.json under evaluation/results.
- Structured output: docs/phase6-example.json contains OCR-derived fields and review evidence for a fictional receipt. See docs/receipt-information-extraction.md for its field definitions.
- Captures and plots: docs/SCREENSHOT_CATALOG.md and docs/examples. Evaluation tables under docs/phase13-measured-tables.md preserve exact denominators, confidence, geometry distributions, categorical confusion data and ablation rows.
- Architecture, requirements, user and classroom guides are indexed in docs/DEVELOPER_GUIDE.md.

The reference edition includes the lecture-ready use-case diagrams and uses no institutional marks. Institution, instructor, course code, semester and formal submission date may be supplied in the editable document by the student.

<!-- page -->
# Appendix D. Screenshots from the final application

![Detected boundary and image correction controls on a fictional receipt](../examples/phase15-geometry.png)

![Actual reports controls using the synthetic regression ledger](../examples/phase15-reports.png)

<!-- page -->
# References

[1] J. F. Canny, “A Computational Approach to Edge Detection,” IEEE Trans. Pattern Anal. Mach. Intell., vol. 8, no. 6, pp. 679–698, 1986. https://doi.org/10.1109/TPAMI.1986.4767851

[2] N. Otsu, “A Threshold Selection Method from Gray-Level Histograms,” IEEE Trans. Syst., Man, Cybern., vol. 9, no. 1, pp. 62–66, 1979. https://doi.org/10.1109/TSMC.1979.4310076

[3] K. Zuiderveld, “Contrast Limited Adaptive Histogram Equalization,” in Graphics Gems IV, pp. 474–485, 1994. https://doi.org/10.1016/B978-0-12-336156-1.50061-6

[4] OpenCV, “Image Thresholding,” OpenCV-Python tutorials. https://docs.opencv.org/4.x/d7/d4d/tutorial_py_thresholding.html

[5] OpenCV, “Geometric Image Transformations,” OpenCV reference. https://docs.opencv.org/4.x/da/d54/group__imgproc__transform.html

[6] R. Smith, “An Overview of the Tesseract OCR Engine,” in Proc. ICDAR, 2007. https://research.google/pubs/an-overview-of-the-tesseract-ocr-engine/

[7] Tesseract contributors, “Command Line Usage,” Tesseract documentation. https://tesseract-ocr.github.io/tessdoc/Command-Line-Usage.html

[8] S. Park et al., “CORD: A Consolidated Receipt Dataset for Post-OCR Parsing,” Document Intelligence Workshop at NeurIPS, 2019. https://openreview.net/forum?id=SJl3z659UH

[9] NAVER Clova AI, “CORD” release and data specification. https://github.com/clovaai/cord

[10] SQLite, “Atomic Commit In SQLite.” https://www.sqlite.org/atomiccommit.html

[11] Streamlit, “Session State.” https://docs.streamlit.io/develop/api-reference/caching-and-state/st.session_state

[12] Python Software Foundation, “decimal — Decimal fixed-point and floating-point arithmetic.” https://docs.python.org/3.12/library/decimal.html

[13] Creative Commons, “Attribution 4.0 International.” https://creativecommons.org/licenses/by/4.0/
