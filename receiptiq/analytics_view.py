"""Read-only Analytics workspace with report generation on request."""

import re
import sqlite3
from datetime import date
from decimal import Decimal
from pathlib import Path

import streamlit as st

from receiptiq.analytics import (
    DATE_PRESETS,
    GROUPINGS,
    MONTH_PAIRS,
    PAYMENTS,
    QUALITY_OPTIONS,
    AnalyticsFilters,
    Period,
    analyze,
    catalog,
    comparison_periods,
    preset_period,
    today_local,
)
from receiptiq.analytics_charts import amount_chart, show_table
from receiptiq.analytics_money import mean_money, money
from receiptiq.analytics_report import (
    CSV_KINDS,
    DETAILS,
    ReportError,
    Table,
    category_table,
    comparison_categories,
    comparison_table,
    csv_report,
    format_percent,
    json_report,
    known,
    merchant_table,
    payment_table,
    printable_report,
    quality_table,
    reconciliation_table,
    trend_table,
    xlsx_report,
)
from receiptiq.category_rules import labels
from receiptiq.frontend import empty, lead, metrics, navigate
from receiptiq.storage_schema import StorageError, configured_path

SECTIONS = (
    "Spending trends",
    "Expense categories",
    "Merchants",
    "Payment methods",
    "Period comparison",
    "Business inventory",
    "Data quality",
    "Reports",
)
FORMATS = ("CSV", "Excel", "JSON", "Printable HTML")
CONTROLS = "analytics_controls"
VERSION = "analytics_control_revision"
PREPARED = "analytics_prepared_report"
AMOUNT = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)")


def _reset():
    st.session_state[VERSION] = st.session_state.get(VERSION, 0) + 1
    st.session_state.pop(CONTROLS, None)
    st.session_state.pop(PREPARED, None)


def _settings():
    """Keep filter form values across page switches without caching database results."""
    values = st.session_state.setdefault(CONTROLS, {})
    revision = st.session_state.get(VERSION, 0)

    def field(widget, name, label, *, options=None, default="", **kwargs):
        key = f"analytics_{revision}_{name}"
        value = values.get(name, default)
        if options is not None and value not in options:
            value = options[0]
            if key in st.session_state:
                st.session_state[key] = value
        if options is not None:
            current = widget(
                label, options, index=options.index(value), key=key, **kwargs
            )
        else:
            current = widget(label, value=value, key=key, **kwargs)
        values[name] = current
        return current

    return field


def _date(text, label):
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text.strip()):
            raise ValueError
        return date.fromisoformat(text.strip())
    except ValueError as error:
        raise ValueError(f"{label} must be a valid YYYY-MM-DD date.") from error


def _amount(text):
    stripped = text.strip()
    if not stripped:
        return None
    if not AMOUNT.fullmatch(stripped):
        raise ValueError(
            "Enter receipt amount filters as decimal numbers, such as 1250.50 or -50."
        )
    return Decimal(stripped)


def _dates(field, key, start_label, end_label, defaults):
    left, right = st.columns(2)
    start = field(
        left.text_input,
        f"{key}_start",
        start_label,
        default=defaults.start.isoformat(),
        placeholder="YYYY-MM-DD",
        max_chars=10,
    )
    end = field(
        right.text_input,
        f"{key}_end",
        end_label,
        default=defaults.end.isoformat(),
        placeholder="YYYY-MM-DD",
        max_chars=10,
    )
    return Period(_date(start, start_label), _date(end, end_label))


