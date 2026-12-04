"""Exercise extracted evidence, ambiguity, arithmetic and human edits."""

import json
from datetime import date, time
from decimal import Decimal

import pytest

from receiptiq.acquisition import acquire_file
from receiptiq.ocr import OCRSetupError, resolve_tesseract
from receiptiq.receipt_data import FIELD_NAMES
from receiptiq.receipt_parser import (
    ParseConfig,
    normalize,
    parse_date,
    parse_money,
    parse_receipt,
)
from receiptiq.receipt_review import review_receipt
from receiptiq.recognition import OCRConfig, OCRResult, OCRWord, recognize
from scripts.evaluate_extraction import SAMPLE, generate_structured_truth, measure


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("250", "250.00"),
        ("1,250.50", "1250.50"),
        ("Rs. 1,250", "1250.00"),
        ("PKR 1250", "1250.00"),
        ("-50.00", "-50.00"),
        ("(50.00)", "-50.00"),
        ("₨ 1, 250 . 50", "1250.50"),
    ],
)
def test_money(raw, expected):
    assert parse_money(raw) == Decimal(expected)


@pytest.mark.parametrize(
    "raw", ["1,25", "1.2.3", "20%", "O50", "1e3", "14:30", "12.5", "123 456", "--50"]
)
def test_invalid_money(raw):
    with pytest.raises(ValueError):
        parse_money(raw)


@pytest.mark.parametrize(
    "raw",
    [
        "17/11/2026",
        "11/17/2026",
        "2026-11-17",
        "17-11-2026",
        "17 Nov 2026",
        "November 17, 2026",
        "17/11/26",
    ],
)
def test_dates(raw):
    assert parse_date(raw, ParseConfig())[0] == date(2026, 11, 17)


def test_ambiguous_and_invalid_dates():
    data = parse_receipt("Corner Shop\nDate: 04/05/2026\nTime: 2:35 pm")
    assert data.fields["transaction_date"].value == date(2026, 5, 4)
    assert data.fields["transaction_date"].warnings
    assert data.fields["transaction_time"].value == time(14, 35)
    assert parse_date("04/05/2026", ParseConfig(date_order="MDY"))[0] == date(
        2026, 4, 5
    )
    bad = parse_receipt("Date: 31/02/2026\nTime: 28:62")
    assert (
        bad.fields["transaction_date"].value is None
        and bad.fields["transaction_date"].warnings
    )
    assert (
        bad.fields["transaction_time"].value is None
        and bad.fields["transaction_time"].warnings
    )


@pytest.mark.parametrize(
    "label",
    [
        "Receipt No.",
        "Receipt #",
        "Invoice No.",
        "Invoice #",
        "Bill No.",
        "Transaction ID",
        "Order No.",
    ],
)
def test_receipt_identifiers(label):
    result = parse_receipt(f"TAX INVOICE\nFern Shop\n{label} A-015\nPhone: 03001234567")
    assert result.fields["receipt_number"].value == "A-015"
    assert result.fields["merchant"].value == "Fern Shop"
    assert not result.items


@pytest.mark.parametrize(
    "value",
    ["Cash", "Credit Card", "Debit Card", "Bank Transfer", "Mobile Wallet", "JazzCash"],
)
def test_payment(value):
    assert parse_receipt(f"Paid By: {value}").fields["payment_method"].value == value


def test_normalization_and_currency():
    assert normalize(" \tMILK × 2  −  ₨  ") == "MILK x 2 - ₨"
    assert parse_receipt("ITEM PKR").fields["currency"].status == "extracted"
    assert parse_receipt("TOTAL 250").fields["currency"].status == "inferred"
    assert parse_receipt("TOTAL $250").fields["currency"].status == "missing"
    assert (
        parse_receipt("TOTAL 250", ParseConfig(default_currency=None))
        .fields["currency"]
        .value
        is None
    )
    assert parse_receipt("PKR\nUSD\nTOTAL 250").fields["currency"].warnings


