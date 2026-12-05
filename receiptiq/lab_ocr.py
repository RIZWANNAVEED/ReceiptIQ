"""Bounded real OCR experiments and reference-aware evidence export."""

import csv
import io
from dataclasses import asdict, dataclass
from time import perf_counter_ns

from PIL import Image

from receiptiq.categorization import Classifier, categorize_receipt
from receiptiq.lab_processing import (
    MAX_PREVIEW,
    Experiment,
    Frame,
    Pixels,
    size,
    working,
)
from receiptiq.ocr_evaluation import ErrorRates, error_rates
from receiptiq.receipt_parser import parse_receipt
from receiptiq.recognition import OCRConfig, OCRResult, draw_word_boxes, recognize

MAX_EXPORT = 10 * 1024 * 1024


@dataclass(frozen=True, slots=True, eq=False)
class OCRTrial:
    label: str
    image: Pixels
    result: OCRResult
    metrics: ErrorRates | None
    reference_source: str | None


def run_trials(
    experiments: tuple[Experiment, ...],
    psm: int,
    reference: str | None = None,
    reference_source: str | None = None,
) -> tuple[OCRTrial, ...]:
    if not 1 <= len(experiments) <= 2:
        raise ValueError("The lab accepts one or two OCR candidates per run.")
    trials = []
    for item in experiments:
        pixels = working(item.after)
        result = recognize(pixels, OCRConfig(psm=psm, timeout=15.0), source=item.title)
        # Never compare OCR to itself. Bound edit-distance work for pasted references.
        matches = (
            error_rates(reference, result.text)
            if reference
            and reference.strip()
            and not result.errors
            and len(reference) * len(result.text) <= 3_000_000
            else None
        )
        trials.append(
            OCRTrial(
                item.title,
                pixels,
                result,
                matches,
                reference_source if reference else None,
            )
        )
    return tuple(trials)


def trial_evidence(trial):
    result = trial.result
    return {
        "profile": trial.label,
        "configuration": asdict(result.config),
        "size": size(trial.image),
        "warnings": result.warnings,
        "errors": result.errors,
        "text": result.text,
        "words": [asdict(word) for word in result.words],
        "mean_confidence": result.mean_confidence,
        "median_confidence": result.median_confidence,
        "low_confidence_word_count": result.low_confidence_count,
        "word_count": result.word_count,
        "timings_ms": result.timings_ms,
        "reference_source": trial.reference_source,
        "error_rates": asdict(trial.metrics) if trial.metrics else None,
    }


def add_pipeline_ocr(experiment, trial, fields, categories):
    result = trial.result
    if result.success:
        frames = [
            Frame(
                "OCR bounding boxes",
                draw_word_boxes(trial.image, result),
                "Executed",
                result.timings_ms.get("total"),
                size(trial.image),
                {"psm": result.config.psm},
            )
        ]
    else:
        frames = [
            Frame(
                "OCR recognition",
                None,
                "Failed",
                result.timings_ms.get("total"),
                size(trial.image),
                detail=" ".join((*result.errors, *result.warnings)),
            )
        ]
    details = {"Recognized text": result.text}
    if fields and result.success:
        start = perf_counter_ns()
        receipt = parse_receipt(result)
        timing = (perf_counter_ns() - start) / 1e6
        details["Extracted fields"] = {
            key: str(value.value) if value.value is not None else None
            for key, value in receipt.fields.items()
        }
        frames.append(
            Frame(
                "Structured extraction",
                None,
                "Executed",
                timing,
                detail="Read-only lab result.",
            )
        )
        if categories:
            start = perf_counter_ns()
            categorized = categorize_receipt(receipt, Classifier())
            details["Categories"] = [
                {
                    "Item": row.description,
                    "Category": row.category,
                    "Status": row.status,
                }
                for row in categorized.items
            ]
            frames.append(
                Frame(
                    "Categorized expenses",
                    None,
                    "Executed",
                    (perf_counter_ns() - start) / 1e6,
                    detail="No database is used.",
                )
            )
        else:
            frames.append(
                Frame(
                    "Categorized expenses",
                    None,
                    "Skipped",
                    detail="Category preview is disabled.",
                )
            )
    else:
        frames.append(
            Frame(
                "Structured extraction and categories",
                None,
                "Skipped",
                detail="Needs successful OCR and an explicit extraction request.",
            )
        )
    return [*experiment.frames[:-1], *frames], {**experiment.details, **details}


def csv_data(headers, rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(headers)
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def png_data(image):
    stream = io.BytesIO()
    Image.fromarray(image).save(stream, format="PNG")
    if stream.tell() > MAX_EXPORT:
        raise ValueError("This image exceeds the laboratory PNG export limit.")
    return stream.getvalue()


def preview(image, *, rgb=False):
    display = Image.fromarray(image)
    if rgb:
        display = display.convert("RGB")
    display.thumbnail((MAX_PREVIEW, MAX_PREVIEW))
    return display


def comparison_png(before, after):
    panels = [preview(image, rgb=True) for image in (before, after)]
    canvas = Image.new(
        "RGB",
        (
            sum(panel.width for panel in panels) + 12,
            max(panel.height for panel in panels),
        ),
        "#f4f6fb",
    )
    canvas.paste(panels[0], (0, 0))
    canvas.paste(panels[1], (panels[0].width + 12, 0))
    stream = io.BytesIO()
    canvas.save(stream, format="PNG")
    return stream.getvalue()
