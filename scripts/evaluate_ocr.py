"""Bounded real OCR experiments on renderer-labeled synthetic development fixtures."""

import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from statistics import mean

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from receiptiq.acquisition import acquire_file
from receiptiq.detection import detect_receipt
from receiptiq.ocr import check_tesseract
from receiptiq.ocr_candidates import compare_candidates, generate_candidates
from receiptiq.ocr_evaluation import error_rates
from receiptiq.recognition import OCRConfig, draw_word_boxes, recognize
from scripts.generate_samples import generate_ground_truth

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


def record(result, reference):
    return {
        "source": result.source,
        "text": result.text,
        "configuration": asdict(result.config),
        "image_size": result.image_size,
        "image_mode": result.image_mode,
        "mean_confidence": result.mean_confidence,
        "median_confidence": result.median_confidence,
        "word_count": result.word_count,
        "low_confidence_count": result.low_confidence_count,
        "success": result.success,
        "warnings": result.warnings,
        "errors": result.errors,
        "timings_ms": result.timings_ms,
        "raw": asdict(error_rates(reference, result.text, None)),
        "normalized": asdict(error_rates(reference, result.text)),
        "words": [asdict(word) for word in result.words],
    }


def example(path, original, candidate, result, title):
    canvas = Image.new("RGB", (1000, 650), "#edf2f5")
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default(size=19)
    for x, pixels, label in (
        (10, original, "Original photograph"),
        (
            510,
            draw_word_boxes(candidate.image, result),
            candidate.name + " + word boxes",
        ),
    ):
        image = Image.fromarray(pixels)
        image.thumbnail((480, 590))
        draw.text((x, 10), label, fill="#173044", font=font)
        canvas.paste(image, (x + (480 - image.width) // 2, 45))
    draw.text(
        (10, 625), "SYNTHETIC DEVELOPMENT FIXTURE - " + title, fill="#173044", font=font
    )
    canvas.save(path)


def main():
    _, version = check_tesseract()
    truth = json.loads(generate_ground_truth().read_text(encoding="utf-8"))
    report = {
        "tesseract": version,
        "synthetic_development_only": True,
        "normalization": "Unicode NFC, whitespace collapse, case-sensitive; digits/punctuation retained.",
        "psm_experiments": [],
        "cases": [],
        "warm_repeats": [],
    }
    # Five layouts × four supported PSMs. References are never passed to recognition.
    for filename, reference in truth["receipts"].items():
        receipt = acquire_file(ROOT / "samples/receipts" / filename)
        for psm in (3, 4, 6, 11):
            result = recognize(receipt.rgb, OCRConfig(psm=psm), source="Original RGB")
            report["psm_experiments"].append(
                {"fixture": filename, **record(result, reference)}
            )
    report["psm_summary"] = {
        str(psm): {
            "mean_cer": mean(
                r["normalized"]["cer"]
                for r in report["psm_experiments"]
                if r["configuration"]["psm"] == psm
            ),
            "mean_wer": mean(
                r["normalized"]["wer"]
                for r in report["psm_experiments"]
                if r["configuration"]["psm"] == psm
            ),
        }
        for psm in (3, 4, 6, 11)
    }
    print("PSM results:", report["psm_summary"], flush=True)
    inputs = [("receipts/" + name, name) for name in truth["receipts"]]
    inputs += [
        ("variations/" + name + ".png", "grocery.png")
        for name in ("uneven-lighting", "salt-and-pepper", "low-resolution")
    ]
    inputs += [("detection/perspective.png", "grocery.png")]
    examples = DOCS / "examples"
    examples.mkdir(exist_ok=True)
    for filename, reference_name in inputs:
        acquired = acquire_file(ROOT / "samples" / filename)
        before, original_bytes = acquired.rgb.copy(), acquired.original_bytes
        corrected = None
        geometry_ms = None
        if filename.startswith("detection/"):
            detection = detect_receipt(acquired.rgb)
            if not detection.success:
                raise RuntimeError("Perspective development fixture was not detected.")
            corrected, geometry_ms = detection.corrected, detection.timings_ms["total"]
        comparison = compare_candidates(
            generate_candidates(acquired.rgb, corrected=corrected),
            OCRConfig(max_candidates=6),
        )
        reference = truth["receipts"][reference_name]
        records = [
            {**record(result, reference), "heuristic": asdict(score)}
            for result, score in comparison.results
        ]
        chosen = (
            comparison.selected_result.source if comparison.selected_result else None
        )
        report["cases"].append(
            {
                "fixture": filename,
                "reference": reference,
                "selected": chosen,
                "candidate_generation_ms": comparison.generation_ms,
                "comparison_total_ms": comparison.total_ms,
                "geometry_ms": geometry_ms,
                "results": records,
            }
        )
        assert (
            np.array_equal(before, acquired.rgb)
            and acquired.original_bytes == original_bytes
        )
        print(
            filename,
            "selected",
            chosen,
            "in",
            round(comparison.total_ms, 1),
            "ms",
            flush=True,
        )
        if (
            filename
            in (
                "receipts/grocery.png",
                "detection/perspective.png",
                "variations/salt-and-pepper.png",
            )
            and comparison.selected
        ):
            example(
                examples / ("phase5-" + Path(filename).stem + ".png"),
                acquired.rgb,
                comparison.selected,
                comparison.selected_result,
                filename,
            )
    # Repeats describe warm OS/model-file caches; each call still starts Tesseract.
    grocery = acquire_file(ROOT / "samples/receipts/grocery.png")
    for _ in range(3):
        report["warm_repeats"].append(
            record(recognize(grocery.rgb), truth["receipts"]["grocery.png"])
        )
    report["first_process_call_ms"] = report["psm_experiments"][0]["timings_ms"][
        "total"
    ]
    report["warm_mean_ms"] = mean(
        row["timings_ms"]["total"] for row in report["warm_repeats"]
    )
    blank = recognize(np.full((300, 400, 3), 255, np.uint8))
    report["blank_image"] = record(blank, "")
    all_results = [row for case in report["cases"] for row in case["results"]]
    report["candidate_calls"] = len(all_results)
    report["empty_outputs"] = sum(row["word_count"] == 0 for row in all_results)
    report["selected_frequency"] = dict(
        Counter(case["selected"] for case in report["cases"])
    )
    selected_rows = [
        row
        for case in report["cases"]
        for row in case["results"]
        if row["source"] == case["selected"]
    ]
    originals = [case["results"][0] for case in report["cases"]]
    report["summary"] = {
        label: {
            "mean_cer": mean(row["normalized"]["cer"] for row in rows),
            "mean_wer": mean(row["normalized"]["wer"] for row in rows),
        }
        for label, rows in (("original", originals), ("selected", selected_rows))
    }
    (DOCS / "phase5-results.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    lines = [
        "# Phase 5 preliminary synthetic OCR evaluation",
        "",
        f"Engine: Tesseract {version}; English, LSTM OEM 1. Application default PSM {OCRConfig().psm}. All results are genuine local CPU measurements.",
        "",
        "The reference text comes from the receipt renderer, not OCR. Normalized metrics use NFC and whitespace collapse, preserving case, digits, currency and punctuation. Raw metrics and word boxes are in [the JSON evidence](phase5-results.json). WER splits on whitespace in both modes. OCR invocation times include PyTesseract temporary-file I/O, lock wait and TSV deserialization; they are not executable-only times.",
        "",
        "## Page segmentation experiment",
        "",
        "Five clean layouts, original RGB, one call per PSM/layout. Arithmetic means of per-image error rates:",
        "",
        "| PSM | Mean CER | Mean WER |",
        "| --- | ---: | ---: |",
    ]
    for psm, values in report["psm_summary"].items():
        lines.append(f"| {psm} | {values['mean_cer']:.2%} | {values['mean_wer']:.2%} |")
    lines += [
        "",
        "## Candidate comparison",
        "",
        "Five candidates for each flat receipt/variation; six for the perspective scene. The app defaults to four and exposes up to six. Ground truth is used only to measure errors after heuristic selection.",
        "",
        "| Fixture | Candidate | CER | WER | Mean confidence | Words | OCR ms | Selected |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for case in report["cases"]:
        for row in case["results"]:
            confidence = (
                "N/A"
                if row["mean_confidence"] is None
                else f"{row['mean_confidence']:.2f}"
            )
            lines.append(
                f"| {case['fixture']} | {row['source']} | {row['normalized']['cer']:.2%} | {row['normalized']['wer']:.2%} | {confidence} | {row['word_count']} | {row['timings_ms'].get('tesseract', 0):.2f} | {'Yes' if row['source'] == case['selected'] else ''} |"
            )
    lines += [
        "",
        "## Aggregate observations",
        "",
        f"Across nine images, original mean CER/WER: {report['summary']['original']['mean_cer']:.2%}/{report['summary']['original']['mean_wer']:.2%}; heuristic-selected mean CER/WER: {report['summary']['selected']['mean_cer']:.2%}/{report['summary']['selected']['mean_wer']:.2%}.",
        "",
        f"Empty outputs: {report['empty_outputs']}/{len(all_results)} candidate calls. Separate blank-image check: {blank.word_count} words, success={blank.success}, no confidence invented. Selected-source frequencies: {report['selected_frequency']}.",
        "",
        f"First OCR call in this experiment process: {report['first_process_call_ms']:.2f} ms. Three later original-grocery repetitions averaged {report['warm_mean_ms']:.2f} ms. This is not a cold OS-cache benchmark: earlier regression checks may have warmed files.",
        "",
        "| Fixture | Candidate generation ms | Total comparison ms | Geometry ms (separate) |",
        "| --- | ---: | ---: | ---: |",
    ]
    for case in report["cases"]:
        lines.append(
            f"| {case['fixture']} | {case['candidate_generation_ms']:.2f} | {case['comparison_total_ms']:.2f} | {case['geometry_ms'] if case['geometry_ms'] is not None else 'Not run'} |"
        )
    lines += [
        "",
        "## Actual before/after text",
        "",
        "The original and selected candidate use the same reference. All candidate results above are retained, including worse preprocessing outputs.",
    ]
    for filename in (
        "receipts/grocery.png",
        "variations/salt-and-pepper.png",
        "detection/perspective.png",
    ):
        case = next(c for c in report["cases"] if c["fixture"] == filename)
        lines += [
            "",
            f"### {filename}",
            "",
            "Reference:",
            "",
            "```text",
            case["reference"],
            "```",
        ]
        for row in (
            case["results"][0],
            next(r for r in case["results"] if r["source"] == case["selected"]),
        ):
            lines += [
                "",
                f"{row['source']}: CER {row['normalized']['cer']:.2%}, WER {row['normalized']['wer']:.2%}, mean confidence {row['mean_confidence']}, OCR {row['timings_ms']['tesseract']:.2f} ms.",
                "",
                "```text",
                row["text"],
                "```",
            ]
        lines += [
            "",
            f"![Actual OCR bounding boxes](examples/phase5-{Path(filename).stem}.png)",
        ]
    lines += [
        "",
        "## Limits",
        "",
        "This small synthetic development set is not a real-world test set. Layouts and fonts are limited; candidate selection has no access to ground truth and may prefer a worse CER/WER. A high engine confidence is not an accuracy probability. Timings are local observations, not real-time guarantees. Formal evaluation belongs to Phase 13.",
        "",
    ]
    (DOCS / "phase5-evaluation.md").write_text("\n".join(lines), encoding="utf-8")
    print("Summary:", report["summary"], flush=True)


if __name__ == "__main__":
    main()
