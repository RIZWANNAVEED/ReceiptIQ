"""Bundled lab sources and independent reference text."""

import io
import json
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from receiptiq.acquisition import (
    AcquiredImage,
    ImageSource,
    acquire_bytes,
    acquire_file,
)

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
LINE_FIXTURE = "Geometry · Synthetic skew lines"
GROUPS = {
    "receipts": "Receipt",
    "variations": "Variation",
    "detection": "Geometry",
    "categories": "Mixed receipt",
}


@dataclass(frozen=True, slots=True, eq=False)
class LabInput:
    receipt: AcquiredImage
    label: str
    synthetic: bool = False
    reference: str | None = None


def sample_paths():
    paths = {}
    for folder, group in GROUPS.items():
        for path in sorted((SAMPLES / folder).iterdir()):
            if path.suffix.lower() in (".jpg", ".jpeg", ".png"):
                paths[f"{group} · {path.stem.replace('-', ' ').title()}"] = path
    return paths


def line_fixture():
    """Eight parallel strokes with a known slope, rendered only in memory."""
    pixels = np.full((450, 650, 3), 255, np.uint8)
    for y in range(56, 373, 44):
        cv2.line(pixels, (90, y), (554, y + 33), (20, 20, 20), 3, cv2.LINE_AA)
    data = io.BytesIO()
    Image.fromarray(pixels).save(data, format="PNG")
    receipt = acquire_bytes(
        data.getvalue(), "synthetic-skew-lines.png", source=ImageSource.SAMPLE
    )
    return LabInput(receipt, LINE_FIXTURE, True)


def load_sample(label):
    if label == LINE_FIXTURE:
        return line_fixture()
    path = sample_paths()[label]
    manifest = json.loads(
        (SAMPLES / "receipts" / "ground-truth.json").read_text(encoding="utf-8")
    )
    folder = path.parent.name
    if folder == "receipts":
        reference = manifest["receipts"].get(path.name)
        if reference is None:
            detailed = json.loads(
                (SAMPLES / folder / "structured-ground-truth.json").read_text(
                    encoding="utf-8"
                )
            )
            reference = detailed.get(path.name, {}).get("text")
    elif folder in ("variations", "detection"):
        mapping = manifest[
            "variations" if folder == "variations" else "geometric_scenes"
        ]
        reference = manifest["receipts"].get(mapping.get(path.name))
    else:
        manifest_path = SAMPLES / folder / "ground-truth.json"
        reference = (
            json.loads(manifest_path.read_text(encoding="utf-8"))
            .get(path.name, {})
            .get("text")
            if manifest_path.exists()
            else None
        )
    return LabInput(
        acquire_file(path, source=ImageSource.SAMPLE), label, True, reference
    )
