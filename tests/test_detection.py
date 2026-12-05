"""Behavioral geometry, contour, deskew, and synthetic evaluation checks."""

from dataclasses import replace
from itertools import permutations

import cv2
import numpy as np
import pytest

from receiptiq.acquisition import acquire_file
from receiptiq.detection import (
    DetectionConfig,
    approximate_quad,
    detect_receipt,
    extract_contours,
    filter_contours,
    prepare_detection,
    score_candidate,
    select_candidate,
)
from receiptiq.geometry import (
    GeometryError,
    deskew_receipt,
    map_corners,
    order_corners,
    polygon_iou,
    validate_bounds,
    warp_receipt,
)
from scripts.evaluate_detection import geometry_metrics
from scripts.generate_detection_samples import DETECTION_DIR, generate_detection_samples

QUADS = [
    [[20, 30], [180, 30], [180, 240], [20, 240]],
    [[100, 0], [200, 100], [100, 200], [0, 100]],
    [[100, 30], [160, 60], [250, 280], [10, 210]],
]


@pytest.mark.parametrize("points", QUADS)
@pytest.mark.parametrize("indices", list(permutations(range(4))))
def test_corner_order_is_stable_for_every_permutation(points, indices):
    source = np.array(points, np.float32)
    expected = order_corners(source)
    actual = order_corners(source[list(indices)])
    np.testing.assert_array_equal(actual, expected)
    assert cv2.isContourConvex(actual)
    assert cv2.contourArea(actual, oriented=True) > 0
    mids = (actual + np.roll(actual, -1, axis=0)) / 2
    assert mids[0, 1] <= min(mids[1:, 1])


@pytest.mark.parametrize(
    "quad",
    [
        [[0, 0], [0, 0], [100, 100], [0, 100]],
        [[0, 0], [10, 0], [20, 0], [30, 0]],
        [[0, 0], [100, 0], [25, 25], [0, 100]],
        [[0, 0], [100, 0], [100, 0.001], [0, 0.001]],
        [[0, 0], [100, 0], [100, float("nan")], [0, 100]],
    ],
)
def test_bad_quadrilaterals_are_rejected(quad):
    with pytest.raises(GeometryError):
        order_corners(quad)


def test_mapping_uses_both_resize_ratios_and_pixel_centers():
    quad = np.array([[10, 20], [150, 20], [150, 80], [10, 80]], np.float32)
    actual = map_corners(quad, (200, 100), (803, 401))
    expected = (quad + 0.5) * [803 / 200, 401 / 100] - 0.5
    np.testing.assert_allclose(actual, expected, atol=0.0001)
    with pytest.raises(GeometryError, match="inside"):
        validate_bounds(quad, (100, 100))


def test_identity_warp_preserves_pixels_and_rgb_channels():
    rng = np.random.default_rng(31)
    rgb = rng.integers(0, 256, (120, 180, 3), dtype=np.uint8)
    source = rgb.copy()
    corners = np.array([[0, 0], [179, 0], [179, 119], [0, 119]], np.float32)
    warp = warp_receipt(rgb, corners)
    assert warp.image.shape == rgb.shape
    np.testing.assert_array_equal(warp.image, rgb)
    np.testing.assert_array_equal(rgb, source)
    bounded = warp_receipt(rgb, corners, max_dimension=60, max_pixels=1800)
    assert max(bounded.image.shape[:2]) <= 60
    assert bounded.image.shape[0] * bounded.image.shape[1] <= 1800


