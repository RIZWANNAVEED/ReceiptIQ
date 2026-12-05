# OCR recognition in ReceiptIQ

Phase 5 recognizes text with the existing local Tesseract installation. It does not extract merchant, date, item, price, or expense fields. Every word shown comes from the engine; the application does not repair spelling or invent missing values.

## Architecture and representations

The acquisition image remains an upright `uint8` RGB NumPy array with its original file bytes retained separately. Optional Phase 4 correction produces another RGB array. Phase 3 can produce two-dimensional grayscale or binary intensity images. All three representations are accepted by `recognition.recognize`; floating-point, RGBA, empty and oversized inputs are rejected. No BGR conversion is performed because the supplied arrays are already RGB.

```mermaid
flowchart LR
    A[Acquired RGB and preserved original bytes] --> G[Optional geometry correction]
    A --> C[Lazy OCR candidates]
    G --> C
    P[Selected Phase 3 intensity output] --> C
    C --> T[One local Tesseract TSV call per candidate]
    T --> W[Words, confidence, boxes and line IDs]
    W --> S[Bounded heuristic comparison]
    S --> U[Session preview and TXT download]
    W --> E[Offline reference-based CER/WER evaluation]
```

`ocr.py` discovers the executable and available languages. `recognition.py` validates inputs, invokes the engine, parses TSV and draws boxes. `ocr_candidates.py` generates candidates and ranks recognition results. `ocr_evaluation.py` implements reference-based metrics. `ocr_view.py` handles Streamlit controls and session state. These engine and evaluation modules do not import Streamlit.

`OCRConfig` is frozen and validated. `OCRWord` retains text, optional confidence, box and page/block/paragraph/line/word identifiers. `OCRLine` retains its identifiers, text and union bounding rectangle. `OCRResult` exposes success, errors, warnings, configuration, source name, image size/mode, words, lines, confidence statistics and measured stage timings. An empty result has `success=False`, no invented confidence, and a warning.

Timings use a monotonic high-resolution clock. `image_preparation` measures conversion to Pillow; `setup` measures executable/language checks; `tesseract` measures the complete PyTesseract invocation wrapper, including lock wait, temporary PNG/TSV I/O and TSV deserialization; `parsing` measures word validation, line reconstruction and statistics. Thus the invocation time is not a pure executable-only benchmark. `total` includes these steps and failure handling.

## Optical Character Recognition, Tesseract and PyTesseract

**What and why:** OCR converts pixel patterns into text. Tesseract is the local recognition engine; PyTesseract is the Python bridge that starts it. This makes a photographed receipt searchable without using a cloud API.

**How and parameters:** The engine segments an image and recognizes its text using installed trained language data. `recognize` passes a validated language, PSM, OEM and timeout. For example, the controlled integration image is recognized as `TOTAL 1250 PKR`.

**Implementation:** `recognition._invoke` uses PyTesseract's lower-level `run_tesseract` runner to request TSV. This deliberately supplies explicit temporary paths on the project drive. TSV includes both text and geometry, so a second `image_to_string` call is unnecessary. It also avoids an extra version-probe process per recognition. Discovery honors `TESSERACT_CMD`, the project installation and PATH in that order.

**Advantages and limits:** Processing is local, reproducible and free. Recognition can still fail on unusual fonts, blur, tiny characters or unsupported languages. Temporary PNG/TSV files are removed by a context manager on success and handled failures; an abrupt application or operating-system termination can interrupt cleanup. Original uploaded bytes are never overwritten or exported by OCR.

**Viva:** Does OCR understand an expense? No. It recognizes visual text; Phase 6 must separately interpret that text.

## LSTM recognition and OCR engine mode

**What and why:** An OCR engine is the recognition algorithm and its trained parameters. LSTM means Long Short-Term Memory, a neural-network design that uses sequence context when reading text. ReceiptIQ uses Tesseract's existing pretrained LSTM engine, OEM 1.

