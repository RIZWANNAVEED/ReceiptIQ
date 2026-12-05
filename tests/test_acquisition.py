"""Tests for encoded receipt input, validation limits, and RGB normalization."""

import hashlib
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest
from PIL import ExifTags, Image, PngImagePlugin

from receiptiq.acquisition import (
    ImageLimits,
    ImageSource,
    ImageValidationError,
    acquire_bytes,
    acquire_file,
    bgr_to_rgb,
    normalize_rgb,
    rgb_to_bgr,
    rgb_to_pillow,
)

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "samples" / "receipts"


def encode(image, image_format="PNG", **options):
    output = BytesIO()
    image.save(output, format=image_format, **options)
    return output.getvalue()


@pytest.mark.parametrize(
    ("filename", "image_format"),
    [("receipt.jpg", "JPEG"), ("receipt.jpeg", "JPEG"), ("receipt.png", "PNG")],
)
def test_load_supported_bytes(filename, image_format):
    data = encode(Image.new("RGB", (145, 115), (220, 20, 30)), image_format)

    result = acquire_bytes(data, filename)

    assert result.rgb.shape == (115, 145, 3)
    assert result.rgb.dtype == np.uint8
    assert result.metadata.detected_format == image_format
    assert not result.metadata.extension_mismatch
    assert result.metadata.source == ImageSource.UPLOAD


def test_local_sample_file():
    sample = SAMPLE_DIR / "grocery.png"
    result = acquire_file(sample, source=ImageSource.SAMPLE)

    assert result.metadata.filename == sample.name
    assert result.metadata.source == ImageSource.SAMPLE
    assert result.original_bytes == sample.read_bytes()


def test_camera_source_preserves_bytes_and_hash():
    data = encode(Image.new("RGB", (145, 115)), "JPEG")

    result = acquire_bytes(data, "capture.jpg", source=ImageSource.CAMERA)

    assert result.original_bytes == data
    assert result.metadata.filename == "capture.jpg"
    assert result.metadata.file_size == len(data)
    assert (result.metadata.width, result.metadata.height) == (145, 115)
    assert result.metadata.original_mode == "RGB"
    assert result.metadata.original_channels == 3
    assert result.metadata.source == ImageSource.CAMERA
    assert result.metadata.sha256 == hashlib.sha256(data).hexdigest()
    assert result.original_orientation_preview is None


@pytest.mark.parametrize("filename", ["receipt.jpg", "receipt.txt", "receipt"])
def test_mismatched_filename_still_loads(filename):
    data = encode(Image.new("RGB", (145, 115)))

    result = acquire_bytes(data, filename)

    assert result.metadata.filename == filename
    assert result.metadata.extension_mismatch
    assert result.metadata.detected_format == "PNG"


@pytest.mark.parametrize(
    ("data", "message"), [(b"", "empty"), (b"some text", "Unreadable")]
)
def test_empty_and_invalid_bytes(data, message):
    with pytest.raises(ImageValidationError, match=message):
        acquire_bytes(data, "receipt.png")


def test_unsupported_image_cannot_pass_as_png():
    data = encode(Image.new("RGB", (145, 115)), "BMP")

    with pytest.raises(ImageValidationError, match="unsupported"):
        acquire_bytes(data, "receipt.png")


