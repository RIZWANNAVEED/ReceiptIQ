"""Local reports from the same filtered snapshot shown on the Analytics page."""

import csv
import io
import json
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from html import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from receiptiq.analytics import (
    ISSUES,
    LOCAL_ZONE,
    Amounts,
    Analytics,
    Report,
    named_categories,
    share,
)
from receiptiq.analytics_money import exact_add
from receiptiq.category_rules import labels
from receiptiq.storage import EXPORT_BYTES_LIMIT
from receiptiq.storage_export import safe_csv_cell

TITLE = "ReceiptIQ financial report"
DETAILS = ("Receipts", "Line Items")
CSV_KINDS = (
    "Receipts",
    "Line Items",
    "Categories",
    "Merchants",
    "Spending Trends",
    "Payment Methods",
    "Inventory Expenses",
    "Data Quality",
    "Reconciliation",
    "Period Comparison",
    "Overview",
)
INVALID_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
WORKBOOK_CELL_LIMIT = 160_000
NAMES = labels()


@dataclass(frozen=True, slots=True)
class Table:
    headers: tuple[str, ...]
    rows: tuple[tuple, ...]


class ReportError(ValueError):
    """A report could not be generated within the current export limits."""


def table(headers, rows) -> Table:
    return Table(tuple(headers), tuple(tuple(row) for row in rows))


