"""Quadrilateral geometry, full-resolution warping, and conservative line deskew."""

from dataclasses import dataclass
from math import ceil, sqrt

import cv2
import numpy as np
from numpy.typing import NDArray

from receiptiq.preprocessing import Pixels, to_grayscale

Points = NDArray[np.float32]


class GeometryError(ValueError):
    """Invalid document geometry or resource limits."""


def order_corners(points: Points) -> Points:
    """Order a convex point set around its uppermost edge as TL, TR, BR, BL."""
    try:
        quad = np.asarray(points, dtype=np.float32)
    except (TypeError, ValueError, OverflowError) as exc:
        raise GeometryError("Provide four finite (x, y) corner coordinates.") from exc
    if quad.shape != (4, 2) or not np.isfinite(quad).all():
        raise GeometryError("Provide four finite (x, y) corner coordinates.")
    if len(np.unique(quad, axis=0)) != 4:
        raise GeometryError("The four corners must be distinct.")
    center = quad.mean(axis=0)
    angles = np.arctan2(quad[:, 1] - center[1], quad[:, 0] - center[0])
    ordered = quad[np.argsort(angles)]
    if not cv2.isContourConvex(ordered):
        raise GeometryError("Corners must form a convex quadrilateral.")
    sides = np.roll(ordered, -1, axis=0) - ordered
    lengths = np.linalg.norm(sides, axis=1)
    crosses = sides[:, 0] * np.roll(sides[:, 1], -1) - sides[:, 1] * np.roll(
        sides[:, 0], -1
    )
    sines = np.abs(crosses) / np.maximum(lengths * np.roll(lengths, -1), 1e-12)
    if lengths.min() < 2 or cv2.contourArea(ordered) < 4 or sines.min() < 0.04:
        raise GeometryError("The quadrilateral is too small or nearly degenerate.")
    midpoints = (ordered + np.roll(ordered, -1, axis=0)) / 2
    # Ties choose the left edge. This also gives a deterministic orientation for diamonds.
    top_edge = int(np.lexsort((midpoints[:, 0], midpoints[:, 1]))[0])
    return np.roll(ordered, -top_edge, axis=0).astype(np.float32)


def validate_bounds(points: Points, size: tuple[int, int]) -> Points:
    """Validate an unordered corner set against width and height in pixel coordinates."""
    quad = order_corners(points)
    width, height = size
    if (
        (quad < 0).any()
        or (quad[:, 0] > width - 1).any()
        or (quad[:, 1] > height - 1).any()
    ):
        raise GeometryError("Corners must lie inside the original image.")
    return quad


def map_corners(
    points: Points, detection_size: tuple[int, int], original_size: tuple[int, int]
) -> Points:
    """Map pixel centers using actual width and height scale factors after rounding."""
    quad = validate_bounds(points, detection_size)
    scale = np.array(original_size, dtype=np.float32) / np.array(
        detection_size, dtype=np.float32
    )
    mapped = (quad + 0.5) * scale - 0.5
    mapped = np.clip(mapped, 0, np.array(original_size) - 1)
    return validate_bounds(mapped, original_size)


def polygon_iou(first: Points, second: Points) -> float:
    """Compute continuous polygon intersection divided by union for two convex quads."""
    first, second = order_corners(first), order_corners(second)
    overlap, _ = cv2.intersectConvexConvex(first, second)
    union = cv2.contourArea(first) + cv2.contourArea(second) - overlap
    return float(np.clip(overlap / union, 0, 1))


@dataclass(frozen=True)
class WarpResult:
    image: Pixels
    corners: Points
    matrix: NDArray[np.float64]
    scale: float


def _output_size(
    width: int, height: int, max_dimension: int, max_pixels: int
) -> tuple[int, int, float]:
    if (
        type(max_dimension) is not int
        or type(max_pixels) is not int
        or max_dimension < 2
        or max_pixels < 4
    ):
        raise GeometryError(
            "Output limits must allow an image of at least 2 × 2 pixels."
        )
    scale = min(
        1.0, max_dimension / max(width, height), sqrt(max_pixels / (width * height))
    )
    target = (max(2, int(width * scale)), max(2, int(height * scale)))
    if target[0] * target[1] > max_pixels:
        raise GeometryError(
            "The requested output limits cannot preserve this geometry."
        )
    return *target, scale