def _filters(path: Path, field, today: date):
    available = catalog(path)
    codes = list(dict.fromkeys(("PKR", *available.currencies)))
    names = labels()
    merchants = dict(available.merchants)
    currency_column, dates_column = st.columns(2)
    currency = field(
        currency_column.selectbox,
        "currency",
        "Analytics currency",
        options=codes,
        default="PKR",
    )
    preset = field(
        dates_column.selectbox,
        "preset",
        "Date preset",
        options=DATE_PRESETS,
        default="All time",
    )
    custom = (
        _dates(
            field,
            "report",
            "Start date",
            "End date",
            preset_period("This month", today),
        )
        if preset == DATE_PRESETS[-1]
        else None
    )
    with st.expander("More filters"):
        left, right = st.columns(2)
        merchant = field(
            left.selectbox,
            "merchant",
            "Merchant filter",
            options=(None, *merchants),
            default=None,
            format_func=lambda key: "All merchants" if key is None else merchants[key],
        )
        category = field(
            right.selectbox,
            "category",
            "Item category filter",
            options=(None, *names),
            format_func=lambda key: names.get(key, "All item categories"),
        )
        payment = field(
            left.selectbox,
            "payment",
            "Payment method filter",
            options=(None, *PAYMENTS),
            format_func=lambda value: value or "All payment methods",
        )
        status = field(
            right.selectbox, "status", "Record status filter", options=QUALITY_OPTIONS
        )
        low = field(left.text_input, "low", "Minimum receipt amount", max_chars=48)
        high = field(right.text_input, "high", "Maximum receipt amount", max_chars=48)
    filters = AnalyticsFilters(
        currency,
        preset_period(preset, today, custom),
        merchant,
        category,
        payment,
        _amount(low),
        _amount(high),
        status,
    )
    return filters, available.unknown_currency


def _overview(summary, unknown_currency):
    currency = summary.filters.currency
    st.subheader("Financial overview")
    st.caption(
        f"{currency} · {summary.filters.period} · Transaction dates use Asia/Karachi."
    )
    if unknown_currency:
        st.caption(
            f"{unknown_currency:,} saved receipt(s) have an unknown currency and stay outside currency totals."
        )
    if not summary.receipts.count:
        empty(
            "No matching receipts",
            "Save a reviewed receipt or adjust the filters to see spending and reports.",
        )
        return
    definitions = [
        (
            "Recorded receipt spending",
            money(currency, known(summary.receipts)),
            "Grand totals of matching receipts",
        ),
        (
            "Matching receipts",
            str(summary.receipts.count),
            f"{summary.receipts.priced} have a recorded total",
        ),
        (
            "Average receipt",
            mean_money(currency, summary.receipts.average),
            "Receipts with recorded totals",
        ),
        (
            "Largest recorded receipt",
            money(currency, summary.receipts.highest),
            "Among matching receipts",
        ),
    ]
    if summary.filters.category:
        definitions.insert(
            0,
            (
                "Selected category spending",
                money(currency, known(summary.spending)),
                "Known matching line amounts only",
            ),
        )
        st.caption(
            "Category filters select receipts containing the category. Item spending uses matching lines. Receipt cards retain receipt totals for context."
        )
    metrics(definitions)
    st.markdown(
        f"**{summary.item_count:,} line items** · {summary.categorized:,} categorized · "
        f"{summary.uncategorized:,} Other or uncategorized · "
        f"{summary.incomplete:,} incomplete receipts · {summary.merchant_count:,} known merchants"
    )
    if summary.inferred_totals:
        st.caption(
            f"{summary.inferred_totals:,} stored grand total(s) were inferred. Reports mark their provenance."
        )


def _trend(summary, *, inventory=False):
    content = trend_table(summary, inventory=inventory)
    title = "Inventory purchase trends" if inventory else f"{summary.grouping} spending"
    st.subheader(title)
    basis = "Known inventory line amounts" if inventory else summary.basis
    amount_chart(content, summary.filters.currency, basis, grouping=summary.grouping)
    undated = summary.inventory_undated if inventory else summary.undated
    if undated.count:
        count = undated.count
        unit = "item" if inventory else "receipt"
        st.caption(
            f"Undated in this selection · {count} {unit}{'s' if count != 1 else ''} · "
            f"{money(summary.filters.currency, known(undated))}. They stay outside the chart."
        )
    if summary.has_gaps:
        st.caption(
            "This range is too wide to insert every empty bucket. The table lists observed periods."
        )
    show_table(content)


