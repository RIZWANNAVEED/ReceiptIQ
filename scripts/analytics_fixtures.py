"""Fictional saved receipt fixtures for Phase 11 tests and local benchmarks."""

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256

from receiptiq.categorization import CategoryMatch
from receiptiq.category_rules import labels
from receiptiq.receipt_data import Check, ReceiptData, ReceiptField, ReceiptItem
from receiptiq.storage import FIELDS


def field(value, status="manual"):
    return (
        ReceiptField(value, status, "Synthetic reviewed value")
        if value is not None
        else ReceiptField()
    )


def amount(value, status="manual"):
    return field(Decimal(value), status) if value is not None else ReceiptField()


def line(
    description, category, value, *, status="manual", manual=False, decision="matched"
):
    row = ReceiptItem(
        field(description), field(Decimal("1")), amount(value), amount(value, status)
    )
    classification = CategoryMatch(
        description,
        category,
        decision,
        "Synthetic category assignment",
        manual=manual,
        automatic_category="clothing" if manual else None,
    )
    return row, classification


def receipt(
    index,
    merchant,
    day,
    currency,
    payment,
    grand,
    lines,
    *,
    tax=None,
    discount=None,
    service=None,
    checks=(),
):
    items = tuple(it for it, _ in lines)
    fields = dict.fromkeys(FIELDS, ReceiptField())
    fields.update(
        merchant=field(merchant),
        transaction_date=field(date.fromisoformat(day) if day else None),
        receipt_number=field(f"SYN-A-{index:05}"),
        currency=field(currency),
        payment_method=field(payment),
        grand_total=amount(grand),
        tax=amount(tax, "inferred" if index == 6 else "manual"),
        discount=amount(discount),
        service_charge=amount(service),
    )
    reviewed = ReceiptData(
        fields,
        items,
        "PRIVATE OCR MARKER IN SYNTHETIC RECORD",
        (),
        (),
        checks=checks,
        confirmed=True,
    )
    digest = sha256(f"phase11-synthetic-{index}".encode()).hexdigest()
    return reviewed, tuple(m for _, m in lines), digest, "Fictional financial fixture"


def controlled_receipts():
    """Nine receipts with manually calculated expected amounts."""
    return [
        receipt(
            1,
            "Scenic Grocer",
            "2026-10-04",
            "PKR",
            "Cash",
            "150.125",
            (
                line("Rice", "groceries", "100.005"),
                line("Kitchen cloth", "household", "40.120"),
            ),
            tax="10.000",
        ),
        receipt(
            2,
            "Alloy Supply",
            "2026-10-06",
            "PKR",
            "Bank Transfer",
            "310.00",
            (
                line("Resale footwear carton", "inventory", "300.00", manual=True),
                line("Stock labels app", "software_subscriptions", "10.00"),
            ),
        ),
        receipt(
            3,
            "Scenic  Grocer",
            "2026-10-13",
            "PKR",
            "Cash",
            "-25.125",
            (
                line("Rice refund", "groceries", "-20.125"),
                line("Bag refund", "other", "-5.000"),
            ),
        ),
        receipt(
            4,
            "Alloy Supply",
            "2026-11-01",
            "PKR",
            None,
            None,
            (line("Display stock", "inventory", "20.1234"),),
        ),
        receipt(
            5,
            None,
            None,
            "PKR",
            None,
            "80.00",
            (
                line("Coffee", "food_dining", "60.00", status="inferred"),
                line("Unidentified purchase", "other", "15.00", decision="ambiguous"),
                line("Wipes", "healthcare", None),
                line("Bandage", "healthcare", "4.00"),
            ),
            checks=(
                Check(
                    "Item 4: quantity × unit price",
                    "inconsistent",
                    "Synthetic mismatch",
                ),
            ),
        ),
        receipt(
            6,
            "Nimble Rail",
            "2026-11-02",
            "PKR",
            "Card",
            "90.000",
            (
                line("Fare", "transportation", "75.125"),
                line("Workshop", "education", "10.00"),
            ),
            tax="2.675",
            discount="1.00",
            service="5.00",
        ),
        receipt(
            7,
            "Alloy Supply",
            "2026-10-06",
            "USD",
            "Credit Card",
            "117.7250",
            (line("Export carton", "inventory", "117.7250"),),
        ),
        receipt(
            8,
            "Scenic Grocer",
            "2026-11-05",
            "USD",
            "JazzCash",
            None,
            (line("Beans", "groceries", None),),
        ),
        receipt(9, "QuickPrint Books", "2026-11-08", "PKR", "Debit Card", "0.00", ()),
    ]


def benchmark_receipts(count):
    """Vary date, category, merchant, currency and documented amount coverage deterministically."""
    names = tuple(labels())
    for index in range(count):
        start = date(2025, 1, 1)
        day = (start + timedelta(days=index % 490)).isoformat() if index % 77 else None
        currency = "USD" if index % 5 == 1 else "EUR" if index % 5 == 3 else "PKR"
        value = Decimal(index % 146) + Decimal("20.127")
        if index % 13 == 0:
            value = -value
        category = names[index % len(names)]
        lines = (
            line("Synthetic line A", category, str(value), manual=index % 17 == 0),
            line("Synthetic line B", "groceries", "5.23" if index % 33 else None),
        )
        yield receipt(
            index + 100,
            f"Synthetic merchant {index % 37 + 1:02}",
            day,
            currency,
            ("Cash", "Bank Transfer", "Debit Card", None)[index % 4],
            str(value + Decimal("5.23")) if index % 29 else None,
            lines,
        )


def corrected_grand(record, value):
    return replace(record, fields={**record.fields, "grand_total": amount(value)})
