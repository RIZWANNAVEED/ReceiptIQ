"""Write report-ready Phase 13 tables using only public measured aggregates."""

import json

from evaluation.dataset import FIELDS, ROOT
from evaluation.scientific_config import ARMS, GROUPS
from evaluation.scientific_summary import PUBLIC

GROUP_NAMES = {
    "development": "Development",
    "cord": "CORD",
    "synthetic": "Pakistan-style",
    "robustness": "Robustness",
}
HELD_OUT = GROUPS[1:]


def pct(number):
    return f"{number:.2%}" if number is not None else "N/A"


def num(number, digits=2):
    return f"{number:,.{digits}f}" if number is not None else "N/A"


def count(stat):
    return (
        f"{stat['correct']}/{stat['eligible']} ({pct(stat['accuracy'])})"
        if stat["eligible"]
        else "N/A"
    )


def measure_cells(stat):
    return [
        stat["n"],
        *(num(stat[key]) for key in ("min", "mean", "median", "p90", "p95", "max")),
    ]


def table(cols, rows):
    def format_row(row):
        return "| " + " | ".join(map(str, row)) + " |"

    return "\n".join(
        [
            format_row(cols),
            format_row(["---"] * len(cols)),
            *(format_row(row) for row in rows),
        ]
    )


def render(report):
    g = report["groups"]
    sections = [
        "# Phase 13 measured tables",
        "Generated from [the committed aggregate](../evaluation/results/phase13-v1.json). "
        "The [scientific report](scientific-evaluation.md) explains the experimental controls and interpretation.",
        "## Summary for the technical report",
    ]

    def overall(key):
        return [
            g[key]["images"],
            g[key]["families"],
            *(
                pct(g[key]["ocr"][arm][metric]["mean"])
                for arm in ("original", "production", "heuristic")
                for metric in ("cer", "wer")
            ),
        ]

    sections.append(
        table(
            [
                "Group",
                "Images",
                "Families",
                "Original CER",
                "Original WER",
                "Production CER",
                "Production WER",
                "Heuristic CER",
                "Heuristic WER",
            ],
            [[GROUP_NAMES[key], *overall(key)] for key in GROUPS],
        )
    )
    sections.append(
        table(
            [
                "Group",
                "OCR eligible",
                "Correct geometry",
                "Accepted median IoU",
                "Accepted mean normalized corners",
                "Merchant",
                "Date",
                "Grand total",
                "Item P / R / F1",
                "Category acc.",
                "Macro F1",
                "Median / P95 ms",
            ],
            [
                [
                    GROUP_NAMES[key],
                    g[key]["ocr"]["production"]["eligible"],
                    (
                        f"{geom['correct']}/{geom['positive']}"
                        if geom["positive"]
                        else "N/A"
                    ),
                    num(geom["accepted_metrics"]["iou"]["median"], 3),
                    pct(geom["accepted_metrics"]["normalized_error"]["mean"]),
                    *(
                        count(ext["fields"][field])
                        for field in ("merchant", "transaction_date", "grand_total")
                    ),
                    " / ".join(
                        pct(ext["line_items"][metric])
                        for metric in ("precision", "recall", "f1")
                    ),
                    pct(cat["accuracy"]),
                    pct(cat["macro_f1"]),
                    f"{num(lat['median'])} / {num(lat['p95'])}",
                ]
                for key in GROUPS
                for geom, ext, cat, lat in [
                    (
                        g[key]["geometry"],
                        g[key]["extraction"]["production"],
                        g[key]["classification"]["end_to_end"],
                        g[key]["pipeline"]["timings_ms"]["end_to_end"],
                    )
                ]
            ],
        )
    )
    for key in GROUPS:
        result = g[key]
        sections.append(f"## {GROUP_NAMES[key]} OCR")
        sections.append(
            table(
                [
                    "Arm",
                    "n",
                    "CER mean / median / pooled",
                    "WER mean / median / pooled",
                    "Mean confidence",
                    "Median prep / OCR ms",
                    "CER better / tied / worse",
                    "WER better / tied / worse",
                    "Empty / timeout / error / skipped",
                ],
                [
                    [
                        arm,
                        arm_data["eligible"],
                        *(
                            f"{pct(arm_data[metric]['mean'])} / {pct(arm_data[metric]['median'])} / {pct(arm_data[f'pooled_{metric}'])}"
                            for metric in ("cer", "wer")
                        ),
                        num(arm_data["mean_confidence"]["mean"]),
                        f"{num(arm_data['preprocessing_ms']['median'])} / {num(arm_data['latency_ms']['median'])}",
                        *(
                            " / ".join(
                                str(arm_data["vs_original"][metric][status])
                                for status in ("improved", "unchanged", "worsened")
                            )
                            for metric in ("cer", "wer")
                        ),
                        " / ".join(
                            str(arm_data["statuses"].get(status, 0))
                            for status in ("empty", "timeout", "error", "skipped")
                        ),
                    ]
                    for arm in ARMS
                    for arm_data in [result["ocr"][arm]]
                ],
            )
        )
    sections.append("## Candidate selection and confidence")
    sections.append(
        table(
            [
                "Group",
                "Original CER/WER",
                "Fixed CER/WER",
                "Selected CER/WER",
                "Oracle CER/WER",
                "Mean CER / WER gap to oracle (pp)",
                "Median search ms",
                "Selected counts",
            ],
            [
                [
                    GROUP_NAMES[key],
                    *(
                        " / ".join(
                            pct(row[metric]["mean"]) for metric in ("cer", "wer")
                        )
                        for row in [
                            *(
                                g[key]["ocr"][arm]
                                for arm in ("original", "production", "heuristic")
                            ),
                            selection["oracle"],
                        ]
                    ),
                    " / ".join(
                        num(
                            metric["mean"] * 100 if metric["mean"] is not None else None
                        )
                        for metric in (
                            selection["heuristic_minus_oracle"][m]
                            for m in ("cer", "wer")
                        )
                    ),
                    num(selection["latency_ms"]["median"]),
                    ", ".join(
                        f"{name} {n}" for name, n in selection["selections"].items()
                    ),
                ]
                for key in GROUPS
                for selection in [g[key]["selection"]]
            ],
        )
    )
    sections.append(
        table(
            [
                "Group",
                "Arm",
                "OCR word confidence",
                "Median receipt confidence",
                "Low-confidence words",
                "CER n / Pearson / Spearman",
                "WER n / Pearson / Spearman",
            ],
            [
                [
                    GROUP_NAMES[key],
                    arm,
                    num(row["mean_confidence"]["mean"]),
                    num(row["median_confidence"]["median"]),
                    pct(row["low_confidence_word_share"]),
                    *(
                        f"{v['n']} / {num(v['pearson'], 3)} / {num(v['spearman'], 3)}"
                        for v in (
                            row["confidence_associations"][metric]
                            for metric in ("cer", "wer")
                        )
                    ),
                ]
                for key in GROUPS
                for arm in ("original", "production", "heuristic")
                for row in [g[key]["ocr"][arm]]
            ],
        )
    )
    sections.append("## Geometry and perspective")
    sections.append(
        table(
            [
                "Group",
                "Positive",
                "Correct",
                "Incorrect accepted",
                "Positive fallback",
                "Positive runtime failure",
                "Negative",
                "Negative accepted",
                "Negative fallback",
                "Unlabeled accepted / attempted",
                "Median detection ms",
            ],
            [
                [
                    GROUP_NAMES[key],
                    *(
                        data[k]
                        for k in (
                            "positive",
                            "correct",
                            "incorrect_accepted",
                            "fallback",
                            "runtime_failure",
                            "negative",
                            "negative_accepted",
                            "negative_fallback",
                        )
                    ),
                    f"{data['unlabeled_accepted']}/{data['unlabeled_attempts']}",
                    num(data["latency_ms"]["total"]["median"]),
                ]
                for key in GROUPS
                for data in [g[key]["geometry"]]
            ],
        )
    )
    for key in GROUPS:
        geo = g[key]["geometry"]
        sections.append(
            table(
                [
                    GROUP_NAMES[key],
                    "Scope",
                    "n",
                    "Min",
                    "Mean",
                    "Median",
                    "P90",
                    "P95",
                    "Max",
                ],
                [
                    [measure, scope, *measure_cells(geo[f"{scope}_metrics"][metric])]
                    for scope in ("accepted", "correct")
                    for metric, measure in (
                        ("iou", "IoU"),
                        ("corner_error", "Mean corner distance per image (px)"),
                        (
                            "maximum_corner_error",
                            "Maximum corner distance per image (px)",
                        ),
                        ("normalized_error", "Normalized mean distance"),
                    )
                    if geo[f"{scope}_metrics"][metric]["n"]
                ],
            )
        )
    sections.append(
        table(
            [
                "Group",
                "Perspective scope",
                "Images",
                "OCR eligible",
                "Original CER / WER",
                "Perspective CER / WER",
            ],
            [
                [
                    GROUP_NAMES[key],
                    scope.replace("_", " "),
                    row["count"],
                    row["original"]["eligible"],
                    *(
                        f"{pct(row[arm]['cer']['mean'])} / {pct(row[arm]['wer']['mean'])}"
                        for arm in ("original", "perspective")
                    ),
                ]
                for key in GROUPS
                for scope, row in g[key]["geometry"]["perspective_subsets"].items()
                if row["count"]
            ],
        )
    )
    sections.append(
        table(
            [
                "Group",
                "Accepted output dimensions (median W × H px)",
                "Warp invocations",
                "Median warp ms",
            ],
            [
                [
                    GROUP_NAMES[key],
                    f"{num(geo['corrected_width']['median'], 0)} × {num(geo['corrected_height']['median'], 0)}",
                    latency["n"],
                    num(latency["median"]),
                ]
                for key in GROUPS
                for geo, latency in [
                    (
                        g[key]["geometry"],
                        g[key]["pipeline"]["timings_ms"]["perspective"],
                    )
                ]
            ],
        )
    )
    sections.append("## Structured receipt and line-item extraction")
    sections.append(
        "Field cells contain **correct / annotated (%)** followed by **wrong / missing** in brackets. "
        "The aggregate JSON also reports unsupported, explicitly absent and other reference-status counts."
    )

    def field(value):
        return (
            f"{count(value)} [{value['incorrect']}/{value['missing']}]"
            if value["eligible"]
            else "N/A"
        )

    sections.append(
        table(
            [
                "Field",
                *(
                    f"{GROUP_NAMES[key]} {mode}"
                    for key in HELD_OUT
                    for mode in ("clean", "OCR")
                ),
            ],
            [
                [
                    name.replace("_", " ").title(),
                    *(
                        field(g[key]["extraction"][mode]["fields"][name])
                        for key in HELD_OUT
                        for mode in ("clean", "production")
                    ),
                ]
                for name in FIELDS
            ],
        )
    )
    sections.append(
        table(
            [
                "Group",
                "Input",
                "Eligible receipts",
                "Matched",
                "Extra",
                "Missed",
                "Exact surface",
                "Child rows excluded",
                "Precision",
                "Recall",
                "F1",
                "Qty",
                "Unit price",
                "Line total",
            ],
            [
                [
                    GROUP_NAMES[key],
                    mode,
                    *(
                        line[k]
                        for k in (
                            "eligible_receipts",
                            "tp",
                            "fp",
                            "fn",
                            "exact_surface_matches",
                            "child_rows",
                        )
                    ),
                    *(pct(line[k]) for k in ("precision", "recall", "f1")),
                    *(
                        count(line["attributes"][k])
                        for k in ("quantity", "unit_price", "line_total")
                    ),
                ]
                for key in GROUPS
                for mode in ("clean", "production")
                for line in [g[key]["extraction"][mode]["line_items"]]
            ],
        )
    )
    sections.append("## Category classification")
    sections.append(
        table(
            [
                "Group",
                "Mode",
                "Eligible",
                "Correct",
                "Missing rate",
                "Extra",
                "Other rate",
                "Ambiguous rate",
                "Accuracy",
                "Micro P / R / F1",
                "Macro F1",
                "Weighted F1",
            ],
            [
                [
                    GROUP_NAMES[key],
                    mode,
                    cat["eligible"],
                    cat["micro"]["tp"],
                    pct(cat["unclassified_rate"]),
                    cat["extra_items"],
                    pct(cat["other_rate"]),
                    pct(cat["ambiguous_rate"]),
                    pct(cat["accuracy"]),
                    " / ".join(
                        pct(cat["micro"][metric])
                        for metric in ("precision", "recall", "f1")
                    ),
                    pct(cat["macro_f1"]),
                    pct(cat["weighted_f1"]),
                ]
                for key in GROUPS
                for mode, cat in g[key]["classification"].items()
            ],
        )
    )
    for key in ("synthetic", "robustness"):
        sections.append(f"### {GROUP_NAMES[key]} per-category metrics")
        sections.append(
            table(
                [
                    "Category",
                    "Mode",
                    "Reference support",
                    "TP",
                    "FP",
                    "FN",
                    "Precision",
                    "Recall",
                    "F1",
                ],
                [
                    [
                        name,
                        mode,
                        row["support"],
                        row["tp"],
                        row["fp"],
                        row["fn"],
                        *(pct(row[key]) for key in ("precision", "recall", "f1")),
                    ]
                    for idx, name in report["class_labels"].items()
                    for mode, aggregate in g[key]["classification"].items()
                    for row in [aggregate["by_class"][idx]]
                ],
            )
        )
    sections.append("## Robustness and deskew")
    sections.append(
        table(
            [
                "Condition",
                "CER clean → changed",
                "WER clean → changed",
                "Geometry clean → changed",
                "Fields correct / eligible",
                "Categories correct / eligible",
                "End-to-end ms clean → changed",
            ],
            [
                [
                    row["scenario"],
                    *(f"{pct(a[key])} → {pct(b[key])}" for key in ("cer", "wer")),
                    f"{a['geometry']} → {b['geometry']}",
                    f"{count(a['fields'])} → {count(b['fields'])}",
                    f"{a['categories']['correct']}/{a['categories']['eligible']} → {b['categories']['correct']}/{b['categories']['eligible']}",
                    f"{num(a['latency_ms'])} → {num(b['latency_ms'])}",
                ]
                for row in report["robustness"]["pairs"]
                for a, b in [(row["clean"], row["degraded"])]
            ],
        )
    )
    sections.append(
        table(
            [
                "Condition",
                "Angle cap (°)",
                "Expected (°)",
                "Estimated (°)",
                "Applied (°)",
                "Estimate error (°)",
                "Model residual (°)",
                "Evidence lines",
                "Decision",
                "ms",
            ],
            [
                [
                    row["scenario"],
                    row["angle_limit"],
                    row["expected"],
                    num(row["estimate"]),
                    num(row["applied_angle"]),
                    num(row["absolute_estimate_error"]),
                    num(row["affine_model_residual"]),
                    row["evidence_count"],
                    row["decision"],
                    num(row["time_ms"]),
                ]
                for row in report["deskew"]
            ],
        )
    )
    sections.append("## Local processing time")
    for key in GROUPS:
        timings = g[key]["pipeline"]
        sections.append(f"### {GROUP_NAMES[key]}")
        sections.append(
            table(
                ["Stage (ms)", "n", "Min", "Mean", "Median", "P90", "P95", "Max"],
                [
                    [stage.replace("_", " "), *measure_cells(stat)]
                    for stage, stat in timings["timings_ms"].items()
                ]
                + [
                    [
                        "Comparison search",
                        *measure_cells(g[key]["selection"]["latency_ms"]),
                    ],
                    [
                        "Repeated warmed panel, end-to-end",
                        *measure_cells(timings["repeated_timings_ms"]["end_to_end"]),
                    ],
                ],
            )
        )
    return "\n\n".join(sections) + "\n"


def main():
    report = json.loads((PUBLIC / "phase13-v1.json").read_bytes())
    (ROOT / "docs" / "phase13-measured-tables.md").write_text(
        render(report), encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main()