@pytest.mark.parametrize("image_format", ["PNG", "JPEG"])
def test_corrupted_and_truncated_images(image_format):
    data = encode(Image.new("RGB", (145, 115)), image_format)
    corrupt = data[: len(data) // 2]

    with pytest.raises(ImageValidationError, match="damaged|Unreadable"):
        acquire_bytes(corrupt, "receipt.png")


def test_png_with_damaged_image_data_is_rejected():
    data = bytearray(encode(Image.new("RGB", (145, 115))))
    data[data.index(b"IDAT") + 4] ^= 0xFF

    with pytest.raises(ImageValidationError, match="damaged"):
        acquire_bytes(bytes(data), "receipt.png")


def test_animated_png_is_rejected():
    first = Image.new("RGB", (145, 115), "red")
    second = Image.new("RGB", (145, 115), "blue")
    data = encode(first, save_all=True, append_images=[second])

    with pytest.raises(ImageValidationError, match="single still image"):
        acquire_bytes(data, "receipt.png")


def test_file_size_is_checked_for_bytes_and_local_files(tmp_path):
    data = encode(Image.new("RGB", (145, 115)))
    limits = ImageLimits(max_file_bytes=len(data) - 1)
    path = tmp_path / "receipt.png"
    path.write_bytes(data)

    with pytest.raises(ImageValidationError, match="byte limit"):
        acquire_bytes(data, path.name, limits=limits)
    with pytest.raises(ImageValidationError, match="byte limit"):
        acquire_file(path, limits=limits)


def test_unreadable_local_file_gives_a_clear_error(tmp_path):
    with pytest.raises(ImageValidationError, match="could not be read"):
        acquire_file(tmp_path / "missing.png")


def test_pixel_limit_is_checked_before_decoding(monkeypatch):
    data = encode(Image.new("RGB", (145, 115)))
    load = Mock(side_effect=AssertionError("Decoder ran before dimension validation"))
    monkeypatch.setattr(PngImagePlugin.PngImageFile, "load", load)

    with pytest.raises(ImageValidationError, match="10,000-pixel limit"):
        acquire_bytes(data, "receipt.png", limits=ImageLimits(max_pixels=10_000))
    load.assert_not_called()


@pytest.mark.parametrize("size", [(99, 140), (140, 99)])
def test_minimum_dimensions(size):
    data = encode(Image.new("RGB", size))

    with pytest.raises(ImageValidationError, match="at least 100 × 100"):
        acquire_bytes(data, "receipt.png")


def test_configured_limits_are_inclusive():
    data = encode(Image.new("L", (100, 100)))
    limits = ImageLimits(max_pixels=10_000, max_file_bytes=len(data))

    assert acquire_bytes(data, "exact.png", limits=limits).rgb.shape == (100, 100, 3)


@pytest.mark.parametrize("pillow_limit", [12_000, 5_000], ids=["warning", "error"])
def test_pillow_decompression_bomb_is_handled(monkeypatch, pillow_limit):
    data = encode(Image.new("RGB", (150, 100)))
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", pillow_limit)

    with pytest.raises(ImageValidationError, match="too large to decode safely"):
        acquire_bytes(data, "receipt.png")


@pytest.mark.parametrize(
    ("orientation", "transformation"),
    [
        (1, None),
        (2, Image.Transpose.FLIP_LEFT_RIGHT),
        (3, Image.Transpose.ROTATE_180),
        (4, Image.Transpose.FLIP_TOP_BOTTOM),
        (5, Image.Transpose.TRANSPOSE),
        (6, Image.Transpose.ROTATE_270),
        (7, Image.Transpose.TRANSVERSE),
        (8, Image.Transpose.ROTATE_90),
    ],
)
def test_exif_orientations_preserve_original_bytes(orientation, transformation):
    image = Image.new("RGB", (145, 115), "white")
    image.paste("red", (0, 0, 65, 30))
    image.paste("blue", (75, 60, 145, 115))
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = orientation
    data = encode(image, exif=exif)

    result = acquire_bytes(data, "oriented.png")

    expected = image if transformation is None else image.transpose(transformation)
    np.testing.assert_array_equal(result.rgb, np.asarray(expected))
    assert result.metadata.orientation_corrected == (transformation is not None)
    if transformation is not None:
        np.testing.assert_array_equal(
            result.original_orientation_preview, np.asarray(image)
        )
    assert result.original_bytes == data
    assert (result.metadata.width, result.metadata.height) == image.size


def test_color_conversions_preserve_channel_order():
    rgb = np.array([[[255, 0, 20], [0, 40, 255]]], dtype=np.uint8)
    expected_bgr = np.array([[[20, 0, 255], [255, 40, 0]]], dtype=np.uint8)

    np.testing.assert_array_equal(rgb_to_bgr(rgb), expected_bgr)
    np.testing.assert_array_equal(bgr_to_rgb(expected_bgr), rgb)
    np.testing.assert_array_equal(normalize_rgb(rgb_to_pillow(rgb)), rgb)


def test_grayscale_is_normalized_to_three_channels():
    result = acquire_bytes(encode(Image.new("L", (145, 115), 83)), "gray.png")

    assert result.metadata.original_mode == "L"
    assert result.metadata.original_channels == 1
    assert result.rgb[0, 0].tolist() == [83, 83, 83]


def test_rgba_is_composited_on_white():
    image = Image.new("RGBA", (145, 115), (255, 0, 0, 128))
    image.putpixel((1, 0), (0, 0, 255, 0))
    image.putpixel((2, 0), (0, 0, 255, 255))

    result = acquire_bytes(encode(image), "alpha.png")

    assert result.metadata.original_mode == "RGBA"
    assert result.metadata.original_channels == 4
    assert result.rgb[0, :3].tolist() == [[255, 127, 127], [255, 255, 255], [0, 0, 255]]


def test_palette_transparency_is_composited_on_white():
    image = Image.new("P", (145, 115))
    image.putpalette([0, 0, 0, 255, 0, 0] + [0] * 762)
    image.putpixel((1, 0), 1)

    result = acquire_bytes(encode(image, transparency=0), "indexed.png")

    assert result.rgb[0, :2].tolist() == [[255, 255, 255], [255, 0, 0]]
