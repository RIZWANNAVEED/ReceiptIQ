"""Derive guided scan steps from the active pipeline results."""

import streamlit as st

STAGES = (
    ("Upload", "scan-upload"),
    ("Correct", "scan-correct"),
    ("Enhance", "scan-enhance"),
    ("Recognize", "scan-ocr"),
    ("Review", "scan-review"),
    ("Categorize", "scan-categories"),
    ("Save", "scan-save"),
)


def progress_states(
    *,
    uploaded=False,
    invalid=False,
    geometry=None,
    enhanced=False,
    enhance_failed=False,
    ocr=None,
    confirmed=False,
    categorized=False,
    saved=False,
):
    if not uploaded:
        return ("Review" if invalid else "Current", *("Pending",) * 6)
    correction = (
        "Review"
        if geometry == "failed"
        else "Complete"
        if geometry == "corrected"
        else "Optional"
    )
    enhancement = "Review" if enhance_failed else "Complete" if enhanced else "Optional"
    return (
        "Complete",
        correction,
        enhancement,
        "Complete"
        if ocr == "recognized"
        else "Review"
        if ocr == "failed"
        else "Current",
        "Complete" if confirmed else "Current" if ocr == "recognized" else "Pending",
        "Complete" if categorized else "Current" if confirmed else "Pending",
        "Complete" if saved else "Current" if categorized else "Pending",
    )


def show_progress(slot, states, *, uploaded=False):
    steps = []
    for index, ((label, target), state) in enumerate(
        zip(STAGES, states, strict=True), 1
    ):
        available = index == 1 or (uploaded and (index <= 4 or state != "Pending"))
        content = f"{index}. {label}<small>{state}</small>"
        attributes = f'data-status="{state}"' + (
            ' aria-current="step"' if state == "Current" else ""
        )
        node = (
            f'<a href="#{target}" {attributes}>{content}</a>'
            if available
            else f'<span class="ri-step" {attributes}>{content}</span>'
        )
        steps.append(f"<li>{node}</li>")
    slot.html(
        '<nav aria-label="Receipt workflow"><ol class="ri-steps">'
        + "".join(steps)
        + "</ol></nav>"
    )


def current_scan_states(*, corrected, receipt, geometry_key, processed, preprocess_key):
    geometry = st.session_state.get("receipt_geometry")
    detect_status = "corrected" if corrected is not receipt.rgb else None
    if detect_status is None and (
        geometry_key[0] == "invalid"
        or (geometry and not geometry["result"].success and not geometry["manual"])
    ):
        detect_status = "failed"
    ocr_result = st.session_state.get("receipt_ocr_result")
    ocr = (
        ("recognized" if ocr_result[1].selected_result is not None else "failed")
        if ocr_result
        else ("failed" if st.session_state.get("scan_ocr_failed") else None)
    )
    review = st.session_state.get("receipt_structured_review")
    confirmed = bool(review and review[1] and review[1].confirmed)
    categories = st.session_state.get("receipt_categories")
    categorized = bool(
        confirmed
        and categories
        and categories.get("cache")
        and categories["cache"][1].items
    )
    saved = bool(confirmed and st.session_state.get("receipt_storage_save"))
    states = progress_states(
        uploaded=True,
        geometry=detect_status,
        enhanced=processed is not None,
        enhance_failed=preprocess_key[0] in ("failed", "invalid"),
        ocr=ocr,
        confirmed=confirmed,
        categorized=categorized,
        saved=saved,
    )
    if confirmed and not categorized:
        states = (*states[:5], "Review", "Complete" if saved else "Current")
    return states
