"""Dashboard, settings and honest links to upcoming project phases."""

import sqlite3
from datetime import date, timedelta
from decimal import Decimal, localcontext
from html import escape

import streamlit as st

from receiptiq import ocr
from receiptiq.category_rules import labels
from receiptiq.category_view import render_settings
from receiptiq.dashboard_data import snapshot
from receiptiq.frontend import HERO, empty, lead, metrics, navigate
from receiptiq.storage import Repository
from receiptiq.storage_schema import SCHEMA_VERSION, StorageError, configured_path
from receiptiq.storage_view import backup_controls


def ocr_check():
    if st.button("Check OCR setup"):
        try:
            _, version = ocr.check_tesseract()
        except ocr.OCRSetupError:
            st.error(
                "Local OCR is unavailable. Check the Tesseract executable and English language data."
            )
        else:
            st.success(f"Tesseract {version} is ready with English language data.")


def money(currency, value):
    return f"{currency} {Decimal(value or '0'):,.2f}"


def _spending(spending, currency):
    values = [
        (row["category"], Decimal(row["amount"]))
        for row in spending
        if row["currency"] == currency
    ]
    if not values:
        empty(
            "No category amounts for this period",
            "A saved receipt with priced items will appear here.",
        )
        return
    names = labels()
    scale = max(abs(amount) for _, amount in values) or Decimal(1)
    rows = []
    for category, amount in sorted(values, key=lambda row: (-row[1], row[0])):
        percent = int(abs(amount) * 100 / scale)
        rows.append(
            f'<div><div class="ri-spend-label"><span>{escape(names.get(category, category))}</span>'
            f"<strong>{escape(money(currency, amount))}</strong></div>"
            f'<div class="ri-track" aria-hidden="true"><span style="width:{percent}%"></span></div></div>'
        )
    st.html('<div class="ri-spend">' + "".join(rows) + "</div>")
    st.caption(
        "Known item totals. Taxes, discounts and unallocated amounts remain separate."
    )


def render_dashboard():
    title, tools = st.columns([4, 1], vertical_alignment="center")
    title.title("ReceiptIQ")
    with tools.popover("OCR setup"):
        ocr_check()
    st.html(
        '<section class="ri-hero" aria-labelledby="ri-overview"><div>'
        '<div class="ri-overline">Expense workspace</div><h2 id="ri-overview">Receipt overview</h2>'
        "<p>Scan a receipt, review the extracted details, and track saved expenses on this computer.</p></div>"
        + HERO
        + "</section>"
    )
    quick, history, _ = st.columns([1, 1, 2])
    quick.button(
        "Scan a receipt",
        type="primary",
        width="stretch",
        on_click=navigate,
        args=("Scan Receipt",),
    )
    history.button(
        "Open expense history",
        width="stretch",
        on_click=navigate,
        args=("Expense History",),
    )

    today = date.today()
    periods = {
        "All dates": (None, None),
        "This month": (today.replace(day=1), today),
        "Last 30 days": (today - timedelta(days=29), today),
    }
    st.subheader("Spending snapshot")
    period = st.selectbox("Spending period", periods)
    try:
        data = snapshot(configured_path(), *periods[period])
    except (OSError, StorageError, sqlite3.Error):
        st.error(
            "Expense totals are unavailable. Open Expense History to check the local database."
        )
        return
    metrics(
        [
            ("Saved receipts", str(data.receipts), "All saved records"),
            (
                "Categorized items",
                str(data.categorized),
                "Items with an assigned category",
            ),
            ("Needs attention", str(data.attention), "Receipts to check"),
        ]
    )
    if not data.receipts:
        empty(
            "No receipts saved yet",
            "Scan a receipt or try a synthetic sample, then confirm and save it.",
        )
        return
    spend, recent = st.columns([5, 6], gap="large")
    with spend:
        st.subheader("Category spending")
        if data.currencies:
            by_code = {row["currency"]: row for row in data.currencies}
            code = st.selectbox(
                "Spending currency",
                by_code,
                index=list(by_code).index("PKR") if "PKR" in by_code else 0,
            )
            amounts = by_code[code]
            with localcontext() as ctx:
                ctx.prec = 40
                avg = Decimal(amounts["period_total"] or "0") / (
                    amounts["period_count"] or 1
                )
            totals = [
                ("All recorded spending", money(code, amounts["total"])),
                ("Selected period", money(code, amounts["period_total"])),
                (
                    "Average receipt in period",
                    money(code, avg) if amounts["period_count"] else "—",
                ),
            ]
            st.html(
                '<dl class="ri-amounts">'
                + "".join(
                    f"<div><dt>{escape(label)}</dt><dd>{escape(value)}</dd></div>"
                    for label, value in totals
                )
                + "</dl>"
            )
            _spending(data.spending, code)
        else:
            empty(
                "No currency amounts",
                "Add a currency to a saved receipt to include it in totals.",
            )
    with recent:
        st.subheader("Recent receipts")
        names = labels()
        st.dataframe(
            [
                {
                    "Merchant": row["merchant"] or "Unknown merchant",
                    "Date": row["transaction_date"] or "—",
                    "Total": money(row["currency"], row["grand_total"])
                    if row["grand_total"] is not None and row["currency"]
                    else row["grand_total"] or "—",
                    "Category": names.get(row["dominant"], "—"),
                }
                for row in data.recent
            ],
            hide_index=True,
            width="stretch",
        )
        st.subheader("Attention required")
        if data.issues:
            reasons = (
                ("missing_total", "Missing total"),
                ("incomplete", "Incomplete details"),
                ("arithmetic", "Arithmetic mismatch"),
                ("uncategorized", "Uncategorized item"),
            )
            st.table(
                [
                    {
                        "Receipt": f"#{row['id']} · {row['merchant'] or 'Unknown merchant'}",
                        "Check": ", ".join(label for key, label in reasons if row[key]),
                    }
                    for row in data.issues
                ]
            )
        else:
            empty(
                "No issues flagged",
                "Saved receipts have no missing details, arithmetic mismatches, or uncategorized items flagged here.",
            )


