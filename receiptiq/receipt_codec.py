"""Rehydrate saved receipt evidence and never infer historical categories on read."""

from datetime import date, time
from decimal import Decimal

from receiptiq.categorization import Candidate, CategoryMatch
from receiptiq.receipt_data import (
    MONEY_FIELDS,
    Evidence,
    ReceiptData,
    ReceiptField,
    ReceiptItem,
    reconcile,
)


def decode_field(name, payload):
    data = dict(payload)
    value = data["value"]
    if value is not None:
        if name in MONEY_FIELDS or name == "quantity":
            value = Decimal(value)
        elif name == "transaction_date":
            value = date.fromisoformat(value)
        elif name == "transaction_time":
            value = time.fromisoformat(value)
    data["value"] = value
    data["warnings"] = tuple(data["warnings"])
    if evidence := data["evidence"]:
        data["evidence"] = Evidence(
            evidence["raw_text"],
            tuple(evidence["source_lines"]),
            tuple(map(tuple, evidence["word_ids"])),
            tuple(map(tuple, evidence["word_boxes"])),
            evidence["ocr_mean_confidence"],
        )
    if previous := data["previous"]:
        data["previous"] = decode_field(name, previous)
    return ReceiptField(**data)


def decode_item(item):
    return ReceiptItem(
        **{
            name: decode_field(name, data)
            for name, data in item.items()
            if name != "categorization"
        }
    )


def decode_receipt(payload, items):
    data = ReceiptData(
        fields={
            name: decode_field(name, field) for name, field in payload["fields"].items()
        },
        items=tuple(decode_item(item) for item in items),
        raw_ocr_text=payload["raw_ocr_text"],
        normalized_lines=tuple(payload["normalized_lines"]),
        unrecognized_lines=tuple(payload["unrecognized_lines"]),
        timings_ms=payload["timings_ms"],
        source=payload["source"],
        tolerance=Decimal(payload["tolerance"]),
        confirmed=payload["confirmed"],
        removed_items=tuple(decode_item(item) for item in payload["removed_items"]),
    )
    from dataclasses import replace

    return replace(data, checks=reconcile(data))


def decode_match(payload):
    def candidate(row):
        return Candidate(**{**row, "strength": tuple(row["strength"])})

    return CategoryMatch(
        **{
            **payload,
            "matched": candidate(payload["matched"]) if payload["matched"] else None,
            "alternatives": tuple(candidate(row) for row in payload["alternatives"]),
        }
    )
