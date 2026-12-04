"""Verify every synthetic receipt and write measured timings and comparison images."""

import platform
from pathlib import Path
from statistics import median

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from receiptiq.acquisition import acquire_file
from receiptiq.preprocessing import (
    PRESETS,
    Pixels,
    PreprocessingResult,
    StageName,
    preprocess,
)
from scripts.generate_variations import SAMPLE_DIR, VARIATION_DIR, VARIATION_NAMES

DOC_DIR = SAMPLE_DIR.parents[1] / "docs"
EXAMPLE_DIR = DOC_DIR / "examples"
REPEATS = 5
PANEL_PRESETS = {
    "uneven-lighting": "Uneven lighting",
    "low-contrast": "Uneven lighting",
    "salt-and-pepper": "Noisy receipt",
}
Comparison = tuple[str, tuple[Image.Image, ...]]


def _check_outputs(preset: str, result: PreprocessingResult, original: Pixels) -> None:
    assert result.input_info.channels == 3
    np.testing.assert_array_equal(result.stages[0].image, original)
    longest = max(original.shape[:2])
    limit = PRESETS[preset].max_dimension
    expected = min(longest, limit) if limit is not None else longest
    assert max(result.output.image.shape[:2]) == expected
    for stage in result.stages:
        assert stage.image.dtype == np.uint8
        if stage.name not in (StageName.ORIGINAL, StageName.RESIZED):
            assert stage.image.ndim == 2
        if stage.name in (StageName.THRESHOLDED, StageName.EDGES):
            assert np.unique(stage.image).tolist() == [0, 255]


def _compare(path: Path) -> tuple[list[str], Comparison]:
    acquired = acquire_file(path)
    original = acquired.rgb.copy()
    results = {}
    latencies = []
    for name, preset in PRESETS.items():
        result = preprocess(acquired.rgb, preset)
        results[name] = result
        _check_outputs(name, result, original)
        latencies.append(
            median(preprocess(acquired.rgb, preset).total_ms for _ in range(REPEATS))
        )
    np.testing.assert_array_equal(acquired.rgb, original)
    assert acquired.original_bytes == path.read_bytes()
    assert results["Original"].output.image.shape == original.shape

    title = path.stem.replace("-", " ").title()
    width, height = acquired.rgb.shape[1], acquired.rgb.shape[0]
    processed_name = PANEL_PRESETS.get(path.stem, "Standard printed receipt")
    processed = results[processed_name]
    grayscale = next(
        stage.image for stage in processed.stages if stage.name is StageName.GRAYSCALE
    )
    edges = results["Edge detection"].edges
    assert edges is not None
    panels = tuple(
        ImageOps.contain(
            Image.fromarray(image), (215, 238), Image.Resampling.LANCZOS
        ).convert("RGB")
        for image in (original, grayscale, processed.output.image, edges.image)
    )
    values = [
        title,
        f"{width} × {height}",
        *(f"{elapsed:.3f}" for elapsed in latencies),
    ]
    return values, (f"{title} · {processed_name} · {width} × {height}", panels)


def _comparison_sheet(title: str, rows: list[Comparison], destination: Path) -> None:
    """Lay out actual input, grayscale, threshold, and Canny images in a grid."""
    gap, panel, row_height = 18, 225, 280
    sheet = Image.new(
        "RGB", (4 * panel + 5 * gap, 100 + len(rows) * row_height), "#f4f6f8"
    )
    draw = ImageDraw.Draw(sheet)
    title_font = ImageFont.load_default(size=24)
    label_font = ImageFont.load_default(size=17)
    ink = "#1e2e40"
    draw.text((gap, 16), title, fill=ink, font=title_font)
    for col, label in enumerate(
        ("Original RGB", "Grayscale", "Binary output", "Canny edges")
    ):
        draw.text((gap + col * (panel + gap), 57), label, fill=ink, font=label_font)
    for row, (label, images) in enumerate(rows):
        top = 96 + row * row_height
        draw.text((gap, top), label, fill=ink, font=label_font)
        for col, image in enumerate(images):
            x = gap + col * (panel + gap) + (panel - image.width) // 2
            sheet.paste(image, (x, top + 27))
    sheet.save(destination)


def generate_evidence() -> None:
    """Run sanity checks locally, and write examples and genuine timings."""
    clean = sorted(
        path
        for path in SAMPLE_DIR.iterdir()
        if path.suffix in (".jpg", ".jpeg", ".png")
    )
    variations = [VARIATION_DIR / f"{name}.png" for name in VARIATION_NAMES]
    assert len(clean) == 5
    for preset in PRESETS.values():
        preprocess(acquire_file(clean[0]).rgb, preset)

    EXAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Phase 3 preprocessing measurements",
        "",
        f"Each number is the median of {REPEATS} measured local CPU runs per fixture and preset "
        f"using Python {platform.python_version()} and OpenCV {cv2.__version__} "
        f"on {platform.system()} {platform.machine()}. Each preset had a warm-up before the measured runs. "
        "Decoding, fixture generation, output checks, and rendering are outside these timings.",
        "",
        "All 12 inputs ran through all five presets. Checks verified original bytes and pixels, "
        "output dimensions and data type, grayscale shape, and both pixel values in binary "
        "threshold and edge maps. These are synthetic development samples and preliminary latency "
        "measurements. OCR accuracy was outside this check.",
        "",
        "| Fixture | Input (px) | "
        + " | ".join(f"{name} (ms)" for name in PRESETS)
        + " |",
        "| " + " | ".join(["---"] * (2 + len(PRESETS))) + " |",
    ]
    for title, paths, filename in (
        ("Clean synthetic receipts", clean, "phase3-clean.png"),
        ("Synthetic grocery receipt variations", variations, "phase3-variations.png"),
    ):
        rows = []
        for path in paths:
            times, images = _compare(path)
            lines.append("| " + " | ".join(times) + " |")
            rows.append(images)
        _comparison_sheet(title, rows, EXAMPLE_DIR / filename)

    lines.extend(
        (
            "",
            "The comparison sheets resize images for display. The Binary output column uses the preset "
            "listed in each row. The Canny column uses the Edge detection preset.",
            "",
            "- [Clean receipt comparison](examples/phase3-clean.png)",
            "- [Synthetic variation comparison](examples/phase3-variations.png)",
            "",
        )
    )
    report = DOC_DIR / "phase3-measurements.md"
    report.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(report.read_text(encoding="utf-8"))


if __name__ == "__main__":
    generate_evidence()
