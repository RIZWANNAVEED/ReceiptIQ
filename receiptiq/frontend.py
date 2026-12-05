"""Shared Streamlit presentation. Dynamic text is escaped in HTML components."""

from html import escape
from pathlib import Path
from string import punctuation

import streamlit as st

from receiptiq.lab_session import restore_lab_controls
from receiptiq.scan_session import restore_scan_controls

PAGES = (
    "Dashboard",
    "Scan Receipt",
    "Expense History",
    "Analytics",
    "Monthly Budgets",
    "Computer Vision Lab",
    "University Demonstration",
    "Settings",
)
NAV_KEY = "receipt_iq_page"
MARKDOWN_ESCAPES = str.maketrans(
    {character: "\\" + character for character in punctuation}
)
CSS = Path(__file__).with_name("frontend.css")
MARK = '<span class="ri-brand-mark" aria-hidden="true"><i></i></span>'
HERO = (
    '<div class="ri-hero-art" aria-hidden="true">'
    '<span class="ri-illustrated-receipt"><i></i><i></i><i></i><i></i><i></i></span>'
    '<span class="ri-illustrated-chart"><i></i><i></i><i></i><i></i><i></i></span></div>'
)


def markdown_text(value: str) -> str:
    """Display private text as a literal in widgets that render Markdown."""
    return value.translate(MARKDOWN_ESCAPES)


def navigation() -> str:
    st.html(CSS)
    with st.sidebar:
        st.html(
            f'<div class="ri-brand">{MARK}<div><strong>ReceiptIQ</strong><small>Expense workspace</small></div></div>'
        )
        page = st.radio("Navigation", PAGES, key=NAV_KEY, on_change=_restore_page)
        st.html('<div class="ri-sidebar-note">Local workspace</div>')
    return page


def navigate(page: str) -> None:
    st.session_state[NAV_KEY] = page
    _restore_page()


def _restore_page() -> None:
    page = st.session_state[NAV_KEY]
    if page == "Scan Receipt":
        restore_scan_controls()
    elif page == "Computer Vision Lab":
        restore_lab_controls()


def lead(message: str) -> None:
    st.html(f'<p class="ri-lead">{escape(message)}</p>')


def empty(title: str, detail: str) -> None:
    st.html(
        f'<div class="ri-empty"><strong>{escape(title)}</strong><p>{escape(detail)}</p></div>'
    )


def metrics(cards: list[tuple[str, str, str]]) -> None:
    body = "".join(
        f'<div class="ri-stat"><span>{escape(label)}</span><strong>{escape(value)}</strong><small>{escape(note)}</small></div>'
        for label, value, note in cards
    )
    st.html(f'<div class="ri-stats">{body}</div>')


def badge(label: str) -> str:
    return f'<span class="ri-chip">{escape(label)}</span>'