def display_cell(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    return (
        value
        if isinstance(value, (str, int, bool)) or value is None
        else value.isoformat()
    )


def known(amounts: Amounts):
    return amounts.total if amounts.priced else None


def format_percent(value: Decimal | None) -> str:
    return "—" if value is None else f"{value:.2f}%"


def category_table(summary: Analytics) -> Table:
    total = named_categories(summary)
    return table(
        (
            "Category",
            "Currency",
            "Known amount",
            "Items",
            "Known amounts",
            "Missing amounts",
            "Inferred amounts",
            "Conflicting amounts",
            "Unresolved or ambiguous",
            "Share (%)",
        ),
        (
            (
                NAMES[name],
                summary.filters.currency,
                known(row.amounts),
                row.amounts.count,
                row.amounts.priced,
                row.missing,
                row.inferred,
                row.conflicting,
                row.unresolved,
                share(row.amounts, total) if name != "other" else None,
            )
            for name, row in summary.categories.items()
        ),
    )


def merchant_table(summary: Analytics, *, inventory: bool = False) -> Table:
    groups = summary.inventory_merchants if inventory else summary.merchants
    ranked = sorted(
        groups.values(),
        key=lambda row: (
            row[1].priced == 0,
            row[1].total.copy_negate(),
            row[0].casefold(),
        ),
    )
    receipt_basis = not inventory and summary.filters.category is None
    headers = (
        "Merchant",
        "Currency",
        "Recorded spending" if receipt_basis else "Known item spending",
        "Inventory items" if inventory else "Receipts",
        "Known amounts",
        (
            "Average receipt"
            if receipt_basis
            else "Average inventory item"
            if inventory
            else "Average category amount per receipt"
        ),
        (
            "Highest receipt"
            if receipt_basis
            else "Highest inventory item"
            if inventory
            else "Highest category amount per receipt"
        ),
        "Most recent transaction",
    )
    return table(
        headers,
        (
            (
                name,
                summary.filters.currency,
                known(amounts),
                amounts.count,
                amounts.priced,
                amounts.average,
                amounts.highest,
                amounts.latest,
            )
            for name, amounts in ranked
        ),
    )


def payment_table(summary: Analytics) -> Table:
    return table(
        (
            "Payment method",
            "Currency",
            "Spending",
            "Receipts",
            "Known amounts",
            "Share (%)",
        ),
        (
            (
                name,
                summary.filters.currency,
                known(amounts),
                amounts.count,
                amounts.priced,
                share(amounts, summary.spending),
            )
            for name, amounts in sorted(summary.payments.items())
        ),
    )


def trend_table(summary: Analytics, *, inventory: bool = False) -> Table:
    return table(
        (
            "Period beginning",
            "Currency",
            "Spending",
            "Inventory items" if inventory else "Receipts",
            "Known amounts",
            "Date status",
        ),
        (
            (
                row.start,
                summary.filters.currency,
                row.amounts.total if not row.amounts.count else known(row.amounts),
                row.amounts.count,
                row.amounts.priced,
                "No matching records"
                if not row.amounts.count
                else "Known total available"
                if row.amounts.priced
                else "Amounts missing",
            )
            for row in (summary.inventory_trends if inventory else summary.trends)
        ),
    )


def reconciliation_table(summary: Analytics) -> Table:
    data = summary.reconciliation
    pairs = (
        ("Recorded receipt grand totals", summary.receipts),
        ("Recorded receipt subtotals", data.subtotal),
        ("Recorded receipt tax", data.tax),
        ("Recorded receipt discounts as saved", data.discount),
        ("Recorded receipt service charges", data.service),
        ("Known line amounts across matching receipts", data.items),
        ("Known named-category line amounts", data.categorized),
        ("Known Other or uncategorized line amounts", data.other),
        ("Signed unallocated amount for receipts with a grand total", data.difference),
    )
    return table(
        ("Measure", "Currency", "Amount", "Known values"),
        (
            *(
                (name, summary.filters.currency, known(amounts), amounts.priced)
                for name, amounts in pairs
            ),
            (
                "Known line amounts on receipts without a grand total",
                summary.filters.currency,
                data.items_without_total,
                None,
            ),
        ),
    )


def quality_table(summary: Analytics) -> Table:
    return table(
        (
            "Finding",
            "Currency",
            "Affected receipts",
            "Affected items",
            "Example receipt IDs",
            "Explanation",
        ),
        (
            (
                name,
                summary.filters.currency,
                finding.receipts,
                finding.items,
                ", ".join(map(str, finding.references)),
                ISSUES[name],
            )
            for name, finding in summary.findings.items()
        ),
    )


def comparison_table(report: Report) -> Table:
    if not report.comparison:
        return table(("Metric", "Period A", "Period B", "Change"), ())
    comparison = report.comparison
    a, b = comparison.current, comparison.previous
    return table(
        ("Metric", "Period A", "Period B", "Change"),
        (
            ("Period", str(a.filters.period), str(b.filters.period), None),
            (
                "Length (calendar days)",
                a.filters.period.days,
                b.filters.period.days,
                None,
            ),
            ("Currency", a.filters.currency, b.filters.currency, None),
            (
                a.basis,
                known(a.spending) if a.receipts.count else Decimal(0),
                known(b.spending) if b.receipts.count else Decimal(0),
                comparison.difference,
            ),
            (
                "Matching receipts",
                a.receipts.count,
                b.receipts.count,
                a.receipts.count - b.receipts.count,
            ),
            (
                "Receipts with usable amounts",
                a.spending.priced,
                b.spending.priced,
                None,
            ),
            ("Percent change", None, None, comparison.change),
        ),
    )


def comparison_categories(report: Report) -> Table:
    if not report.comparison:
        return table(("Category", "Currency", "Period A", "Period B", "Change"), ())
    a, b = report.comparison.current, report.comparison.previous
    rows = []
    for name in NAMES:
        if name not in a.categories and name not in b.categories:
            continue
        amounts_a = a.categories.get(name)
        amounts_b = b.categories.get(name)
        x = known(amounts_a.amounts) if amounts_a else Decimal(0)
        y = known(amounts_b.amounts) if amounts_b else Decimal(0)
        rows.append(
            (
                NAMES[name],
                a.filters.currency,
                x,
                y,
                exact_add(x, y.copy_negate())
                if x is not None and y is not None
                else None,
            )
        )
    return table(("Category", "Currency", "Period A", "Period B", "Change"), rows)


def metadata(report: Report, include_details: bool, generated: datetime) -> dict:
    current = report.summary
    filters = current.filters
    category = NAMES.get(filters.category, "All categories")
    merchant = (
        current.merchants.get(filters.merchant or "", ("Unknown merchant",))[0]
        if filters.merchant == ""
        else (
            current.merchants.get(filters.merchant, (filters.merchant,))[0]
            if filters.merchant
            else "All merchants"
        )
    )
    return {
        "Title": TITLE,
        "Generated (Asia/Karachi)": generated.astimezone(LOCAL_ZONE).isoformat(
            timespec="seconds"
        ),
        "Reporting period": str(filters.period),
        "Start transaction date": filters.period.start,
        "End transaction date": filters.period.end,
        "Currency": filters.currency,
        "Merchant": merchant,
        "Item category": category,
        "Payment method": filters.payment or "All payment methods",
        "Minimum receipt amount": filters.amount_min,
        "Maximum receipt amount": filters.amount_max,
        "Record status": filters.quality,
        "Trend grouping": current.grouping,
        "Spending basis": current.basis,
        "Report scope": "Complete filtered summary and all matching detailed records"
        if include_details
        else "Complete filtered summary",
        "Missing values": "Blank cells or null mean unavailable. Zero is a measured amount or an empty dated period.",
        "Money precision": "Stored amounts are exact decimal strings. Ratios use 40 significant digits.",
        "Filtering and reconciliation": (
            "Category filters select matching receipts and restrict spending to matching known lines. "
            "Reconciliation uses all lines on those receipts. Tax, discounts and services remain separate."
        ),
    }


def overview_table(report: Report, include_details: bool, generated: datetime) -> Table:
    summary = report.summary
    return table(
        ("Measure", "Value"),
        (
            *metadata(report, include_details, generated).items(),
            ("Total recorded spending for matching receipts", known(summary.receipts)),
            ("Filtered spending", known(summary.spending)),
            ("Saved receipts matching filters", summary.receipts.count),
            ("Receipts with known grand totals", summary.receipts.priced),
            ("Receipts with inferred grand totals", summary.inferred_totals),
            ("Average receipt with a recorded amount", summary.receipts.average),
            ("Largest recorded receipt", summary.receipts.highest),
            ("Line items within item scope", summary.item_count),
            ("Categorized items", summary.categorized),
            ("Other or uncategorized items", summary.uncategorized),
            ("Incomplete receipts", summary.incomplete),
            ("Distinct known merchants", summary.merchant_count),
            ("Undated receipts in selection", summary.undated.count),
            ("Recorded undated spending", known(summary.undated)),
            (
                "Missing line amounts across matching receipts",
                summary.reconciliation.missing_items,
            ),
            (
                "Inferred line amounts across matching receipts",
                summary.reconciliation.inferred_items,
            ),
            (
                "Conflicting line amounts across matching receipts",
                summary.reconciliation.conflicting_items,
            ),
            ("Known inventory expenditure", known(summary.inventory)),
            ("Inventory items", summary.inventory.count),
            (
                "Example inventory receipt IDs",
                ", ".join(map(str, summary.inventory_references)),
            ),
        ),
    )


def detail_tables(summary: Analytics) -> dict[str, Table]:
    if summary.detail_error:
        raise ReportError(summary.detail_error)
    if len(summary.details) != summary.receipts.count:
        raise ReportError(
            "Generate the report with the matching receipt details loaded."
        )
    receipts = table(
        (
            "Receipt ID",
            "Merchant",
            "Transaction date",
            "Receipt number",
            "Currency",
            "Payment method",
            "Grand total",
            "Subtotal",
            "Tax",
            "Discount",
            "Service charge",
            "Inferred fields",
            "Confirmed",
        ),
        (
            (
                record.id,
                record.merchant,
                record.day,
                record.number,
                record.currency,
                record.payment,
                record.total,
                record.subtotal,
                record.tax,
                record.discount,
                record.service,
                ", ".join(
                    "grand total"
                    if name == "grand"
                    else "service charge"
                    if name == "service"
                    else name
                    for name in record.inferred_fields
                ),
                record.confirmed,
            )
            for record in summary.details
        ),
    )
    items = table(
        (
            "Receipt ID",
            "Line",
            "Date",
            "Currency",
            "Description",
            "Quantity",
            "Unit price",
            "Unit price inferred",
            "Stored line amount",
            "Known line amount",
            "Amount status",
            "Category",
            "Classification",
            "Manual assignment",
        ),
        (
            (
                record.id,
                item.position,
                record.day,
                record.currency,
                item.description,
                item.quantity,
                item.unit_price,
                item.unit_inferred,
                item.amount,
                item.known,
                item.state,
                NAMES.get(item.category, item.category),
                item.classification,
                item.manual,
            )
            for record in summary.details
            for item in record.items
            if not summary.filters.category or item.category == summary.filters.category
        ),
    )
    return {"Receipts": receipts, "Line Items": items}


def tables(
    report: Report, include_details: bool, generated: datetime
) -> dict[str, Table]:
    summary = report.summary
    return {
        "Overview": overview_table(report, include_details, generated),
        **(detail_tables(summary) if include_details else {}),
        "Categories": category_table(summary),
        "Merchants": merchant_table(summary),
        "Spending Trends": trend_table(summary),
        "Payment Methods": payment_table(summary),
        "Inventory Expenses": merchant_table(summary, inventory=True),
        "Inventory Trends": trend_table(summary, inventory=True),
        "Data Quality": quality_table(summary),
        "Reconciliation": reconciliation_table(summary),
        "Period Comparison": comparison_table(report),
        "Period Category Changes": comparison_categories(report),
    }


def _limit(data: bytes) -> bytes:
    if len(data) > EXPORT_BYTES_LIMIT:
        raise ReportError(
            "The report exceeds 8 MiB. Narrow the Analytics filters and try again."
        )
    return data


def csv_report(report: Report, kind: str) -> bytes:
    if kind not in CSV_KINDS:
        raise ReportError("Choose an available CSV table.")
    content = (
        detail_tables(report.summary)
        if kind in DETAILS
        else tables(report, False, datetime.now(LOCAL_ZONE))
    )[kind]
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, quoting=csv.QUOTE_ALL)
    writer.writerow(content.headers)
    for row in content.rows:
        writer.writerow(safe_csv_cell(display_cell(cell)) for cell in row)
        if stream.tell() > EXPORT_BYTES_LIMIT:
            raise ReportError(
                "The CSV exceeds 8 MiB. Narrow the Analytics filters and try again."
            )
    return _limit(stream.getvalue().encode("utf-8-sig"))


