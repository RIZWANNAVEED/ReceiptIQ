"""Generate independent synthetic labels and evaluate actual local categorization."""

import json
from pathlib import Path
from time import perf_counter_ns

from PIL import Image, ImageDraw, ImageFont

from receiptiq.acquisition import acquire_file
from receiptiq.categorization import Classifier, categorize_receipt, categorized_json
from receiptiq.category_rules import labels
from receiptiq.receipt_parser import parse_receipt
from receiptiq.receipt_review import review_receipt
from receiptiq.recognition import recognize

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples" / "categories"
# Independently assigned fixtures. The last two receipts illustrate adversarial ambiguity.
FIXTURES = {
    "grocer": (
        "Meadow Supermarket",
        (
            ("Yogurt tub", "groceries"),
            ("NOTE BOOK pack", "education"),
            ("Printer-Paper ream", "office_supplies"),
            ("Cleaning spray", "household"),
            ("Shampoo bottle", "personal_care"),
            ("Sneakers", "clothing_footwear"),
            ("Sneakers for resale", "inventory"),
            ("Atlas X9", "other"),
            ("Cinema ticket", "entertainment"),
            ("Electricity bill", "utilities"),
        ),
    ),
    "cafe": (
        "Juniper Cafe",
        (
            ("Chef special", "food_dining"),
            ("Pizza slice", "food_dining"),
            ("Bandage roll", "healthcare"),
            ("Hotel stay", "travel"),
            ("Software license", "software_subscriptions"),
            ("Taxi fare", "transportation"),
            ("Carpet runner", "household"),
            ("Textbook", "education"),
            ("Petrol", "transportation"),
            ("Mogul X2", "food_dining"),
        ),
    ),
    "outlet": (
        "North Window Outlet",
        (
            ("Basmatirice bag", "groceries"),
            ("Detergemt refill", "household"),
            ("Airfare voucher", "travel"),
            ("Movie ticket", "entertainment"),
            ("Wholesale stock labels", "inventory"),
            ("Ink cartridge", "office_supplies"),
            ("Cloud storage", "software_subscriptions"),
            ("Internet bill", "utilities"),
            ("Toothpaste", "personal_care"),
            ("Medicine pack", "healthcare"),
            ("T shirt", "clothing_footwear"),
            ("Milk and bread", "groceries"),
            ("Burger and notebook", "other"),
            ("Blue carton Q7", "other"),
        ),
    ),
}


