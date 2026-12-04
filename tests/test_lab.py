"""Verify the lab with known pixel values, synthetic scenes and real local OCR."""

import io
from dataclasses import replace

import cv2
import numpy as np
import pytest
from PIL import Image

from receiptiq.geometry import GeometryError
from receiptiq.lab_ocr import (
    add_pipeline_ocr,
    comparison_png,
    csv_data,
    png_data,
    run_trials,
    trial_evidence,
)
from receiptiq.lab_processing import (
    add_noise,
    binary_experiment,
    channels,
    complete_pipeline,
    contrast_experiment,
    deskew_experiment,
    edges_experiment,
    filter_experiment,
    geometry_details,
    histogram,
    inspect_pixel,
    lab_detect,
    manual_warp,
    profile_experiment,
    resize_experiment,
    size,
)
from receiptiq.lab_sources import LINE_FIXTURE, load_sample
from receiptiq.preprocessing import (
    Contrast,
    Morphology,
    Noise,
    Polarity,
    PreprocessingConfig,
    Threshold,
)


@pytest.fixture(scope="module")
def grocery():
    return load_sample("Receipt · Grocery")


def test_color_coordinates_and_histogram():
    pixels = np.array(
        [[[255, 0, 0], [0, 255, 0]], [[0, 0, 255], [255, 0, 0]]], dtype=np.uint8
    )
    assert channels(pixels)["Red"].tolist() == [[255, 0], [0, 255]]
    assert inspect_pixel(pixels, 0, 1)[:2] == ((0, 0, 255), 29)
    assert inspect_pixel(pixels, 0, 0)[:2] == ((255, 0, 0), 76)
    with pytest.raises(ValueError, match="inside"):
        inspect_pixel(pixels, 2, 1)
    rgb = histogram(pixels, rgb=True)
    assert [rgb[name][255] for name in ("Red", "Green", "Blue")] == [2, 1, 1]
    assert [h.sum() for h in rgb.values()] == [4, 4, 4]
    gray = histogram(pixels)["Gray"]
    assert gray.sum() == 4 and gray[76] == 2 and gray[150] == 1


@pytest.mark.parametrize(
    "interpolation", ["Nearest neighbor", "Bilinear", "Bicubic", "Area"]
)
def test_resize_and_bound(interpolation):
    image = np.zeros((80, 120, 3), np.uint8)
    result = resize_experiment(image, 60, True, interpolation)
    assert size(result.after) == (60, 40)
    assert result.details["Pixel-count change"] == -7200
    assert result.frames[0].ms > 0
    assert size(resize_experiment(image, 60, False, interpolation, 30).after) == (
        60,
        30,
    )
    with pytest.raises(ValueError, match="1600"):
        resize_experiment(image, 1601, True, interpolation)


@pytest.mark.parametrize("kind, amount", [("Gaussian", 20), ("Salt and pepper", 0.2)])
def test_noise_is_deterministic_and_preserves_source(kind, amount):
    image = np.full((40, 60, 3), 120, np.uint8)
    a = add_noise(image, kind, amount, 21)
    np.testing.assert_array_equal(a, add_noise(image, kind, amount, 21))
    assert not np.array_equal(a, add_noise(image, kind, amount, 22))
    assert (image == 120).all()
    if kind == "Salt and pepper":
        assert set(np.unique(a)) == {0, 120, 255}


def test_gaussian_and_median_of_an_impulse():
    impulse = np.zeros((33, 33), np.uint8)
    impulse[16, 16] = 255
    result = filter_experiment(
        impulse,
        PreprocessingConfig(noise=Noise.GAUSSIAN, noise_kernel=5),
        companion=True,
    )
    weights = np.asarray(result.kernel)
    assert weights.shape == (5, 5)
    assert weights.sum() == pytest.approx(1)
    assert weights[2, 2] > weights[0, 0]
    assert 0 < result.after[16, 16] < 255 and result.after[15, 16] > 0
    assert not result.alt.any() and impulse[16, 16] == 255


def test_contrast_matches_both_real_algorithms():
    gray = np.tile(np.arange(100, 148, dtype=np.uint8), (60, 1))
    result = contrast_experiment(
        gray, PreprocessingConfig(contrast=Contrast.CLAHE), compare=True
    )
    np.testing.assert_array_equal(
        result.after, cv2.createCLAHE(2.0, (8, 8)).apply(gray)
    )
    np.testing.assert_array_equal(result.alt, cv2.equalizeHist(gray))
    assert np.ptp(result.alt) > np.ptp(gray)
    assert all(frame.ms > 0 for frame in result.frames)


def test_otsu_cutoff_polarity_and_adaptive_comparison():
    image = np.full((48, 64), 200, np.uint8)
    image[:, :32] = 30
    otsu = binary_experiment(image, PreprocessingConfig(threshold=Threshold.OTSU))
    assert otsu.cutoff == 30
    assert otsu.details["Foreground proportion"] == 0.5
    assert tuple(otsu.after[0, (0, -1)]) == (0, 255)
    for mode in (Threshold.ADAPTIVE_MEAN, Threshold.ADAPTIVE_GAUSSIAN):
        config = PreprocessingConfig(threshold=mode, adaptive_block=11, adaptive_c=4)
        result = binary_experiment(image, config)
        assert result.cutoff is None
        assert result.frames[0].settings["block_size"] == 11
        assert set(np.unique(result.after)) == {0, 255}
        np.testing.assert_array_equal(result.alt, otsu.after)


