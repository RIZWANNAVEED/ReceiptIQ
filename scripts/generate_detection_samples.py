"""Small deterministic synthetic photographs with explicit ground-truth boundaries."""

import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from scripts.generate_samples import SAMPLE_DIR

DETECTION_DIR = SAMPLE_DIR.parent / "detection"
SCENARIOS = {
    "straight": [[220, 65], [610, 65], [610, 610], [220, 610]],
    "rotated": [[300, 45], [660, 180], [460, 650], [100, 515]],
    "perspective": [[270, 60], [620, 130], [680, 610], [120, 580]],
    "long-narrow": [[330, 25], [500, 45], [520, 665], [290, 650]],
    "textured": [[220, 65], [610, 65], [610, 610], [220, 610]],
    "uneven-lighting": [[270, 60], [620, 130], [680, 610], [120, 580]],
    "shadow": [[220, 65], [610, 65], [610, 610], [220, 610]],
    "partial": [[220, -60], [610, -60], [610, 610], [220, 610]],
    "weak-contrast": [[220, 65], [610, 65], [610, 610], [220, 610]],
    "distractors": [[380, 60], [745, 100], [710, 630], [360, 610]],
    "fills-frame": [[0, 0], [849, 0], [849, 699], [0, 699]],
    "no-receipt": None,
    "ambiguous": [[70, 100], [350, 100], [350, 600], [70, 600]],
}


def generate_detection_samples(directory: Path = DETECTION_DIR) -> dict:
    """Project the clean fictional receipt onto backgrounds with known corners."""
    directory.mkdir(parents=True, exist_ok=True)
    receipt = np.asarray(Image.open(SAMPLE_DIR / "grocery.png").convert("RGB"))
    height, width = receipt.shape[:2]
    source = np.array(
        [[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]], np.float32
    )
    rng = np.random.default_rng(412)
    manifest = {}
    for name, corners in SCENARIOS.items():
        background = np.full((700, 850, 3), (66, 88, 100), np.uint8)
        if name == "textured":
            texture = rng.integers(-16, 17, background.shape[:2], dtype=np.int16)
            background = np.clip(
                background.astype(np.int16) + texture[:, :, None], 0, 255
            ).astype(np.uint8)
        if name == "weak-contrast":
            background[:] = (248, 246, 236)
        if name == "distractors":
            cv2.rectangle(background, (20, 90), (300, 330), (190, 120, 90), -1)
            cv2.rectangle(background, (35, 440), (270, 610), (100, 160, 180), -1)
        if name == "no-receipt":
            for radius in (80, 120, 180):
                cv2.circle(background, (425, 350), radius, (160, 190, 180), 3)
        if corners is not None:
            matrix = cv2.getPerspectiveTransform(source, np.array(corners, np.float32))
            projected = cv2.warpPerspective(receipt, matrix, (850, 700))
            mask = cv2.warpPerspective(
                np.full((height, width), 255, np.uint8), matrix, (850, 700)
            )
            background[mask > 127] = projected[mask > 127]
        if name == "ambiguous":
            second = np.array(
                [[500, 100], [780, 100], [780, 600], [500, 600]], np.float32
            )
            matrix = cv2.getPerspectiveTransform(source, second)
            image = cv2.warpPerspective(receipt, matrix, (850, 700))
            mask = cv2.warpPerspective(
                np.full((height, width), 255, np.uint8), matrix, (850, 700)
            )
            background[mask > 127] = image[mask > 127]
        if name == "uneven-lighting":
            light = np.linspace(0.48, 1, 850)[None, :, None]
            background = np.rint(background * light).astype(np.uint8)
        if name == "shadow":
            shade = np.ones((700, 850), np.float32)
            shade[70:630, 185:235] = 0.55
            shade = cv2.GaussianBlur(shade, (31, 31), 10)
            background = np.rint(background * shade[:, :, None]).astype(np.uint8)
        filename = name + ".png"
        Image.fromarray(background).save(directory / filename)
        manifest[name] = {
            "file": filename,
            "synthetic": True,
            "corners": corners,
            "eligible": name
            not in ("partial", "fills-frame", "no-receipt", "ambiguous"),
            "expected": "fallback"
            if name
            in ("partial", "fills-frame", "no-receipt", "ambiguous", "weak-contrast")
            else "detection",
        }
    (directory / "ground-truth.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


if __name__ == "__main__":
    generate_detection_samples()