**How and example:** The installed English model can recognize a sequence such as `1250 PKR`. We use the model; we did not train it. `OCRConfig` accepts only OEM 1, avoiding unsupported legacy-model combinations. Engine errors remain explicit when an installation cannot run the requested model.

**Advantages and limits:** Existing trained models eliminate custom training and GPU requirements, but their knowledge does not guarantee accurate recognition of every receipt font or script.

**Viva:** Did the student train Tesseract? No; the project's contribution is the acquisition, Computer Vision, integration, comparison and evaluation pipeline.

## Page segmentation and reading layout

**What and why:** Page segmentation divides a document into regions, lines and words before recognition. The same pixels can yield different text when a layout assumption changes.

| PSM | Assumption | Example use | Limitation |
| --- | --- | --- | --- |
| 3 | Automatic page layout | A document with several regions | May split aligned prices from item text |
| 4 | One column with varying text sizes | A receipt with a large heading and smaller items | Not a universal multi-column solution |
| 6 | One uniform text block | A tightly grouped text area | Can join background artifacts to receipt lines |
| 11 | Sparse text | Scattered labels | Reading order may be less coherent |

**Implementation and parameters:** `OCRConfig.psm` and the OCR page-segmentation selector expose these four modes. English and PSM 4 are defaults. On the five original synthetic layouts, PSM 3 and 4 tied at mean CER 0.58% and WER 7.23%; PSM 6 produced 3.28%/11.06%, and PSM 11 produced 4.40%/11.80%. PSM 4 was chosen as the variable-size column assumption. This is development evidence, not proof that 4 is best on real receipts.

**Viva:** Why can changing PSM change recognition? Segmentation changes which pixels form a line or word, altering what the recognition model sees.

## Preprocessing for OCR

**What and why:** Resizing, grayscale conversion, filtering and thresholding can make text easier to separate from its background. Geometric correction addresses perspective before intensity preprocessing.

**How and parameters:** `generate_candidates` reuses Phase 3 presets on the active corrected image, or on the original if correction is unavailable/bypassed. Candidates include original RGB, corrected RGB when available, grayscale, Standard printed receipt, Uneven lighting, Noisy receipt, and an explicitly selected Phase 3 output. Presets have their documented resizing and threshold settings. Canny is a boundary representation, not a normal OCR intensity candidate; it is excluded.

**Example:** The uneven-lighting fixture had 95.06% original CER and 1.85% CER with the Uneven lighting preset. On the clean grocery fixture, that same preset increased CER from 1.23% to 2.47%.

**Advantages and limits:** Preprocessing can recover obscured text, but blur, resizing and morphology can also erase character detail. No preset is assumed to improve every image.

**Viva:** Why keep original RGB as a candidate? Tesseract already has internal image processing, and additional thresholding can make an adequate input worse.

## Word boxes, text reconstruction and reading order

**What and why:** Each TSV word has a rectangle `(left, top, width, height)` measured from the submitted image's upper-left corner. Boxes connect recognized text to visible evidence and will support later line-item extraction.

**How and example:** `parse_data` keeps level-5 word rows, ignores blank/structural rows, validates geometry and sorts by page, block, paragraph, line and word identifiers. Words in a line are joined with one space; lines use newlines. For `TOTAL` followed by `1250`, the reconstructed line is `TOTAL 1250`. No semantic role is inferred from that line. A line box encloses all its words.

**Implementation and parameters:** `OCRWord`, `OCRLine`, `parse_data` and `draw_word_boxes` retain the hierarchy and render green higher-confidence boxes or red low/unknown-confidence boxes. Confidence labels are optional. Overlays are drawn on a copy of the exact candidate image and then resized as a whole for preview. Corrected-image boxes are never placed onto the original photograph.

