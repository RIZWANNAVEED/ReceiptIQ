"""Receipt boundary detection using Phase 3 Canny edges and geometric heuristics."""

from dataclasses import dataclass, field
from time import perf_counter_ns

import cv2
import numpy as np

from receiptiq.geometry import (
    DeskewResult,
    GeometryError,
    Points,
    WarpResult,
    deskew_receipt,
    map_corners,
    order_corners,
    polygon_iou,
    warp_receipt,
)
from receiptiq.preprocessing import (
    EdgeSource,
    Noise,
    Pixels,
    PreprocessingConfig,
    preprocess,
)


@dataclass(frozen=True)
class DetectionConfig:
    max_dimension: int = 1000
    canny_low: int = 40
    canny_high: int = 120
    close_kernel: int = 3
    min_coverage: float = 0.08
    epsilons: tuple[float, ...] = (0.01, 0.02, 0.035)
    min_score: float = 0.70
    ambiguity_margin: float = 0.06
    max_contours: int = 40
    max_output_dimension: int = 4000
    max_output_pixels: int = 12_000_000
    deskew: bool = False
    max_skew_angle: float = 8.0

    def __post_init__(self) -> None:
        for name, value, low, high in (
            ("Detection dimension", self.max_dimension, 100, 2000),
            ("Closing kernel", self.close_kernel, 1, 9),
            ("Contour budget", self.max_contours, 1, 100),
            ("Output dimension", self.max_output_dimension, 2, 8000),
            ("Output pixels", self.max_output_pixels, 4, 25_000_000),
        ):
            if type(value) is not int or not low <= value <= high:
                raise GeometryError(f"{name} must be an integer from {low} to {high}.")
        if self.close_kernel % 2 == 0:
            raise GeometryError("Closing kernel must be odd.")
        for name, value, low, high in (
            ("Minimum coverage", self.min_coverage, 0.01, 0.95),
            ("Minimum score", self.min_score, 0, 1),
            ("Ambiguity margin", self.ambiguity_margin, 0, 0.5),
            ("Deskew angle", self.max_skew_angle, 0.1, 15),
        ):
            if type(value) not in (int, float) or not low <= value <= high:
                raise GeometryError(f"{name} must be between {low} and {high}.")
        if (
            not isinstance(self.epsilons, tuple)
            or not 1 <= len(self.epsilons) <= 5
            or any(
                type(e) not in (int, float) or not 0.001 <= e <= 0.08
                for e in self.epsilons
            )
        ):
            raise GeometryError(
                "Use one to five epsilon ratios between 0.001 and 0.08."
            )
        if type(self.deskew) is not bool:
            raise GeometryError("Deskew must be true or false.")
        PreprocessingConfig(canny_low=self.canny_low, canny_high=self.canny_high)


@dataclass(frozen=True)
class ContourInfo:
    points: np.ndarray
    area: float
    perimeter: float
    bounding_rect: tuple[int, int, int, int]
    coverage: float
    convex: bool


@dataclass
class Candidate:
    corners: Points
    coverage: float
    agreement: float
    edge_support: float
    weakest_side: float
    score: float
    reasons: tuple[str, ...]
    epsilon: float
    contour: ContourInfo


@dataclass
class DetectionResult:
    success: bool
    method: str
    original_size: tuple[int, int]
    detection_size: tuple[int, int]
    corrected: Pixels
    corners: Points | None = None
    quality_score: float | None = None
    candidates: list[Candidate] = field(default_factory=list)
    rejections: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    timings_ms: dict[str, float] = field(default_factory=dict)
    visualizations: dict[str, Pixels] = field(default_factory=dict)
    warp: WarpResult | None = None
    deskew: DeskewResult | None = None
    contour_count: int = 0
    eligible_contour_count: int = 0

    @property
    def corrected_size(self) -> tuple[int, int]:
        return self.corrected.shape[1], self.corrected.shape[0]


