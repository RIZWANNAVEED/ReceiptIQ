"""Verify OpenCV pixel behavior, stage metadata, and configuration validation."""

import numpy as np
import pytest

from receiptiq.preprocessing import (
    PRESETS,
    Contrast,
    EdgeSource,
    KernelShape,
    Morphology,
    Noise,
    Polarity,
    PreprocessingConfig,
    PreprocessingError,
    StageName,
    Threshold,
    apply_morphology,
    canny_edges,
    enhance_contrast,
    preprocess,
    reduce_noise,
    resize_image,
    threshold_image,
    to_grayscale,
)


@pytest.mark.parametrize(
    ("shape", "expected"),
    [((80, 200, 3), (40, 100, 3)), ((200, 80, 3), (100, 40, 3)), ((1, 200), (1, 100))],
)
def test_resize_preserves_proportions_and_limits_long_side(shape, expected):
    image = np.full(shape, 129, dtype=np.uint8)
    resized = resize_image(image, 100)
    assert resized.shape == expected
    assert resized.dtype == np.uint8
    assert np.all(resized == 129)


def test_small_images_are_reused_without_upscaling():
    image = np.zeros((50, 75, 3), dtype=np.uint8)
    assert resize_image(image, 1600) is image


def test_grayscale_distinguishes_red_green_and_blue():
    rgb = np.array([[[255, 0, 0], [0, 255, 0], [0, 0, 255]]], dtype=np.uint8)
    gray = to_grayscale(rgb)
    assert gray.tolist() == [[76, 150, 29]]
    assert gray.ndim == 2
    assert gray.dtype == np.uint8
    assert to_grayscale(gray) is gray


def test_gaussian_and_median_have_different_impulse_responses():
    gray = np.zeros((9, 9), dtype=np.uint8)
    gray[4, 4] = 255
    gaussian = reduce_noise(gray, PreprocessingConfig(noise=Noise.GAUSSIAN))
    median = reduce_noise(gray, PreprocessingConfig(noise=Noise.MEDIAN))
    assert 0 < gaussian[4, 3] < gaussian[4, 4] < 255
    assert not median.any()
    assert reduce_noise(gray, PreprocessingConfig()) is gray
    assert gray[4, 4] == 255


def test_histogram_equalization_stretches_four_levels():
    gray = np.tile(np.array([48, 96, 144, 192], dtype=np.uint8), (32, 8))
    equalized = enhance_contrast(gray, PreprocessingConfig(contrast=Contrast.EQUALIZE))
    assert np.unique(equalized).tolist() == [0, 85, 170, 255]
    assert enhance_contrast(gray, PreprocessingConfig()) is gray


def test_clahe_remaps_low_contrast_neighborhoods():
    gray = np.tile(np.arange(100, 132, dtype=np.uint8), (32, 1))
    clahe = enhance_contrast(
        gray,
        PreprocessingConfig(
            contrast=Contrast.CLAHE, clahe_tiles=(2, 2), clahe_clip_limit=2
        ),
    )
    assert clahe.dtype == np.uint8
    assert clahe.shape == gray.shape
    assert np.ptp(clahe) > np.ptp(gray)
    assert not np.array_equal(clahe, gray)


def test_global_threshold_includes_equality_and_handles_polarity():
    gray = np.array([[0, 127, 128, 129, 255]], dtype=np.uint8)
    config = PreprocessingConfig(threshold=Threshold.GLOBAL, global_threshold=128)
    binary, cutoff = threshold_image(gray, config)
    assert cutoff == 128.0
    assert binary.tolist() == [[0, 0, 0, 255, 255]]
    negative, _ = threshold_image(
        gray,
        PreprocessingConfig(threshold=Threshold.GLOBAL, polarity=Polarity.LIGHT_TEXT),
    )
    np.testing.assert_array_equal(negative, 255 - binary)
    assert threshold_image(gray, PreprocessingConfig())[0] is gray


def test_otsu_records_a_cutoff_between_two_intensity_groups():
    gray = np.full((60, 80), 220, dtype=np.uint8)
    gray[:, :40] = 20
    result = preprocess(gray, PreprocessingConfig(threshold=Threshold.OTSU))
    cutoff = dict(result.output.parameters)["selected_threshold"]
    assert 20 <= cutoff < 220
    assert np.all(result.output.image[:, :40] == 0)
    assert np.all(result.output.image[:, 40:] == 255)


