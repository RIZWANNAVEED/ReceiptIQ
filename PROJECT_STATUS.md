# ReceiptIQ project status

Phase 1 is the stable baseline on `main` at `7048448`. Approved Phase 2 is recorded at `5122fdd`. Phase 3 is implemented on `dev`.

## Verified scope

- Home provides the real Tesseract setup diagnostic. Scan Receipt validates JPEG and PNG content from uploads, the camera widget, and synthetic samples.
- Original uploaded bytes and the SHA-256 hash stay with the in-memory acquisition result. The normalized RGB input stays intact during preprocessing.
- Scan Receipt runs adjustable OpenCV presets and shows actual executed stages, a final image, separate Canny edges, parameters, and measured times.
- The five clean receipts and seven synthetic variations were exercised using all five presets. See [Phase 3 results](docs/phase3-measurements.md) and [verification](PROJECT_ROADMAP.md#phase-3-verification).
- Hosted Actions remains gated under [the zero-cost policy](AGENTS.md). Local checks are the verification path. Physical webcam capture remains unverified.

Phase 4 requires explicit approval. The preprocessing module exposes an edge map and resized image geometry for future boundary detection.