def test_warp_matches_all_four_known_correspondences():
    rgb = np.full((300, 300, 3), 255, np.uint8)
    corners = order_corners(QUADS[2])
    colors = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (30, 90, 170)]
    for point, color in zip(corners, colors, strict=True):
        cv2.circle(rgb, tuple(point.astype(int)), 9, color, -1)
    warp = warp_receipt(rgb, corners)
    samples = [
        warp.image[0, 0],
        warp.image[0, -1],
        warp.image[-1, -1],
        warp.image[-1, 0],
    ]
    np.testing.assert_array_equal(samples, colors)
    projected = cv2.perspectiveTransform(corners[None], warp.matrix)[0]
    h, w = warp.image.shape[:2]
    np.testing.assert_allclose(
        projected, [[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], atol=1e-4
    )


def test_warp_rejects_invalid_limits_and_outside_coordinates():
    rgb = np.zeros((100, 100, 3), np.uint8)
    with pytest.raises(GeometryError):
        warp_receipt(rgb, QUADS[0])
    with pytest.raises(GeometryError):
        warp_receipt(rgb, [[0, 0], [99, 0], [99, 99], [0, 99]], max_pixels=2)


def test_contours_filter_text_and_approximate_large_rectangle():
    edges = np.zeros((300, 400), np.uint8)
    cv2.rectangle(edges, (80, 30), (320, 270), 255, 1)
    cv2.rectangle(edges, (150, 150), (160, 160), 255, 1)
    config = DetectionConfig()
    contours, _ = extract_contours(edges, 1)
    eligible = filter_contours(contours, config)
    assert len(contours) > len(eligible) >= 1
    contour = eligible[0]
    assert contour.area > 50_000 and contour.perimeter > 900
    assert contour.coverage > 0.4
    quad = approximate_quad(contour, 0.02)
    candidate = score_candidate(quad, contour, edges, 0.02, config)
    assert candidate.score > 0.9 and not candidate.reasons
    rejected = score_candidate(quad, contour, np.zeros_like(edges), 0.02, config)
    assert rejected.reasons
    best, reason = select_candidate([rejected], config.ambiguity_margin)
    assert best is None and reason


def test_deduplication_and_ambiguity():
    receipt = acquire_file(DETECTION_DIR / "straight.png")
    result = detect_receipt(receipt.rgb)
    assert result.success
    good = next(c for c in result.candidates if not c.reasons)
    assert select_candidate([good, good], 0.06)[0] is good
    shifted = replace(good, corners=good.corners + [150, 0])
    assert select_candidate([good, shifted], 0.06)[0] is None


@pytest.mark.parametrize(
    "name",
    [
        "straight",
        "rotated",
        "perspective",
        "long-narrow",
        "textured",
        "uneven-lighting",
        "shadow",
        "distractors",
    ],
)
def test_detected_fixture_geometry_and_original_preservation(name):
    receipt = acquire_file(DETECTION_DIR / f"{name}.png")
    original = receipt.rgb.copy()
    result = detect_receipt(receipt.rgb)
    assert result.success and result.method == "automatic"
    assert result.corners.shape == (4, 2)
    assert result.corrected.dtype == np.uint8 and result.corrected.shape[2] == 3
    np.testing.assert_array_equal(receipt.rgb, original)
    assert result.timings_ms["total"] >= sum(
        result.timings_ms[k]
        for k in ("preparation", "contours", "candidates", "perspective", "deskew")
    )
    assert "Selected corners" in result.visualizations


@pytest.mark.parametrize(
    "name", ["partial", "weak-contrast", "fills-frame", "no-receipt", "ambiguous"]
)
def test_fallback_returns_original_and_reports_failure(name):
    receipt = acquire_file(DETECTION_DIR / f"{name}.png")
    result = detect_receipt(receipt.rgb)
    assert not result.success and result.method == "fallback"
    assert result.corrected is receipt.rgb
    assert result.corners is None and result.warp is None
    assert result.quality_score is None and result.warnings


def test_detection_downsampling_warps_full_resolution():
    small = acquire_file(DETECTION_DIR / "straight.png").rgb
    rgb = cv2.resize(small, None, fx=2, fy=2)
    result = detect_receipt(rgb, DetectionConfig(max_dimension=600))
    assert result.success
    assert result.detection_size[0] == 600
    assert result.original_size == (1700, 1400)
    assert result.corrected_size[1] > 1000
    assert result.corrected_size[0] > 700
    prepared, edges = prepare_detection(rgb, DetectionConfig(max_dimension=600))
    assert prepared.shape[:2] == edges.shape
    assert np.unique(edges).tolist() == [0, 255]


def line_image(angle):
    gray = np.full((400, 600, 3), 255, np.uint8)
    slope = np.tan(np.radians(angle))
    for y in range(70, 320, 35):
        cv2.line(gray, (90, y), (480, round(y + 390 * slope)), (0, 0, 0), 2)
    return gray


def test_deskew_estimates_and_corrects_controlled_line_rotation():
    rgb = line_image(4)
    original = rgb.copy()
    result = deskew_receipt(rgb)
    assert result.applied and abs(result.angle - 4) < 0.6
    assert result.image.shape[0] > rgb.shape[0]
    assert result.image.shape[1] > rgb.shape[1]
    second = deskew_receipt(result.image)
    assert not second.applied and abs(second.angle) < 0.4
    np.testing.assert_array_equal(original, rgb)


def test_deskew_refuses_large_angles_insufficient_evidence_and_output_overflow():
    rgb = line_image(10)
    assert not deskew_receipt(rgb, 5).applied
    blank = np.full((300, 300, 3), 255, np.uint8)
    assert deskew_receipt(blank).image is blank
    assert not deskew_receipt(line_image(4), max_pixels=100).applied


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_dimension": 0},
        {"close_kernel": 2},
        {"epsilons": ()},
        {"epsilons": (float("nan"),)},
        {"min_coverage": 2},
        {"min_score": float("inf")},
        {"max_output_pixels": 0},
        {"max_skew_angle": 20},
    ],
)
def test_invalid_detection_parameters(kwargs):
    with pytest.raises(ValueError):
        DetectionConfig(**kwargs)


def test_synthetic_fixture_reproducibility_and_metrics(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    manifest = generate_detection_samples(first)
    assert generate_detection_samples(second) == manifest
    for case in manifest.values():
        assert (first / case["file"]).read_bytes() == (
            second / case["file"]
        ).read_bytes()
    a = np.array([[0, 0], [20, 0], [20, 20], [0, 20]], np.float32)
    b = a + [10, 0]
    assert polygon_iou(a, a) == 1
    assert polygon_iou(a, b) == pytest.approx(1 / 3)
    error, normalized, _ = geometry_metrics(a, b, (100, 100))
    assert error == 10
    assert normalized == pytest.approx(10 / np.hypot(100, 100))