@pytest.mark.parametrize(
    "method", [Threshold.ADAPTIVE_MEAN, Threshold.ADAPTIVE_GAUSSIAN]
)
def test_adaptive_threshold_identifies_dark_marks_on_uneven_background(method):
    gray = np.full((65, 80), 215, dtype=np.uint8)
    gray[:, :40] = 80
    gray[27:32, 18:23] = 40
    gray[27:32, 58:63] = 175
    binary, cutoff = threshold_image(
        gray, PreprocessingConfig(threshold=method, adaptive_block=21, adaptive_c=7.0)
    )
    assert cutoff is None
    assert binary[29, 20] == binary[29, 60] == 0
    assert binary[17, 20] == binary[17, 60] == 255
    assert np.unique(binary).tolist() == [0, 255]


@pytest.mark.parametrize("polarity", list(Polarity))
@pytest.mark.parametrize(
    ("operation", "count"),
    [
        (Morphology.ERODE, 1),
        (Morphology.DILATE, 25),
        (Morphology.OPEN, 9),
        (Morphology.CLOSE, 9),
    ],
)
def test_morphology_operates_on_text_foreground(operation, count, polarity):
    text, paper = (0, 255) if polarity is Polarity.DARK_TEXT else (255, 0)
    binary = np.full((17, 17), paper, dtype=np.uint8)
    binary[7:10, 7:10] = text
    if operation is Morphology.OPEN:
        binary[3, 3] = text
    if operation is Morphology.CLOSE:
        binary[8, 8] = paper
    copy = binary.copy()

    output = apply_morphology(
        binary,
        PreprocessingConfig(
            threshold=Threshold.GLOBAL, morphology=operation, polarity=polarity
        ),
    )
    assert np.count_nonzero(output == text) == count
    assert output[8, 8] == text
    np.testing.assert_array_equal(binary, copy)


@pytest.mark.parametrize(
    ("shape", "iterations", "count"),
    [
        (KernelShape.RECTANGLE, 2, 25),
        (KernelShape.CROSS, 2, 13),
        (KernelShape.ELLIPSE, 1, 5),
    ],
)
def test_morphology_kernel_shape_and_iterations(shape, iterations, count):
    binary = np.full((15, 15), 255, dtype=np.uint8)
    binary[7, 7] = 0
    output = apply_morphology(
        binary,
        PreprocessingConfig(
            threshold=Threshold.GLOBAL,
            morphology=Morphology.DILATE,
            morphology_shape=shape,
            morphology_iterations=iterations,
        ),
    )
    assert np.count_nonzero(output == 0) == count


def test_canny_marks_rectangle_boundaries_and_ignores_flat_pixels():
    gray = np.zeros((64, 64), dtype=np.uint8)
    gray[15:49, 15:49] = 220
    edges = canny_edges(gray, PreprocessingConfig(canny=True))
    assert np.unique(edges).tolist() == [0, 255]
    assert np.count_nonzero(edges[14:16, 17:45]) >= 25
    assert not edges[18:45, 18:45].any()
    assert not canny_edges(np.zeros_like(gray), PreprocessingConfig(canny=True)).any()


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"max_dimension": 0}, "Maximum dimension"),
        ({"grayscale": 1}, "switches"),
        ({"noise": "Gaussian"}, "Noise method"),
        ({"noise_kernel": 4}, "Noise kernel"),
        ({"noise_kernel": 51}, "Noise kernel"),
        ({"gaussian_sigma": float("nan")}, "Gaussian sigma"),
        ({"gaussian_sigma": 10**1000}, "Gaussian sigma"),
        ({"clahe_clip_limit": 0}, "CLAHE clip"),
        ({"clahe_tiles": (0, 1)}, "CLAHE tile"),
        ({"clahe_tiles": (8,)}, "CLAHE tiles"),
        ({"global_threshold": 256}, "Global threshold"),
        ({"adaptive_block": 8}, "Adaptive block"),
        ({"adaptive_c": float("inf")}, "Adaptive C"),
        ({"morphology_kernel": 2}, "Morphology kernel"),
        ({"morphology_iterations": 6}, "Morphology iterations"),
        ({"morphology": Morphology.CLOSE}, "binary threshold"),
        ({"canny_low": 150, "canny_high": 150}, "below the upper"),
        ({"canny_high": 256}, "Canny upper threshold"),
        ({"grayscale": False, "canny": True}, "Enable grayscale"),
    ],
)
def test_invalid_config_is_reported(kwargs, message):
    with pytest.raises(PreprocessingError, match=message):
        PreprocessingConfig(**kwargs)


