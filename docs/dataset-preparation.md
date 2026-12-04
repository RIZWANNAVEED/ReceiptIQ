# Prepare and verify the ReceiptIQ corpus

The `phase12-v1` corpus combines the official CORD v2 test partition with independent fictional receipts generated locally. Phase 13 can use the frozen IDs and task coverage without inspecting or choosing samples by OCR success. The [source register](dataset-sources.md) records attribution and access terms.

## Reproduce it

From the repository root on Windows, use the existing locked Python 3.12 environment. Set the uv cache to the project drive. The preparation command needs internet access only for the initial CORD download. The archive is 234,202,795 bytes and is checked against the pinned publisher hash before it is used. Before downloading, Phase 12 measured 220.63 GB free on E:.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD.Path '.uv-cache'
uv sync --locked --offline
uv run --locked --offline python -m scripts.prepare_datasets --download-cord
uv run --locked --offline python -m scripts.validate_datasets --print-stats
uv run --locked --offline python -m scripts.check_dataset_readiness
```

After the first download, omit `--download-cord` for fully offline rebuilding. Both preparation and validation can take `--root` for another local dataset directory. Put a verified copy of the archive at the matching relative raw path when supplying an archive manually. A differing existing generated file is reported and left in place. Use a new output directory to investigate a mismatch. Dataset revisions require their own checked-in version and an explanation of the change.

```text
samples/                                 approved development images and references
evaluation/
  cord.py                                read-only publisher adapter and downloader
  development.py                         mapping for existing fixtures
  synthetic.py                           independent renderer and controlled variants
  dataset.py and validation.py           schema, safe paths, integrity and leakage checks
  manifests/phase12-v1.json               frozen metadata and checksums
  manifests/phase12-v1.stats.json         frozen counts and leakage diagnostics
data/datasets/                           ignored local corpus
  raw/cord-v2/                           verified original Parquet and publisher annotations
  generated/held-out/                    new synthetic receipt images
  generated/robustness/                  clean and perturbed images in paired families
  annotations/                           normalized references keyed by sample ID
  manifests/                              verified local copies
data/private/                            separate application data
```

Original CORD image bytes stay inside the Parquet archive. A manifest entry locates its image by archive path and row index. The test archive is streamed one row at a time using the locked PyArrow dependency. Existing development images are referenced in place. There is no second extracted CORD image tree.

The verified local copy uses 234,202,795 bytes for the raw shard, 3,808,259 bytes for the 48 generated PNGs, 2,973,079 bytes for normalized annotations and 294,121 bytes for local manifest copies.

## Sampling and validation

- **CORD** uses every eligible row of the publisher’s official test shard. The adapter verifies source version, split, source ID, image size and file integrity before mapping labels. One 17,240,894-byte source image exceeded the application’s 15 MiB acquisition limit. The exclusion was set by feasibility before any recognition attempt.
- **Fictional held-out receipts** use a fixed NumPy PCG64 seed of **120426** and separate per-domain seed offsets. Prices, dates, purchase counts and selected products are drawn from authored options. Product categories are assigned in the written fixture specification. Merchant names, currency marks, payment methods, quantity layout, receipt identifiers and optional summary fields vary. These are English-language fictional receipts with Pakistani-style notation.
- **Controlled variants** pair each of 12 distinct receipts with one degraded image. The perturbations are Gaussian noise, salt-and-pepper noise, uneven illumination, low contrast, motion blur, Gaussian blur, reduced resolution, rotation, perspective, shadow, distractors and partial visibility. Geometry and visible text rectangles are derived from the rendering transform. The partial view is retained for the boundary fallback check.
- **Separation** keeps original development families, held-out receipts and robustness families in their assigned partitions. Validation compares SHA-256, normalized reference fingerprints, source IDs and family identities. For perceptual triage it compares 64-bit difference hashes with Hamming distance at most 4 and aspect ratios within 10%. Similar fictional layouts are resolved by comparing independently specified merchant, date and ordered item attributes. The clean member supplies the family identity for a clipped variant. Perceptual hashing is a screening method with limited reach.
- **Readiness** uses an existing synthetic development perspective image. It verifies acquisition, geometry, preprocessing, genuine local Tesseract recognition, parsing and reference association. Held-out images are read for integrity and labeling checks.

The verified preparation environment used Windows 11 build 26300, Python 3.12.15, NumPy 2.5.5, Pillow 13.0.0, OpenCV 5.1.0 and PyArrow 26.0.1. Byte-for-byte image checks bind the renderer and image encoding to the locked software. Platform-specific rendering differences require investigation before creating another dataset version.

[Dataset card and task coverage](dataset-card.md) · [Annotation format](annotation-format.md) · [Phase 13 protocol](phase13-evaluation-protocol.md)
