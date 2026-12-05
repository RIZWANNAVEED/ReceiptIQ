"""Receipt values, source evidence, JSON export and Decimal reconciliation."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date, time
from decimal import Decimal
from typing import Literal

type Value = str | date | time | Decimal
type Status = Literal["extracted", "inferred", "missing", "manual"]

FIELD_NAMES = (
    "merchant",
    "transaction_date",
    "transaction_time",
    "receipt_number",
    "currency",
    "subtotal",
    "tax",
    "discount",
    "service_charge",
    "grand_total",
    "payment_method",
)
ITEM_FIELDS = ("description", "quantity", "unit_price", "line_total")
MONEY_FIELDS = (
    "subtotal",
    "tax",
    "discount",
    "service_charge",
    "grand_total",
    "unit_price",
    "line_total",
)


@dataclass(frozen=True)
class Evidence:
    raw_text: str
    source_lines: tuple[int, ...]
    word_ids: tuple[tuple[int, ...], ...] = ()
    word_boxes: tuple[tuple[int, int, int, int], ...] = ()
    ocr_mean_confidence: float | None = None


@dataclass(frozen=True)
class ReceiptField:
    value: Value | None = None
    status: Status = "missing"
    rule: str = ""
    evidence: Evidence | None = None
    warnings: tuple[str, ...] = ()
    previous: ReceiptField | None = None


@dataclass(frozen=True)
class ReceiptItem:
    description: ReceiptField
    quantity: ReceiptField = ReceiptField()
    unit_price: ReceiptField = ReceiptField()
    line_total: ReceiptField = ReceiptField()


@dataclass(frozen=True)
class Check:
    name: str
    status: Literal["exact", "within_tolerance", "inconsistent", "missing"]
    detail: str
    difference: Decimal | None = None


@dataclass(frozen=True)
class ReceiptData:
    fields: dict[str, ReceiptField]
    items: tuple[ReceiptItem, ...]
    raw_ocr_text: str
    normalized_lines: tuple[str, ...]
    unrecognized_lines: tuple[str, ...]
    checks: tuple[Check, ...] = ()
    timings_ms: dict[str, float] = field(default_factory=dict)
    source: str = "Text"
    tolerance: Decimal = Decimal("0.01")
    confirmed: bool = False
    removed_items: tuple[ReceiptItem, ...] = ()

    def to_json(self) -> str:
        """Serialise decimals as exact strings, and dates and times as ISO strings."""

        def encode(value):
            if isinstance(value, Decimal):
                return format(value, "f")
            if isinstance(value, (date, time)):
                return value.isoformat()
            raise TypeError(f"Unsupported value: {type(value)}")

        return json.dumps(
            asdict(self), default=encode, ensure_ascii=False, indent=2, allow_nan=False
        )


def reconcile(data: ReceiptData) -> tuple[Check, ...]:
    """Compare printed amounts, keeping signed discount conventions explicit."""

    def check(name, expected, observed):
        if expected is None or observed is None:
            return Check(name, "missing", "Required values are unavailable.")
        difference = observed - expected
        if not difference:
            return Check(name, "exact", "Amounts match exactly.", difference)
        if abs(difference) <= data.tolerance:
            return Check(
                name,
                "within_tolerance",
                "Difference is within rounding tolerance.",
                difference,
            )
        return Check(
            name,
            "inconsistent",
            f"Expected {expected}, observed {observed}.",
            difference,
        )

    fields = data.fields
    subtotal, tax, service, discount, total = (
        fields[name].value
        for name in ("subtotal", "tax", "service_charge", "discount", "grand_total")
    )
    expected = None
    if subtotal is not None:
        expected = subtotal + (tax or 0) + (service or 0) - abs(discount or 0)
    summary = check("Subtotal + adjustments vs total", expected, total)
    absent = [
        name
        for name in ("tax", "service_charge", "discount")
        if fields[name].value is None
    ]
    if absent and expected is not None:
        summary = Check(
            summary.name,
            summary.status,
            summary.detail
            + " Comparison uses available adjustments only. Missing: "
            + ", ".join(absent)
            + ".",
            summary.difference,
        )
    totals = [item.line_total.value for item in data.items]
    checks = [
        summary,
        check(
            "Sum of items vs subtotal",
            sum(totals, Decimal(0)) if totals and None not in totals else None,
            subtotal,
        ),
    ]
    if subtotal is None and all(value is None for value in (tax, service, discount)):
        checks.append(
            check(
                "Sum of items vs total (no observed adjustments)",
                sum(totals, Decimal(0)) if totals and None not in totals else None,
                total,
            )
        )
    for index, item in enumerate(data.items, 1):
        quantity, price, amount = (
            item.quantity.value,
            item.unit_price.value,
            item.line_total.value,
        )
        checks.append(
            check(
                f"Item {index}: quantity × unit price",
                quantity * price
                if quantity is not None and price is not None
                else None,
                amount,
            )
        )
    return tuple(checks)
