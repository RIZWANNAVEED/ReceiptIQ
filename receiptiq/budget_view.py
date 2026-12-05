"""Monthly budget setup and exact local spending comparisons."""

import re
import sqlite3
from decimal import Decimal

import streamlit as st

from receiptiq.analytics import today_local
from receiptiq.analytics_money import money
from receiptiq.budgets import (
    Budget,
    budget_statuses,
    delete_budget,
    load_budgets,
    month_period,
    save_budget,
)
from receiptiq.category_rules import labels
from receiptiq.frontend import lead
from receiptiq.storage import Repository
from receiptiq.storage_schema import StorageError


def render_budgets():
    st.header("Monthly Budgets")
    lead("Set monthly spending limits by currency and optionally by item category.")
    date_column, currency_column = st.columns(2)
    month = date_column.text_input(
        "Budget month", today_local().strftime("%Y-%m"), max_chars=7
    )
    currency = (
        currency_column.text_input("Budget currency", "PKR", max_chars=3)
        .strip()
        .upper()
    )
    try:
        month_period(month)
        if not re.fullmatch(r"[A-Z]{3}", currency):
            raise ValueError("Enter a three-letter currency code such as PKR.")
        path = Repository().path
        budgets = load_budgets(path, month, currency)
        rows, undated = budget_statuses(path, month, currency, budgets)
    except (ValueError, sqlite3.Error, OSError) as error:
        st.error(
            str(error)
            if isinstance(error, ValueError)
            else "The local budget database is unavailable."
        )
        return
    names = {"": "Overall", **labels()}
    if undated:
        st.caption(
            f"{undated} saved {currency} receipt(s) lack a transaction date and are excluded."
        )
    st.caption(
        "Overall budgets use saved grand totals. Category budgets use known item totals. Taxes and discounts are not allocated to categories."
    )
    if rows:
        st.dataframe(
            [
                {
                    "Budget": names[row.budget.category],
                    "Limit": money(currency, row.budget.amount),
                    "Known spending": money(currency, row.spending),
                    "Remaining from known spending": money(currency, row.remaining),
                    "Used": f"{row.percent_used:.1f}%"
                    if row.percent_used is not None
                    else "—",
                    "Missing or unverified amounts": row.missing,
                    "Status": "Disabled"
                    if not row.budget.enabled
                    else "Exceeded"
                    if row.exceeded
                    else "Incomplete"
                    if row.missing
                    else "Within limit",
                }
                for row in rows
            ],
            hide_index=True,
            width="stretch",
        )
        if any(row.missing for row in rows):
            st.warning(
                "Some amounts are missing or unverified. Remaining amounts use known spending only."
            )
    else:
        st.info("Add a budget for this month and currency.")
    category = st.selectbox("Budget scope", tuple(names), format_func=names.__getitem__)
    current = next((budget for budget in budgets if budget.category == category), None)
    edit_key = f"budget_{month}_{currency}_{category}_{current}"
    with st.form(edit_key):
        amount = st.text_input(
            "Budget amount",
            str(current.amount) if current else "",
            placeholder="0.00",
            max_chars=19,
        )
        enabled = st.checkbox(
            "Budget enabled", value=current.enabled if current else True
        )
        submitted = st.form_submit_button("Save budget", type="primary")
    if submitted:
        try:
            if not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,6})?", amount.strip()):
                raise ValueError(
                    "Enter a nonnegative decimal amount with at most six fractional digits."
                )
            save_budget(
                path,
                Budget(month, currency, category, Decimal(amount.strip()), enabled),
                expected=current,
            )
        except (ValueError, sqlite3.Error, OSError) as error:
            st.error(
                str(error)
                if isinstance(error, ValueError)
                else "The budget could not be saved locally."
            )
        else:
            st.session_state["budget_notice"] = "Budget saved."
            st.rerun()
    if notice := st.session_state.pop("budget_notice", None):
        st.success(notice)
    if current:
        confirmed = st.checkbox("Confirm budget deletion", key=f"{edit_key}_delete")
        if st.button("Delete budget", disabled=not confirmed):
            try:
                delete_budget(path, current, confirmed=confirmed)
            except (StorageError, sqlite3.Error, OSError) as error:
                st.error(
                    str(error)
                    if isinstance(error, StorageError)
                    else "The budget could not be deleted locally."
                )
            else:
                st.session_state["budget_notice"] = "Budget deleted."
                st.rerun()
