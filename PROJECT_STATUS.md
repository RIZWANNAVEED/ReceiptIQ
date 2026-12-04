# ReceiptIQ project status

Stable main is at `7048448`. Phase 3 was approved at `70ace22`. Phase 4 is implemented on dev.

## Verified functionality

- Acquisition validates JPEG and PNG content and retains exact source bytes and SHA-256 in memory.
- The independent Phase 3 pipeline provides intensity processing and separate Canny maps.
- Receipt detection reuses the detection-oriented Phase 3 pipeline, scores convex quadrilaterals, maps corners to original resolution, and applies bounded perspective correction.
- Scan Receipt supports original, contour, candidate, numbered-corner, warped, and optional deskew views. Manual coordinates and bypass support unsuccessful or incorrect automatic results.
- Corrected RGB enters the existing preprocessing controls. Replacing an image or changing detection settings invalidates dependent results.
- Deterministic synthetic scene geometry, per-stage CPU timing, and failure cases are documented in [Phase 4 evaluation](docs/phase4-evaluation.md).
- Hosted CI stays gated under the zero-cost policy. Verification uses the local locked environment. Physical webcam capture remains unverified.

Phase 5 requires explicit approval. The original and corrected RGB images are available for future OCR work.
