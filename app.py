"""Streamlit entry point for ReceiptIQ."""

import streamlit as st

from receiptiq.analytics_view import render_analytics
from receiptiq.budget_view import render_budgets
from receiptiq.demo_view import DEMO, render_demo
from receiptiq.frontend import navigation
from receiptiq.lab_session import preserve_lab_controls
from receiptiq.lab_view import render_lab
from receiptiq.scan_page import render_scan_page
from receiptiq.scan_session import preserve_scan_controls
from receiptiq.storage_view import render_history
from receiptiq.workspace_view import render_dashboard, settings_page

st.set_page_config(page_title="ReceiptIQ", layout="wide", initial_sidebar_state="auto")

page = navigation()
if page != "Scan Receipt":
    preserve_scan_controls()
if page != "Computer Vision Lab":
    preserve_lab_controls()
if page != "University Demonstration":
    st.session_state.pop(DEMO, None)
if page == "Dashboard":
    render_dashboard()
elif page == "Scan Receipt":
    render_scan_page()
elif page == "Expense History":
    render_history()
elif page == "Settings":
    settings_page()
elif page == "Computer Vision Lab":
    render_lab()
elif page == "Analytics":
    render_analytics()
elif page == "Monthly Budgets":
    render_budgets()
elif page == "University Demonstration":
    render_demo()
