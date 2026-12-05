"""Session-only OCR controls. Recognition runs exclusively on an explicit click."""

from dataclasses import asdict

import streamlit as st
from PIL import Image

from receiptiq.acquisition import AcquiredImage
from receiptiq.ocr import OCRSetupError, installed_languages
from receiptiq.ocr_candidates import (
    CORRECTED,
    ORIGINAL,
    candidate_names,
    compare_candidates,
    generate_candidates,
)
from receiptiq.preprocessing import Pixels, PreprocessingError, PreprocessingResult
from receiptiq.receipt_review_view import clear_review, render_review
from receiptiq.recognition import OCRConfig, OCRError, draw_word_boxes

STATE = "receipt_ocr_result"


def clear_ocr() -> None:
    st.session_state.pop(STATE, None)
    st.session_state.pop("scan_ocr_failed", None)
    clear_review()


def render_ocr(
    receipt: AcquiredImage,
    corrected: Pixels,
    geometry_key: object,
    processed: PreprocessingResult | None,
    preprocessing_key: object,
) -> None:
    """Display exact submitted pixels and genuine output without semantic extraction."""
    st.divider()
    st.subheader("Text recognition", anchor="scan-ocr")
    st.caption(
        "Local Tesseract OCR · Review the recognized text and extracted receipt."
    )
    try:
        languages = installed_languages()
    except OCRSetupError as exc:
        clear_ocr()
        st.session_state["scan_ocr_failed"] = True
        st.error(str(exc))
        return
    if not languages:
        clear_ocr()
        st.session_state["scan_ocr_failed"] = True
        st.error(
            "No text-recognition language is installed. Install English data locally."
        )
        return
    corrected_input = None if corrected is receipt.rgb else corrected
    processed_input = None if processed is None else processed.output.image
    options = candidate_names(
        corrected=corrected_input is not None, selected=processed_input is not None
    )
    # Default to the active corrected image, or the original when geometry is bypassed.
    default = CORRECTED if corrected_input is not None else ORIGINAL
    source = st.selectbox(
        "OCR source",
        options,
        index=options.index(default),
        key=f"scan_setting_ocr_source_{corrected_input is not None}_{processed_input is not None}",
    )
    first, second = st.columns(2)
    psm = first.selectbox(
        "OCR page segmentation", [3, 4, 6, 11], index=1, key="scan_setting_psm"
    )
    language = second.selectbox(
        "OCR language",
        languages,
        index=languages.index("eng") if "eng" in languages else 0,
        key="scan_setting_ocr_language",
    )
    compare = st.checkbox(
        "Compare OCR candidates", value=False, key="scan_setting_ocr_compare"
    )
    with st.expander("OCR settings"):
        low = st.slider(
            "Low-confidence threshold", 0, 100, 60, key="scan_setting_ocr_low"
        )
        timeout = st.number_input(
            "OCR timeout per candidate (seconds)",
            1,
            60,
            15,
            key="scan_setting_ocr_timeout",
        )
        count = st.number_input(
            "Maximum OCR candidates", 1, 6, 4, key="scan_setting_ocr_count"
        )
        overall = st.number_input(
            "OCR comparison budget (seconds)", 1, 120, 45, key="scan_setting_ocr_budget"
        )
        st.caption(
            "PSM 3: automatic · 4: column · 6: block · 11: sparse text. Engine: LSTM (OEM 1)."
        )
    # Preference order begins with the user-selected source; no ground truth is used.
    names = tuple(dict.fromkeys((source, *options)))[:count] if compare else (source,)
    if compare:
        st.caption("Candidates in execution order: " + " → ".join(names))
    config = OCRConfig(
        language=language,
        psm=psm,
        timeout=timeout,
        low_confidence=low,
        max_candidates=count if compare else 1,
        overall_timeout=overall,
    )
    metadata = receipt.metadata
    identity = (
        metadata.sha256,
        metadata.filename,
        metadata.source,
        geometry_key,
        preprocessing_key,
        source,
        config,
        names,
        count,
        compare,
    )
    saved = st.session_state.get(STATE)
    if saved is not None and saved[0] != identity:
        clear_ocr()
        saved = None
    run_column, reset_column = st.columns(2)
    run = run_column.button("Run OCR", type="primary")
    reset_column.button("Reset OCR result", on_click=clear_ocr)
    if run:
        clear_ocr()
        try:
            candidates = generate_candidates(
                receipt.rgb,
                corrected=corrected_input,
                selected=processed_input,
                names=names,
            )
            with st.spinner(
                "Comparing OCR candidates locally…"
                if compare
                else "Recognizing receipt text locally…"
            ):
                comparison = compare_candidates(candidates, config)
            saved = (identity, comparison)
            st.session_state[STATE] = saved
        except (OCRError, PreprocessingError) as exc:
            st.session_state["scan_ocr_failed"] = True
            st.error(str(exc))
            return
    if saved is None:
        st.caption("Run OCR to see the recognized text and word locations.")
        return
    comparison = saved[1]
    for warning in comparison.warnings:
        st.warning(warning)
    for result, _ in comparison.results:
        for error in result.errors:
            st.error(f"{result.source}: {error}")
        for warning in result.warnings:
            st.warning(f"{result.source}: {warning}")
    if compare:
        st.table(
            [
                {
                    "Candidate": result.source,
                    "Words": result.word_count,
                    "Mean confidence": result.mean_confidence,
                    "Median confidence": result.median_confidence,
                    "Heuristic score": round(score.score, 4),
                    "OCR time (ms)": round(result.timings_ms.get("tesseract", 0), 2),
                    "Status": "Recognized"
                    if result.success
                    else "Failed"
                    if result.errors
                    else "Empty",
                }
                for result, score in comparison.results
            ]
        )
    result, candidate = comparison.selected_result, comparison.selected
    st.caption(
        f"Candidate generation {comparison.generation_ms:.2f} ms · Total OCR comparison {comparison.total_ms:.2f} ms"
    )
    if result is None or candidate is None:
        return
    st.success("OCR complete")
    st.caption(
        f"Selected source: {candidate.name}. Heuristic preference combines confidence, bounded word count and text coverage; it is not guaranteed to be most accurate."
    )
    columns = st.columns(4)
    columns[0].metric("Recognized words", result.word_count)
    columns[1].metric(
        "Mean confidence",
        "Unavailable"
        if result.mean_confidence is None
        else f"{result.mean_confidence:.1f}",
    )
    columns[2].metric(
        "Median confidence",
        "Unavailable"
        if result.median_confidence is None
        else f"{result.median_confidence:.1f}",
    )
    columns[3].metric("Low-confidence words", result.low_confidence_count)
    st.caption(
        "Confidence is an engine score, not a probability or measured accuracy. Unknown confidence is excluded from statistics."
    )
    recognized, boxes = st.columns([6, 5], gap="large")
    with recognized.container(border=True):
        st.markdown("**Recognized text**")
        st.code(result.text, language=None, wrap_lines=True)
        st.download_button(
            "Download recognized text",
            result.text.encode("utf-8"),
            file_name="receiptiq-ocr.txt",
            mime="text/plain; charset=utf-8",
            on_click="ignore",
        )
    with boxes.container(border=True):
        st.markdown("**Word locations**")
        labels = st.checkbox("Show word confidence labels")
        overlay = Image.fromarray(
            draw_word_boxes(candidate.image, result, labels=labels)
        )
        overlay.thumbnail((1100, 900))
        st.image(
            overlay,
            caption=f"Word bounding boxes — {candidate.name} (green: higher confidence; red: low or unavailable)",
        )
    with st.expander("Structured words, lines and OCR timings"):
        st.dataframe([asdict(word) for word in result.words], hide_index=True)
        st.json(
            {
                "lines": [asdict(line) for line in result.lines],
                "configuration": asdict(result.config),
                "timings_ms": result.timings_ms,
                "candidate_scores": [
                    {"source": item.source, **asdict(score)}
                    for item, score in comparison.results
                ],
            }
        )
    render_review(result, receipt.metadata.sha256)
