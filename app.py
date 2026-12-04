"""Streamlit entry point for the ReceiptIQ foundation."""

import streamlit as st

from receiptiq.ocr import OCRSetupError, check_tesseract

st.set_page_config(page_title="ReceiptIQ")
st.title("ReceiptIQ")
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