def settings_page():
    st.header("Settings")
    lead("Check local processing, manage category rules, and back up saved receipts.")
    local, storage = st.columns(2, gap="large")
    with local.container(border=True):
        st.subheader("Local processing")
        st.markdown("ReceiptIQ · OCR and document processing run on this computer.")
        ocr_check()
        st.caption(
            "PKR is the default when a receipt has no recognized currency. Review each receipt’s currency before saving."
        )
    with storage.container(border=True):
        st.subheader("Database and backups")
        st.caption(f"SQLite schema version {SCHEMA_VERSION}")
        if configured_path().is_file():
            try:
                backup_controls(Repository())
            except (OSError, StorageError, sqlite3.Error):
                st.error(
                    "A database backup could not be prepared. Check local storage and retry."
                )
        else:
            st.info("Save a receipt to create the local database and enable backup.")
        with st.expander("Restore a backup"):
            st.write(
                "Stop ReceiptIQ before restoring. The command validates the backup and creates a safety copy."
            )
            st.code(
                'uv run --locked --offline python -m scripts.restore_database "backup.db" --confirm-replace',
                language="powershell",
            )
    with st.expander("Privacy and service cost"):
        st.write(
            "OCR runs locally. Saved receipt data and OCR evidence stay in the configured SQLite file. Original images stay in session memory. Backups and exports contain private receipt information. Usage statistics are disabled and processing uses no paid services."
        )
    render_settings()


def upcoming(page):
    st.header(page)
    if page == "Analytics":
        empty(
            "Advanced analytics · Phase 11",
            "The Dashboard shows current spending and categories from your saved receipts.",
        )
        st.button(
            "Open dashboard", type="primary", on_click=navigate, args=("Dashboard",)
        )
    else:
        empty(
            "Computer Vision Lab · Phase 10",
            "Use Scan Receipt to inspect the current detection, preprocessing, and OCR previews.",
        )
        st.button(
            "Open Scan Receipt",
            type="primary",
            on_click=navigate,
            args=("Scan Receipt",),
        )