def warp_receipt(
    rgb: Pixels,
    points: Points,
    *,
    max_dimension: int = 4000,
    max_pixels: int = 12_000_000,
) -> WarpResult:
    """Warp the original RGB pixels into a bounded rectangle using a homography."""
    if (
        not isinstance(rgb, np.ndarray)
        or rgb.dtype != np.uint8
        or rgb.ndim != 3
        or rgb.shape[2] != 3
        or not rgb.size
    ):
        raise GeometryError(
            "Perspective correction requires a non-empty uint8 RGB image."
        )
    corners = validate_bounds(points, (rgb.shape[1], rgb.shape[0]))
    tl, tr, br, bl = corners
    width = round(max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl))) + 1
    height = round(max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr))) + 1
    width, height, scale = _output_size(width, height, max_dimension, max_pixels)
    destination = np.array(
        [[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]], np.float32
    )
    matrix = cv2.getPerspectiveTransform(corners, destination)
    # Check in normalized coordinates so large source offsets do not imply singularity.
    source_norm = corners / np.array([rgb.shape[1], rgb.shape[0]], np.float32)
    unit = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], np.float32)
    normalized = cv2.getPerspectiveTransform(source_norm, unit)
    if not np.isfinite(matrix).all() or np.linalg.cond(normalized) > 1e6:
        raise GeometryError("The perspective transformation is nearly singular.")
    image = cv2.warpPerspective(
        rgb,
        matrix,
        (width, height),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(255, 255, 255),
    )
    return WarpResult(image, corners, matrix, scale)


@dataclass(frozen=True)
class DeskewResult:
    image: Pixels
    angle: float
    applied: bool
    reason: str
    matrix: NDArray[np.float64] | None = None
    evidence: tuple[tuple[int, int, int, int], ...] = ()
    evidence_count: int = 0


def deskew_receipt(
    rgb: Pixels,
    max_angle: float = 8.0,
    *,
    max_dimension: int = 4000,
    max_pixels: int = 12_000_000,
    trace: bool = False,
) -> DeskewResult:
    """Use agreement among interior near-horizontal Hough lines to estimate small skew."""
    if not 0 < max_angle <= 15:
        raise GeometryError(
            "Deskew angle limit must be greater than zero and at most 15 degrees."
        )
    gray = to_grayscale(rgb)
    height, width = gray.shape
    edges = cv2.Canny(gray, 50, 150)
    lines = cv2.HoughLinesP(
        edges,
        1,
        np.pi / 1800,
        threshold=30,
        minLineLength=max(25, width // 8),
        maxLineGap=10,
    )
    samples = []
    evidence = []
    if lines is not None:
        for x1, y1, x2, y2 in lines.reshape(-1, 4):
            angle = (np.degrees(np.arctan2(y2 - y1, x2 - x1)) + 90) % 180 - 90
            mid_y = (y1 + y2) / 2
            if abs(angle) <= 20 and height * 0.08 < mid_y < height * 0.92:
                samples.append((angle, mid_y))
                if trace and len(evidence) < 300:
                    evidence.append(tuple(map(int, (x1, y1, x2, y2))))

    def report(image, angle, applied, reason, matrix=None):
        return DeskewResult(
            image, angle, applied, reason, matrix, tuple(evidence), len(samples)
        )

    if len(samples) < 5:
        return report(rgb, 0, False, "Insufficient interior line evidence.")
    angles, rows = np.array(samples).T
    angle = float(np.median(angles))
    spread = float(np.median(np.abs(angles - angle)))
    if spread > 1.5 or np.ptp(rows) < height * 0.2:
        return report(
            rgb, angle, False, "Line directions or locations are inconsistent."
        )
    if abs(angle) > max_angle:
        return report(
            rgb, angle, False, "Estimated angle exceeds the configured limit."
        )
    if abs(angle) < 0.4:
        return report(rgb, angle, False, "The estimated rotation is already small.")
    matrix = cv2.getRotationMatrix2D(((width - 1) / 2, (height - 1) / 2), angle, 1)
    cosine, sine = abs(matrix[0, 0]), abs(matrix[0, 1])
    out_width, out_height = (
        ceil(width * cosine + height * sine),
        ceil(height * cosine + width * sine),
    )
    bounded_w, bounded_h, scale = _output_size(
        out_width, out_height, max_dimension, max_pixels
    )
    if scale < 1:
        return report(rgb, angle, False, "Expanded deskew image exceeds output limits.")
    matrix[:, 2] += [(bounded_w - width) / 2, (bounded_h - height) / 2]
    image = cv2.warpAffine(
        rgb,
        matrix,
        (bounded_w, bounded_h),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(255, 255, 255),
    )
    return report(image, angle, True, "Consistent interior line directions.", matrix)
