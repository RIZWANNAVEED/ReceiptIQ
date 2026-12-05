"""Configurable OpenCV preprocessing for upright uint8 RGB or grayscale images."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from time import perf_counter_ns
from types import MappingProxyType

import cv2
import numpy as np
from numpy.typing import NDArray

Pixels = NDArray[np.uint8]


class PreprocessingError(ValueError):
    """An invalid input image or preprocessing setting."""


class Noise(StrEnum):
    NONE = "None"
    GAUSSIAN = "Gaussian"
    MEDIAN = "Median"


class Contrast(StrEnum):
    NONE = "None"
    EQUALIZE = "Histogram equalization"
    CLAHE = "CLAHE"


class Threshold(StrEnum):
    NONE = "None"
    GLOBAL = "Global"
    OTSU = "Otsu"
    ADAPTIVE_MEAN = "Adaptive mean"
    ADAPTIVE_GAUSSIAN = "Adaptive Gaussian"


class Polarity(StrEnum):
    DARK_TEXT = "Dark text on light"
    LIGHT_TEXT = "Light text on dark"


class Morphology(StrEnum):
    NONE = "None"
    ERODE = "Erosion"
    DILATE = "Dilation"
    OPEN = "Opening"
    CLOSE = "Closing"


class KernelShape(StrEnum):
    RECTANGLE = "Rectangle"
    CROSS = "Cross"
    ELLIPSE = "Ellipse"


class EdgeSource(StrEnum):
    GRAYSCALE = "Grayscale"
    DENOISED = "Denoised"


class StageName(StrEnum):
    ORIGINAL = "Original"
    RESIZED = "Resized"
    GRAYSCALE = "Grayscale"
    DENOISED = "Denoised"
    CONTRAST = "Contrast enhanced"
    THRESHOLDED = "Thresholded"
    MORPHOLOGY = "Morphology"
    EDGES = "Canny edges"


def _integer(
    label: str, value: int, minimum: int, maximum: int, *, odd: bool = False
) -> None:
    if (
        type(value) is not int
        or not minimum <= value <= maximum
        or (odd and value % 2 == 0)
    ):
        kind = "an odd integer" if odd else "an integer"
        raise PreprocessingError(f"{label} must be {kind} from {minimum} to {maximum}.")


def _number(label: str, value: float, minimum: float, maximum: float) -> None:
    if type(value) not in (int, float) or not minimum <= value <= maximum:
        raise PreprocessingError(
            f"{label} must be a finite number from {minimum:g} to {maximum:g}."
        )


@dataclass(frozen=True, slots=True)
class PreprocessingConfig:
    """Parameters for each stage. Disabled stages leave the current image alone."""

    max_dimension: int | None = 1600
    grayscale: bool = True
    noise: Noise = Noise.NONE
    noise_kernel: int = 3
    gaussian_sigma: float = 0.0
    contrast: Contrast = Contrast.NONE
    clahe_clip_limit: float = 2.0
    clahe_tiles: tuple[int, int] = (8, 8)
    threshold: Threshold = Threshold.NONE
    global_threshold: int = 128
    adaptive_block: int = 31
    adaptive_c: float = 7.0
    polarity: Polarity = Polarity.DARK_TEXT
    morphology: Morphology = Morphology.NONE
    morphology_kernel: int = 3
    morphology_shape: KernelShape = KernelShape.RECTANGLE
    morphology_iterations: int = 1
    canny: bool = False
    canny_low: int = 50
    canny_high: int = 150
    edge_source: EdgeSource = EdgeSource.GRAYSCALE

    def __post_init__(self) -> None:
        for name, option, enum in (
            ("Noise method", self.noise, Noise),
            ("Contrast method", self.contrast, Contrast),
            ("Threshold method", self.threshold, Threshold),
            ("Binary polarity", self.polarity, Polarity),
            ("Morphology method", self.morphology, Morphology),
            ("Morphology shape", self.morphology_shape, KernelShape),
            ("Canny input", self.edge_source, EdgeSource),
        ):
            if not isinstance(option, enum):
                raise PreprocessingError(f"{name} is not a supported option.")

        if self.max_dimension is not None:
            _integer("Maximum dimension", self.max_dimension, 1, 10_000)
        if type(self.grayscale) is not bool or type(self.canny) is not bool:
            raise PreprocessingError(
                "Grayscale and Canny switches must be true or false."
            )
        _integer("Noise kernel", self.noise_kernel, 3, 31, odd=True)
        _number("Gaussian sigma", self.gaussian_sigma, 0, 20)
        _number("CLAHE clip limit", self.clahe_clip_limit, 0.1, 20)
        if not isinstance(self.clahe_tiles, tuple) or len(self.clahe_tiles) != 2:
            raise PreprocessingError("CLAHE tiles must contain column and row counts.")
        for count in self.clahe_tiles:
            _integer("CLAHE tile count", count, 1, 32)
        _integer("Global threshold", self.global_threshold, 0, 255)
        _integer("Adaptive block size", self.adaptive_block, 3, 101, odd=True)
        _number("Adaptive C", self.adaptive_c, -50, 50)
        _integer("Morphology kernel", self.morphology_kernel, 1, 31, odd=True)
        _integer("Morphology iterations", self.morphology_iterations, 1, 5)
        _integer("Canny lower threshold", self.canny_low, 0, 254)
        _integer("Canny upper threshold", self.canny_high, 1, 255)
        if self.canny_low >= self.canny_high:
            raise PreprocessingError(
                "Canny lower threshold must be below the upper threshold."
            )
        if self.morphology is not Morphology.NONE and self.threshold is Threshold.NONE:
            raise PreprocessingError(
                "Choose a binary threshold method before applying morphology."
            )
        if not self.grayscale and (
            self.noise is not Noise.NONE
            or self.contrast is not Contrast.NONE
            or self.threshold is not Threshold.NONE
            or self.canny
        ):
            raise PreprocessingError(
                "Enable grayscale to use filtering, thresholding, or Canny."
            )


PRESETS: Mapping[str, PreprocessingConfig] = MappingProxyType(
    {
        "Original": PreprocessingConfig(max_dimension=None, grayscale=False),
        "Standard printed receipt": PreprocessingConfig(
            noise=Noise.GAUSSIAN, threshold=Threshold.OTSU
        ),
        "Uneven lighting": PreprocessingConfig(
            contrast=Contrast.CLAHE, threshold=Threshold.ADAPTIVE_GAUSSIAN
        ),
        "Noisy receipt": PreprocessingConfig(
            noise=Noise.MEDIAN, threshold=Threshold.OTSU
        ),
        "Edge detection": PreprocessingConfig(
            noise=Noise.GAUSSIAN, canny=True, edge_source=EdgeSource.DENOISED
        ),
    }
)


@dataclass(frozen=True, slots=True)
class PixelInfo:
    """Dimensions and pixel representation for an input, stage, or output."""

    width: int
    height: int
    channels: int
    dtype: str


@dataclass(frozen=True, slots=True, eq=False)
class ImageStage:
    """A named, read-only stage and the settings and time used to produce it."""

    name: StageName
    image: Pixels
    elapsed_ms: float | None = None
    parameters: tuple[tuple[str, str | int | float], ...] = ()

    @property
    def info(self) -> PixelInfo:
        height, width = self.image.shape[:2]
        channels = 1 if self.image.ndim == 2 else self.image.shape[2]
        return PixelInfo(width, height, channels, str(self.image.dtype))


@dataclass(frozen=True, slots=True, eq=False)
class PreprocessingResult:
    """Executed stages, separate edges, final intensity image, and elapsed time."""

    stages: tuple[ImageStage, ...]
    skipped: tuple[StageName, ...]
    output: ImageStage
    total_ms: float

    @property
    def input_info(self) -> PixelInfo:
        return self.stages[0].info

    @property
    def output_info(self) -> PixelInfo:
        return self.output.info

    @property
    def edges(self) -> ImageStage | None:
        return next(
            (stage for stage in self.stages if stage.name is StageName.EDGES), None
        )


def _validate_image(image: Pixels, *, grayscale_only: bool = False) -> None:
    if not isinstance(image, np.ndarray) or image.dtype != np.uint8 or not image.size:
        raise PreprocessingError("Provide a non-empty uint8 NumPy image.")
    if image.ndim != 2 and (grayscale_only or image.ndim != 3 or image.shape[2] != 3):
        expected = (
            "H × W grayscale" if grayscale_only else "H × W grayscale or H × W × 3 RGB"
        )
        raise PreprocessingError(f"Expected an {expected} image.")


def resize_image(image: Pixels, max_dimension: int) -> Pixels:
    """Downscale RGB or grayscale with area interpolation and keep the aspect ratio."""
    _validate_image(image)
    _integer("Maximum dimension", max_dimension, 1, 10_000)
    height, width = image.shape[:2]
    if max(height, width) <= max_dimension:
        return image
    scale = max_dimension / max(height, width)
    size = (max(1, round(width * scale)), max(1, round(height * scale)))
    return resize_pixels(image, size)


def resize_pixels(
    image: Pixels, size: tuple[int, int], interpolation: int = cv2.INTER_AREA
) -> Pixels:
    """Resize to explicit (width, height); production downscaling defaults to area."""
    _validate_image(image)
    if any(type(n) is not int or not 1 <= n <= 10_000 for n in size):
        raise PreprocessingError("Invalid target image dimensions.")
    return cv2.resize(image, size, interpolation=interpolation)


def to_grayscale(image: Pixels) -> Pixels:
    """Convert H × W × 3 RGB to H × W grayscale or reuse an existing gray image."""
    _validate_image(image)
    if image.ndim == 2:
        return image
    return cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)


def reduce_noise(gray: Pixels, config: PreprocessingConfig) -> Pixels:
    """Apply one configured filter to a grayscale image."""
    _validate_image(gray, grayscale_only=True)
    kernel = config.noise_kernel
    if config.noise is Noise.GAUSSIAN:
        return cv2.GaussianBlur(gray, (kernel, kernel), sigmaX=config.gaussian_sigma)
    if config.noise is Noise.MEDIAN:
        return cv2.medianBlur(gray, kernel)
    return gray


def enhance_contrast(gray: Pixels, config: PreprocessingConfig) -> Pixels:
    """Remap grayscale intensities globally or with clipped tile histograms."""
    _validate_image(gray, grayscale_only=True)
    if config.contrast is Contrast.EQUALIZE:
        return cv2.equalizeHist(gray)
    if config.contrast is Contrast.CLAHE:
        clahe = cv2.createCLAHE(
            clipLimit=config.clahe_clip_limit, tileGridSize=config.clahe_tiles
        )
        return clahe.apply(gray)
    return gray


def threshold_image(
    gray: Pixels, config: PreprocessingConfig
) -> tuple[Pixels, float | None]:
    """Return the binary image and global cutoff, or no cutoff for local methods."""
    _validate_image(gray, grayscale_only=True)
    binary_type = (
        cv2.THRESH_BINARY
        if config.polarity is Polarity.DARK_TEXT
        else cv2.THRESH_BINARY_INV
    )
    if config.threshold is Threshold.NONE:
        return gray, None
    if config.threshold is Threshold.GLOBAL:
        cutoff, binary = cv2.threshold(gray, config.global_threshold, 255, binary_type)
        return binary, cutoff
    if config.threshold is Threshold.OTSU:
        cutoff, binary = cv2.threshold(gray, 0, 255, binary_type | cv2.THRESH_OTSU)
        return binary, cutoff
    adaptive = (
        cv2.ADAPTIVE_THRESH_MEAN_C
        if config.threshold is Threshold.ADAPTIVE_MEAN
        else cv2.ADAPTIVE_THRESH_GAUSSIAN_C
    )
    binary = cv2.adaptiveThreshold(
        gray, 255, adaptive, binary_type, config.adaptive_block, config.adaptive_c
    )
    return binary, None


def apply_morphology(binary: Pixels, config: PreprocessingConfig) -> Pixels:
    """Apply morphology to a 0/255 image with text treated as foreground."""
    _validate_image(binary, grayscale_only=True)
    if config.morphology is Morphology.NONE:
        return binary
    operation = {
        Morphology.ERODE: cv2.MORPH_ERODE,
        Morphology.DILATE: cv2.MORPH_DILATE,
        Morphology.OPEN: cv2.MORPH_OPEN,
        Morphology.CLOSE: cv2.MORPH_CLOSE,
    }[config.morphology]
    kernel = morphology_kernel(config)
    dark_text = config.polarity is Polarity.DARK_TEXT
    foreground = cv2.bitwise_not(binary) if dark_text else binary
    result = cv2.morphologyEx(
        foreground, operation, kernel, iterations=config.morphology_iterations
    )
    # This destination belongs to the current stage. The caller's array is untouched.
    if dark_text:
        cv2.bitwise_not(result, dst=result)
    return result


def morphology_kernel(config: PreprocessingConfig) -> Pixels:
    """Return the actual structuring element used by production morphology."""
    shape = {
        KernelShape.RECTANGLE: cv2.MORPH_RECT,
        KernelShape.CROSS: cv2.MORPH_CROSS,
        KernelShape.ELLIPSE: cv2.MORPH_ELLIPSE,
    }[config.morphology_shape]
    size = config.morphology_kernel
    return cv2.getStructuringElement(shape, (size, size))


def canny_edges(gray: Pixels, config: PreprocessingConfig) -> Pixels:
    """Return a two-dimensional 0/255 edge map with white edge pixels."""
    _validate_image(gray, grayscale_only=True)
    return cv2.Canny(gray, config.canny_low, config.canny_high, L2gradient=True)


def preprocess(
    image: Pixels, config: PreprocessingConfig = PRESETS["Standard printed receipt"]
) -> PreprocessingResult:
    """Process Phase 2 RGB without changing the caller's array or acquisition bytes."""
    began = perf_counter_ns()
    _validate_image(image)
    original = image.view()
    original.setflags(write=False)
    stages = [ImageStage(StageName.ORIGINAL, original)]

    def run(
        name: StageName,
        operation: Callable[[], Pixels],
        **parameters: str | int | float,
    ) -> Pixels:
        started = perf_counter_ns()
        pixels = operation()
        elapsed = (perf_counter_ns() - started) / 1e6
        pixels.setflags(write=False)
        stages.append(ImageStage(name, pixels, elapsed, tuple(parameters.items())))
        return pixels

    working = original
    if (
        config.max_dimension is not None
        and max(working.shape[:2]) > config.max_dimension
    ):
        limit = config.max_dimension
        working = run(
            StageName.RESIZED,
            lambda: resize_image(working, limit),
            max_dimension=limit,
            interpolation="Area",
        )
    if config.grayscale and working.ndim == 3:
        working = run(
            StageName.GRAYSCALE, lambda: to_grayscale(working), conversion="RGB to gray"
        )

    gray = working
    edge_input = gray
    edge_input_name = EdgeSource.GRAYSCALE
    if config.noise is not Noise.NONE:
        noise_params: dict[str, str | int | float] = {
            "method": config.noise,
            "kernel": config.noise_kernel,
        }
        if config.noise is Noise.GAUSSIAN:
            noise_params["sigma"] = config.gaussian_sigma
        working = run(
            StageName.DENOISED, lambda: reduce_noise(working, config), **noise_params
        )
        if config.edge_source is EdgeSource.DENOISED:
            edge_input = working
            edge_input_name = EdgeSource.DENOISED
    if config.contrast is not Contrast.NONE:
        contrast_params: dict[str, str | int | float] = {"method": config.contrast}
        if config.contrast is Contrast.CLAHE:
            cols, rows = config.clahe_tiles
            contrast_params.update(
                clip_limit=config.clahe_clip_limit, tiles=f"{cols} × {rows}"
            )
        working = run(
            StageName.CONTRAST,
            lambda: enhance_contrast(working, config),
            **contrast_params,
        )
    if config.threshold is not Threshold.NONE:
        started = perf_counter_ns()
        working, cutoff = threshold_image(working, config)
        elapsed = (perf_counter_ns() - started) / 1e6
        threshold_params: dict[str, str | int | float] = {
            "method": config.threshold,
            "polarity": config.polarity,
        }
        if cutoff is None:
            threshold_params.update(
                block_size=config.adaptive_block, constant_c=config.adaptive_c
            )
        else:
            threshold_params["selected_threshold"] = cutoff
        working.setflags(write=False)
        stages.append(
            ImageStage(
                StageName.THRESHOLDED, working, elapsed, tuple(threshold_params.items())
            )
        )
    if config.morphology is not Morphology.NONE:
        run(
            StageName.MORPHOLOGY,
            lambda: apply_morphology(working, config),
            method=config.morphology,
            kernel=config.morphology_kernel,
            shape=config.morphology_shape,
            iterations=config.morphology_iterations,
            polarity=config.polarity,
        )
    output = stages[-1]

    if config.canny:
        run(
            StageName.EDGES,
            lambda: canny_edges(edge_input, config),
            source=edge_input_name,
            lower_threshold=config.canny_low,
            upper_threshold=config.canny_high,
            gradient="L2",
        )

    executed = {stage.name for stage in stages}
    skipped = tuple(name for name in StageName if name not in executed)
    return PreprocessingResult(
        tuple(stages), skipped, output, (perf_counter_ns() - began) / 1e6
    )
