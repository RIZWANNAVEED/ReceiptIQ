"""Generate reproducible synthetic variants without changing the clean fixtures."""

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from scripts.generate_samples import SAMPLE_DIR

VARIATION_DIR = SAMPLE_DIR.parent / "variations"
VARIATION_NAMES = (
    "uneven-lighting",
    "low-contrast",
    "gaussian-noise",
    "salt-and-pepper",
    "mild-blur",
    "low-resolution",
    "high-resolution",
)


def generate_variations(directory: Path = VARIATION_DIR) -> tuple[Path, ...]:
    """Write seven labeled PNG variations based on the fictional grocery sample."""
    with Image.open(SAMPLE_DIR / "grocery.png") as source:
        pixels = np.asarray(ImageOps.exif_transpose(source).convert("RGB"))

    height, width = pixels.shape[:2]
    rng = np.random.default_rng(20261204)
    y = np.linspace(0, 1, height, dtype=np.float32)[:, None]
    x = np.linspace(0, 1, width, dtype=np.float32)[None, :]
    illumination = 0.34 + 0.62 * (0.7 * x + 0.3 * y)
    signal = pixels.astype(np.float32)
    noise = rng.normal(0, 16, size=(height, width, 1))
    selection = rng.random((height, width))
    salt_and_pepper = pixels.copy()
    salt_and_pepper[selection < 0.018] = 0
    salt_and_pepper[selection > 0.982] = 255

    variants = (
        np.rint(signal * illumination[:, :, None]).astype(np.uint8),
        np.rint(151 + (signal - 128) * 0.28).astype(np.uint8),
        np.clip(np.rint(signal + noise), 0, 255).astype(np.uint8),
        salt_and_pepper,
        cv2.GaussianBlur(pixels, (7, 7), 1.25),
        cv2.resize(pixels, (width // 2, height // 2), interpolation=cv2.INTER_AREA),
        cv2.resize(pixels, (width * 3, height * 3), interpolation=cv2.INTER_CUBIC),
    )
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for label, variant in zip(VARIATION_NAMES, variants, strict=True):
        path = directory / f"{label}.png"
        Image.fromarray(variant).save(path)
        paths.append(path)
    return tuple(paths)


if __name__ == "__main__":
    for path in generate_variations():
        print(path)
