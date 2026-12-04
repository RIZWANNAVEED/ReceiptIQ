"""Streamlit Quick Scan and batch review using the shared receipt editor."""

import sqlite3

import streamlit as st

from receiptiq.acquisition import DEFAULT_LIMITS, fit_preview, rgb_to_pillow
from receiptiq.categorization import Classifier
from receiptiq.category_rules import labels, load_user_rules
from receiptiq.preprocessing import PreprocessingError
from receiptiq.receipt_review_view import clear_review, render_review
from receiptiq.recognition import OCRError
from receiptiq.scan_automation import (
    MAX_BATCH,
    MAX_BATCH_BYTES,
    process_batch,
    scan_automatically,
)
from receiptiq.storage import Repository
from receiptiq.storage_schema import StorageError

QUICK = "quick_scan_result"
BATCH = "batch_scan_result"
BATCH_ACTIVE = "batch_active_receipt"
BATCH_REVISION = "batch_input_version"


def clear_quick():
    st.session_state.pop(QUICK, None)
    clear_review()


def _classifier():
    try:
        return Classifier(load_user_rules())
    except (OSError, ValueError):
        st.warning(
            "Local category rules could not be loaded. Using packaged category rules."
        )
        return Classifier()


def show_suggestions(categories):
    if categories and categories.items:
        names = labels()
        with st.expander("Automatic category suggestions"):
            st.dataframe(
                [
                    {
                        "Item": entry.description,
                        "Suggested category": names[entry.category],
                        "Reason": entry.explanation,
                    }
                    for entry in categories.items
                ],
                hide_index=True,
                width="stretch",
            )


def render_quick(receipt):
    metadata = receipt.metadata
    identity = (metadata.sha256, metadata.filename, metadata.source)
    stored = st.session_state.get(QUICK)
    if stored and stored[0] != identity:
        clear_quick()
        stored = None
    st.subheader("Quick Scan")
    st.caption(
        "Automatically detect, recognize and extract this receipt. Review the result before saving."
    )
    if st.button("Run Quick Scan", type="primary"):
        clear_quick()
        classifier = _classifier()
        with st.status("Starting local scan…", expanded=True) as status:
            try:
                scan = scan_automatically(
                    receipt, classifier=classifier, progress=st.write
                )
            except (OCRError, PreprocessingError) as error:
                status.update(label="Quick Scan needs attention", state="error")
                st.error(str(error))
                return
            status.update(
                label="Quick Scan complete" if scan.result else "OCR needs attention",
                state="complete" if scan.result else "error",
                expanded=False,
            )
        stored = (identity, scan)
        st.session_state[QUICK] = stored
    if stored is None:
        return
    scan = stored[1]
    st.caption(f"Processing time {scan.timings_ms['total'] / 1000:.2f} s")
    for warning in scan.geometry.warnings:
        st.warning(warning)
    for warning in scan.comparison.warnings:
        st.warning(warning)
    if scan.result is None:
        detail = next(
            (
                message
                for result, _ in scan.comparison.results
                for message in result.errors
            ),
            "No readable text was returned. Try a sharper photo or use Advanced Scan.",
        )
        st.error(detail)
        return
    with st.expander("Quick Scan processing evidence"):
        if scan.geometry.success:
            st.image(
                fit_preview(rgb_to_pillow(scan.geometry.corrected)),
                caption="Perspective-corrected receipt",
            )
        candidate = scan.comparison.selected
        st.caption(f"OCR source · {scan.result.source}")
        if candidate is not None:
            st.image(
                fit_preview(rgb_to_pillow(candidate.image))
                if candidate.image.ndim == 3
                else candidate.image,
                caption="Selected OCR input",
            )
        st.table(
            [
                {
                    "Source": item.source,
                    "Recognized words": item.word_count,
                    "Score": round(score.score, 3),
                }
                for item, score in scan.comparison.results
            ]
        )
    show_suggestions(scan.categories)
    render_review(scan.result, metadata.sha256, automatic_data=scan.data)


def _reset_batch():
    st.session_state.pop(BATCH, None)
    st.session_state.pop(BATCH_ACTIVE, None)
    st.session_state[BATCH_REVISION] = st.session_state.get(BATCH_REVISION, 0) + 1
    clear_review()


def render_batch():
    st.subheader("Batch receipt processing")
    st.caption(
        f"Up to {MAX_BATCH} files and {MAX_BATCH_BYTES // (1024**2)} MiB combined. Each receipt is reviewed and saved individually."
    )
    revision = st.session_state.get(BATCH_REVISION, 0)
    files = st.file_uploader(
        "Batch receipt images",
        accept_multiple_files=True,
        max_upload_size=DEFAULT_LIMITS.max_file_bytes // (1024**2),
        key=f"batch_upload_{revision}",
        on_change=_clear_batch_results,
    )
    st.button("Clear batch", on_click=_reset_batch)
    if st.button("Process batch", type="primary", disabled=not files):
        _clear_batch_results()
        classifier = _classifier()
        with st.status("Validating and processing receipts…", expanded=True) as status:
            progress = st.progress(0)
            progress_text = st.empty()

            def update(index, stage):
                progress.progress(index / len(files))
                progress_text.text(f"Receipt {index + 1} of {len(files)} · {stage}")

            try:
                results = process_batch(files, classifier=classifier, progress=update)
            except ValueError as error:
                status.update(label="Batch could not start", state="error")
                st.error(str(error))
                return
            progress.progress(1)
            status.update(
                label="Batch processing finished", state="complete", expanded=False
            )
        st.session_state[BATCH] = (results, {})
    current = st.session_state.get(BATCH)
    if current is None:
        return
    entries, saved = current
    usable = {
        index: entry for index, entry in enumerate(entries) if entry.result is not None
    }
    st.metric("Ready for review", len(usable) - len(saved))
    st.dataframe(
        [
            {
                "File": entry.name,
                "Status": f"Saved #{saved[index]}"
                if index in saved
                else f"Exact duplicate of {entry.duplicate_of}"
                if entry.duplicate_of
                else "Failed"
                if entry.error
                else "Ready · original-image fallback"
                if entry.fallback
                else "Ready",
                "Detail": entry.error or "",
                "Time (ms)": round(entry.elapsed_ms, 1) if entry.elapsed_ms else None,
            }
            for index, entry in enumerate(entries)
        ],
        hide_index=True,
        width="stretch",
    )
    if not usable:
        return
    selection = st.selectbox(
        "Receipt to review",
        tuple(usable),
        format_func=lambda index: f"{index + 1}. {usable[index].name}",
        key=f"batch_pick_{revision}",
    )
    entry = usable[selection]
    if st.session_state.get(BATCH_ACTIVE) != selection:
        clear_review()
        st.session_state[BATCH_ACTIVE] = selection
    try:
        matches = Repository().duplicate_matches(entry.data, entry.digest)
    except (OSError, sqlite3.Error, StorageError):
        st.warning(
            "Existing receipt matches could not be checked. Save will check again."
        )
    else:
        if matches and selection not in saved:
            st.warning(
                f"Possible saved duplicate. Matching receipt IDs: {', '.join(str(match.id) for match in matches)}."
            )
    show_suggestions(entry.categories)
    render_review(
        entry.result,
        entry.digest,
        automatic_data=entry.data,
        saved_id=saved.get(selection),
        on_saved=lambda receipt_id: saved.__setitem__(selection, receipt_id),
    )


def _clear_batch_results():
    st.session_state.pop(BATCH, None)
    st.session_state.pop(BATCH_ACTIVE, None)
    clear_review()
