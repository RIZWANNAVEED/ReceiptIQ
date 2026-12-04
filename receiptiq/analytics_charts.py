"""Streamlit-safe presentation for exact analytics results."""

from datetime import date
from decimal import Decimal
from math import isfinite

import altair as alt
import streamlit as st

from receiptiq.analytics_report import Table, display_cell, format_percent

CHART_LIMIT = 400


def _view_value(header, value):
    if header == "Share (%)":
        return format_percent(value)
    if header.startswith("Average ") and isinstance(value, Decimal):
        if len(format(value, "f").partition(".")[2]) > 4:
            return f"≈ {value:,.4f}"
    return display_cell(value)


def show_table(content: Table):
    if not content.rows:
        st.caption("No matching rows.")
        return
    st.dataframe(
        [
            {
                header: _view_value(header, value)
                for header, value in zip(content.headers, row, strict=True)
            }
            for row in content.rows
        ],
        hide_index=True,
        width="stretch",
    )


def amount_chart(
    content: Table, currency: str, title: str, *, grouping: str | None = None, top=None
):
    rows = content.rows
    if top:
        rows = tuple(row for row in rows if row[2] is not None)[:top]
    if len(rows) > CHART_LIMIT:
        st.info(
            "Choose a wider time grouping or a shorter date range to chart more than 400 periods. The table contains every period."
        )
        return
    data = []
    for label, _, amount, count, *_ in rows:
        value = float(amount) if amount is not None else None
        if value is not None and not isfinite(value):
            st.info(
                "Some values are outside the chart's numeric range. Use the exact data table below."
            )
            return
        data.append(
            {
                "Group": label.isoformat() if isinstance(label, date) else label,
                "Chart amount": value,
                "Exact amount": display_cell(amount)
                if amount is not None
                else "Unavailable",
                "Count": count,
            }
        )
    if not any(row["Chart amount"] is not None for row in data):
        st.caption("No known spending amounts are available for this chart.")
        return
    axis = alt.Axis(format="~s")
    series = alt.Chart(alt.Data(values=data)).encode(
        tooltip=[
            alt.Tooltip("Group:N", title=content.headers[0]),
            alt.Tooltip("Exact amount:N", title=currency),
            alt.Tooltip("Count:Q", title=content.headers[3]),
        ],
    )
    if grouping:
        # Label actual calendar buckets and thin ticks on longer time series.
        stops = {round(i * (len(rows) - 1) / 5) for i in range(6)}
        ticks = [
            alt.DateTime(year=day.year, month=day.month, date=day.day, utc=True)
            for index, (day, *_) in enumerate(rows)
            if index in stops
        ]
        date_format = {"Monthly": "%b %Y", "Yearly": "%Y"}.get(grouping, "%d %b %y")
        series = series.mark_line(
            point=True, color="#244cbb", invalid="break-paths-show-domains"
        ).encode(
            x=alt.X(
                "Group:T",
                title="Period beginning",
                axis=alt.Axis(format=date_format, values=ticks, labelOverlap=True),
                scale=alt.Scale(type="utc"),
            ),
            y=alt.Y(
                "Chart amount:Q",
                title=f"Spending ({currency})",
                axis=axis,
                scale=alt.Scale(zero=True),
            ),
        )
    else:
        series = series.mark_bar(cornerRadiusEnd=3).encode(
            y=alt.Y(
                "Group:N",
                title=content.headers[0],
                sort=None,
                axis=alt.Axis(labelLimit=125),
            ),
            x=alt.X(
                "Chart amount:Q",
                title=f"Spending ({currency})",
                axis=axis,
                scale=alt.Scale(zero=True),
            ),
            color=alt.condition(
                "datum['Chart amount'] < 0", alt.value("#a13d52"), alt.value("#244cbb")
            ),
        )
    st.altair_chart(series.properties(title=title, height=265), width="stretch")
