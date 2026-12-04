"""Exercise the acquisition-to-parser path using a development receipt only."""

from pathlib import Path

from evaluation.dataset import (
    DATA,
    FROZEN,
    load_manifest,
    read_json,
    resolve_path,
    sample_from_json,
)
from evaluation.validation import iter_media, validate_reference
from receiptiq.acquisition import acquire_bytes
from receiptiq.detection import detect_receipt
from receiptiq.preprocessing import PRESETS, preprocess
from receiptiq.receipt_parser import parse_receipt
from receiptiq.recognition import recognize

DEVELOPMENT_SMOKE = "dev-detection-perspective"


def main():
    raw = load_manifest(FROZEN)
    sample = next(
        sample_from_json(row)
        for row in raw["samples"]
        if row["sample_id"] == DEVELOPMENT_SMOKE and row["split"] == "development"
    )
    _, content = next(iter_media((sample,), DATA))
    reference = read_json(resolve_path(DATA, sample.annotation_path))
    if validate_reference(reference, sample):
        raise SystemExit("Development smoke reference could not be validated.")
    acquired = acquire_bytes(content, Path(sample.image.path).name)
    corrected = detect_receipt(acquired.rgb).corrected
    prepared = preprocess(corrected, PRESETS["Standard printed receipt"])
    recognition = recognize(prepared.output.image)
    if not recognition.success or not recognition.words:
        raise SystemExit(
            "Development smoke Tesseract recognition did not return words."
        )
    result = parse_receipt(recognition)
    if not result.fields or not reference["ocr"]["reference_text"]["value"]:
        raise SystemExit(
            "Development smoke extraction or reference association failed."
        )
    print(
        f"{sample.sample_id}: acquisition, geometry, preprocessing, real OCR, parser and reference association passed."
    )
    print(
        f"Read {len(recognition.words)} OCR words. No held-out receipts or scores were used."
    )


if __name__ == "__main__":
    main()
