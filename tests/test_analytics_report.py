"""Read back real local reports and check exact money and untrusted text handling."""

import csv
import io
import json
from datetime import datetime, timezone
from decimal import Decimal
from zipfile import ZipFile

import pytest
from openpyxl import load_workbook

from receiptiq.analytics import AnalyticsFilters, analyze
from receiptiq.analytics_report import (
    ReportError,
    csv_report,
    json_report,
    printable_report,
    xlsx_report,
)
from receiptiq.storage import Repository
from scripts.analytics_fixtures import controlled_receipts, line, receipt

STAMP = datetime(2026, 12, 4, 12, tzinfo=timezone.utc)


@pytest.fixture
def report(tmp_path):
    repo = Repository(tmp_path / "test.db")
    repo.save_batch(controlled_receipts())
    return analyze(repo.path, details=True)


def test_csv_summary_details_and_exact_cells(report):
    decoded = csv_report(report, "Receipts").decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(decoded)))
    assert len(rows) == 7
    assert rows[0]["Grand total"] == "150.125"
    assert rows[2]["Grand total"] == "-25.125"
    assert rows[3]["Grand total"] == "" and rows[4]["Transaction date"] == ""
    categories = list(
        csv.DictReader(
            io.StringIO(csv_report(report, "Categories").decode("utf-8-sig"))
        )
    )
    inv = next(row for row in categories if row["Category"] == "Inventory")
    assert inv["Known amount"] == "320.1234" and inv["Currency"] == "PKR"
    assert inv["Share (%)"] == ""


@pytest.mark.parametrize(
    "kind",
    (
        "Merchants",
        "Spending Trends",
        "Payment Methods",
        "Inventory Expenses",
        "Data Quality",
        "Reconciliation",
        "Period Comparison",
    ),
)
def test_csv_report_has_headers(report, kind):
    output = csv_report(report, kind).decode("utf-8-sig")
    assert len(next(csv.reader(io.StringIO(output)))) >= 3


def test_excel_workbook_style_and_exact_values(report):
    payload = xlsx_report(report, include_details=True, generated=STAMP)
    book = load_workbook(io.BytesIO(payload))
    assert {
        "Overview",
        "Receipts",
        "Line Items",
        "Categories",
        "Merchants",
        "Spending Trends",
        "Payment Methods",
        "Inventory Expenses",
        "Data Quality",
    } <= set(book.sheetnames)
    page = book["Receipts"]
    assert page.freeze_panes == "B4" and page.auto_filter.ref == "A3:M10"
    assert page.column_dimensions["G"].width > 12 and page["G3"].font.bold
    assert page["G4"].value == "150.125" and page["G4"].data_type == "s"
    assert page["G6"].value == "-25.125"
    assert page["G7"].value is None
    assert "Receipts" not in load_workbook(io.BytesIO(xlsx_report(report))).sheetnames
    with ZipFile(io.BytesIO(payload)) as workbook:
        assert not any("vbaProject" in name for name in workbook.namelist())


def test_json_matches_snapshot_and_contains_no_ocr_evidence(report):
    payload = json_report(report, generated=STAMP)
    data = json.loads(payload)
    assert data["metadata"]["Currency"] == "PKR"
    assert data["metadata"]["Generated (Asia/Karachi)"].endswith("+05:00")
    assert data["metadata"]["Reporting period"] == "All time"
    assert "Receipts" not in data["worksheets"]
    overview = {row["Measure"]: row["Value"] for row in data["worksheets"]["Overview"]}
    assert Decimal(
        overview["Total recorded spending for matching receipts"]
    ) == Decimal("605")
    assert overview["Saved receipts matching filters"] == 7
    assert b"PRIVATE OCR MARKER" not in json_report(report, include_details=True)


def test_formula_text_and_printable_html_are_safe(tmp_path):
    repo = Repository(tmp_path / "unsafe-text-fixture.db")
    merchant = '=HYPERLINK("https://example.invalid","synthetic") <script>bad</script>'
    description = "  +SUM(1,9)"
    repo.save_batch(
        [
            receipt(
                101,
                merchant,
                "2026-10-06",
                "PKR",
                "Cash",
                "1.000003",
                (line(description, "inventory", "1.000003"),),
            )
        ]
    )
    report = analyze(repo.path, details=True)
    csv_detail = next(
        csv.DictReader(io.StringIO(csv_report(report, "Receipts").decode("utf-8-sig")))
    )
    assert csv_detail["Merchant"] == "'" + merchant
    csv_line = next(
        csv.DictReader(
            io.StringIO(csv_report(report, "Line Items").decode("utf-8-sig"))
        )
    )
    assert csv_line["Description"] == "'" + description
    excel = load_workbook(io.BytesIO(xlsx_report(report, include_details=True)))
    assert (
        excel["Receipts"]["B4"].data_type == "s"
        and excel["Receipts"]["B4"].value == merchant
    )
    assert excel["Line Items"]["E4"].data_type == "s"
    assert excel["Receipts"]["G4"].value == "1.000003"
    html = printable_report(report, generated=STAMP).decode("utf-8")
    assert "@media print" in html and "ReceiptIQ financial report" in html
    assert "&lt;script&gt;bad&lt;/script&gt;" in html and "<script>" not in html
    assert not any(
        token in html
        for token in ("<script src", "<link rel", "<iframe", "PRIVATE OCR MARKER")
    )


def test_item_export_follows_category_and_rejects_over_limit(tmp_path, monkeypatch):
    repo = Repository(tmp_path / "detail.db")
    repo.save_batch(controlled_receipts())
    filters = AnalyticsFilters(category="groceries")
    report = analyze(repo.path, filters, details=True)
    lines = list(
        csv.DictReader(
            io.StringIO(csv_report(report, "Line Items").decode("utf-8-sig"))
        )
    )
    assert [item["Description"] for item in lines] == ["Rice", "Rice refund"]
    monkeypatch.setattr("receiptiq.analytics.EXPORT_RECORD_LIMIT", 1)
    crowded = analyze(repo.path, filters, details=True)
    with pytest.raises(ReportError, match="Narrow"):
        xlsx_report(crowded, include_details=True)
    assert len(json.loads(json_report(crowded))["worksheets"]["Categories"]) == 1
    monkeypatch.setattr("receiptiq.analytics_report.EXPORT_BYTES_LIMIT", 10)
    with pytest.raises(ReportError, match="8 MiB"):
        printable_report(report)
