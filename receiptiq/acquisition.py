"""Validate receipt images and prepare a consistent RGB representation."""

import hashlib
import warnings
from dataclasses import dataclass
from enum import StrEnum
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
from numpy.typing import NDArray
from PIL import ExifTags, Image, ImageOps, UnidentifiedImageError

RGBArray = NDArray[np.uint8]
PREVIEW_SIZE = (1200, 1200)
FORMAT_EXTENSIONS = {"JPEG": {".jpg", ".jpeg"}, "PNG": {".png"}}


class ImageSource(StrEnum):
    """Where the receipt entered the application."""

    UPLOAD = "Upload"
    CAMERA = "Camera"
    SAMPLE = "Sample receipt"
    LOCAL_FILE = "Local file"


class ImageValidationError(ValueError):
    """An acquisition problem that can be shown to the user."""


@dataclass(frozen=True, slots=True)
class ImageLimits:
    """Byte and pixel limits for a single receipt image."""

    max_file_bytes: int = 15 * 1024 * 1024
    max_pixels: int = 25_000_000
    min_width: int = 100
    min_height: int = 100

    def __post_init__(self) -> None:
        if (
            min(self.max_file_bytes, self.max_pixels, self.min_width, self.min_height)
            < 1
        ):
            raise ValueError("Image limits must be positive.")


DEFAULT_LIMITS = ImageLimits()


@dataclass(frozen=True, slots=True)
class ImageMetadata:
    """Facts about the original file and its normalized representation."""

    filename: str
    detected_format: str
    file_size: int
    width: int
    height: int
    original_mode: str
    original_channels: int
    orientation_corrected: bool
    source: ImageSource
    sha256: str
    extension_mismatch: bool


@dataclass(frozen=True, slots=True)
class AcquiredImage:
    """Exact input bytes alongside a separate, upright H × W × 3 RGB array."""

    original_bytes: bytes
    rgb: RGBArray
    metadata: ImageMetadata
    original_orientation_preview: RGBArray | None


def normalize_rgb(image: Image.Image) -> RGBArray:
    """Convert Pillow pixels into uint8 RGB, compositing transparency onto white."""
    if "A" in image.getbands() or "transparency" in image.info:
        foreground = image.convert("RGBA")
        white = Image.new("RGBA", foreground.size, "white")
        image = Image.alpha_composite(white, foreground)
    return np.array(image.convert("RGB"), dtype=np.uint8)


def rgb_to_pillow(rgb: RGBArray) -> Image.Image:
    """Create a Pillow image from a canonical RGB array."""
    return Image.fromarray(rgb)


def fit_preview(image: Image.Image) -> Image.Image:
    """Limit display size without upscaling or changing the working pixels."""
    if max(image.size) <= PREVIEW_SIZE[0]:
        return image
    return ImageOps.contain(image, PREVIEW_SIZE)


def rgb_to_bgr(rgb: RGBArray) -> NDArray[np.uint8]:
    """Reorder red, green, blue channels for OpenCV operations that expect BGR."""
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def bgr_to_rgb(bgr: NDArray[np.uint8]) -> RGBArray:
    """Convert an OpenCV BGR array back to the application's channel order."""
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)


def _check_dimensions(image: Image.Image, limits: ImageLimits) -> None:
    width, height = image.size
    if width * height > limits.max_pixels:
        raise ImageValidationError(
            f"The image exceeds the {limits.max_pixels:,}-pixel limit."
        )
    if width < limits.min_width or height < limits.min_height:
        raise ImageValidationError(
            f"The image must be at least {limits.min_width} × {limits.min_height} pixels."
        )


def acquire_bytes(
    data: bytes,
    filename: str,
    *,
    source: ImageSource = ImageSource.UPLOAD,
    limits: ImageLimits = DEFAULT_LIMITS,
) -> AcquiredImage:
    """Validate encoded bytes, apply EXIF orientation, and keep the original intact."""
    if not data:
        raise ImageValidationError("The image file is empty.")
    if len(data) > limits.max_file_bytes:
        raise ImageValidationError(
            f"The image file exceeds the {limits.max_file_bytes:,}-byte limit."
        )

    original_preview = None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data), formats=list(FORMAT_EXTENSIONS)) as image:
                detected_format = image.format
                assert detected_format is not None
                _check_dimensions(image, limits)
                if getattr(image, "is_animated", False):
                    raise ImageValidationError(
                        "Choose a single still image instead of an animated PNG."
                    )
                image.verify()

            # verify() invalidates the decoder. Reopen to catch pixel-level corruption.
            with Image.open(BytesIO(data), formats=[detected_format]) as image:
                image.load()
                width, height = image.size
                original_mode = image.mode
                original_channels = len(image.getbands())
                orientation = image.getexif().get(ExifTags.Base.Orientation, 1)
                orientation_corrected = orientation in (2, 3, 4, 5, 6, 7, 8)
                if orientation_corrected:
                    original_preview = normalize_rgb(fit_preview(image))
                    ImageOps.exif_transpose(image, in_place=True)
                rgb = normalize_rgb(image)
    except (Image.DecompressionBombWarning, Image.DecompressionBombError) as exc:
        raise ImageValidationError("The image is too large to decode safely.") from exc
    except UnidentifiedImageError as exc:
        raise ImageValidationError(
            "Unreadable or unsupported image. Choose JPEG or PNG."
        ) from exc
    except ImageValidationError:
        raise
    except (OSError, SyntaxError, ValueError, EOFError) as exc:
        raise ImageValidationError(
            "The image is damaged or could not be decoded."
        ) from exc

    metadata = ImageMetadata(
        filename=filename,
        detected_format=detected_format,
        file_size=len(data),
        width=width,
        height=height,
        original_mode=original_mode,
        original_channels=original_channels,
        orientation_corrected=orientation_corrected,
        source=source,
        sha256=hashlib.sha256(data).hexdigest(),
        extension_mismatch=Path(filename).suffix.lower()
        not in FORMAT_EXTENSIONS[detected_format],
    )
    return AcquiredImage(data, rgb, metadata, original_preview)


def acquire_file(
    path: Path,
    *,
    source: ImageSource = ImageSource.LOCAL_FILE,
    limits: ImageLimits = DEFAULT_LIMITS,
) -> AcquiredImage:
    """Read a local image with a bounded byte count and validate it as usual."""
    try:
        with path.open("rb") as image_file:
            data = image_file.read(limits.max_file_bytes + 1)
    except OSError as exc:
        raise ImageValidationError("The local image file could not be read.") from exc
    return acquire_bytes(data, path.name, source=source, limits=limits)
