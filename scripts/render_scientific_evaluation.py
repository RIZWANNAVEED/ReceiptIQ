"""Render reproducible Phase 13 figures from privacy-safe aggregate measurements."""

import argparse
import json
from math import ceil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from evaluation.dataset import ROOT
from evaluation.scientific_config import ARMS, run_directory
from evaluation.scientific_metrics import EXTRA, MISSING
from evaluation.scientific_summary import PUBLIC, gather, write_public

INK = "#172c42"
MUTED = "#41566b"
GRID = "#dbe4ec"
SERIES = ("#0c6b88", "#ad531c", "#6454a4")
GOOD = "#218372"
BAD = "#b9602e"
ABSENT = "#9da8b4"
GROUPS = ("cord", "synthetic", "robustness")
NAMES = {"cord": "CORD", "synthetic": "Pakistan-style", "robustness": "Robustness"}
ARM_NAMES = (
    "Original RGB",
    "Grayscale",
    "Gaussian",
    "Median",
    "Equalization",
    "CLAHE",
    "Global threshold",
    "Otsu",
    "Adaptive mean",
    "Adaptive Gaussian",
    "Perspective (fallback incl.)",
    "Production fixed",
    "Heuristic selection",
)


def text(draw, at, value, size=24, *, color=INK, anchor="la"):
    draw.text(
        at, str(value), font=ImageFont.load_default(size), fill=color, anchor=anchor
    )


def canvas(title, subtitle, height=940, width=1550):
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    text(draw, (45, 28), title, 43)
    text(draw, (47, 87), subtitle, 23, color=MUTED)
    return image, draw


def legend(draw, left, top, entries):
    for label, color in entries:
        draw.rounded_rectangle(
            (left, top + 4, left + 19, top + 22), radius=3, fill=color
        )
        text(draw, (left + 28, top), label, 20)
        left += int(draw.textlength(label, font=ImageFont.load_default(20))) + 60


def axis(draw, left, right, top, bottom, maximum, units, steps=5):
    for step in range(steps + 1):
        x = round(left + (right - left) * step / steps)
        draw.line((x, top, x, bottom), fill=GRID, width=2)
        value = maximum * step / steps
        text(draw, (x, bottom + 7), f"{value:g}{units}", 18, color=MUTED, anchor="ma")


def bars(
    draw, left, right, top, bottom, names, matrix, maximum, *, units="%", colors=SERIES
):
    axis(draw, left, right, top, bottom, maximum, units)
    cell = (bottom - top) / len(names)
    height = min(13, int((cell - 4) / len(colors)) - 2)
    for index, (name, values) in enumerate(zip(names, matrix, strict=True)):
        y = top + index * cell
        text(draw, (left - 12, round(y + cell / 2)), name, 20, anchor="rm")
        for rank, (value, color) in enumerate(zip(values, colors, strict=True)):
            y_pos = round(
                y + (cell - len(colors) * (height + 2)) / 2 + rank * (height + 2)
            )
            if value is None:
                text(draw, (left + 4, y_pos - 3), "N/A", 12, color=MUTED)
                continue
            bound = round(left + value / maximum * (right - left))
            if bound > left:
                draw.rounded_rectangle(
                    (left, y_pos, bound, y_pos + height), radius=3, fill=color
                )
            else:
                draw.line((left, y_pos, left, y_pos + height), fill=color, width=2)


def percent(value):
    return None if value is None else 100 * value


def axis_cap(values, step, minimum):
    return max(minimum, step * ceil(max(values) / step))


def ablation(groups):
    image, draw = canvas(
        "OCR preprocessing ablations",
        "Phase12-v1 evaluation groups  |  Macro error; lower is better  |  All eligible OCR references",
        985,
    )
    legend(
        draw,
        45,
        132,
        [
            (
                f"{NAMES[group]} (n={groups[group]['ocr']['original']['eligible']})",
                color,
            )
            for group, color in zip(GROUPS, SERIES, strict=True)
        ],
    )
    text(draw, (600, 184), "Character Error Rate", 26, anchor="ma")
    text(draw, (1200, 184), "Word Error Rate", 26, anchor="ma")
    for metric, left, right in (("cer", 305, 873), ("wer", 952, 1507)):
        matrix = [
            [percent(groups[group]["ocr"][arm][metric]["mean"]) for group in GROUPS]
            for arm in ARMS
        ]
        cap = axis_cap((value for row in matrix for value in row), 25, 25)
        bars(
            draw,
            left,
            right,
            230,
            920,
            ARM_NAMES if metric == "cer" else [""] * len(ARMS),
            matrix,
            cap,
        )
    return image


