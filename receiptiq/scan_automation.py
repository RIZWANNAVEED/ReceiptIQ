"""Bounded automatic recognition shared by Quick Scan and batch processing."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns

from receiptiq.acquisition import (
    DEFAULT_LIMITS,
    AcquiredImage,
    ImageValidationError,
    acquire_bytes,
)
from receiptiq.categorization import (
    CategorizationResult,
    Classifier,
    categorize_receipt,
)
from receiptiq.detection import DetectionResult, detect_receipt
from receiptiq.ocr_candidates import (
    CORRECTED,
    GRAYSCALE,
    ORIGINAL,
    ComparisonResult,
    compare_candidates,
    generate_candidates,
)
from receiptiq.preprocessing import PreprocessingError
from receiptiq.receipt_data import ReceiptData
from receiptiq.receipt_parser import parse_receipt
from receiptiq.recognition import OCRConfig, OCRError, OCRResult

MAX_BATCH = 10
MAX_BATCH_BYTES = 40 * 1024 * 1024
AUTO_OCR = OCRConfig(max_candidates=3)
Progress = Callable[[str], None]


@dataclass(slots=True)
class AutomaticScan:
    geometry: DetectionResult
    comparison: ComparisonResult
    data: ReceiptData | None
    categories: CategorizationResult | None
    timings_ms: dict[str, float]

    @property
    def result(self) -> OCRResult | None:
        return self.comparison.selected_result


def scan_automatically(
    receipt: AcquiredImage,
    *,
    config: OCRConfig = AUTO_OCR,
    classifier: Classifier | None = None,
    progress: Progress | None = None,
) -> AutomaticScan:
    """Run only on a validated receipt; preserve original pixels and hold bounded OCR attempts."""
    notify = progress if progress is not None else lambda _: None
    start = perf_counter_ns()
    notify("Detecting the receipt boundary")
    geometry = detect_receipt(receipt.rgb)
    corrected = geometry.corrected if geometry.success else None
    names = (
        (ORIGINAL, CORRECTED, GRAYSCALE)
        if geometry.success
        else (ORIGINAL, GRAYSCALE, "Uneven lighting")
    )
    notify("Comparing local OCR candidates")
    recognized = compare_candidates(
        generate_candidates(receipt.rgb, corrected=corrected, names=names),
        config,
    )
    timings = {
        "geometry": geometry.timings_ms["total"],
        "comparison": recognized.total_ms,
    }
    data = categories = None
    if recognized.selected_result is not None:
        notify("Extracting fields and line items")
        begin = perf_counter_ns()
        data = parse_receipt(recognized.selected_result)
        timings["parsing"] = (perf_counter_ns() - begin) / 1e6
        notify("Assigning suggested categories")
        begin = perf_counter_ns()
        categories = categorize_receipt(data, classifier or Classifier())
        timings["categorization"] = (perf_counter_ns() - begin) / 1e6
    timings["total"] = (perf_counter_ns() - start) / 1e6
    return AutomaticScan(geometry, recognized, data, categories, timings)


@dataclass(frozen=True, slots=True)
class BatchEntry:
    name: str
    digest: str
    result: OCRResult | None = None
    data: ReceiptData | None = None
    categories: CategorizationResult | None = None
    error: str | None = None
    duplicate_of: str | None = None
    fallback: bool = False
    elapsed_ms: float | None = None


def process_batch(
    files: Sequence,
    *,
    max_files: int = MAX_BATCH,
    max_bytes: int = MAX_BATCH_BYTES,
    classifier: Classifier | None = None,
    progress: Callable[[int, str], None] | None = None,
) -> tuple[BatchEntry, ...]:
    """Process each upload sequentially and retain structured outputs without image arrays."""

    if not 1 <= max_files <= MAX_BATCH or not 1 <= max_bytes <= MAX_BATCH_BYTES:
        raise ValueError("Batch limits must be within the application resource limits.")
    if not 1 <= len(files) <= max_files:
        raise ValueError(f"Choose between 1 and {max_files} receipt files.")
    if sum(file.size for file in files) > max_bytes:
        raise ValueError(f"Combined upload size exceeds {max_bytes / 1024**2:g} MiB.")
    output = []
    seen = {}
    classifier = classifier or Classifier()
    for index, file in enumerate(files):
        if progress:
            progress(index, "Validating receipt image")
        start = perf_counter_ns()
        name = Path(file.name).name
        if file.size > DEFAULT_LIMITS.max_file_bytes:
            output.append(
                BatchEntry(
                    name, "", error="This image exceeds the receipt file-size limit."
                )
            )
            continue
        raw = file.getvalue()
        digest = sha256(raw).hexdigest()
        if digest in seen:
            output.append(BatchEntry(name, digest, duplicate_of=seen[digest]))
            continue

        def update(stage):
            if progress:
                progress(index, stage)

        try:
            receipt = acquire_bytes(raw, name)
            scan = scan_automatically(receipt, classifier=classifier, progress=update)
        except (ImageValidationError, PreprocessingError, OCRError) as error:
            output.append(BatchEntry(name, digest, error=str(error)))
            continue
        elapsed = (perf_counter_ns() - start) / 1e6
        if scan.data is None:
            messages = [
                error
                for result, _ in scan.comparison.results
                for error in result.errors
            ]
            message = (
                messages[0]
                if messages
                else "No readable text was returned. Try a sharper image."
            )
            output.append(BatchEntry(name, digest, error=message, elapsed_ms=elapsed))
        else:
            output.append(
                BatchEntry(
                    name,
                    digest,
                    scan.result,
                    scan.data,
                    scan.categories,
                    fallback=not scan.geometry.success,
                    elapsed_ms=elapsed,
                )
            )
            seen[digest] = name
        del receipt, scan, raw
    return tuple(output)