def _categories(summary):
    st.subheader("Expense categories")
    content = category_table(summary)
    amount_chart(content, summary.filters.currency, "Known spending by item category")
    show_table(content)
    st.caption(
        "Share uses known named-category amounts. It is unavailable with negative contributions or a zero base."
    )
    st.subheader("Financial reconciliation")
    st.caption(
        "Receipt-level taxes, discounts and service charges stay separate. The signed difference compares grand totals with all known lines of the matching receipts."
    )
    show_table(reconciliation_table(summary))
    data = summary.reconciliation
    st.caption(
        f"Excluded from known line amounts · {data.missing_items} missing · {data.inferred_items} inferred · {data.conflicting_items} arithmetic conflicts."
    )


def _merchants(summary, *, inventory=False):
    content = merchant_table(summary, inventory=inventory)
    title = (
        "Inventory expenditure by merchant"
        if inventory
        else "Top merchants by spending"
    )
    st.subheader(title)
    basis = "Known inventory line amounts" if inventory else summary.basis
    amount_chart(content, summary.filters.currency, basis, top=12)
    show_table(content)


def _payments(summary):
    st.subheader("Recorded payment methods")
    content = payment_table(summary)
    amount_chart(content, summary.filters.currency, "Spending by payment method")
    show_table(content)
    st.caption(
        "Unknown payment methods remain visible. A generic card entry is listed under Other."
    )


def _period_controls(field, today):
    choice = field(
        st.selectbox, "comparison_mode", "Comparison periods", options=MONTH_PAIRS
    )
    if choice != "Custom periods":
        return comparison_periods(choice, today)
    a, b = comparison_periods(MONTH_PAIRS[0], today)
    return (
        _dates(field, "period_a", "Period A start date", "Period A end date", a),
        _dates(field, "period_b", "Period B start date", "Period B end date", b),
    )


def _comparison(report):
    st.subheader("Period comparison")
    comparison = report.comparison
    st.caption(
        "Each comparison uses its own dates and carries over the other Analytics filters."
    )
    content = comparison_table(report)
    show_table(Table(content.headers, content.rows[:-1]))
    if (
        comparison.current.filters.period.days
        != comparison.previous.filters.period.days
    ):
        st.info(
            "The periods contain different numbers of calendar days. Spending totals are not normalized by length."
        )
    for name, side in (
        ("Period A", comparison.current),
        ("Period B", comparison.previous),
    ):
        if side.receipts.count != side.spending.priced:
            st.caption(
                f"{name} contains {side.receipts.count - side.spending.priced} receipt(s) without a usable amount for this comparison."
            )
    st.markdown(f"**Percentage change**  {format_percent(comparison.change)}")
    if comparison.change is None:
        st.caption(
            "A percentage needs an available amount, a positive Period B baseline and a nonnegative Period A total."
        )
    show_table(comparison_categories(report))


def _inventory(summary):
    st.subheader("Business inventory expenses")
    st.caption("Uses saved Inventory assignments, including manual selections.")
    metrics(
        [
            (
                "Known inventory spending",
                money(summary.filters.currency, known(summary.inventory)),
                "Known Inventory lines",
            ),
            (
                "Inventory items",
                str(summary.inventory.count),
                f"{summary.inventory.priced} have a known amount",
            ),
        ]
    )
    if references := summary.inventory_references:
        st.caption(
            "Example receipt IDs · " + ", ".join(f"#{value}" for value in references)
        )
    _merchants(summary, inventory=True)
    _trend(summary, inventory=True)


def _quality(summary):
    st.subheader("Financial data quality")
    st.caption(
        "Findings use current reviewed fields, item amounts, categories and saved arithmetic checks. Receipt IDs are examples."
    )
    show_table(quality_table(summary))
    st.button(
        "Open Expense History to review records",
        on_click=navigate,
        args=("Expense History",),
    )


