"""Streamlit entry point for ReceiptIQ."""

import streamlit as st

from receiptiq.frontend import navigation
from receiptiq.scan_page import render_scan_page
from receiptiq.storage_view import render_history
from receiptiq.workspace_view import render_dashboard, settings_page, upcoming

st.set_page_config(page_title="ReceiptIQ", layout="wide", initial_sidebar_state="auto")

page = navigation()
if page == "Dashboard":
    render_dashboard()
elif page == "Scan Receipt":
    render_scan_page()
elif page == "Expense History":
    render_history()
elif page == "Settings":
    settings_page()
else:
    upcoming(page)