def _cell(page, row, column, value):
    value = display_cell(value)
    if isinstance(value, str):
        value = INVALID_XML.sub("", value)
        if len(value) > 32767:
            raise ReportError(
                "A spreadsheet cell exceeds Excel's text limit. Narrow the report filters."
            )
        cell = page.cell(row, column, value)
        cell.data_type = "s"
        return cell
    return page.cell(row, column, value)


def xlsx_report(
    report: Report, *, include_details: bool = False, generated=None
) -> bytes:
    generated = generated or datetime.now(LOCAL_ZONE)
    content_by_page = tables(report, include_details, generated)
    cells = sum(
        len(content.headers) * (len(content.rows) + 1)
        for content in content_by_page.values()
    )
    if cells > WORKBOOK_CELL_LIMIT:
        raise ReportError(
            "This workbook exceeds the local cell limit. Narrow the Analytics filters and try again."
        )
    book = Workbook()
    book.remove(book.active)
    for name, content in content_by_page.items():
        page = book.create_sheet(name)
        page.sheet_view.showGridLines = False
        page.merge_cells(
            start_row=1, start_column=1, end_row=1, end_column=len(content.headers)
        )
        heading = page["A1"]
        heading.value = f"{TITLE} · {name}"
        heading.font = Font(size=15, bold=True, color="173465")
        page.row_dimensions[1].height = 27
        _cell(
            page,
            2,
            1,
            f"{report.summary.filters.currency} · {report.summary.filters.period}",
        )
        page.freeze_panes = "B4"
        widths = [12] * len(content.headers)
        for index, row in enumerate((content.headers, *content.rows), 3):
            for column, value in enumerate(row, 1):
                cell = _cell(page, index, column, value)
                widths[column - 1] = max(
                    widths[column - 1], min(len(str(cell.value or "")) + 3, 62)
                )
                if index == 3:
                    cell.font = Font(color="FFFFFF", bold=True)
                    cell.fill = PatternFill("solid", fgColor="264484")
                elif index % 2 == 0:
                    cell.fill = PatternFill("solid", fgColor="F0F4FA")
                if isinstance(value, Decimal):
                    cell.alignment = Alignment(horizontal="right")
        for column, width in enumerate(widths, 1):
            page.column_dimensions[get_column_letter(column)].width = width
        if content.rows:
            page.auto_filter.ref = (
                f"A3:{get_column_letter(len(content.headers))}{page.max_row}"
            )
    stream = io.BytesIO()
    book.save(stream)
    return _limit(stream.getvalue())