@pytest.mark.parametrize("polarity", list(Polarity))
@pytest.mark.parametrize(
    "operation, delta", [(Morphology.ERODE, -16), (Morphology.DILATE, 24)]
)
def test_morphology_visualizes_actual_kernel_and_foreground_change(
    polarity, operation, delta
):
    image = np.full((31, 31), 255, np.uint8)
    image[13:18, 13:18] = 0
    result = binary_experiment(
        image,
        PreprocessingConfig(
            threshold=Threshold.GLOBAL, morphology=operation, polarity=polarity
        ),
    )
    assert result.kernel == [[1] * 3] * 3
    assert result.details["Foreground intensity"] == (
        0 if polarity is Polarity.DARK_TEXT else 255
    )
    assert result.details["Foreground pixel change"] == delta


def test_canny_contours_and_source_coordinates():
    scene = load_sample("Geometry · Perspective")
    image = scene.receipt.rgb
    edges = edges_experiment(image, PreprocessingConfig(noise=Noise.GAUSSIAN))
    assert edges.details["Edge pixels"] == np.count_nonzero(edges.after) > 0
    assert (
        edges.details["Edge density"]
        == np.count_nonzero(edges.after) / edges.after.size
    )
    detection = lab_detect(image)
    assert detection.warp is not None
    assert detection.contour_count > detection.eligible_contour_count > 0
    assert {
        "Canny edges",
        "Contours",
        "Selected corners",
    } <= detection.visualizations.keys()
    warp = detection.warp
    output = geometry_details(warp, image)
    mapped = cv2.perspectiveTransform(warp.corners[None], warp.matrix)[0]
    np.testing.assert_allclose(
        mapped, output["Destination corners TL, TR, BR, BL"], atol=0.001
    )
    assert output["Source size"] == size(image)
    with pytest.raises(GeometryError):
        manual_warp(image, np.zeros((4, 2), np.float32))


def test_deskew_shows_real_hough_evidence_and_declines_blank_input():
    image = load_sample(LINE_FIXTURE).receipt.rgb
    skew = deskew_experiment(image, 8.0)
    assert skew.details["Eligible interior segments"] >= 5
    assert abs(skew.details["Applied correction (degrees)"]) == pytest.approx(
        4, abs=0.7
    )
    assert not np.array_equal(image, skew.alt)
    declined = deskew_experiment(np.full_like(image, 255), 8.0)
    assert declined.frames[0].status == "Fallback"
    assert declined.details["Estimated skew (degrees)"] is None
    assert declined.details["Applied correction (degrees)"] == 0


def test_real_ocr_and_independent_reference(grocery):
    image = grocery.receipt.rgb
    a = profile_experiment(image, "Original RGB")
    b = profile_experiment(image, "Otsu")
    raw, filtered = run_trials((a, b), 4, grocery.reference, "Renderer")
    assert {raw.label, filtered.label} == {"Original RGB", "Otsu"}
    assert "TOTAL" in raw.result.text.upper()
    assert raw.result.word_count > 10 and filtered.result.word_count > 10
    evidence = trial_evidence(raw)
    assert evidence["words"][0]["confidence"] > 0
    assert raw.metrics.cer is not None and filtered.metrics.wer is not None
    (private,) = run_trials((b,), 4)
    assert private.result.success and private.metrics is None
    with pytest.raises(ValueError, match="one or two"):
        run_trials((a, b, a), 4)


def test_pipeline_stages_exports_and_limits(grocery, tmp_path, monkeypatch):
    db = tmp_path / "untouched.sqlite3"
    monkeypatch.setenv("RECEIPTIQ_DB_PATH", str(db))
    r = grocery.receipt
    initial = r.rgb.copy()
    pipeline = complete_pipeline(r, "Standard printed receipt", detect=False)
    assert pipeline.frames[1].name == "EXIF orientation correction"
    assert pipeline.frames[1].status == "Skipped"
    assert pipeline.frames[-1].name == "OCR, fields and categories"
    assert pipeline.frames[-1].status == "Skipped"
    assert any(
        frame.name == "Thresholded" and frame.ms > 0 for frame in pipeline.frames
    )
    (trial,) = run_trials((pipeline,), 4, grocery.reference, "Renderer")
    frames, details = add_pipeline_ocr(pipeline, trial, True, True)
    assert frames[-1].name == "Categorized expenses" and frames[-1].ms > 0
    assert details["Extracted fields"].get("merchant")
    assert details["Categories"]
    assert not db.exists()
    assert r.original_bytes == grocery.receipt.original_bytes
    np.testing.assert_array_equal(r.rgb, initial)
    png = png_data(pipeline.after)
    np.testing.assert_array_equal(
        np.asarray(Image.open(io.BytesIO(png))), pipeline.after
    )
    with Image.open(io.BytesIO(comparison_png(initial, pipeline.after))) as panels:
        assert panels.width > initial.shape[1] and panels.mode == "RGB"
    assert csv_data(("bin", "count"), [(25, 12)]).splitlines() == [
        b"bin,count",
        b"25,12",
    ]
    large = replace(r, rgb=np.zeros((120, 3200, 3), np.uint8))
    bounded = complete_pipeline(large, "Original", detect=False)
    assert max(size(bounded.after)) == 1600
    assert any(
        frame.name == "Bounded working input" and frame.ms > 0
        for frame in bounded.frames
    )


def test_ambiguous_scene_falls_back_and_has_no_text_reference():
    scene = load_sample("Geometry · Ambiguous")
    assert scene.reference is None
    result = complete_pipeline(scene.receipt, "Original")
    warp = next(
        frame for frame in result.frames if frame.name == "Perspective correction"
    )
    assert warp.status == "Fallback" and warp.image is None
    assert "Multiple plausible" in warp.detail
    np.testing.assert_array_equal(result.after, scene.receipt.rgb)