**Advantages and limits:** The hierarchy preserves Tesseract's reading order. Multi-column layouts, irregular spacing and right-aligned prices can still be grouped incorrectly. Spaces are reconstructed, not an exact reproduction of the printed spacing. Box dimensions alone do not identify an image; callers must provide the matching candidate pixels.

**Viva:** Can the same coordinates be used on an unwarped photograph? No. Perspective correction changes the coordinate system and would require an inverse transformation.

## Confidence statistics

**What and why:** Confidence is Tesseract's score for a recognized word. It helps locate text needing review but is not a calibrated probability of correctness.

**How and parameters:** Valid word scores are finite numbers from 0 to 100. Mean and median use only these scores. Zero is valid. Negative, missing, non-numeric or out-of-range scores become `None`; the word text remains visible but is excluded from confidence statistics. Structural records do not contribute words or confidence. The default low-confidence threshold is 60, adjustable from 0 to 100. Low-confidence counts include known scores below the threshold; unknown scores are separately warned about.

**Example and implementation:** Scores 80, 95.5 and 40 yield mean 71.83, median 80, and one low-confidence word. `recognize` calculates these values after `parse_data` validates the table. Empty text has no mean or median.

**Advantages and limits:** Confidence is useful for review and candidate ranking. A nearly empty image can contain one word scored above 95 while missing the rest of the receipt.

**Viva:** Is confidence 90 the same as 90% OCR accuracy? No. Accuracy requires comparison against independently known reference text.

## Bounded candidate comparison

**What and why:** Different receipts need different preprocessing. Optional comparison evaluates a few candidates and offers a transparent preference without an exhaustive search.

**How and parameters:** The UI runs one source unless comparison is enabled. Comparison defaults to four candidates and permits one to six, starting with the selected source followed by available sources in their displayed order. Defaults are 15 seconds per invocation and a 45-second comparison budget, with validation maxima of 60 and 120 seconds. No engine call begins after the comparison deadline, and the remaining budget limits the next call. Image generation, language inspection (bounded to five seconds), cleanup and Python bookkeeping may add overhead beyond that deadline. A lock serializes PyTesseract's process-global executable setting and its wait consumes invocation budget.

**Scoring formula:** `score_candidate` defines:

- `Q = (0.6 × mean + 0.4 × median) / 100`, using zero for unavailable summaries.
- `N` is the number of words with known confidence at least 30.
- `C = min(log(1 + N) / log(31), 1)` rewards completeness but saturates at 30 words.
- `A = min(sum(reliable word box areas) / (0.12 × image area), 1)` is a bounded coverage proxy. Overlapping boxes can be counted twice; it is not exact foreground segmentation.
- `R = 0.15 × max(0, (repeated-token fraction − 0.5) / 0.5)` penalizes extreme repetition.
- `score = max(0, Q × (0.35 + 0.65C) × (0.85 + 0.15A) − R)`.

An empty/failed result scores zero and cannot win. Ties retain the earlier requested candidate. Only the selected image is retained with the text-only comparison records. Unknown-confidence words do not inflate completeness or coverage.

**Example, advantages and limits:** A single high-confidence word does not automatically defeat a complete medium-confidence receipt. Saturation also prevents unbounded count rewards. However, plausible-looking errors can still score well: the perspective fixture's heuristic selected Uneven lighting at 29.01% CER although Corrected RGB achieved 9.88%. Ground truth never influences application selection.

**Viva:** Is the selected candidate guaranteed to have the lowest CER? No. The heuristic estimates useful output without knowing the correct text.

## Levenshtein distance, CER and WER

**What and why:** Edit distance counts the smallest number of insertions, deletions and substitutions needed to turn recognized text into reference text. It measures actual recognition error when independently known ground truth exists.

**How:** `edit_distance` uses dynamic programming. A cell takes the minimum cost of insertion, deletion or substitution; matching characters cost zero. Two rows keep memory proportional to the shorter sequence. Runtime remains proportional to the product of the two sequence lengths, so these utilities are intended for bounded receipt texts.