def generate(directory=SAMPLES):
    directory.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for name, (merchant, items) in FIXTURES.items():
        lines = [merchant, "SYNTHETIC RECEIPT", "Date: 2026-11-22", "ITEM PKR"]
        lines += [
            f"{description}  {100 + i * 10}.00"
            for i, (description, _) in enumerate(items)
        ]
        lines.append(f"Grand Total {sum(100 + i * 10 for i in range(len(items)))}.00")
        image = Image.new("RGB", (900, 52 * len(lines) + 50), "white")
        draw = ImageDraw.Draw(image)
        for i, line in enumerate(lines):
            draw.text(
                (32, 20 + i * 52),
                line,
                fill="black",
                font=ImageFont.load_default(size=29),
            )
        filename = f"{name}.png"
        image.save(directory / filename)
        manifest[filename] = {
            "merchant": merchant,
            "text": "\n".join(lines),
            "items": [
                {"description": desc, "category": category} for desc, category in items
            ],
        }
    (directory / "ground-truth.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def metrics(expected, predicted):
    names = list(labels())
    columns = [*names, "missing"]
    matrix = {true: dict.fromkeys(columns, 0) for true in names}
    for true, guess in zip(expected, predicted, strict=True):
        matrix[true][guess] += 1
    detail = {}

    def ratio(numerator, denominator):
        return numerator / denominator if denominator else 0.0

    for name in names:
        tp = matrix[name][name]
        support = sum(matrix[name].values())
        precision = ratio(tp, sum(matrix[true][name] for true in names))
        recall = ratio(tp, support)
        detail[name] = {
            "support": support,
            "precision": precision,
            "recall": recall,
            "f1": ratio(2 * precision * recall, precision + recall),
        }
    evaluated = [v for v in detail.values() if v["support"]]
    return {
        "accuracy": ratio(
            sum(a == b for a, b in zip(expected, predicted, strict=True)), len(expected)
        ),
        "macro_f1": ratio(sum(row["f1"] for row in evaluated), len(evaluated)),
        "weighted_f1": ratio(
            sum(row["f1"] * row["support"] for row in evaluated), len(expected)
        ),
        "other_rate": ratio(predicted.count("other"), len(expected)),
        "missing_rate": ratio(predicted.count("missing"), len(expected)),
        "detail": detail,
        "matrix": matrix,
    }


def run():
    manifest = generate()
    # Freeze rules before prediction. Labels are consulted only in metrics.
    classifiers = {
        mode: Classifier(mode=mode)
        for mode in ("basic", "priority", "merchant", "fuzzy")
    }
    expected = [
        item["category"] for fixture in manifest.values() for item in fixture["items"]
    ]
    measurements = {}
    docs = ROOT / "docs"
    for source in ("clean", "ocr"):
        for mode, classifier in classifiers.items():
            predictions, outcomes, timings = [], [], []
            for file, fixture in manifest.items():
                start = perf_counter_ns()
                ocr_ms = 0
                if source == "ocr":
                    receipt = acquire_file(SAMPLES / file)
                    ocr = recognize(receipt.rgb, source="Original RGB")
                    if ocr.errors:
                        raise RuntimeError(f"OCR failed for {file}: {ocr.errors}")
                    raw = ocr
                    ocr_ms = ocr.timings_ms["total"]
                else:
                    raw = fixture["text"]
                parsed = parse_receipt(raw)
                # Use the Phase 6 review contract with no truth-based edits.
                fields = {
                    key: str(value.value) if value.value is not None else ""
                    for key, value in parsed.fields.items()
                }
                rows = [
                    {
                        "original": i,
                        **{
                            key: str(getattr(item, key).value)
                            if getattr(item, key).value is not None
                            else ""
                            for key in (
                                "description",
                                "quantity",
                                "unit_price",
                                "line_total",
                            )
                        },
                    }
                    for i, item in enumerate(parsed.items)
                ]
                reviewed = review_receipt(parsed, fields, rows, confirmed=True)
                result = categorize_receipt(reviewed, classifier)
                total = (perf_counter_ns() - start) / 1e6
                # Fixture amounts uniquely identify printed rows even if OCR skips
                # one. For duplicate detected amounts, keep the first in reading order.
                by_amount = {}
                for item, assigned in zip(reviewed.items, result.items, strict=True):
                    by_amount.setdefault(item.line_total.value, assigned)
                used = set()
                for index, item in enumerate(fixture["items"]):
                    amount = 100 + index * 10
                    match = by_amount.get(amount)
                    if match:
                        used.add(amount)
                    predicted = match.category if match else "missing"
                    predictions.append(predicted)
                    outcomes.append(
                        {
                            "fixture": file,
                            **item,
                            "observed": match.description if match else None,
                            "predicted": predicted,
                            "status": match.status if match else "missing",
                        }
                    )
                timings.append(
                    {
                        "fixture": file,
                        "ocr_ms": ocr_ms,
                        "parsing_ms": parsed.timings_ms["total"],
                        "end_to_end_ms": total,
                        "categorization_ms": result.timings_ms,
                        "unmatched_extracted_rows": len(result.items) - len(used),
                    }
                )
                if source == "ocr" and mode == "merchant" and file == "grocer.png":
                    (docs / "phase7-example.json").write_text(
                        categorized_json(reviewed, result) + "\n", encoding="utf-8"
                    )
            measurements[f"{source}/{mode}"] = {
                **metrics(expected, predictions),
                "outcomes": outcomes,
                "timings": timings,
                "ambiguous_rate": sum(row["status"] == "ambiguous" for row in outcomes)
                / len(expected),
                "manual_corrections": sum(
                    row["status"] == "manual_override" for row in outcomes
                ),
            }
    (docs / "phase7-results.json").write_text(
        json.dumps(measurements, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# Phase 7 synthetic evaluation",
        "",
        "Three generated receipts contain 34 independently labeled items. The benchmark compares the same examples in every mode and retains deliberate ambiguity and OCR-like spelling errors. The fixtures are development evidence. No rules were tuned from measured failures.",
        "",
        "The OCR arm uses original upright RGB, local English Tesseract and the Phase 6 parser and review model without manual edits. Printed line totals uniquely align rows within each receipt. Missing rows count as wrong predictions. Extra or duplicate rows are recorded separately in the raw results. Manual corrections were zero in these experiments.",
        "",
        "| Input / rules | Accuracy | Macro F1 | Weighted F1 | Other | Ambiguous | Missing | Mean category ms per receipt |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for key, result in measurements.items():
        timing = sum(
            row["categorization_ms"]["total"] for row in result["timings"]
        ) / len(result["timings"])
        lines.append(
            f"| {key} | {result['accuracy']:.2%} | {result['macro_f1']:.3f} | {result['weighted_f1']:.3f} | {result['other_rate']:.2%} | {result['ambiguous_rate']:.2%} | {result['missing_rate']:.2%} | {timing:.2f} |"
        )
    full = measurements["ocr/merchant"]
    lines += [
        "",
        "## OCR with default merchant policy",
        "",
        "| Category | Support | Precision | Recall | F1 |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for category, row in full["detail"].items():
        lines.append(
            f"| {labels()[category]} | {row['support']} | {row['precision']:.2%} | {row['recall']:.2%} | {row['f1']:.3f} |"
        )
    lines += [
        "",
        "Macro F1 averages supported categories equally. Weighted F1 weights them by the number of printed items. Undefined precision or recall is recorded as zero.",
        "",
        "| Receipt | OCR ms | Parse ms | Category ms | Acquisition through category ms |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for row in full["timings"]:
        lines.append(
            f"| {row['fixture']} | {row['ocr_ms']:.2f} | {row['parsing_ms']:.2f} | {row['categorization_ms']['total']:.2f} | {row['end_to_end_ms']:.2f} |"
        )
    lines += ["", "## Errors", ""]
    for key, result in measurements.items():
        for row in result["outcomes"]:
            if row["category"] != row["predicted"]:
                lines.append(
                    f"- {key}, {row['fixture']}, {row['description']!r}. Expected {row['category']}, got {row['predicted']} from {row['observed']!r}."
                )
    lines += [
        "",
        "Detailed prediction rows and per-stage timings are in [raw results](phase7-results.json). See the [count confusion matrix](phase7-confusion.md) and [actual categorized receipt](phase7-example.json).",
        "",
    ]
    (docs / "phase7-evaluation.md").write_text("\n".join(lines), encoding="utf-8")
    columns = [*labels(), "missing"]
    matrix = [
        "# OCR and merchant rules confusion matrix",
        "",
        "Rows are true labels. Columns are predicted labels. Cells count items. IDs correspond to the evaluation table and category taxonomy.",
        "",
        "| True → predicted | " + " | ".join(columns) + " |",
        "| --- | " + " | ".join("---:" for _ in columns) + " |",
    ]
    for key, row in full["matrix"].items():
        matrix.append(
            "| " + key + " | " + " | ".join(str(row[col]) for col in columns) + " |"
        )
    (docs / "phase7-confusion.md").write_text(
        "\n".join(matrix) + "\n", encoding="utf-8"
    )
    print("\n".join(lines[:19]))


if __name__ == "__main__":
    run()