@pytest.mark.parametrize(
    "image",
    [
        np.zeros((0, 5), dtype=np.uint8),
        np.zeros((5, 5, 4), dtype=np.uint8),
        np.ones((5, 5), dtype=float),
    ],
)
def test_invalid_image_formats_are_rejected(image):
    with pytest.raises(PreprocessingError):
        preprocess(image)


@pytest.mark.parametrize(
    ("name", "stages", "output"),
    [
        ("Original", [], StageName.ORIGINAL),
        (
            "Standard printed receipt",
            [StageName.GRAYSCALE, StageName.DENOISED, StageName.THRESHOLDED],
            StageName.THRESHOLDED,
        ),
        (
            "Uneven lighting",
            [StageName.GRAYSCALE, StageName.CONTRAST, StageName.THRESHOLDED],
            StageName.THRESHOLDED,
        ),
        (
            "Noisy receipt",
            [StageName.GRAYSCALE, StageName.DENOISED, StageName.THRESHOLDED],
            StageName.THRESHOLDED,
        ),
        (
            "Edge detection",
            [StageName.GRAYSCALE, StageName.DENOISED, StageName.EDGES],
            StageName.DENOISED,
        ),
    ],
)
def test_preset_stage_availability(name, stages, output):
    image = np.full((70, 75, 3), 240, dtype=np.uint8)
    result = preprocess(image, PRESETS[name])
    assert [stage.name for stage in result.stages] == [StageName.ORIGINAL, *stages]
    assert result.output.name is output
    assert (result.edges is not None) == (name == "Edge detection")
    assert StageName.RESIZED in result.skipped
    assert np.shares_memory(result.stages[0].image, image)
    assert not result.stages[0].image.flags.writeable
    assert image.flags.writeable


def test_full_pipeline_keeps_input_and_records_measured_stages():
    rng = np.random.default_rng(12)
    rgb = rng.integers(0, 256, (120, 160, 3), dtype=np.uint8)
    original = rgb.copy()
    config = PreprocessingConfig(
        max_dimension=80,
        noise=Noise.MEDIAN,
        contrast=Contrast.CLAHE,
        threshold=Threshold.ADAPTIVE_MEAN,
        morphology=Morphology.OPEN,
        canny=True,
        edge_source=EdgeSource.DENOISED,
    )
    result = preprocess(rgb, config)
    assert not result.skipped
    assert result.input_info.width == 160
    assert result.input_info.height == 120
    assert result.input_info.channels == 3
    assert result.output_info.width == 80
    assert result.output_info.height == 60
    assert result.output_info.channels == 1
    assert result.output_info.dtype == "uint8"
    assert not result.output.image.flags.writeable
    assert result.output.name is StageName.MORPHOLOGY
    assert result.edges is not None
    assert not np.shares_memory(result.edges.image, result.output.image)
    assert dict(result.edges.parameters)["source"] == "Denoised"
    durations = [stage.elapsed_ms for stage in result.stages[1:]]
    assert result.stages[0].elapsed_ms is None
    assert all(duration > 0 for duration in durations)
    assert result.total_ms >= sum(durations)
    np.testing.assert_array_equal(rgb, original)


def test_existing_grayscale_skips_conversion_and_canny_uses_available_gray():
    gray = np.zeros((30, 45), dtype=np.uint8)
    result = preprocess(
        gray, PreprocessingConfig(canny=True, edge_source=EdgeSource.DENOISED)
    )
    assert result.output.name is StageName.ORIGINAL
    assert StageName.GRAYSCALE in result.skipped
    assert dict(result.edges.parameters)["source"] == "Grayscale"