def prepare_detection(
    rgb: Pixels, config: DetectionConfig, *, trace: dict[str, Pixels] | None = None
) -> tuple[Pixels, Pixels]:
    """Reuse the Phase 3 pipeline to produce a resized RGB image and denoised Canny."""
    if (
        not isinstance(rgb, np.ndarray)
        or rgb.ndim != 3
        or rgb.shape[2] != 3
        or rgb.dtype != np.uint8
        or not rgb.size
    ):
        raise GeometryError("Detection requires a non-empty uint8 RGB image.")
    result = preprocess(
        rgb,
        PreprocessingConfig(
            max_dimension=config.max_dimension,
            noise=Noise.GAUSSIAN,
            canny=True,
            canny_low=config.canny_low,
            canny_high=config.canny_high,
            edge_source=EdgeSource.DENOISED,
        ),
    )
    resized = next(
        (stage.image for stage in result.stages if stage.name == "Resized"), rgb
    )
    assert result.edges is not None
    if trace is not None:
        trace.update(
            {
                "Detection " + stage.name.value.lower(): stage.image
                for stage in result.stages[1:]
                if stage.name != "Canny edges"
            }
        )
    return resized, result.edges.image


def extract_contours(
    edges: Pixels, close_kernel: int = 3
) -> tuple[list[ContourInfo], Pixels]:
    """Retrieve nested contours with compressed straight segments from a closed edge map."""
    connected = edges
    if close_kernel > 1:
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (close_kernel, close_kernel))
        connected = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel)
    contours, _ = cv2.findContours(connected, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    image_area = edges.shape[0] * edges.shape[1]
    info = [
        ContourInfo(
            c,
            cv2.contourArea(c),
            cv2.arcLength(c, True),
            cv2.boundingRect(c),
            cv2.contourArea(c) / image_area,
            bool(cv2.isContourConvex(c)),
        )
        for c in contours
    ]
    return sorted(info, key=lambda c: c.area, reverse=True), connected


def filter_contours(
    contours: list[ContourInfo], config: DetectionConfig
) -> list[ContourInfo]:
    """Bound candidate work to substantial contours, with area relative to the image."""
    return [c for c in contours if c.coverage >= config.min_coverage][
        : config.max_contours
    ]


def approximate_quad(contour: ContourInfo, epsilon: float) -> Points:
    """Approximate a convex hull using a bounded fraction of its perimeter."""
    hull = cv2.convexHull(contour.points)
    approx = cv2.approxPolyDP(hull, epsilon * cv2.arcLength(hull, True), True)
    if len(approx) != 4:
        raise GeometryError(f"Approximation has {len(approx)} vertices.")
    return order_corners(approx[:, 0])


def score_candidate(
    quad: Points,
    contour: ContourInfo,
    edges: Pixels,
    epsilon: float,
    config: DetectionConfig,
) -> Candidate:
    """Combine coverage, area agreement, and original Canny support along all four sides."""
    height, width = edges.shape
    area = cv2.contourArea(quad)
    coverage = area / (height * width)
    agreement = min(contour.area, area) / max(contour.area, area)
    support = []
    # A three-pixel tolerance accounts for Canny's thin edge and approximation error.
    distance = cv2.distanceTransform(255 - edges, cv2.DIST_L2, 3)
    for a, b in zip(quad, np.roll(quad, -1, axis=0), strict=True):
        points = np.linspace(a, b, max(20, int(np.linalg.norm(b - a))))
        xy = np.rint(points).astype(int)
        xy[:, 0] = np.clip(xy[:, 0], 0, width - 1)
        xy[:, 1] = np.clip(xy[:, 1], 0, height - 1)
        support.append(float(np.mean(distance[xy[:, 1], xy[:, 0]] <= 3)))
    average, weakest = float(np.mean(support)), min(support)
    score = (
        0.25 * min(coverage / 0.5, 1)
        + 0.25 * agreement
        + 0.35 * average
        + 0.15 * weakest
    )
    reasons = []
    if coverage < config.min_coverage:
        reasons.append("Insufficient image coverage")
    if agreement < 0.75:
        reasons.append("Contour and quadrilateral areas disagree")
    if weakest < 0.45:
        reasons.append("Weak support on at least one side")
    if (
        (quad <= 1).any()
        or (quad[:, 0] >= width - 2).any()
        or (quad[:, 1] >= height - 2).any()
    ):
        reasons.append("Boundary touches the image frame")
    if score < config.min_score:
        reasons.append("Geometric score below threshold")
    return Candidate(
        quad,
        coverage,
        agreement,
        average,
        weakest,
        score,
        tuple(reasons),
        epsilon,
        contour,
    )


def select_candidate(
    candidates: list[Candidate], margin: float
) -> tuple[Candidate | None, str]:
    ranked = sorted(
        (c for c in candidates if not c.reasons), key=lambda c: c.score, reverse=True
    )
    if not ranked:
        return None, "Automatic boundary detection found no reliable quadrilateral."
    best = ranked[0]
    distinct = [c for c in ranked[1:] if polygon_iou(best.corners, c.corners) < 0.90]
    if distinct and best.score - distinct[0].score < margin:
        return None, "Multiple plausible boundaries have similar geometric scores."
    return best, ""


def corner_overlay(rgb: Pixels, corners: Points) -> Pixels:
    overlay = rgb.copy()
    points = np.rint(corners).astype(np.int32)
    cv2.polylines(overlay, [points], True, (30, 200, 80), 2, cv2.LINE_AA)
    for number, (x, y) in enumerate(points, 1):
        cv2.circle(overlay, (x, y), 5, (220, 40, 50), -1)
        cv2.putText(
            overlay,
            str(number),
            (max(0, x - 16), max(18, y - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (220, 40, 50),
            2,
            cv2.LINE_AA,
        )
    return overlay


def detect_receipt(
    rgb: Pixels, config: DetectionConfig = DetectionConfig(), *, trace: bool = False
) -> DetectionResult:
    """Detect a boundary, warp full-resolution pixels, or explicitly return the input."""
    start = perf_counter_ns()
    preparation = {} if trace else None
    resized, edges = prepare_detection(rgb, config, trace=preparation)
    timings = {"preparation": (perf_counter_ns() - start) / 1e6}
    result = DetectionResult(
        False,
        "fallback",
        (rgb.shape[1], rgb.shape[0]),
        (resized.shape[1], resized.shape[0]),
        rgb,
        timings_ms=timings,
    )
    began = perf_counter_ns()
    contours, connected = extract_contours(edges, config.close_kernel)
    eligible = filter_contours(contours, config)
    result.contour_count, result.eligible_contour_count = len(contours), len(eligible)
    timings["contours"] = (perf_counter_ns() - began) / 1e6
    began = perf_counter_ns()
    for index, contour in enumerate(eligible):
        for epsilon in config.epsilons:
            try:
                quad = approximate_quad(contour, epsilon)
                candidate = score_candidate(quad, contour, edges, epsilon, config)
                result.candidates.append(candidate)
            except GeometryError as exc:
                result.rejections.append(
                    f"Contour {index + 1}, epsilon {epsilon:g} — {exc}"
                )
    best, warning = select_candidate(result.candidates, config.ambiguity_margin)
    timings["candidates"] = (perf_counter_ns() - began) / 1e6
    contour_image = resized.copy()
    cv2.drawContours(contour_image, [c.points for c in eligible], -1, (255, 160, 25), 1)
    candidates_image = resized.copy()
    for candidate in result.candidates:
        color = (220, 50, 50) if candidate.reasons else (20, 170, 230)
        cv2.polylines(
            candidates_image,
            [np.rint(candidate.corners).astype(np.int32)],
            True,
            color,
            1,
        )
    result.visualizations = {
        **(preparation or {}),
        "Canny edges": edges,
        "Connected edges": connected,
        "Contours": contour_image,
        "Candidate boundaries": candidates_image,
    }
    timings["perspective"] = 0.0
    timings["deskew"] = 0.0
    if best is not None:
        began = perf_counter_ns()
        try:
            corners = map_corners(
                best.corners, result.detection_size, result.original_size
            )
            warp = warp_receipt(
                rgb,
                corners,
                max_dimension=config.max_output_dimension,
                max_pixels=config.max_output_pixels,
            )
            result.warp, result.corners, result.corrected = warp, corners, warp.image
            result.success, result.method, result.quality_score = (
                True,
                "automatic",
                best.score,
            )
            result.visualizations["Selected corners"] = corner_overlay(
                resized, best.corners
            )
        except GeometryError as exc:
            warning = str(exc)
        timings["perspective"] = (perf_counter_ns() - began) / 1e6
    if not result.success:
        result.warnings.append(warning + " The original normalized image is retained.")
    elif config.deskew:
        began = perf_counter_ns()
        result.deskew = deskew_receipt(
            result.corrected,
            config.max_skew_angle,
            max_dimension=config.max_output_dimension,
            max_pixels=config.max_output_pixels,
        )
        result.corrected = result.deskew.image
        if not result.deskew.applied:
            result.warnings.append(result.deskew.reason)
        timings["deskew"] = (perf_counter_ns() - began) / 1e6
    timings["total"] = (perf_counter_ns() - start) / 1e6
    return result
