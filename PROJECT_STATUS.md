# ReceiptIQ project status

Phase 1 is the stable baseline on `main` at `7048448`. Phase 2 is developed on `dev`.

## Phase 2

- Scan Receipt accepts JPG, JPEG, and PNG content from uploads, camera input, or local samples.
- Acquisition validates encoded size and decoded dimensions, rejects malformed or unsupported input, and reports filename mismatches.
- The original bytes and SHA-256 remain separate from the upright RGB working image. Receipt images entered through the UI are handled in memory.
- The five bundled receipts are deterministic synthetic fixtures with fictional merchants and PKR totals.
- Phase 1 OCR diagnostics remain accessible from Home. Phase 3 requires explicit approval.

See [Phase 2 verification](PROJECT_ROADMAP.md#phase-2-verification) for test and browser evidence. GitHub-hosted checks are gated on verified free usage and protection from charges. The Phase 2 checks ran locally because billing API access could not verify those conditions.
