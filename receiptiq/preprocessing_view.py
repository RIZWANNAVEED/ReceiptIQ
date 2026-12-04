"""Streamlit controls and session-scoped previews for receipt preprocessing."""

from enum import StrEnum

import streamlit as st
from PIL import Image

from receiptiq.acquisition import AcquiredImage
from receiptiq.ocr_view import clear_ocr
from receiptiq.preprocessing import (
    PRESETS,
    Contrast,
    Morphology,
    Noise,
    Pixels,
    PreprocessingConfig,
    PreprocessingError,
    PreprocessingResult,
    Threshold,
    preprocess,
)

RESULT_KEY = "receipt_preprocessing_result"
SETTINGS_VERSION_KEY = "receipt_preprocessing_settings_version"
VIEW_VERSION_KEY = "receipt_preprocessing_view_version"


def clear_preprocessing() -> None:
    """Discard processed pixels when their receipt is no longer active."""
    st.session_state.pop(RESULT_KEY, None)
    clear_ocr()


def _reset_settings() -> None:
    st.session_state[SETTINGS_VERSION_KEY] = (
        st.session_state.get(SETTINGS_VERSION_KEY, 0) + 1
    )
    clear_preprocessing()


def _choice[Option: StrEnum](label: str, default: Option, key: str) -> Option:
    choices = list(type(default))
    return st.selectbox(
        label, choices, index=choices.index(default), key=f"{key}_{label}"
    )


def _settings(preset: PreprocessingConfig, key: str) -> PreprocessingConfig:
    with st.expander("Algorithm settings"):
        first, second, third = st.columns(3, gap="medium")
        with first:
            resize = st.checkbox(
                "Limit image dimensions",
                preset.max_dimension is not None,
                key=f"{key}_resize",
            )
            max_dimension = st.number_input(
                "Maximum dimension (px)",
                1,
                10_000,
                preset.max_dimension or 1600,
                key=f"{key}_max",
                disabled=not resize,
            )
            grayscale = st.checkbox(
                "Convert RGB to grayscale", preset.grayscale, key=f"{key}_gray"
            )
            if not grayscale:
                st.caption(
                    "Enable grayscale to adjust intensity filters, thresholding, and Canny."
                )
                return PreprocessingConfig(
                    max_dimension=max_dimension if resize else None, grayscale=False
                )
            noise = _choice("Noise reduction", preset.noise, key)
            kernel = preset.noise_kernel
            sigma = preset.gaussian_sigma
            if noise is not Noise.NONE:
                kernel = st.number_input(
                    "Noise kernel", 3, 31, kernel, step=2, key=f"{key}_noise"
                )
            if noise is Noise.GAUSSIAN:
                sigma = st.number_input(
                    "Gaussian sigma", 0.0, 20.0, sigma, step=0.1, key=f"{key}_sigma"
                )

        with second:
            contrast = _choice("Contrast enhancement", preset.contrast, key)
            clip, tiles = preset.clahe_clip_limit, preset.clahe_tiles
            if contrast is Contrast.CLAHE:
                clip = st.number_input(
                    "CLAHE clip limit", 0.1, 20.0, clip, key=f"{key}_clip"
                )
                tile_cols = st.number_input(
                    "CLAHE tile columns", 1, 32, tiles[0], key=f"{key}_tile_cols"
                )
                tile_rows = st.number_input(
                    "CLAHE tile rows", 1, 32, tiles[1], key=f"{key}_tile_rows"
                )
                tiles = (tile_cols, tile_rows)
            threshold = _choice("Threshold method", preset.threshold, key)
            cutoff, block, constant = (
                preset.global_threshold,
                preset.adaptive_block,
                preset.adaptive_c,
            )
            polarity = preset.polarity
            if threshold is Threshold.GLOBAL:
                cutoff = st.number_input(
                    "Global threshold", 0, 255, cutoff, key=f"{key}_threshold"
                )
            if threshold in (Threshold.ADAPTIVE_MEAN, Threshold.ADAPTIVE_GAUSSIAN):
                block = st.number_input(
                    "Adaptive block size", 3, 101, block, step=2, key=f"{key}_block"
                )
                constant = st.number_input(
                    "Adaptive C", -50.0, 50.0, constant, key=f"{key}_c"
                )
            if threshold is not Threshold.NONE:
                polarity = _choice("Binary polarity", preset.polarity, key)

        with third:
            morphology = Morphology.NONE
            morph_kernel, shape, iterations = (
                preset.morphology_kernel,
                preset.morphology_shape,
                preset.morphology_iterations,
            )
            if threshold is not Threshold.NONE:
                morphology = _choice("Morphology", preset.morphology, key)
            if morphology is not Morphology.NONE:
                morph_kernel = st.number_input(
                    "Morphology kernel",
                    1,
                    31,
                    morph_kernel,
                    step=2,
                    key=f"{key}_morph_kernel",
                )
                shape = _choice("Kernel shape", preset.morphology_shape, key)
                iterations = st.number_input(
                    "Morphology iterations", 1, 5, iterations, key=f"{key}_iterations"
                )
            canny = st.checkbox(
                "Generate Canny edge map", preset.canny, key=f"{key}_canny"
            )
            low, high, edge_source = (
                preset.canny_low,
                preset.canny_high,
                preset.edge_source,
            )
            if canny:
                low = st.number_input(
                    "Canny lower threshold", 0, 254, low, key=f"{key}_canny_low"
                )
                high = st.number_input(
                    "Canny upper threshold", 1, 255, high, key=f"{key}_canny_high"
                )
                edge_source = _choice("Canny input", preset.edge_source, key)

    return PreprocessingConfig(
        max_dimension=max_dimension if resize else None,
        noise=noise,
        noise_kernel=kernel,
        gaussian_sigma=sigma,
        contrast=contrast,
        clahe_clip_limit=clip,
        clahe_tiles=tiles,
        threshold=threshold,
        global_threshold=cutoff,
        adaptive_block=block,
        adaptive_c=constant,
        polarity=polarity,
        morphology=morphology,
        morphology_kernel=morph_kernel,
        morphology_shape=shape,
        morphology_iterations=iterations,
        canny=canny,
        canny_low=low,
        canny_high=high,
        edge_source=edge_source,
    )


