"""Run representative local Phase 10 experiments on synthetic development inputs."""

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw

from receiptiq.lab_ocr import run_trials
from receiptiq.lab_processing import (
    deskew_experiment,
    lab_detect,
    profile_experiment,
)
from receiptiq.lab_sources import LINE_FIXTURE, load_sample

CASES = (
    ("Receipt · Grocery", "Otsu"),
    ("Variation · Uneven Lighting", "Adaptive Gaussian"),
    ("Variation · Low Contrast", "CLAHE"),
    ("Variation · Gaussian Noise", "Gaussian (5 × 5)"),
    ("Variation · Salt And Pepper", "Median (5 × 5)"),
    ("Variation · Mild Blur", "Otsu"),
    ("Variation · Low Resolution", "Otsu"),
    ("Geometry · Perspective", "Perspective corrected"),
    ("Geometry · Weak Contrast", "Perspective corrected"),
    ("Geometry · Ambiguous", "Perspective corrected"),
)


def experiments():
    rows, example_panels = [], []
    for label, profile in CASES:
        sample = load_sample(label)
        a, b = (
            profile_experiment(sample.receipt.rgb, name)
            for name in ("Original RGB", profile)
        )
        trials = run_trials(
            (a, b), 4, sample.reference, "Bundled renderer ground truth"
        )
        row = {"sample": label, "profile": profile}
        if profile == "Perspective corrected":
            detection = lab_detect(sample.receipt.rgb)
            row.update(
                contours=detection.contour_count,
                candidates=len(detection.candidates),
                accepted=detection.warp is not None,
                warnings=detection.warnings,
            )
        row["runs"] = [
            {
                "profile": trial.label,
                "status": panel.frames[-1].status if panel.frames else "Input",
                "processing_ms": sum(frame.ms or 0 for frame in panel.frames),
                "ocr_ms": trial.result.timings_ms["total"],
                "words": trial.result.word_count,
                "mean_confidence": trial.result.mean_confidence,
                "cer": trial.metrics.cer if trial.metrics else None,
                "wer": trial.metrics.wer if trial.metrics else None,
            }
            for panel, trial in zip((a, b), trials, strict=True)
        ]
        rows.append(row)
        if label in (
            "Variation · Uneven Lighting",
            "Geometry · Perspective",
            "Geometry · Ambiguous",
        ):
            example_panels.append(
                (label, a.after, b.after, profile, b.frames[-1].status)
            )
    lines = load_sample(LINE_FIXTURE)
    skew = deskew_experiment(lines.receipt.rgb, 8.0)
    return {
        "cases": rows,
        "deskew": {**skew.details, "ms": skew.frames[0].ms},
    }, example_panels


def save_examples(path, panels):
    canvas = Image.new("RGB", (1090, 390 * len(panels)), "#f2f5fb")
    draw = ImageDraw.Draw(canvas)
    for index, (label, before, after, profile, status) in enumerate(panels):
        y = index * 390
        for x, pixels, caption in (
            (16, before, f"{label} | Original RGB"),
            (553, after, f"{profile} | {status}"),
        ):
            image = Image.fromarray(pixels).convert("RGB")
            image.thumbnail((520, 343))
            draw.text((x, y + 10), caption, fill="#172541", font_size=20)
            canvas.paste(image, (x + (520 - image.width) // 2, y + 38))
    canvas.save(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Optional JSON output path")
    parser.add_argument("--examples", type=Path, help="Optional comparison PNG path")
    args = parser.parse_args()
    report, panels = experiments()
    contents = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(contents + "\n", encoding="utf-8")
    else:
        print(contents)
    if args.examples:
        save_examples(args.examples, panels)


if __name__ == "__main__":
    main()
