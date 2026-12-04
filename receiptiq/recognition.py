"""Local, bounded Tesseract recognition. Coordinates refer to submitted pixels."""

import csv
import io
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from statistics import mean, median
from tempfile import TemporaryDirectory
from threading import Lock
from time import perf_counter, perf_counter_ns

import cv2
import numpy as np
import pytesseract
from PIL import Image

from receiptiq.ocr import OCRSetupError, installed_languages, resolve_tesseract
from receiptiq.preprocessing import Pixels

OCR_LOCK = Lock()  # PyTesseract's executable setting is process-global.
TEMP_ROOT = Path(__file__).resolve().parents[1] / ".tools" / "tmp" / "ocr"
FIELDS = (
    "level",
    "page_num",
    "block_num",
    "par_num",
    "line_num",
    "word_num",
    "left",
    "top",
    "width",
    "height",
    "conf",
    "text",
)


class OCRError(ValueError):
    """Invalid recognition input, configuration, or structured engine output."""


@dataclass(frozen=True, slots=True)
class OCRConfig:
    language: str = "eng"
    psm: int = 4
    oem: int = 1
    timeout: float = 15.0
    low_confidence: float = 60.0
    max_candidates: int = 4
    overall_timeout: float = 45.0
    max_pixels: int = 25_000_000

    def __post_init__(self) -> None:
        if (
            not isinstance(self.language, str)
            or not re.fullmatch(r"[A-Za-z0-9_]+", self.language)
            or self.language == "osd"
        ):
            raise OCRError("Choose one installed recognition language.")
        if type(self.psm) is not int or self.psm not in (3, 4, 6, 11):
            raise OCRError("Page segmentation must be 3, 4, 6, or 11.")
        if type(self.oem) is not int or self.oem != 1:
            raise OCRError("Only the LSTM engine (OEM 1) is supported.")
        for label, value, low, high in (
            ("OCR timeout", self.timeout, 0.1, 60),
            ("Comparison timeout", self.overall_timeout, 0.1, 120),
            ("Low-confidence threshold", self.low_confidence, 0, 100),
        ):
            if (
                type(value) not in (int, float)
                or not math.isfinite(value)
                or not low <= value <= high
            ):
                raise OCRError(f"{label} must be from {low} to {high}.")
        if type(self.max_candidates) is not int or not 1 <= self.max_candidates <= 6:
            raise OCRError("Maximum candidates must be an integer from 1 to 6.")
        if type(self.max_pixels) is not int or not 1 <= self.max_pixels <= 25_000_000:
            raise OCRError("OCR pixel limit must be between 1 and 25,000,000.")


@dataclass(frozen=True, slots=True)
class OCRWord:
    text: str
    confidence: float | None
    left: int
    top: int
    width: int
    height: int
    page_num: int
    block_num: int
    par_num: int
    line_num: int
    word_num: int

    @property
    def line_key(self) -> tuple[int, int, int, int]:
        return self.page_num, self.block_num, self.par_num, self.line_num


@dataclass(frozen=True, slots=True)
class OCRLine:
    key: tuple[int, int, int, int]
    text: str
    box: tuple[int, int, int, int]


@dataclass(slots=True)
class OCRResult:
    source: str
    config: OCRConfig
    image_size: tuple[int, int] = (0, 0)
    image_mode: str = ""
    success: bool = False
    text: str = ""
    words: tuple[OCRWord, ...] = ()
    lines: tuple[OCRLine, ...] = ()
    mean_confidence: float | None = None
    median_confidence: float | None = None
    low_confidence_count: int = 0
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    timings_ms: dict[str, float] = field(default_factory=dict)

    @property
    def word_count(self) -> int:
        return len(self.words)


def validate_image(image: Pixels, max_pixels: int = 25_000_000) -> None:
    """Require uint8 grayscale/binary or RGB; never reinterpret BGR or float data."""
    if not isinstance(image, np.ndarray) or image.dtype != np.uint8 or not image.size:
        raise OCRError("OCR needs a non-empty uint8 NumPy image.")
    if image.ndim != 2 and (image.ndim != 3 or image.shape[2] != 3):
        raise OCRError("OCR needs H × W grayscale or H × W × 3 RGB pixels.")
    height, width = image.shape[:2]
    if (
        min(height, width) < 2
        or max(height, width) > 10_000
        or height * width > max_pixels
    ):
        raise OCRError("OCR image exceeds the configured dimension or pixel limits.")