def _preview(pixels: Pixels) -> Image.Image:
    image = Image.fromarray(pixels)
    image.thumbnail((520, 570), Image.Resampling.LANCZOS)
    return image


def _show_result(result: PreprocessingResult) -> None:
    st.success("Preprocessing complete")
    info = result.output_info
    st.caption(
        f"Total {result.total_ms:.2f} ms · Final {result.output.name.value} · "
        f"{info.width} × {info.height} px · {info.channels} channel(s) · {info.dtype}"
    )
    stages = {stage.name.value: stage for stage in result.stages}
    names = list(stages)
    selected = st.selectbox(
        "Intermediate stage",
        names,
        index=names.index(result.output.name.value),
        key=f"preprocessing_stage_{st.session_state[VIEW_VERSION_KEY]}",
    )
    before, after = st.columns(2, gap="large")
    before.image(
        _preview(result.stages[0].image),
        caption="Preprocessing input",
        width="content",
        output_format="PNG",
    )
    after.image(
        _preview(stages[selected].image),
        caption=selected,
        width="content",
        output_format="PNG",
    )
    with st.expander("Applied algorithms and timings"):
        st.table(
            [
                {
                    "Stage": stage.name.value,
                    "Image": f"{stage.info.width} × {stage.info.height} · {stage.info.channels} ch · {stage.info.dtype}",
                    "Time (ms)": "Input"
                    if stage.elapsed_ms is None
                    else f"{stage.elapsed_ms:.3f}",
                    "Settings": ", ".join(
                        f"{name.replace('_', ' ')} = {value}"
                        for name, value in stage.parameters
                    ),
                }
                for stage in result.stages
            ]
        )
        if result.skipped:
            st.caption("Skipped stages · " + ", ".join(result.skipped))


def render_preprocessing(
    receipt: AcquiredImage, image: Pixels | None = None, geometry_key: object = None
) -> tuple[PreprocessingResult | None, object]:
    """Configure and process the current receipt without keeping stale results."""
    st.divider()
    st.subheader("Preprocessing", anchor="scan-enhance")
    st.caption("Try a preset to improve contrast or remove noise before OCR.")
    preset_column, reset_column = st.columns([3, 2], vertical_alignment="bottom")
    with preset_column:
        preset = st.selectbox(
            "Preprocessing preset",
            list(PRESETS),
            index=1,
            key="receipt_preprocessing_preset",
            on_change=_reset_settings,
        )
    reset_column.button("Reset preprocessing settings", on_click=_reset_settings)
    version = st.session_state.get(SETTINGS_VERSION_KEY, 0)
    try:
        config = _settings(PRESETS[preset], f"preprocess_{version}")
    except PreprocessingError as exc:
        clear_preprocessing()
        st.error(str(exc))
        return None, ("invalid", version)

    metadata = receipt.metadata
    identity = (
        metadata.sha256,
        metadata.filename,
        metadata.source,
        config,
        geometry_key,
    )
    saved = st.session_state.get(RESULT_KEY)
    if saved is not None and saved[0] != identity:
        clear_preprocessing()
        saved = None
    if st.button("Process image", type="primary"):
        try:
            with st.spinner("Enhancing the receipt image…"):
                output = preprocess(receipt.rgb if image is None else image, config)
        except PreprocessingError as exc:
            clear_preprocessing()
            st.error(str(exc))
            return None, ("failed", identity)
        saved = (identity, output)
        st.session_state[RESULT_KEY] = saved
        st.session_state[VIEW_VERSION_KEY] = (
            st.session_state.get(VIEW_VERSION_KEY, 0) + 1
        )
    if saved is not None:
        _show_result(saved[1])
    return (None if saved is None else saved[1]), (
        identity,
        st.session_state.get(VIEW_VERSION_KEY, 0),
    )