def confidence(result):
    image, draw = canvas(
        "OCR confidence versus measured error",
        "Fixed production preprocessing  |  Each point is one eligible fictional image with valid word confidence",
        700,
    )
    series = [("synthetic", SERIES[1]), ("robustness", SERIES[2])]
    legend(
        draw,
        45,
        131,
        [
            (
                f"{NAMES[group]} (n={len(result['synthetic_confidence_points'][group])})",
                color,
            )
            for group, color in series
        ],
    )
    for index, field in ((1, "CER"), (2, "WER")):
        left, right = (125, 723) if index == 1 else (873, 1475)
        top, bottom = 206, 595
        points = (
            pair[index] * 100
            for group, _ in series
            for pair in result["synthetic_confidence_points"][group]
        )
        maximum = axis_cap(points, 25, 100)
        axis(draw, left, right, top, bottom, 100, "")
        for step in range(5):
            y = round(bottom - (bottom - top) * step / 4)
            draw.line((left, y, right, y), fill=GRID, width=2)
            text(
                draw,
                (left - 11, y),
                f"{maximum * step / 4:g}%",
                18,
                color=MUTED,
                anchor="rm",
            )
        text(draw, ((left + right) // 2, 172), field, 25, anchor="ma")
        text(
            draw,
            ((left + right) // 2, 647),
            "Mean Tesseract word confidence (0–100)",
            20,
            anchor="ma",
        )
        for group, color in series:
            for point in result["synthetic_confidence_points"][group]:
                x = left + point[0] / 100 * (right - left)
                y = bottom - point[index] * 100 / maximum * (bottom - top)
                draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=color, outline="white")
    return image


def geometry(groups):
    image, draw = canvas(
        "Automatic boundary detection",
        "Independently annotated positive scenes  |  Geometry measured on accepted quadrilaterals",
        680,
    )
    legend(
        draw,
        46,
        134,
        [
            ("Correct", GOOD),
            ("Incorrect accepted", BAD),
            ("Fallback / failure", ABSENT),
        ],
    )
    panels = [
        (name, groups[name]["geometry"])
        for name in ("development", "synthetic", "robustness")
    ]
    left, right = 280, 1490
    axis(draw, left, right, 210, 430, 100, "%")
    for index, (group, values) in enumerate(panels):
        y = 230 + 70 * index
        n = values["positive"]
        text(
            draw,
            (left - 13, y + 19),
            f"{NAMES.get(group, 'Development')} (n={n})",
            23,
            anchor="rm",
        )
        counts = (
            values["correct"],
            values["incorrect_accepted"],
            values["fallback"] + values["runtime_failure"],
        )
        cursor = left
        for value, color in zip(counts, (GOOD, BAD, ABSENT), strict=True):
            x = cursor + (right - left) * value / n
            if value:
                draw.rectangle((cursor, y, x, y + 36), fill=color)
                if x - cursor > 34:
                    text(
                        draw,
                        ((x + cursor) / 2, y + 18),
                        value,
                        19,
                        color="white",
                        anchor="mm",
                    )
            cursor = x
    for index, (group, values) in enumerate(panels):
        data = values["accepted_metrics"]
        iou, pixels = data["iou"], data["corner_error"]
        name = NAMES.get(group, "Development")
        x = 48 + index * 500
        text(draw, (x, 515), f"{name}  |  n={iou['n']}", 24)
        if iou["n"]:
            text(
                draw,
                (x, 556),
                f"IoU median {iou['median']:.3f}  •  P90 {iou['p90']:.3f}",
                20,
                color=MUTED,
            )
            text(
                draw,
                (x, 586),
                f"Corner error median {pixels['median']:.2f} px  •  P90 {pixels['p90']:.2f} px",
                20,
                color=MUTED,
            )
    return image


def extraction(groups):
    image, draw = canvas(
        "Structured extraction after OCR",
        "Exact field accuracy and normalized item matching  |  Blank denominator shown as N/A",
        885,
    )
    legend(
        draw,
        47,
        134,
        [(NAMES[group], color) for group, color in zip(GROUPS, SERIES, strict=True)],
    )
    fields = groups["synthetic"]["extraction"]["production"]["fields"]
    names = [field.replace("_", " ").capitalize() for field in fields]
    matrix = [
        [
            percent(
                groups[group]["extraction"]["production"]["fields"][field]["accuracy"]
            )
            for group in GROUPS
        ]
        for field in fields
    ]
    bars(draw, 260, 895, 205, 806, names, matrix, 100)
    text(draw, (1203, 164), "Item-row matching", 25, anchor="ma")
    item_metrics = ["precision", "recall", "f1"]
    items = [
        [
            percent(groups[group]["extraction"]["production"]["line_items"][metric])
            for group in GROUPS
        ]
        for metric in item_metrics
    ]
    bars(draw, 1045, 1485, 205, 429, ["Precision", "Recall", "F1"], items, 100)
    for idx, group in enumerate(GROUPS):
        line = groups[group]["extraction"]["production"]["line_items"]
        text(
            draw,
            (1032, 520 + 45 * idx),
            f"{NAMES[group]}: TP {line['tp']}, FP {line['fp']}, FN {line['fn']}",
            19,
            color=MUTED,
        )
    return image


def classification(result):
    groups = result["groups"]
    prepared = groups["synthetic"]["classification"]["end_to_end"]
    image, draw = canvas(
        "Expense classification by category",
        f"Pakistan-style held-out receipts after OCR  |  n={prepared['eligible']} labeled item instances",
        1285,
        1900,
    )
    ids = tuple(result["class_labels"])
    name = result["class_labels"]
    columns = (*ids, MISSING)
    short = tuple(
        label.replace("Software and Subscriptions", "Software")
        .replace("Food and Dining", "Dining")
        .replace("Office Supplies", "Office")
        .replace("Transportation", "Transit")
        .replace("Entertainment", "Leisure")
        .replace("Healthcare", "Health")
        for label in (name[key] for key in ids)
    ) + ("Missing",)
    left, top, cell = 295, 318, 52
    biggest = max(max(row.values()) for row in prepared["matrix"].values())
    text(draw, (left + 265, 144), "Predicted category", 27, anchor="ma")
    text(draw, (52, 260), "True category (support)", 22)
    for index, label in enumerate(short):
        marker = Image.new("RGBA", (142, 24))
        d = ImageDraw.Draw(marker)
        text(d, (0, 0), label, 20)
        marker = marker.rotate(65, expand=True)
        image.paste(marker, (left + index * cell - 15, top - marker.height + 2), marker)
    for index, key in enumerate((*ids, EXTRA)):
        support = sum(prepared["matrix"][key].values())
        text(
            draw,
            (left - 11, top + index * cell + cell / 2),
            f"{name.get(key, 'Extra items')} ({support})",
            20,
            anchor="rm",
        )
        for col, predicted in enumerate(columns):
            value = prepared["matrix"][key][predicted]
            factor = (value / biggest) ** 0.6 if biggest else 0
            color = tuple(round(242 - delta * factor) for delta in (221, 125, 93))
            x, y = left + col * cell, top + index * cell
            draw.rectangle((x, y, x + cell - 2, y + cell - 2), fill=color)
            text(
                draw,
                (x + cell / 2, y + cell / 2),
                value,
                20,
                color="white" if factor > 0.56 else INK,
                anchor="mm",
            )
    text(draw, (1635, 250), "Per-category F1", 25, anchor="ma")
    bars(
        draw,
        1448,
        1855,
        318,
        1098,
        [name[k] for k in ids],
        [[percent(prepared["by_class"][k]["f1"])] for k in ids],
        100,
        colors=(SERIES[0],),
    )
    text(
        draw,
        (50, 1206),
        "Missing = labeled item with no matched prediction. Extra = parsed item without a labeled match.",
        22,
        color=MUTED,
    )
    return image


def robustness(result):
    pairs = result["robustness"]["pairs"]
    image, draw = canvas(
        "Robustness under controlled degradation",
        f"Fixed production OCR  |  {len(pairs)} matched families, {result['robustness']['ocr_pairable']} with paired OCR ground truth",
        874,
    )
    colors = (SERIES[0], SERIES[1])
    legend(draw, 45, 136, [("Clean control", colors[0]), ("Degraded", colors[1])])
    matrix = [
        [percent(row[side]["cer"]) for side in ("clean", "degraded")] for row in pairs
    ]
    cap = axis_cap(
        (value for pair in matrix for value in pair if value is not None), 25, 25
    )
    bars(
        draw,
        300,
        1500,
        199,
        810,
        [row["scenario"].replace("-", " ").capitalize() for row in pairs],
        matrix,
        cap,
        colors=colors,
    )
    return image


def latency(groups):
    image, draw = canvas(
        "Local pipeline latency",
        "Warmed fixed production path  |  Milliseconds per image  |  One Python worker and one OCR thread",
        970,
    )
    legend(
        draw,
        45,
        135,
        [
            (f"{NAMES[group]} (n={groups[group]['images']})", color)
            for group, color in zip(GROUPS, SERIES, strict=True)
        ],
    )
    stages = (
        ("acquisition", "Acquisition"),
        ("detection_preparation", "Detection prep"),
        ("boundary_search", "Boundary search"),
        ("perspective", "Perspective warp"),
        ("preprocessing", "Preprocessing"),
        ("parsing", "Parsing"),
        ("categorization", "Categorization"),
    )
    text(draw, (899, 186), "Stage medians excluding OCR", 25, anchor="ma")
    matrix = [
        [groups[group]["pipeline"]["timings_ms"][key]["median"] for group in GROUPS]
        for key, _ in stages
    ]
    cap = axis_cap((v for row in matrix for v in row if v is not None), 10, 10)
    bars(draw, 285, 1485, 235, 618, [name for _, name in stages], matrix, cap, units="")
    text(draw, (900, 661), "OCR and end-to-end latency", 25, anchor="ma")
    keys = (
        ("ocr_invocation", "median"),
        ("end_to_end", "median"),
        ("end_to_end", "p95"),
    )
    matrix = [
        [groups[group]["pipeline"]["timings_ms"][stage][metric] for group in GROUPS]
        for stage, metric in keys
    ]
    cap = axis_cap((v for row in matrix for v in row if v is not None), 300, 300)
    bars(
        draw,
        285,
        1485,
        710,
        918,
        ["Tesseract median", "End-to-end median", "End-to-end P95"],
        matrix,
        cap,
        units="",
    )
    return image


def charts(report, directory):
    directory.mkdir(parents=True, exist_ok=True)
    groups = report["groups"]
    for filename, image in (
        ("ablation", ablation(groups)),
        ("confidence", confidence(report)),
        ("geometry", geometry(groups)),
        ("extraction", extraction(groups)),
        ("categories", classification(report)),
        ("robustness", robustness(report)),
        ("latency", latency(groups)),
    ):
        image.save(directory / f"phase13-{filename}.png", optimize=True, dpi=(180, 180))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default="phase13-v1")
    parser.add_argument(
        "--verification",
        type=Path,
        help="Optional local verified test and integration ledger",
    )
    parser.add_argument(
        "--from-aggregate",
        type=Path,
        help="Render existing public aggregate without private artifacts",
    )
    args = parser.parse_args()
    if args.from_aggregate is None:
        verification = (
            json.loads(args.verification.read_bytes()) if args.verification else None
        )
        report = gather(run_directory(args.run_id), verification=verification)
        write_public(report, PUBLIC)
    else:
        report = json.loads(args.from_aggregate.read_bytes())
    charts(report, ROOT / "docs" / "examples")
    print("Rendered seven Phase 13 figures.")


if __name__ == "__main__":
    main()