def json_report(
    report: Report, *, include_details: bool = False, generated=None
) -> bytes:
    generated = generated or datetime.now(LOCAL_ZONE)
    data = {
        "metadata": metadata(report, include_details, generated),
        "worksheets": {
            name: [dict(zip(content.headers, row, strict=True)) for row in content.rows]
            for name, content in tables(report, include_details, generated).items()
        },
    }
    return _limit(
        json.dumps(
            data, default=display_cell, ensure_ascii=False, indent=2, allow_nan=False
        ).encode("utf-8")
    )


def _html_table(name, content):
    header = "".join(
        f'<th scope="col">{escape(heading)}</th>' for heading in content.headers
    )

    def render(value):
        return escape(str(display_cell(value))) if value is not None else "—"

    rows = "".join(
        "<tr>" + "".join(f"<td>{render(cell)}</td>" for cell in row) + "</tr>"
        for row in content.rows
    )
    return f"<section><h2>{escape(name)}</h2><table><thead><tr>{header}</tr></thead><tbody>{rows}</tbody></table></section>"


def printable_report(report: Report, *, generated=None) -> bytes:
    generated = generated or datetime.now(LOCAL_ZONE)
    body = "".join(
        _html_table(name, content)
        for name, content in tables(report, False, generated).items()
    )
    return _limit(
        f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{TITLE}</title>
<style>
body{{font:14px system-ui,sans-serif;color:#172846;margin:32px auto;padding:0 20px;max-width:1100px}}
table{{width:100%;border-collapse:collapse;overflow-wrap:anywhere}}
th,td{{border-bottom:1px solid #ccd7e6;text-align:left;padding:6px;vertical-align:top}}
th{{background:#e9eff9}}section{{margin:20px 0}}h2{{break-after:avoid}}
tr{{break-inside:avoid}}thead{{display:table-header-group}}
@media print{{body{{font-size:9pt;margin:0;padding:0}} .screen-only{{display:none}}}}
</style>
<main><h1>{TITLE}</h1><p class="screen-only">Use your browser's Print dialog to print or save as PDF.</p>
{body}</main></html>""".encode("utf-8")
    )