def test_summary_items_and_reconciliation():
    raw = "Fern Shop\nMilk 250.00\nBread 2 x 180.00 360.00\nNotebook 3 @ 120.00 360.00\nSubtotal 970.00\nGST 5% 48.50\nDiscount (10.00)\nService Charge 5.00\nGrand Total\n1,013.51"
    data = parse_receipt(raw)
    assert data.raw_ocr_text == raw
    assert [i.description.value for i in data.items] == ["Milk", "Bread", "Notebook"]
    assert (
        data.items[0].unit_price.value is None and data.items[0].quantity.value is None
    )
    assert data.items[1].quantity.value == 2 and data.items[1].unit_price.value == 180
    assert data.fields["tax"].value == Decimal("48.50")
    assert data.fields["discount"].value == -10
    assert data.fields["grand_total"].evidence.source_lines == (9, 10)
    assert [c.status for c in data.checks] == [
        "within_tolerance",
        "exact",
        "missing",
        "exact",
        "exact",
    ]


def test_ambiguity_invalid_amounts_and_summary_context():
    data = parse_receipt(
        "Milk 100.00\nSubtotal 100.00\nTax 10%\nGrand Total 100.00\nTotal 500.00\nCash 1000"
    )
    assert len(data.items) == 1
    assert data.fields["tax"].value is None and data.fields["tax"].warnings
    assert (
        data.fields["grand_total"].value == 100 and data.fields["grand_total"].warnings
    )
    assert data.fields["payment_method"].value == "Cash"
    assert parse_receipt("TOTAL 1, 25").fields["grand_total"].value is None
    assert not parse_receipt("Milk 1, 25").items


def test_geometry_alignment_and_provenance():
    tokens = [
        ("Notebook", 10, 65),
        ("3", 120, 70),
        ("120.00", 160, 90),
        ("360.00", 225, 98),
    ]
    words = tuple(
        OCRWord(token, confidence, x, 50, 28, 10, 1, j + 1, 1, 1, 1)
        for j, (token, x, confidence) in enumerate(tokens)
    )
    result = OCRResult(
        "Corrected RGB",
        OCRConfig(),
        (300, 150),
        "RGB",
        True,
        text="Notebook\n3\n120.00\n360.00",
        words=words,
    )
    data = parse_receipt(result)
    item = data.items[0]
    assert (
        item.description.value == "Notebook"
        and item.quantity.value == 3
        and item.unit_price.value == 120
    )
    assert (
        item.line_total.value == 360 and len(item.line_total.evidence.word_boxes) == 4
    )
    assert item.quantity.evidence.word_ids == ((1, 2, 1, 1, 1),)
    assert data.raw_ocr_text == result.text


def test_review_provenance_removal_new_item_and_json():
    data = parse_receipt("Fern Shop\nMilk 250.00\nBread 100.00\nTOTAL 350.00")
    fields = {name: str(data.fields[name].value or "") for name in FIELD_NAMES}
    fields["grand_total"] = "320.00"
    reviewed = review_receipt(
        data,
        fields,
        [
            {"original": "0", "description": "Milk", "line_total": "200.00"},
            {"original": "1", "remove": True},
            {"description": "Pens", "line_total": "130"},
        ],
        confirmed=True,
    )
    assert reviewed.confirmed and reviewed.fields["grand_total"].status == "manual"
    assert reviewed.fields["grand_total"].previous.value == 350
    assert reviewed.removed_items[0].description.value == "Bread"
    assert reviewed.items[0].line_total.previous.value == 250
    payload = json.loads(reviewed.to_json())
    assert payload["fields"]["grand_total"]["value"] == "320.00"
    assert any(c.status == "inconsistent" for c in reviewed.checks)
    assert data.fields["grand_total"].value == 350
    with pytest.raises(ValueError, match="positive"):
        review_receipt(data, fields, [{"description": "Milk", "quantity": "0"}])


def test_fixture_reproducibility_and_clean_extraction(tmp_path):
    truth = generate_structured_truth(tmp_path)
    first = (tmp_path / SAMPLE).read_bytes()
    assert generate_structured_truth(tmp_path) == truth
    assert (tmp_path / SAMPLE).read_bytes() == first
    for reference in truth.values():
        parsed = parse_receipt(reference["text"])
        assert all(
            row["outcome"] in ("match", "absent") for row in measure(parsed, reference)
        )


def test_real_ocr_to_parser(tmp_path):
    try:
        resolve_tesseract()
    except OCRSetupError:
        pytest.skip("Tesseract unavailable")
    truth = generate_structured_truth(tmp_path)
    image = acquire_file(tmp_path / SAMPLE)
    result = recognize(image.rgb)
    data = parse_receipt(result)
    assert result.success and data.fields["grand_total"].value == Decimal("635.50")
    assert data.fields["merchant"].value == truth[SAMPLE]["fields"]["merchant"]
    assert data.items[0].line_total.evidence.word_ids