def parse_data(
    data: dict[str, list], image_size: tuple[int, int]
) -> tuple[tuple[OCRWord, ...], tuple[OCRLine, ...], list[str]]:
    """Keep genuine word content; group by Tesseract hierarchy, not guessed semantics."""
    if not isinstance(data, dict) or any(
        key not in data or not isinstance(data[key], list) for key in FIELDS
    ):
        raise OCRError("Tesseract returned an unexpected table structure.")
    count = len(data["text"])
    if count > 50_000 or any(len(data[key]) != count for key in FIELDS):
        raise OCRError("Tesseract returned inconsistent or excessive table rows.")
    width, height = image_size
    words, warnings = [], set()
    for index in range(count):
        try:
            if int(data["level"][index]) != 5:
                continue
            text = (
                str(data["text"][index]).strip()
                if data["text"][index] is not None
                else ""
            )
            if not text:
                continue
            left, top, w, h = (
                int(data[key][index]) for key in ("left", "top", "width", "height")
            )
            ids = tuple(
                int(data[key][index])
                for key in ("page_num", "block_num", "par_num", "line_num", "word_num")
            )
            if (
                min(ids) < 1
                or min(left, top) < 0
                or min(w, h) <= 0
                or left + w > width
                or top + h > height
            ):
                raise ValueError
        except (ValueError, TypeError, OverflowError):
            warnings.add(
                "Invalid word geometry or reading-order identifiers were skipped."
            )
            continue
        try:
            confidence = float(data["conf"][index])
            if not math.isfinite(confidence) or not 0 <= confidence <= 100:
                raise ValueError
        except (ValueError, TypeError, OverflowError):
            confidence = None
            warnings.add(
                "Some words have unavailable confidence; they are excluded from confidence statistics."
            )
        words.append(OCRWord(text, confidence, left, top, w, h, *ids))
    words.sort(key=lambda word: (*word.line_key, word.word_num))
    groups: dict[tuple[int, int, int, int], list[OCRWord]] = {}
    for word in words:
        groups.setdefault(word.line_key, []).append(word)
    lines = []
    for key, group in groups.items():
        left, top = min(w.left for w in group), min(w.top for w in group)
        right, bottom = (
            max(w.left + w.width for w in group),
            max(w.top + w.height for w in group),
        )
        lines.append(
            OCRLine(
                key,
                " ".join(w.text for w in group),
                (left, top, right - left, bottom - top),
            )
        )
    return tuple(words), tuple(lines), sorted(warnings)


def _invoke(
    image: Image.Image, executable: str, config: OCRConfig, timeout: float
) -> dict[str, list]:
    """One PyTesseract TSV invocation, with temporary input/output confined to E:."""
    start = perf_counter()
    if not OCR_LOCK.acquire(timeout=timeout):
        raise RuntimeError("Tesseract process timeout")
    previous = pytesseract.pytesseract.tesseract_cmd
    try:
        pytesseract.pytesseract.tesseract_cmd = executable
        TEMP_ROOT.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix="receipt-", dir=TEMP_ROOT) as temporary:
            source = Path(temporary) / "input.png"
            output = Path(temporary) / "output"
            image.save(source, format="PNG")
            remaining = timeout - (perf_counter() - start)
            if remaining <= 0:
                raise RuntimeError("Tesseract process timeout")
            # The lower-level runner permits an explicit temporary directory. TSV
            # supplies text AND boxes in one call; no second text invocation.
            pytesseract.pytesseract.run_tesseract(
                str(source),
                str(output),
                "tsv",
                lang=config.language,
                config=f"--psm {config.psm} --oem {config.oem} -c tessedit_create_tsv=1",
                timeout=remaining,
            )
            table = output.with_suffix(".tsv")
            if table.stat().st_size > 8_000_000:
                raise OCRError("Tesseract output exceeded the 8 MB text limit.")
            reader = csv.DictReader(
                io.StringIO(table.read_text(encoding="utf-8")),
                delimiter="\t",
                quoting=csv.QUOTE_NONE,
            )
            if reader.fieldnames != list(FIELDS):
                raise OCRError("Tesseract returned an unexpected table structure.")
            data = {key: [] for key in FIELDS}
            for row in reader:
                for key in FIELDS:
                    data[key].append(row[key])
            return data
    finally:
        pytesseract.pytesseract.tesseract_cmd = previous
        OCR_LOCK.release()


