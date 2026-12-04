# ReceiptIQ project status

Stable main is at `7048448`. Phase 4 was approved at `8d51c97`. Phase 5 is implemented on dev.

## Verified functionality

- Acquisition validates JPEG and PNG content and retains exact source bytes and SHA-256 in memory.
- The independent Phase 3 pipeline provides intensity processing and separate Canny maps.
- Receipt detection reuses the detection-oriented Phase 3 pipeline, scores convex quadrilaterals, maps corners to original resolution, and applies bounded perspective correction.
- Scan Receipt supports original, contour, candidate, numbered-corner, warped, and optional deskew views. Manual coordinates and bypass support unsuccessful or incorrect automatic results.
- Corrected RGB enters the existing preprocessing controls. Replacing an image or changing detection settings invalidates dependent results.
- Deterministic synthetic scene geometry, per-stage CPU timing, and failure cases are documented in [Phase 4 evaluation](docs/phase4-evaluation.md).
- Local Tesseract recognizes original, corrected, deskewed and preprocessed intensity images. It returns actual words, boxes, reading order, line groups, confidence and measured latency. Scan Receipt includes bounded candidate comparison, TXT download, error messages and stale-result invalidation.
- English, LSTM OEM 1 and PSM 4 are the defaults. PSM 3/4 tied on the five clean development layouts; all four supported PSMs remain selectable. Confidence and heuristic scores are explicitly distinct from measured accuracy.
- Renderer-derived references cover all five fictional receipt types. CER/WER utilities and the [Phase 5 preliminary evaluation](docs/phase5-evaluation.md) retain failure cases and worse preprocessing results.
- Local Phase 5 checks passed: 289 tests including all 210 approved tests, locked offline sync, Ruff, real Tesseract integration/smoke, Streamlit health and headless Chrome workflows. No physical webcam capture was performed.
- Hosted CI stays gated under the zero-cost policy. Verification uses the local locked environment. Physical webcam capture remains unverified.

Phase 6 requires explicit approval. Recognized text and geometric word records are ready for future structured parsing; no semantic receipt fields, database or expense analytics have been implemented.
