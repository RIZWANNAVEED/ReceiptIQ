"""Run with uv run --locked python -m scripts.check_ocr."""

import cv2
import numpy as np
import pytesseract
from PIL import Image

from receiptiq.ocr import OCRSetupError, check_tesseract


def main() -> None:
    """Check recognition against a small in-memory English fixture."""
    try:
        executable, version = check_tesseract()
    except OCRSetupError as exc:
        raise SystemExit(str(exc)) from exc

    image = np.full((150, 640), 255, dtype=np.uint8)
    expected = "TOTAL 1250 PKR"
    cv2.putText(
        image, expected, (24, 95), cv2.FONT_HERSHEY_SIMPLEX, 2, 0, 3, cv2.LINE_AA
    )
    recognized = pytesseract.image_to_string(
        Image.fromarray(image), lang="eng", config="--psm 7"
    )
    recognized = " ".join(recognized.split())
    if recognized != expected:
        raise SystemExit(
            f"OCR smoke check failed: expected {expected!r}, got {recognized!r}"
        )

    print(f"Tesseract {version} at {executable}")
    print(f"English OCR smoke check passed: {recognized}")


if __name__ == "__main__":
    main()
