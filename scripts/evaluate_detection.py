"""Measure synthetic geometry and produce actual pipeline comparison images."""

import json
from pathlib import Path
from time import perf_counter_ns

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from receiptiq.acquisition import acquire_file
from receiptiq.detection import detect_receipt
from receiptiq.geometry import deskew_receipt, order_corners, polygon_iou
from scripts.generate_detection_samples import DETECTION_DIR

DOCS = Path(__file__).resolve().parents[1] / "docs"


def geometry_metrics(actual, expected, size):
    """Mean cyclically matched corner distance and continuous polygon IoU."""
    first, second = order_corners(actual), order_corners(expected)
    # Equivalent cyclic starts can differ at a diamond's top-edge tie.
    errors = [
        np.linalg.norm(first - np.roll(second, shift, axis=0), axis=1).mean()
        for shift in range(4)
    ]
    error = float(min(errors))
    return error, error / np.hypot(*size), polygon_iou(first, second)


def evaluate(directory=DETECTION_DIR):
    manifest = json.loads((directory / "ground-truth.json").read_text())
    records = []
    examples = []
    for name, case in manifest.items():
        receipt = acquire_file(directory / case["file"])
        before = receipt.rgb.copy()
        result = detect_receipt(receipt.rgb)
        np.testing.assert_array_equal(before, receipt.rgb)
        assert receipt.original_bytes == (directory / case["file"]).read_bytes()
        error, normalized, iou = None, None, None
        status = "fallback"
        if result.success:
            status = "incorrect"
            if case["eligible"]:
                error, normalized, iou = geometry_metrics(
                    result.corners, case["corners"], result.original_size
                )
                if normalized <= 0.02 and iou >= 0.90:
                    status = "success"
        records.append(
            {
                "fixture": name,
                "eligible": case["eligible"],
                "status": status,
                "corner_error_px": error,
                "normalized_error": normalized,
                "iou": iou,
                "score": result.quality_score,
                "timings_ms": result.timings_ms,
                "warnings": result.warnings,
            }
        )
        if name in ("perspective", "textured", "weak-contrast", "partial", "ambiguous"):
            panels = [
                receipt.rgb,
                result.visualizations["Canny edges"],
                result.visualizations["Contours"],
                result.visualizations.get(
                    "Selected corners", result.visualizations["Candidate boundaries"]
                ),
                result.corrected,
            ]
            examples.append((name + " - " + status, panels))
        print(name, status, result.quality_score, iou, flush=True)

    DOCS.mkdir(exist_ok=True)
    (DOCS / "phase4-results.json").write_text(
        json.dumps(records, indent=2) + "\n", encoding="utf-8"
    )
    eligible = [r for r in records if r["eligible"]]
    success = [r for r in eligible if r["status"] == "success"]
    lines = [
        "# Phase 4 synthetic geometric verification",
        "",
        f"Correct automatic detections on fully visible single-receipt cases: {len(success)}/{len(eligible)} "
        f"({100 * len(success) / len(eligible):.1f}%). A correct detection requires IoU ≥ 0.90 and mean corner "
        "error ≤ 2% of the image diagonal. Full-frame and partial receipts, ambiguity, and empty scenes "
        "are reported separately and fallbacks never count as successful detections.",
        "",
        "Corner error averages four Euclidean distances after cyclic corner alignment. Normalized error "
        "divides that value by the original diagonal. IoU is the continuous intersection area divided by "
        "the union area. Timings use perf_counter_ns and are single observed local CPU runs, including "
        "cold-start effects. Manual correction is excluded from the automatic metrics.",
        "",
        "| Fixture | Outcome | Corner error px | Diagonal % | IoU | Detection ms | Warp ms | Total ms |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in records:

        def fmt(v):
            return "—" if v is None else f"{v:.3f}"

        t = r["timings_ms"]
        detection = sum(t[k] for k in ("preparation", "contours", "candidates"))
        lines.append(
            f"| {r['fixture']} | {r['status']} | {fmt(r['corner_error_px'])} | "
            f"{fmt(None if r['normalized_error'] is None else 100 * r['normalized_error'])} | {fmt(r['iou'])} | "
            f"{detection:.2f} | {t['perspective']:.2f} | {t['total']:.2f} |"
        )
    mean_error = float(np.mean([r["corner_error_px"] for r in success]))
    mean_iou = float(np.mean([r["iou"] for r in success]))
    mean_normalized = float(np.mean([r["normalized_error"] for r in success]))
    lines.extend(
        [
            "",
            f"Across the {len(success)} successful automatic detections, mean corner error was "
            f"{mean_error:.3f} px ({100 * mean_normalized:.3f}% of image diagonal), and mean IoU was {mean_iou:.4f}.",
        ]
    )
    deskew_image = np.full((400, 600, 3), 255, np.uint8)
    for y in range(70, 320, 35):
        cv2.line(
            deskew_image,
            (90, y),
            (480, round(y + 390 * np.tan(np.radians(4)))),
            (0, 0, 0),
            2,
        )
    began = perf_counter_ns()
    deskew = deskew_receipt(deskew_image)
    elapsed = (perf_counter_ns() - began) / 1e6
    residual = deskew_receipt(deskew.image)
    lines.extend(
        [
            "",
            f"A separate 600 × 400 controlled line image with 4° slope produced a {deskew.angle:.3f}° "
            f"deskew estimate. Correction applied = {deskew.applied}. The second estimate was "
            f"{residual.angle:.3f}°. The first deskew operation took {elapsed:.3f} ms.",
        ]
    )
    lines += [
        "",
        "The raw JSON records all stage timings, scores, and warnings. Deskew is disabled for these "
        "automatic geometry runs and tested separately on controlled line images. These fixtures are "
        "development examples. Their results cannot establish real-world accuracy.",
        "",
        "![Actual detection stages and fallback examples](examples/phase4-detection.png)",
        "",
    ]
    (DOCS / "phase4-evaluation.md").write_text("\n".join(lines), encoding="utf-8")
    canvas = Image.new("RGB", (1200, 90 + len(examples) * 245), "white")
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default(size=17)
    draw.text(
        (15, 10),
        "Synthetic detection examples - actual pipeline output",
        fill="black",
        font=font,
    )
    for i, label in enumerate(
        ("Original", "Canny", "Contours", "Boundary candidates", "Corrected / fallback")
    ):
        draw.text((15 + i * 240, 45), label, fill="black", font=font)
    for row, (label, panels) in enumerate(examples):
        y = 85 + row * 245
        draw.text((15, y), label, fill="black", font=font)
        for col, pixels in enumerate(panels):
            image = ImageOps.contain(Image.fromarray(pixels), (225, 210))
            canvas.paste(image, (10 + col * 240, y + 25))
    (DOCS / "examples").mkdir(exist_ok=True)
    canvas.save(DOCS / "examples/phase4-detection.png")
    return records


if __name__ == "__main__":
    evaluate()
