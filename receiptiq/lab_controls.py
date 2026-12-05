"""Validated parameter controls for the interactive lab."""

from dataclasses import replace

import streamlit as st

from receiptiq.detection import DetectionConfig
from receiptiq.lab_processing import INTERPOLATIONS, WORK_SIZE
from receiptiq.preprocessing import (
    Contrast,
    KernelShape,
    Morphology,
    Noise,
    Polarity,
    PreprocessingConfig,
    Threshold,
)

ODDS = list(range(3, 32, 2))
BLOCKS = list(range(3, 102, 2))


def image_controls(mode, key):
    first, second = st.columns(2)
    if mode == "Resize":
        interpolation = first.selectbox(
            "Interpolation", list(INTERPOLATIONS), index=3, key=f"{key}_interpolation"
        )
        preserve = second.checkbox(
            "Preserve aspect ratio", value=True, key=f"{key}_aspect"
        )
        target = first.slider(
            "Target long side (px)" if preserve else "Target width (px)",
            100,
            WORK_SIZE,
            400,
            key=f"{key}_target",
        )
        height = (
            None
            if preserve
            else second.slider(
                "Target height (px)", 100, WORK_SIZE, 400, key=f"{key}_height"
            )
        )
        return target, preserve, interpolation, height
    if mode == "Noise Reduction":
        method = first.selectbox(
            "Noise filter", (Noise.GAUSSIAN, Noise.MEDIAN), key=f"{key}_method"
        )
        kernel = second.select_slider(
            "Filter kernel size", options=ODDS, value=5, key=f"{key}_kernel"
        )
        sigma = (
            first.slider("Gaussian sigma", 0.0, 10.0, 0.0, 0.1, key=f"{key}_sigma")
            if method is Noise.GAUSSIAN
            else 0.0
        )
        companion = second.checkbox(
            "Compare the other filter", True, key=f"{key}_companion"
        )
        kind = st.selectbox(
            "Artificial noise",
            ["None", "Gaussian", "Salt and pepper"],
            key=f"{key}_noise",
        )
        noise = None
        if kind != "None":
            amount = (
                first.slider(
                    "Noise sigma", 0.0, 60.0, 16.0, 1.0, key=f"{key}_noise_sigma"
                )
                if kind == "Gaussian"
                else (
                    first.slider(
                        "Noise density (%)", 0, 30, 5, key=f"{key}_noise_density"
                    )
                    / 100
                )
            )
            seed = int(
                second.number_input(
                    "Noise random seed", 0, 999999, 42, key=f"{key}_seed"
                )
            )
            noise = (kind, amount, seed)
        return (
            PreprocessingConfig(
                noise=method, noise_kernel=kernel, gaussian_sigma=sigma
            ),
            noise,
            companion,
        )
    if mode == "Contrast Enhancement":
        method = first.selectbox(
            "Contrast method",
            (Contrast.EQUALIZE, Contrast.CLAHE),
            index=1,
            key=f"{key}_contrast",
        )
        compare = second.checkbox(
            "Show the other enhancement", True, key=f"{key}_other"
        )
        clip, grid = 2.0, 8
        if method is Contrast.CLAHE:
            clip = first.slider(
                "CLAHE clip limit", 0.1, 20.0, 2.0, 0.1, key=f"{key}_clip"
            )
            grid = second.slider("CLAHE tile grid side", 1, 32, 8, key=f"{key}_tiles")
        return PreprocessingConfig(
            contrast=method, clahe_clip_limit=clip, clahe_tiles=(grid, grid)
        ), compare
    morphology = mode == "Morphological Operations"
    method = first.selectbox(
        "Threshold method",
        list(Threshold)[1:],
        index=1 if morphology else 3,
        key=f"{key}_method",
    )
    polarity = second.selectbox(
        "Foreground polarity", list(Polarity), key=f"{key}_polarity"
    )
    cutoff = 128
    block, constant = 31, 7.0
    if method is Threshold.GLOBAL or (not morphology and method is not Threshold.OTSU):
        cutoff = first.slider("Global threshold", 0, 255, 128, key=f"{key}_cutoff")
    if method in (Threshold.ADAPTIVE_MEAN, Threshold.ADAPTIVE_GAUSSIAN):
        block = second.select_slider(
            "Adaptive block size", options=BLOCKS, value=31, key=f"{key}_block"
        )
        constant = first.slider(
            "Adaptive constant C", -50.0, 50.0, 7.0, 1.0, key=f"{key}_constant"
        )
    config = PreprocessingConfig(
        threshold=method,
        polarity=polarity,
        global_threshold=cutoff,
        adaptive_block=block,
        adaptive_c=constant,
    )
    if morphology:
        operation = first.selectbox(
            "Morphology operation",
            list(Morphology)[1:],
            index=2,
            key=f"{key}_operation",
        )
        shape = second.selectbox("Kernel shape", list(KernelShape), key=f"{key}_shape")
        kernel = first.select_slider(
            "Morphology kernel size", options=[1, *ODDS], value=3, key=f"{key}_size"
        )
        iterations = second.slider(
            "Morphology iterations", 1, 5, 1, key=f"{key}_iterations"
        )
        config = replace(
            config,
            morphology=operation,
            morphology_kernel=kernel,
            morphology_shape=shape,
            morphology_iterations=iterations,
        )
    return config


def canny_controls(key):
    left, right = st.columns(2)
    low, high = left.slider(
        "Canny threshold range", 0, 255, (40, 120), key=f"{key}_edges"
    )
    kernel = right.select_slider(
        "Canny smoothing kernel", options=ODDS, value=3, key=f"{key}_smooth"
    )
    sigma = right.slider(
        "Canny smoothing sigma", 0.0, 10.0, 0.0, 0.1, key=f"{key}_sigma"
    )
    return PreprocessingConfig(
        noise=Noise.GAUSSIAN,
        noise_kernel=kernel,
        gaussian_sigma=sigma,
        canny_low=int(low),
        canny_high=int(high),
    )


def detector_controls(key):
    with st.expander("Boundary detection settings"):
        left, right = st.columns(2)
        low, high = left.slider(
            "Detection thresholds", 0, 255, (40, 120), key=f"{key}_thresholds"
        )
        area = (
            left.slider("Minimum contour area (%)", 1, 95, 8, key=f"{key}_coverage")
            / 100
        )
        epsilon = (
            right.slider(
                "Polygon epsilon (% of perimeter)",
                0.1,
                8.0,
                2.0,
                0.1,
                key=f"{key}_epsilon",
            )
            / 100
        )
        score = right.slider(
            "Minimum geometric score", 0.0, 1.0, 0.70, 0.01, key=f"{key}_score"
        )
        close = left.select_slider(
            "Edge closing kernel", options=[1, 3, 5, 7, 9], value=3, key=f"{key}_close"
        )
    return DetectionConfig(
        canny_low=int(low),
        canny_high=int(high),
        min_coverage=area,
        epsilons=tuple(
            sorted({max(0.001, epsilon * 0.5), epsilon, min(0.08, epsilon * 1.75)})
        ),
        min_score=score,
        close_kernel=close,
        max_output_dimension=WORK_SIZE,
        max_output_pixels=WORK_SIZE**2,
    )