**Parameters and examples:** `error_rates` accepts optional `TextNormalization`. Defaults apply Unicode NFC and collapse whitespace while preserving case, punctuation, currency, digits and prices. Case folding is opt-in. Passing `None` computes raw character error. WER always tokenizes by whitespace. `kitten` → `sitting` needs three edits. Reference `a` against `a b c` has WER 2, or 200%; rates are not capped.

`CER = character edit distance / reference character count`.

`WER = word edit distance / reference word count`.

Empty reference and empty hypothesis produce zero. Empty reference with nonempty output produces an undefined rate (`None`, serialized as JSON null) while retaining the edit count. A nonempty reference with empty output has error rate one.

**Advantages and limits:** CER and WER are deterministic and reproducible. They penalize spacing/tokenization differently and do not identify semantic expense-field accuracy. For example, deleting one space can have a small CER but change multiple word tokens. Do not equate confidence, `1 − CER`, and financial-field correctness.

**Viva:** Why can WER exceed 100%? Inserted words can outnumber the words in the reference.

## Ground truth and preliminary evaluation

`scripts.generate_samples.rendered_lines` is the single source for both Pillow text rendering and reference text. Five fictional PKR receipts cover grocery, restaurant, transportation, education/stationery and inventory. The transportation reference is upright after EXIF correction. Regeneration is byte-tested against the approved fixtures; the images were not changed to improve scores.

`samples/receipts/ground-truth.json` associates the seven existing grocery variations and suitable geometric scenes with grocery text. Partial, empty and multiple-receipt scenes are explicitly excluded from full-receipt text comparison. Synthetic distortions preserve the underlying reference where the text remains visible.

`scripts.evaluate_ocr` evaluates four PSMs on five clean layouts, then five/six candidates on nine inputs, plus three warm repetitions and a blank image: 70 recognition calls in one bounded experiment run. It records raw and normalized metrics, actual words/boxes, confidence, preparation/setup/invocation/parsing times, candidate-generation time, total comparison time, empty outputs and selection frequencies. Geometry timing is separate. First-process and warm timings are labeled; they do not imply a cold operating-system cache.

See [actual results, text and comparisons](phase5-evaluation.md) and [machine-readable evidence](phase5-results.json). Real-world generalization, more languages, receipts with folds and handwriting, and final benchmark splits remain unverified. Formal evaluation is Phase 13.

**Viva:** Why are synthetic results insufficient for final accuracy claims? The examples cover a small set of known fonts, layouts and controlled distortions, not the diversity of real receipt photographs.

## Session state, limits and failures

OCR runs only when **Run OCR** is clicked. Viewing boxes, expanding diagnostics or downloading text does not invoke Tesseract again. Identity includes the source hash, filename/source, geometric revision and settings (including uncommitted corner edits), preprocessing settings/result revision, selected OCR source and OCR configuration. Relevant changes remove stale results. Reset and Clear image remove recognition state. No private image/text is cached globally or written to a database.

Inputs are limited to 25 million pixels and a 10,000-pixel side. TSV is limited to 8 MB and 50,000 rows. Invalid input, missing executable/language, timeouts, engine failures and malformed output produce meaningful messages. Empty or low-confidence text generates warnings rather than fabricated success. The UI has no user-provided command-string field; engine arguments are constructed from validated values without a shell.

**Viva:** Why invalidate OCR when corners change? The corrected pixels and their coordinate system change, making the old text and boxes potentially unrelated to the active image.

## Primary references

The supported PSMs, TSV structure and OEM 1 behavior follow the [official Tesseract command-line documentation](https://tesseract-ocr.github.io/tessdoc/Command-Line-Usage.html). The [official image-quality guide](https://tesseract-ocr.github.io/tessdoc/ImproveQuality.html) explains how preprocessing and segmentation affect recognition. The integration also follows the installed, locked PyTesseract implementation; no extra OCR package or model was downloaded.
