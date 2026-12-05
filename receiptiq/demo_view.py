"""Offline university demonstration using fictional receipts and an isolated ledger."""

import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
import streamlit as st
from PIL import Image

from receiptiq.acquisition import acquire_file
from receiptiq.analytics import AnalyticsFilters, analyze
from receiptiq.analytics_money import money
from receiptiq.automatic_scan_view import show_suggestions
from receiptiq.frontend import lead, navigate
from receiptiq.preprocessing import PRESETS, PreprocessingError, preprocess
from receiptiq.receipt_data import ITEM_FIELDS
from receiptiq.recognition import OCRError
from receiptiq.scan_automation import scan_automatically
from receiptiq.storage import Repository

ROOT = Path(__file__).resolve().parents[1]
DEMO = "university_demo_result"
SAMPLES = {
    "Perspective and contour detection": ROOT
    / "samples"
    / "detection"
    / "perspective.png",
    "Uneven lighting and thresholding": ROOT
    / "samples"
    / "variations"
    / "uneven-lighting.png",
    "Structured receipt and categories": ROOT
    / "samples"
    / "receipts"
    / "phase6-detailed.png",
}


def demo_analytics():
    from scripts.analytics_fixtures import controlled_receipts

    temporary = ROOT / ".tools" / "tmp"
    temporary.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="university-demo-", dir=temporary) as folder:
        path = Path(folder) / "synthetic.db"
        Repository(path).save_batch(controlled_receipts())
        return analyze(path, AnalyticsFilters(currency="PKR")).summary


def _exit_demo():
    st.session_state.pop(DEMO, None)
    navigate("Dashboard")


def _preview(pixels):
    bitmap = Image.fromarray(pixels)
    bitmap.thumbnail((720, 500))
    return bitmap


def render_demo():
    st.header("University Demonstration")
    lead(
        "Fictional receipts and a separate demonstration ledger. Personal expenses are never read or written here."
    )
    st.button("Exit demonstration", on_click=_exit_demo)
    pick = st.selectbox("Demonstration example", tuple(SAMPLES))
    stored = st.session_state.get(DEMO)
    if stored and stored[0] != pick:
        st.session_state.pop(DEMO)
        stored = None
    if st.button("Run demonstration", type="primary"):
        with st.spinner("Running local computer vision, OCR and analytics…"):
            try:
                receipt = acquire_file(SAMPLES[pick])
                scan = scan_automatically(receipt)
                threshold = preprocess(
                    scan.geometry.corrected, PRESETS["Standard printed receipt"]
                ).output.image
                summary = demo_analytics()
            except (sqlite3.Error, OSError, ValueError, OCRError, PreprocessingError):
                st.error(
                    "The example could not be prepared. Verify local Tesseract and project access."
                )
                return
        stored = (pick, receipt, scan, threshold, summary)
        st.session_state[DEMO] = stored
    if stored is None:
        return
    _, receipt, scan, threshold, summary = stored
    st.subheader("Image processing")
    stages = {
        "Original": receipt.rgb,
        **scan.geometry.visualizations,
        "Perspective output": scan.geometry.corrected,
        "Otsu threshold example": threshold,
    }
    selected = st.selectbox("Demonstration stage", tuple(stages))
    st.image(_preview(stages[selected]), caption=selected)
    st.caption(
        "Inspect the Canny edges, then the detected boundary and perspective output. Compare Otsu with the original to see how stroke detail changes."
    )
    for warning in scan.geometry.warnings:
        st.warning(warning)
    st.subheader("Recognition and extraction")
    if scan.result:
        st.code(scan.result.text, language=None, wrap_lines=True)
        st.table(
            [
                {
                    "Field": name.replace("_", " ").title(),
                    "Value": str(field.value) if field.value is not None else "Missing",
                }
                for name, field in scan.data.fields.items()
            ]
        )
        st.dataframe(
            [
                {
                    key: str(value)
                    if (value := getattr(item, key).value) is not None
                    else ""
                    for key in ITEM_FIELDS
                }
                for item in scan.data.items
            ],
            hide_index=True,
        )
        show_suggestions(scan.categories)
    else:
        st.warning(
            "No readable text from this example. Check local Tesseract or try another example."
        )
    st.subheader("Fictional ledger analytics")
    st.metric("Known PKR receipt totals", money("PKR", summary.receipts.total))
    st.bar_chart(
        pd.DataFrame(
            [
                {
                    "Category": name,
                    "Known item spending (PKR)": float(row.amounts.total),
                }
                for name, row in summary.categories.items()
            ]
        ),
        x="Category",
        y="Known item spending (PKR)",
    )
    st.caption(
        "Example spending comes from a temporary synthetic database that has been closed and removed."
    )
