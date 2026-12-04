"""Generate structured synthetic references and measure clean and OCR extraction."""

import json
from statistics import median
from time import perf_counter_ns

from PIL import Image, ImageDraw, ImageFont

from receiptiq.acquisition import acquire_file
from receiptiq.ocr import OCRSetupError, resolve_tesseract
from receiptiq.receipt_data import FIELD_NAMES, ITEM_FIELDS
from receiptiq.receipt_parser import parse_receipt
from receiptiq.recognition import recognize
from scripts.generate_samples import RECEIPTS, SAMPLE_DIR, reference_text

ROOT = SAMPLE_DIR.parents[1]
SAMPLE = "phase6-detailed.png"
MONEY = "{:.2f}".format


def generate_structured_truth(directory=SAMPLE_DIR):
    fixtures = {}
    for index, receipt in enumerate(RECEIPTS, 1):
        items = []
        for description, price in receipt.items:
            base, marker, count = description.rpartition(" x ")
            items.append(
                {
                    "description": base if marker else description,
                    "quantity": count if marker else None,
                    "unit_price": None,
                    "line_total": MONEY(price),
                }
            )
        fields = dict.fromkeys(FIELD_NAMES)
        fields.update(
            merchant=receipt.merchant,
            transaction_date=receipt.date,
            currency="PKR",
            grand_total=MONEY(sum(amount for _, amount in receipt.items)),
        )
        fixtures[receipt.filename] = {
            "fields": fields,
            "items": items,
            "text": reference_text(receipt, index),
        }
    fields = dict(
        merchant="Crescent Paper Shop",
        transaction_date="2026-11-17",
        transaction_time="14:35:22",
        receipt_number="CP-328",
        currency="PKR",
        subtotal="610.00",
        tax="30.50",
        discount="10.00",
        service_charge="5.00",
        grand_total="635.50",
        payment_method="Debit Card",
    )
    items = [
        {
            "description": "Notebook",
            "quantity": "3",
            "unit_price": "120.00",
            "line_total": "360.00",
        },
        {
            "description": "Drawing pad",
            "quantity": "2",
            "unit_price": "125.00",
            "line_total": "250.00",
        },
    ]
    text = "\n".join(
        [
            fields["merchant"],
            "SYNTHETIC RECEIPT",
            "Date: 17/11/2026",
            f"Time: {fields['transaction_time']}",
            f"Receipt No: {fields['receipt_number']}",
            "ITEM PKR",
            *(
                f"{item['description']} {item['quantity']} x {item['unit_price']} {item['line_total']}"
                for item in items
            ),
            f"Subtotal {fields['subtotal']}",
            f"Sales Tax 5% {fields['tax']}",
            f"Discount {fields['discount']}",
            f"Service Charge {fields['service_charge']}",
            f"Grand Total {fields['grand_total']}",
            f"Paid By: {fields['payment_method']}",
        ]
    )
    fixtures[SAMPLE] = {"fields": fields, "items": items, "text": text}
    directory.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (800, 750), "white")
    draw = ImageDraw.Draw(image)
    for index, line in enumerate(text.splitlines()):
        draw.text(
            (32, 24 + index * 49),
            line,
            fill="black",
            font=ImageFont.load_default(size=30),
        )
    image.save(directory / SAMPLE)
    (directory / "structured-ground-truth.json").write_text(
        json.dumps(fixtures, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return fixtures


def measure(data, reference):
    payload = json.loads(data.to_json())
    pairs = [
        (name, value, payload["fields"][name])
        for name, value in reference["fields"].items()
    ]
    # Compare item rows in printed order. Extra rows are counted separately.
    for index, item in enumerate(reference["items"]):
        got = payload["items"][index] if index < len(payload["items"]) else {}
        pairs.extend(
            (name, item[name], got.get(name, {"value": None, "status": "missing"}))
            for name in ITEM_FIELDS
        )
    rows = []
    for name, expected, got in pairs:
        actual = got["value"]
        outcome = (
            ("absent" if actual is None else "false_positive")
            if expected is None
            else (
                "match"
                if actual == expected and got["status"] == "extracted"
                else "miss"
            )
        )
        rows.append(
            {
                "field": name,
                "expected": expected,
                "actual": actual,
                "status": got["status"],
                "outcome": outcome,
            }
        )
    return rows


def main():
    try:
        resolve_tesseract()
    except OCRSetupError as exc:
        raise SystemExit(str(exc)) from exc
    fixtures = generate_structured_truth()
    records = []
    for filename, reference in fixtures.items():
        clean = parse_receipt(reference["text"])
        start = perf_counter_ns()
        image = acquire_file(SAMPLE_DIR / filename)
        acquired = perf_counter_ns()
        ocr = recognize(image.rgb, source="Original RGB")
        recognized = perf_counter_ns()
        parsed = parse_receipt(ocr)
        end = perf_counter_ns()
        if filename == SAMPLE:
            (ROOT / "docs/phase6-example.json").write_text(
                parsed.to_json() + "\n", encoding="utf-8"
            )
        records.append(
            {
                "fixture": filename,
                "ocr_success": ocr.success,
                "ocr_errors": ocr.errors,
                "acquisition_ms": (acquired - start) / 1e6,
                "ocr_ms": (recognized - acquired) / 1e6,
                "end_to_end_ms": (end - start) / 1e6,
                "parse_ms": parsed.timings_ms,
                "clean_parse_ms": clean.timings_ms,
                "ocr_text": ocr.text,
                "clean": measure(clean, reference),
                "ocr": measure(parsed, reference),
                "item_count": {
                    "expected": len(reference["items"]),
                    "clean": len(clean.items),
                    "ocr": len(parsed.items),
                },
            }
        )
    (ROOT / "docs/phase6-results.json").write_text(
        json.dumps(records, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# Phase 6 synthetic field evaluation",
        "",
        "Six deterministic local development receipts, including one detailed receipt. Clean text comes from the renderer. End-to-end tests use original normalized RGB, local English LSTM OCR and PSM 4. Each image is processed once.",
        "",
        "Exact match means the observed field equals the reference as serialized. Inferred defaults do not count. Item fields are compared in printed row order. Extra item counts are shown separately. Blank reference fields are reported independently.",
        "",
        "| Field | Clean exact / present | OCR exact / present | Clean absent / absent expected | OCR absent / absent expected |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for field in (*FIELD_NAMES, *ITEM_FIELDS):
        stats = []
        for mode in ("clean", "ocr"):
            values = [
                v for record in records for v in record[mode] if v["field"] == field
            ]
            stats.append(
                (
                    f"{sum(v['outcome'] == 'match' for v in values)}/{sum(v['expected'] is not None for v in values)}",
                    f"{sum(v['outcome'] == 'absent' for v in values)}/{sum(v['expected'] is None for v in values)}",
                )
            )
        lines.append(
            f"| {field} | {stats[0][0]} | {stats[1][0]} | {stats[0][1]} | {stats[1][1]} |"
        )
    lines.extend(
        [
            "",
            "| Fixture | Item rows expected / clean / OCR | Acquire ms | OCR ms | Parse ms | End-to-end ms |",
            "| --- | --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for record in records:
        counts = record["item_count"]
        lines.append(
            f"| {record['fixture']} | {counts['expected']} / {counts['clean']} / {counts['ocr']} | {record['acquisition_ms']:.2f} | {record['ocr_ms']:.2f} | {record['parse_ms']['total']:.2f} | {record['end_to_end_ms']:.2f} |"
        )
    lines.extend(
        [
            "",
            "| Parser stage | Clean median ms | OCR-input median ms |",
            "| --- | ---: | ---: |",
        ]
    )
    for stage in records[0]["parse_ms"]:
        lines.append(
            f"| {stage} | {median(r['clean_parse_ms'][stage] for r in records):.3f} | {median(r['parse_ms'][stage] for r in records):.3f} |"
        )
    lines.extend(["", "## Observed extraction errors", ""])
    for record in records:
        for mode in ("clean", "ocr"):
            for row in record[mode]:
                if row["outcome"] in ("miss", "false_positive"):
                    lines.append(
                        f"- {record['fixture']} / {mode} / {row['field']} expected {row['expected']!r}, got {row['actual']!r} ({row['status']})."
                    )
    lines.extend(
        [
            "",
            "The structured [JSON example](phase6-example.json) is the actual automatic result for the detailed receipt. The [raw measurements](phase6-results.json) retain field outcomes, OCR text and stage timings. These observations cover rendered synthetic layouts. Phone camera, thermal fading and real-world accuracy require separate evaluation.",
            "",
        ]
    )
    (ROOT / "docs/phase6-evaluation.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:38]))


if __name__ == "__main__":
    main()
