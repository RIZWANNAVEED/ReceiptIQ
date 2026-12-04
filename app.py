"""Streamlit entry point for ReceiptIQ."""

import streamlit as st

from receiptiq.category_view import render_settings
from receiptiq.ocr import OCRSetupError, check_tesseract
from receiptiq.scan_page import render_scan_page
from receiptiq.storage_view import render_history

st.set_page_config(page_title="ReceiptIQ", layout="wide")
st.title("ReceiptIQ")

page = st.sidebar.radio(
    "Navigation", ["Home", "Scan Receipt", "Expense History", "Settings"]
)
if page == "Scan Receipt":
    render_scan_page()
elif page == "Settings":
    render_settings()
elif page == "Expense History":
    render_history()
else:
    st.write("Smart Receipt & Expense Categorizer")
    st.write("Default currency · Pakistani Rupee (PKR)")

    if st.button("Check OCR setup"):
        try:
            executable, version = check_tesseract()
        except OCRSetupError as exc:
            st.error(str(exc))
        else:
            st.success(f"Tesseract {version} is ready with English language data.")
            st.caption(executable)