def _report_download(report, field, path):
    summary = report.summary
    st.subheader("Financial reports")
    st.caption(
        f"Complete filtered summary · {summary.receipts.count:,} matching receipt(s) · {summary.filters.currency} · {summary.filters.period}"
    )
    st.caption(
        "Detailed reports include all matching receipt records within 250 receipts, 5,000 items and 8 MiB. Expense History also offers a current-page export."
    )
    selected = field(st.selectbox, "report_format", "Report format", options=FORMATS)
    kind = (
        field(
            st.selectbox,
            "csv_kind",
            "CSV report contents",
            options=CSV_KINDS,
            default="Categories",
        )
        if selected == "CSV"
        else None
    )
    detail = (
        field(
            st.checkbox,
            "report_details",
            "Include all matching receipt and line-item details",
            default=False,
        )
        if selected in ("Excel", "JSON")
        else kind in DETAILS
    )
    if summary.detail_error:
        st.info(summary.detail_error)
    a = comparison_table(report)
    b = comparison_categories(report)
    signature = (
        path,
        summary.filters,
        summary.grouping,
        summary.fingerprint,
        a,
        b,
        selected,
        kind,
        detail,
    )
    cached = st.session_state.get(PREPARED)
    if cached and cached[0] != signature:
        st.session_state.pop(PREPARED, None)
        cached = None
    if st.button(
        "Prepare report", type="primary", disabled=bool(detail and summary.detail_error)
    ):
        try:
            if selected == "CSV":
                data = csv_report(report, kind)
                suffix, mime = f"{kind.lower().replace(' ', '-')}.csv", "text/csv"
            elif selected == "Excel":
                data = xlsx_report(report, include_details=detail)
                suffix, mime = (
                    "analytics.xlsx",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            elif selected == "JSON":
                data = json_report(report, include_details=detail)
                suffix, mime = "analytics.json", "application/json"
            else:
                data = printable_report(report)
                suffix, mime = "printable-report.html", "text/html"
            cached = signature, data, f"receiptiq-{suffix}", mime
            st.session_state[PREPARED] = cached
        except ReportError as error:
            st.session_state.pop(PREPARED, None)
            cached = None
            st.error(str(error))
    if cached:
        st.caption(f"{cached[2]} is ready.")
        st.download_button(
            "Download report", cached[1], cached[2], mime=cached[3], on_click="ignore"
        )
    if selected == "Printable HTML":
        st.caption(
            "Open the downloaded HTML in your browser and use Print to print or save as PDF."
        )


def render_analytics():
    st.header("Analytics")
    lead("Phase 11 · Explore saved expenses and generate reports on this computer.")
    st.button("Reset analytics filters", on_click=_reset)
    field = _settings()
    path = configured_path()
    today = today_local()
    try:
        filters, unknown_currency = _filters(path, field, today)
        left, right = st.columns(2)
        section = field(
            left.selectbox, "section", "Analytics section", options=SECTIONS
        )
        grouping = field(
            right.selectbox,
            "group",
            "Group spending by",
            options=GROUPINGS,
            default="Monthly",
        )
        periods = (
            _period_controls(field, today)
            if section in ("Period comparison", "Reports")
            else None
        )
        report = analyze(path, filters, grouping, periods, details=section == "Reports")
    except (OSError, sqlite3.Error, StorageError) as error:
        st.session_state.pop(PREPARED, None)
        st.error(
            str(error)
            if isinstance(error, StorageError)
            else "Could not read the local database. Open Expense History to check it."
        )
        return
    except ValueError as error:
        st.session_state.pop(PREPARED, None)
        st.error(str(error))
        return
    summary = report.summary
    _overview(summary, unknown_currency)
    if section == "Reports":
        _report_download(report, field, path)
    elif section == "Period comparison":
        _comparison(report)
    elif summary.receipts.count:
        render = {
            "Spending trends": _trend,
            "Expense categories": _categories,
            "Merchants": _merchants,
            "Payment methods": _payments,
            "Business inventory": _inventory,
            "Data quality": _quality,
        }
        render[section](summary)
