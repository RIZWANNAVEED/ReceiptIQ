# ReceiptIQ project roadmap

After each phase, record the verification command or artifact, its observed result, and any remaining issue. Start the next phase only after explicit approval.

| Phase | Scope | Acceptance criteria | Verification evidence |
| --- | --- | --- | --- |
| 1 | Environment setup, project foundation and GitHub repository | Inspect Windows and installed tools, sync the Python 3.12 lockfile, run English OCR and app checks, push the foundation to GitHub. | [Phase 1 verification](#phase-1-verification) |
| 2 | Image acquisition and validation | Accept JPG, JPEG, and PNG from upload, camera, or samples. Validate content and limits, apply EXIF orientation, retain original bytes and hash, and expose image metadata. | [Phase 2 verification](#phase-2-verification) |
| 3 | Computer Vision image preprocessing | Provide configurable resizing, grayscale, noise filtering, contrast enhancement, global and adaptive thresholding, morphology, and separate Canny edges with measured intermediate stages. | [Phase 3 verification](#phase-3-verification) |
| 4 | Receipt boundary detection and perspective correction | Use contours to detect and order receipt corners, correct perspective, and apply fallback preprocessing when a reliable boundary is unavailable. | [Phase 4 verification](#phase-4-verification) |
| 5 | OCR integration and text recognition | Run Tesseract on original and processed candidates and retain words, bounding boxes, confidence, and candidate comparison. | [Phase 5 verification](#phase-5-verification) |
| 6 | Structured receipt information and line-item extraction | Extract merchant, receipt number, date, time, currency, line item fields, totals, taxes, discounts, and payment method where supported by evidence. Flag missing or uncertain fields. | [Phase 6 verification](#phase-6-verification) |
| 7 | Automatic expense categorization | Apply configurable rules across the original twelve categories plus Household, Personal Care and Travel. Support overrides and category totals. | [Phase 7 verification](#phase-7-verification) |
| 8 | SQLite database and expense management | Persist receipts and line items, support search, filters, edits, confirmed deletion, and identify duplicates. | [Phase 8 verification](#phase-8-verification) |
| 9 | Professional frontend development | Provide a working dashboard, guided scan and review, expense history and settings, with navigation for planned Analytics and Computer Vision Lab. | [Phase 9 verification](#phase-9-verification) |
| 10 | Computer Vision Lab | Display actual intermediate images, OCR word boxes and confidence, processing timings, and beginner-friendly explanations. | [Phase 10 verification](#phase-10-verification) |
| 11 | Analytics and report generation | Provide category and merchant summaries, trends, date filters, and CSV and Excel exports that reconcile with source records. | [Phase 11 verification](#phase-11-verification) |
| 12 | Dataset preparation | Curate documented receipt samples with usable permissions, ground truth, and reproducible evaluation splits. | [Phase 12 verification](#phase-12-verification) |
| 13 | Automated testing, benchmarking and scientific evaluation | Measure CER, WER, merchant/date/total extraction accuracy, category accuracy, latency, and preprocessing ablations against documented ground truth. | [Phase 13 verification](#phase-13-verification) |
| 14 | Bonus features and quality improvements | Improve OCR, extraction and categorization using measured evidence. Verify Quick Scan, batch review, monthly budgets and an isolated demonstration. | [Phase 14 verification](#phase-14-verification) |
| 15 | Technical report and documentation | Deliver the README, technical report, architecture diagrams, installation and user guides, algorithm explanations, evaluation results, actual screenshots, and demonstration guide. | [Phase 15 verification](#phase-15-verification) |
| 16 | Final GitHub submission and stable release | Verify installation from a disposable clone, local quality gates, release notes, and a tagged GitHub submission. | [Phase 16 verification](#phase-16-verification) |
| 17 | Viva preparation and project understanding | Prepare at least 50 project-specific questions and answers and rehearse the pipeline, algorithm choices, measured results, and limitations. | Pending. Reviewed viva guide and completed demonstration rehearsal. |

## Phase 1 verification

| Check | Observed result |
| --- | --- |
| Workspace and OS | `E:\ComputerVision\ReceiptIQ`; Windows 11 Home, 26H2, build 26300. The workspace was empty and had no Git repository at inspection. |
| Free disk space at inspection | C: 25.5 GiB, D: 66.2 GiB, E: 206.4 GiB. |
| Development tools | Existing uv-managed Python 3.12.15, uv 0.12.23, Git 2.56.0.windows.1, GitHub CLI 2.106.0, VS Code 1.148.0. GitHub CLI authentication verified as `RIZWANNAVEED`. |
| Python environment | `uv sync --locked` passed. The local virtual environment uses Python 3.12.15 and includes SQLite 3.53.1 through the Python standard library. |
| Native OCR | The upstream Windows Tesseract executable reported 5.5.3.20260724. The language listing contained `eng` and `osd`. |
| PyTesseract recognition | `uv run --locked python -m scripts.check_ocr` recognized `TOTAL 1250 PKR` using both project-local discovery and `TESSERACT_CMD`. |
| Application and quality checks | The Streamlit localhost health endpoint returned HTTP 200. Ruff lint and format checks passed. Pytest reported 6 passing tests. |
| GitHub | Verify the pushed foundation in the [private ReceiptIQ repository](https://github.com/RIZWANNAVEED/ReceiptIQ) and its [CI runs](https://github.com/RIZWANNAVEED/ReceiptIQ/actions/workflows/ci.yml). |

## Phase 2 verification

| Check | Observed result |
| --- | --- |
| Stable baseline | `main` and `origin/main` matched `7048448`. The clean baseline passed all 6 Phase 1 tests, Ruff checks, and real English OCR before creating `dev`. |
| Local validation suite | Locked dependency synchronization, Ruff lint and format checks, and all 44 tests passed. Tests include actual format recognition, malformed inputs, byte and pixel limits, Pillow decompression-bomb handling, all EXIF orientations, color conversion, original bytes, SHA-256, and deterministic samples. |
| Application | Local Streamlit returned HTTP 200. Streamlit AppTest exercised Camera widget rendering, Transportation sample selection, metadata, and clearing the selection. Headless Chrome verified all five fixture uploads, the renamed PNG warning, invalid-image rejection, clearing, and the original and corrected Transportation previews. A local screenshot was captured using a synthetic receipt. |
| Camera | Camera widget rendering and camera-source bytes were verified. Physical webcam capture remains unverified. |
| GitHub | See the [dev branch](https://github.com/RIZWANNAVEED/ReceiptIQ/tree/dev) and [workflow status](https://github.com/RIZWANNAVEED/ReceiptIQ/actions/workflows/ci.yml). Hosted jobs are gated by the zero-cost policy. |

## Phase 3 verification

| Check | Observed result |
| --- | --- |
| Approved baseline | Clean `dev` matched `origin/dev` at `5122fdd`, and local and remote `main` matched `7048448`. Locked sync, 44 baseline tests, Ruff, live health, and real English OCR passed before changes. |
| OpenCV execution | The five clean fixtures and seven variations passed pixel and byte-preservation checks across all five presets. The [comparison images and measurements](docs/phase3-measurements.md) record the actual output and latency. |
| Application | Streamlit returned HTTP 200. Headless Chrome verified upload, sample selection, preset selection, a Canny threshold adjustment, grayscale, binary and edge previews, reset, and invalidation after replacing or clearing the image. |
| Quality and regression | Locked offline dependency sync, 100 Pytest cases, Ruff lint and format checks, and real Tesseract OCR passed. The 3.23 MP input was resized with a 1,600 px long side, and measured preset medians are in the linked report. |
| GitHub | See [dev](https://github.com/RIZWANNAVEED/ReceiptIQ/tree/dev) and [workflow status](https://github.com/RIZWANNAVEED/ReceiptIQ/actions/workflows/ci.yml). Hosted jobs remain gated, and verification was executed locally. |

## Phase 4 verification

| Check | Evidence |
| --- | --- |
| Approved baseline | Clean dev and origin/dev matched 70ace22. Local and remote main matched 7048448. All 100 existing tests, Ruff, locked offline sync, Streamlit startup, and real OCR passed before implementation. |
| Geometry | The detector uses Phase 3 Canny. Tests cover 72 corner permutations, coordinate ratios, pixel-preserving identity warp, perspective correspondence, output limits, fallback, scoring, and conservative deskew. |
| Synthetic results | [Evaluation report](docs/phase4-evaluation.md) and [raw stage timings](docs/phase4-results.json) report genuine observations on 13 generated scenes. Fallback and manual correction are excluded from automatic success. |
| Application | Streamlit AppTest covers automatic/manual correction, invalid corners, fallback, deskew controls, dependent preprocessing, reset, and stale-result invalidation. Local Chrome verified uploads, samples, contours, numbered corners, manual editing, fallback, deskew, corrected preprocessing, bypass, resets, and image replacement. All 210 tests, Ruff checks, health verification, and OCR smoke passed. |
| Policy | Existing local dependencies and CPU execution. Hosted Actions remains gated. The permanent zero-cost policy remains in AGENTS.md. |

## Phase 5 verification

| Check | Evidence |
| --- | --- |
| Approved baseline | Clean dev and origin/dev matched `8d51c97`; local and remote main remained `7048448`. All 210 existing tests passed in 7.77 seconds, with Ruff, offline locked sync, Streamlit HTTP 200 and real Tesseract smoke verification. Installed data: eng and osd; osd is excluded from recognition choices. |
| Recognition | Genuine Tesseract TSV supplies words, boxes, confidence and hierarchy in one recognition call per candidate. RGB, grayscale and binary integration inputs recognize `TOTAL 1250 PKR`; source preservation, cleanup, errors and timeouts are tested. |
| Comparison and evaluation | [Measured results](docs/phase5-evaluation.md) and [raw JSON](docs/phase5-results.json) document four PSMs on five layouts, 46 candidate invocations on nine inputs, warm repetitions and a blank-image case. CER/WER use independent renderer-derived reference text. Failed heuristic choices and worse preprocessing are retained. |
| Application | AppTest covers OCR, TXT availability, bounded comparison, explicit execution, language errors, timeouts and setting/source invalidation. Local Chrome verifies upload, geometric correction, preprocessing, actual OCR, box display, comparison, TXT content, resets, setting changes and image replacement. Actual screenshots are retained locally under ignored `.tools/receipt-iq-phase5-*.png`. |
| Regression | Complete suite: 289 passing tests. Ruff lint and format checks, locked offline synchronization, Streamlit startup/HTTP 200, and existing real OCR smoke pass. Previous 210 tests remain unchanged. |
| Scope and cost | No Phase 6 semantic parsing. Existing local CPU/dependencies only; no added model or package downloads, no paid service, no enabled billing. Hosted CI stays gated and is intentionally skipped. Private receipts/text are session-only except cleaned transient OCR files; committed artifacts use synthetic fixtures. |

## Phase 6 verification

| Check | Observed result |
| --- | --- |
| Baseline | Clean synchronized dev at `c46526a`. All 289 approved tests passed along with Ruff, Streamlit HTTP 200, and genuine Tesseract smoke. |
| Extraction | [Measured clean and OCR-input results](docs/phase6-evaluation.md) include printed-field denominators, absence tests, errors and local timing for six synthetic receipts. |
| Review | Local Chrome checked upload, real OCR, merchant/date, item prices, adding/removing items, summary edits, warnings, confirmation, JSON contents and provenance, reset, replacement and clearing. |
| Local checks | 334 tests passed, including all 289 approved tests. Locked offline sync, Ruff lint and format, Tesseract smoke, and Streamlit HTTP 200 passed. |
| Policy | Existing locked dependencies and local CPU. Hosted jobs remain gated. Only synthetic fixtures and measured synthetic evidence were added. |

## Phase 7 verification

| Check | Observed result |
| --- | --- |
| Approved baseline | Clean synchronized dev at `efed6fa`. All 334 existing tests passed, with Ruff and genuine Tesseract smoke. |
| Category evaluation | [Measured results](docs/phase7-evaluation.md) include 34 synthetic item labels across 15 categories and four policies in both clean-text and local OCR arms. |
| Application | Local Chrome verified real OCR, item edits, automatic and manual categories, reclassification, reset, stale-state clearing, JSON export and isolated local rule management. |
| Local checks | 371 tests passed, including all 334 approved tests. Locked offline sync, Ruff lint and format, real Tesseract smoke, and Streamlit HTTP 200 passed. |
| Cost | Locked dependencies and CPU execution. Hosted jobs remain gated under the permanent zero-cost policy. |

## Phase 8 verification

| Check | Evidence |
| --- | --- |
| Baseline | Clean synchronized dev at `74ba2b6`. All 371 approved tests, Ruff, and genuine OCR passed before implementation. |
| Repository | Isolated tests verify schema migration, Decimal round trips, duplicate acknowledgement, bound searches, atomic updates and deletion, and safe backup/restore. |
| Application | Local Chrome verified perspective correction, preprocessing, real OCR, categorization, confirmed save, exact duplicate warning, filtered history, stored price edit, all export downloads, backup download, server restart and confirmed deletion. Streamlit testing also verified an item category change in stored data. |
| Local checks | 389 tests passed, including all 371 approved tests. Ruff lint and format, locked offline sync, Tesseract smoke and Streamlit HTTP 200 passed. The offline restore command restored two synthetic records and preserved a safety snapshot. |
| Evaluation | [Measured timings](docs/phase8-performance.md) for 100, 1,000 and 5,000 synthetic receipts. |
| Privacy and cost | Files and backups stay local. No image bytes are persisted in the database. The existing zero-cost gate and locked dependencies remain in place. |

## Phase 9 verification

| Check | Evidence |
| --- | --- |
| Baseline | Clean synchronized dev at `cdae129`. All 389 Phase 8 tests, Ruff, genuine OCR, SQLite connectivity, and HTTP 200 passed. |
| Design | [Frontend guide](docs/frontend-design.md) documents shared styling, live currency-aware metrics, guided workflow, accessibility, and state. |
| Verification | 394 tests, Ruff and genuine OCR passed. Local Chrome verified end-to-end receipt saving, 30-record filtered export, keyboard navigation and four viewport widths. [Measurements and screenshots](docs/phase9-ui-verification.md). |
| Cost | Existing locked dependencies and local browser/CPU execution. Hosted CI remains gated. |

## Phase 10 verification

| Check | Evidence |
| --- | --- |
| Baseline | Clean synchronized dev at `d234db7`. The 394 approved tests, Ruff, real English Tesseract, SQLite integrity and Streamlit health passed. |
| Lab | Actual pixels, preprocessing and geometry stages, local OCR comparison, read-only pipeline preview, guided viva exercises and evidence exports. [Lab guide](docs/computer-vision-lab.md) |
| Verification | 417 tests passed, including all 394 approved tests. Locked offline sync, Ruff lint and formatting, Tesseract smoke and HTTP 200 passed. |
| Browser | Local Chrome verified lab acquisition, image controls, histograms, geometry and deskew, OCR, the pipeline, evidence downloads, guided demonstrations, reset and production handoff. The production workflow continued through OCR, review, categorization, an isolated SQLite save and Expense History. Checked at 1440, 1024, 768 and 390 px. |
| Evaluation | [Ten measured synthetic comparisons](docs/phase10-experiments.md) include worse OCR results, rejected geometry and measured Hough deskew. They support development and viva demonstrations. |
| Cost | The existing locked dependencies, local CPU and local browser were used. Hosted CI remains gated. |

## Phase 11 verification

| Check | Evidence |
| --- | --- |
| Baseline | Clean dev synchronized at `57f8b7d`. All 417 approved tests, Ruff, offline locked sync, live Tesseract, SQLite integrity, and Streamlit HTTP 200 passed. |
| Financial accuracy | Independent synthetic totals matched across currencies and reports. Checks cover calendar periods, signed refunds, incomplete amounts, category scope and reconciliation. [Results and benchmarks](docs/phase11-verification.md) |
| Application | Local Chrome verified filters, charts, comparisons, inventory, quality, CSV, XLSX, JSON and printable HTML. Production OCR/save/edit/delete updated Analytics. Lab state survived navigation. Layouts inspected at 1440, 1024, 768 and 390 px. |
| Local verification | 458 tests passed, including all 417 approved tests. Ruff lint and formatting, locked offline sync and real OCR passed. |
| Cost | Local SQLite, CPU and Chrome. OpenPyXL is free and locked. Hosted CI remains gated. |

## Phase 12 verification

| Check | Evidence |
| --- | --- |
| Baseline | Clean dev and remote synchronized at `f8f5b6d`. All 458 approved tests, Ruff, offline locked sync, Streamlit HTTP 200 and genuine Tesseract passed. |
| Frozen corpus | 176 verified images, including 99 real CORD v2 test receipts and 24 new synthetic held-out receipts. Zero exact duplicates and zero unresolved cross-partition candidates. One CORD record exceeded the application byte limit. [Counts and checks](docs/dataset-card.md) |
| Reproduction | Deterministic rebuild matched the frozen manifest and statistics. The source archive, labels and images were validated locally. [Preparation](docs/dataset-preparation.md) · [Terms](docs/dataset-sources.md) |
| Local verification | 489 tests passed. Ruff lint and format checks passed. The development-only readiness smoke used genuine Tesseract and verified parsing and reference association. [Phase 13 protocol](docs/phase13-evaluation-protocol.md) |
| Cost and privacy | Free source archive and local CPU processing. Public metadata only for the CORD source. Hosted CI remains gated. |

## Phase 13 verification

| Area | Evidence |
| --- | --- |
| Approved baseline | Clean synchronized dev at `dfe085a`; stable main `7048448`. All 489 existing tests, locked offline sync, Ruff, English OCR and live Streamlit passed before changes. |
| Corpus | `phase12-v1` validated 176 images, with 147 evaluation images across 135 independent families. Production modules, dependencies, manifest and annotations were kept at their approved versions. |
| Scientific measurements | The 13-path matrix, paired robustness, geometry and deskew, field and item extraction, category metrics and 36 measurements from the repeated performance panel are available in the [measured tables](docs/phase13-measured-tables.md), [public JSON](evaluation/results/phase13-v1.json) and [scientific report](docs/scientific-evaluation.md). |
| Local verification | 507 passing tests. Ruff lint and format, locked offline sync, genuine Tesseract and Streamlit HTTP 200 passed. Local browser verified scan, automatic boundary correction, preprocessing, OCR, review, classification, SQLite save/edit/delete, Lab, Analytics and downloads on isolated synthetic records. |
| Scope and cost | Public artifacts contain aggregates and fictional case diagnostics. Private results and real source files remain local. Hosted Actions was left gated. Phase 14 remains pending approval. |

## Phase 14 verification

| Area | Evidence |
| --- | --- |
| Approved baseline | Clean `dev` synchronized at `62e9c31`. All 507 baseline tests, locked offline sync, Ruff, real Tesseract and frozen dataset validation passed. |
| Quality | [Measured comparisons](docs/phase14-evaluation.md) report full repeated evaluation and six fresh synthetic validation images. Original Phase 13 artifacts and dataset bytes are preserved. |
| Product workflows | [Phase 14 guide](docs/phase14-improvements.md) covers Quick Scan, Advanced Scan, independent batch review, budgets, demonstration isolation, migration, security and privacy. |
| Local verification | 524 tests, offline locked sync, Ruff lint and format, real Tesseract and HTTP 200. Local Chrome verified the scan-to-report path, mixed batch with one explicit save, budget persistence and isolated demonstration. Responsive checks covered 1440, 1024, 768 and 390 px. |
| Scope | Local CPU workflows and aggregate-only results. Hosted runners remain gated. Phase 15 is pending explicit approval. |

## Phase 15 verification

| Area | Evidence |
| --- | --- |
| Approved baseline | Phase 14 application `3b552d8`; Phase 13 evidence `62e9c31`. The original scientific data and results were retained. |
| Report and documentation | [Final package](docs/final/README.md), [nine architecture and workflow diagrams](docs/diagrams/README.md), [requirements traceability](docs/REQUIREMENTS_TRACEABILITY.md) and [verified fictional screenshots](docs/SCREENSHOT_CATALOG.md). |
| Local verification | 524 passing tests, offline locked sync, clean Ruff lint and format, genuine Tesseract, Streamlit HTTP 200 and local headless Chrome. |
| Scope | Documentation on dev. Phase 16 awaits explicit approval. |

## Phase 16 verification

See [release verification](docs/final/RELEASE_VERIFICATION.md) and the [submission checklist](docs/final/SUBMISSION_CHECKLIST.md). Phase 17 awaits explicit approval.
