"""Session-scoped automatic and manual receipt correction controls."""

from time import perf_counter_ns

import numpy as np
import streamlit as st
from PIL import Image

from receiptiq.acquisition import AcquiredImage
from receiptiq.detection import DetectionConfig, corner_overlay, detect_receipt
from receiptiq.geometry import GeometryError, deskew_receipt, warp_receipt
from receiptiq.preprocessing_view import clear_preprocessing

STATE = "receipt_geometry"
VERSION = "receipt_geometry_version"


def clear_detection() -> None:
    st.session_state.pop(STATE, None)
    clear_preprocessing()


def _reset_detection() -> None:
    st.session_state[VERSION] = st.session_state.get(VERSION, 0) + 1
    clear_detection()


def _preview(pixels):
    image = Image.fromarray(pixels)
    image.thumbnail((480, 440))
    return image


def render_detection(receipt: AcquiredImage):
    """Return the selected RGB image and a revision token for dependent preprocessing."""
    st.divider()
    st.subheader("Receipt boundary correction", anchor="scan-correct")
    st.caption(
        "Use this optional step to straighten receipts photographed at an angle."
    )
    version = st.session_state.get(VERSION, 0)
    with st.expander("Detection settings"):
        left, right = st.columns(2)
        limit = left.number_input(
            "Detection maximum dimension",
            100,
            2000,
            1000,
            key=f"detect_limit_{version}",
        )
        low = left.number_input(
            "Detection Canny lower", 0, 254, 40, key=f"detect_low_{version}"
        )
        high = left.number_input(
            "Detection Canny upper", 1, 255, 120, key=f"detect_high_{version}"
        )
        coverage = right.number_input(
            "Minimum receipt coverage",
            0.01,
            0.95,
            0.08,
            key=f"detect_coverage_{version}",
        )
        closing = right.number_input(
            "Edge closing kernel", 1, 9, 3, step=2, key=f"detect_close_{version}"
        )
        deskew = right.checkbox(
            "Enable conservative deskew", key=f"detect_deskew_{version}"
        )
        angle = right.number_input(
            "Maximum deskew angle", 0.1, 15.0, 8.0, key=f"detect_angle_{version}"
        )

    metadata = receipt.metadata
    try:
        config = DetectionConfig(
            max_dimension=limit,
            canny_low=low,
            canny_high=high,
            min_coverage=coverage,
            close_kernel=closing,
            deskew=deskew,
            max_skew_angle=angle,
        )
    except ValueError as exc:
        clear_detection()
        st.error(str(exc))
        return receipt.rgb, (
            "invalid",
            version,
            limit,
            low,
            high,
            coverage,
            closing,
            deskew,
            angle,
        )

    identity = (metadata.sha256, metadata.filename, metadata.source, config)
    saved = st.session_state.get(STATE)
    if saved is not None and saved["identity"] != identity:
        clear_detection()
        saved = None

    first, second = st.columns(2)
    detect = first.button("Detect receipt", type="primary")
    second.button("Reset boundary correction", on_click=_reset_detection)
    if detect:
        clear_preprocessing()
        with st.spinner("Detecting and correcting the receipt boundary…"):
            result = detect_receipt(receipt.rgb, config)
        revision = st.session_state.get("geometry_revision", 0) + 1
        st.session_state["geometry_revision"] = revision
        saved = {
            "identity": identity,
            "result": result,
            "manual": None,
            "revision": revision,
            "manual_version": 0,
        }
        st.session_state[STATE] = saved
    if saved is None:
        st.caption("Run detection to inspect boundaries or enter four corners.")
        return receipt.rgb, ("original", identity, version)

    result = saved["result"]
    if result.success:
        st.success("Automatic boundary detected")
        st.caption(f"Geometric quality {result.quality_score:.3f} · heuristic score")
    else:
        st.warning("Automatic detection unsuccessful — using original image")
    for warning in result.warnings:
        st.caption(warning)
    st.caption(f"Total geometric processing {result.timings_ms['total']:.2f} ms")
    stages = st.selectbox("Detection visualization", list(result.visualizations))
    st.image(_preview(result.visualizations[stages]), caption=stages)
    with st.expander("Candidate scores and timing details"):
        st.json(result.timings_ms)
        st.table(
            [
                {
                    "Score": c.score,
                    "Coverage": c.coverage,
                    "Area agreement": c.agreement,
                    "Edge support": c.edge_support,
                    "Weakest side": c.weakest_side,
                    "Rejection": ", ".join(c.reasons),
                    "Epsilon": c.epsilon,
                }
                for c in result.candidates
            ]
        )
        for rejection in result.rejections:
            st.caption(rejection)

    width, height = result.original_size
    defaults = result.corners
    if defaults is None:
        defaults = np.array(
            [[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]],
            np.float32,
        )
    with st.expander("Manual corner correction"):
        st.caption(
            "Coordinates use original pixels. Corners 1–4 follow the receipt perimeter."
        )
        if st.button("Reset to automatic corners"):
            saved["manual_version"] += 1
            saved["manual"] = None
            clear_preprocessing()
        key = f"{saved['revision']}_{saved['manual_version']}"
        points = []
        for index, point in enumerate(defaults):
            x_column, y_column = st.columns(2)
            x = x_column.number_input(
                f"Corner {index + 1} x",
                0.0,
                float(width - 1),
                float(point[0]),
                key=f"corner_x_{index}_{key}",
            )
            y = y_column.number_input(
                f"Corner {index + 1} y",
                0.0,
                float(height - 1),
                float(point[1]),
                key=f"corner_y_{index}_{key}",
            )
            points.append([x, y])
        manual_identity = tuple(tuple(point) for point in points)
        if saved["manual"] is not None and saved["manual"][0] != manual_identity:
            saved["manual"] = None
            clear_preprocessing()
        # Draw only a small display copy, keeping the source untouched.
        preview = _preview(receipt.rgb)
        scale = np.array(preview.size) / np.array([width, height])
        overlay = corner_overlay(
            np.asarray(preview), np.asarray(points, np.float32) * scale
        )
        st.image(overlay, caption="Numbered manual corners")
        if st.button("Apply manual corners"):
            clear_preprocessing()
            try:
                start = perf_counter_ns()
                warp = warp_receipt(
                    receipt.rgb,
                    np.asarray(points, np.float32),
                    max_dimension=config.max_output_dimension,
                    max_pixels=config.max_output_pixels,
                )
                corrected = warp.image
                skew = None
                if config.deskew:
                    skew = deskew_receipt(corrected, config.max_skew_angle)
                    corrected = skew.image
                saved["manual"] = (
                    manual_identity,
                    corrected,
                    warp,
                    skew,
                    (perf_counter_ns() - start) / 1e6,
                )
            except GeometryError as exc:
                saved["manual"] = None
                st.error(str(exc))

    manual = saved["manual"]
    corrected = result.corrected if manual is None else manual[1]
    warp = result.warp if manual is None else manual[2]
    skew = result.deskew if manual is None else manual[3]
    if manual is not None:
        st.success("Manual perspective correction applied")
        st.caption(f"Manual correction {manual[4]:.2f} ms")
    if warp is not None:
        before, after = st.columns(2)
        before.image(_preview(receipt.rgb), caption="Original photograph")
        after.image(_preview(warp.image), caption="Perspective-corrected receipt")
    if skew is not None:
        st.caption(f"Deskew estimate {skew.angle:.2f}° · {skew.reason}")
        if skew.applied:
            st.image(_preview(skew.image), caption="Deskewed receipt")

    use_original = st.checkbox(
        "Bypass boundary correction", key=f"bypass_{saved['revision']}"
    )
    if use_original:
        return receipt.rgb, ("original", identity, saved["revision"], manual_identity)
    token = (identity, saved["revision"], manual_identity, manual is not None)
    st.caption(
        "The preprocessing controls below use the corrected image when correction succeeds."
    )
    return corrected, token