def recognize(
    image: Pixels,
    config: OCRConfig = OCRConfig(),
    *,
    source: str = "Receipt",
    deadline: float | None = None,
) -> OCRResult:
    """Recognize once; return failures explicitly without changing source pixels."""
    start = perf_counter_ns()
    result = OCRResult(source, config)
    try:
        validate_image(image, config.max_pixels)
        height, width = image.shape[:2]
        result.image_size = width, height
        result.image_mode = "L" if image.ndim == 2 else "RGB"
        prepared = Image.fromarray(image)
        result.timings_ms["image_preparation"] = (perf_counter_ns() - start) / 1e6
        setup = perf_counter_ns()
        executable = resolve_tesseract()
        if config.language not in installed_languages(executable):
            raise OCRSetupError(f"OCR language '{config.language}' is not installed.")
        result.timings_ms["setup"] = (perf_counter_ns() - setup) / 1e6
        budget = config.timeout
        if deadline is not None:
            budget = min(budget, deadline - perf_counter())
        if budget <= 0:
            raise RuntimeError("Tesseract process timeout")
        invocation = perf_counter_ns()
        try:
            data = _invoke(prepared, executable, config, budget)
        finally:
            result.timings_ms["tesseract"] = (perf_counter_ns() - invocation) / 1e6
        parsing = perf_counter_ns()
        result.words, result.lines, result.warnings = parse_data(
            data, result.image_size
        )
        result.text = "\n".join(line.text for line in result.lines)
        valid = [
            word.confidence for word in result.words if word.confidence is not None
        ]
        result.mean_confidence = mean(valid) if valid else None
        result.median_confidence = median(valid) if valid else None
        result.low_confidence_count = sum(
            value < config.low_confidence for value in valid
        )
        result.success = bool(result.words)
        if not result.words:
            result.warnings.append(
                "No text was recognized. Try another image, preprocessing method, or segmentation mode."
            )
        elif (
            result.mean_confidence is None
            or result.mean_confidence < config.low_confidence
        ):
            result.warnings.append(
                "Recognition confidence is low or unavailable; review the image and text carefully."
            )
        result.timings_ms["parsing"] = (perf_counter_ns() - parsing) / 1e6
    except (OCRSetupError, OCRError) as exc:
        result.errors.append(str(exc))
    except pytesseract.TesseractNotFoundError:
        result.errors.append(
            "Tesseract executable is unavailable. Check TESSERACT_CMD."
        )
    except pytesseract.TesseractError:
        result.errors.append(
            "Tesseract could not recognize this image with the selected language and LSTM engine."
        )
    except RuntimeError:
        result.errors.append(
            "OCR timed out or the engine was busy. Try a smaller image or fewer candidates."
        )
    except (OSError, ValueError, TypeError, csv.Error, cv2.error):
        result.errors.append(
            "OCR could not read its image or temporary output. Check local storage and image settings."
        )
    result.timings_ms["total"] = (perf_counter_ns() - start) / 1e6
    return result


def draw_word_boxes(
    image: Pixels, result: OCRResult, *, labels: bool = False
) -> Pixels:
    """Render on a copy of the exact OCR input; a later preview resize scales both."""
    validate_image(image)
    if (image.shape[1], image.shape[0]) != result.image_size:
        raise OCRError(
            "Bounding boxes must be drawn on the exact OCR input dimensions."
        )
    overlay = (
        cv2.cvtColor(image, cv2.COLOR_GRAY2RGB) if image.ndim == 2 else image.copy()
    )
    for word in result.words:
        color = (
            (190, 50, 40)
            if word.confidence is None or word.confidence < result.config.low_confidence
            else (0, 130, 85)
        )
        cv2.rectangle(
            overlay,
            (word.left, word.top),
            (word.left + word.width - 1, word.top + word.height - 1),
            color,
            1,
        )
        if labels:
            label = "?" if word.confidence is None else f"{word.confidence:.0f}"
            cv2.putText(
                overlay,
                label,
                (word.left, max(10, word.top - 3)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.35,
                color,
                1,
            )
    return overlay
