"""Summarize local Phase 13 checkpoints without exporting source text or identifiers."""

import csv
import json
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import chain
from pathlib import Path

from evaluation.dataset import ROOT, DatasetError, json_bytes
from evaluation.scientific_config import (
    ARMS,
    GROUPS,
    REPETITIONS,
    fingerprint,
    group_of,
    load_frozen,
    repeat_panel,
)
from evaluation.scientific_metrics import (
    bootstrap_groups,
    change_counts,
    classification_summary,
    distribution,
    geometry_summary,
    summarize_extraction,
    summarize_ocr,
    tally_outcomes,
)
from evaluation.scientific_run import STAGES, RunStore
from receiptiq.category_rules import labels

CLASS_LABELS = labels()
METRICS = ("cer", "wer")
PUBLIC = ROOT / "evaluation" / "results"
MODES = ("clean", "conditional", "end_to_end")
VERIFICATION_COUNTS = (
    "baseline_tests",
    "final_tests",
    "ruff_formatted_files",
    "streamlit_health",
    "health_startup_ms",
    "sqlite_foreign_key_violations",
    "physical_cpu_cores",
)
VERIFICATION_FLAGS = (
    "locked_offline_sync_passed",
    "genuine_tesseract_passed",
    "ruff_lint_passed",
    "ruff_format_passed",
    "browser_regression_passed",
    "isolated_sqlite_integrity_passed",
    "hosted_runner_enabled",
)


def verification_summary(verification):
    if verification is None:
        return None
    if not isinstance(verification, dict) or set(verification) != set(
        (*VERIFICATION_COUNTS, *VERIFICATION_FLAGS)
    ):
        raise DatasetError("The verification ledger does not match its public schema.")
    if any(
        type(verification[key]) is not int or verification[key] < 0
        for key in VERIFICATION_COUNTS
    ):
        raise DatasetError("Verification counts must be nonnegative integers.")
    if any(type(verification[key]) is not bool for key in VERIFICATION_FLAGS):
        raise DatasetError("Verification flags must be Boolean.")
    return verification


def score(row, metric):
    return row["score"][metric] if row and row["score"] else None


def compare(before, after):
    return {
        metric: change_counts(
            (score(left, metric), score(right, metric))
            for left, right in zip(before, after, strict=True)
        )
        for metric in METRICS
    }


def candidate_summary(rows):
    selections = [row["selection"] for row in rows if row["selection"]]
    selected_rows = [row["arms"]["heuristic"] for row in rows]
    oracle_rows = [row["selection"].get("oracle") for row in rows]
    gap = {}
    for metric in METRICS:
        pairs = [
            (score(left, metric), score(right, metric))
            for left, right in zip(selected_rows, oracle_rows, strict=True)
        ]
        gap[metric] = distribution(
            left - right
            for left, right in pairs
            if left is not None and right is not None
        )
    return {
        "requested_candidates": distribution(
            len(row["requested"]) for row in selections
        ),
        "attempted_candidates": distribution(
            len(row["candidates"]) for row in selections
        ),
        "candidate_status": dict(
            Counter(
                trial["status"] for row in selections for trial in row["candidates"]
            )
        ),
        "selections": dict(
            Counter(row["selected_name"] or "no_selection" for row in selections)
        ),
        "oracle_sources": dict(Counter(row["name"] for row in oracle_rows if row)),
        "oracle": summarize_ocr([row for row in oracle_rows if row]),
        "heuristic_minus_oracle": gap,
        "heuristic_vs_production": compare(
            [row["arms"]["production"] for row in rows], selected_rows
        ),
        "latency_ms": distribution(row["time_ms"] for row in selections),
        "generation_ms": distribution(row["generation_ms"] for row in selections),
    }


def stage_timings(pipelines):
    return {
        stage: distribution(row["timings_ms"][stage] for row in pipelines)
        for stage in STAGES
    }


def summarize_group(rows, repeat_rows):
    arms = {}
    original = [row["arms"]["original"] for row in rows]
    for arm in ARMS:
        results = [row["arms"][arm] for row in rows]
        arms[arm] = summarize_ocr(results)
        arms[arm]["vs_original"] = compare(original, results)
    geom = geometry_summary([row["geometry"] for row in rows])
    partitions = {}
    for name, chosen in {
        "accepted": [row for row in rows if row["geometry"]["accepted"]],
        "correct_annotated": [
            row for row in rows if row["geometry"]["status"] == "correct"
        ],
        "fallback": [row for row in rows if row["geometry"]["status"] == "fallback"],
        "incorrect_annotated": [
            row
            for row in rows
            if row["geometry"]["accepted"] and row["geometry"]["status"] == "incorrect"
        ],
    }.items():
        before = [row["arms"]["original"] for row in chosen]
        after = [row["arms"]["perspective"] for row in chosen]
        partitions[name] = {
            "count": len(chosen),
            "original": summarize_ocr(before),
            "perspective": summarize_ocr(after),
            "vs_original": compare(before, after),
        }
    dimensions = [
        row["geometry"]["output_size"] for row in rows if row["geometry"]["accepted"]
    ]
    geom.update(
        perspective_subsets=partitions,
        corrected_width=distribution(width for width, _ in dimensions),
        corrected_height=distribution(height for _, height in dimensions),
        latency_ms={
            stage: distribution(
                row["geometry"].get("timings_ms", {}).get(stage) for row in rows
            )
            for stage in ("preparation", "contours", "candidates", "total")
        },
        scenario_status={
            scenario: dict(
                Counter(
                    row["geometry"]["status"]
                    for row in rows
                    if row["scenario"] == scenario
                )
            )
            for scenario in sorted({row["scenario"] for row in rows})
        },
    )
    pipelines = [row["pipeline"] for row in rows]
    scored = [
        (
            row["group_id"],
            score(row["arms"]["production"], "cer")
            - score(row["arms"]["original"], "cer"),
        )
        for row in rows
        if score(row["arms"]["original"], "cer") is not None
    ]
    return {
        "images": len(rows),
        "families": len({row["group_id"] for row in rows}),
        "tasks": dict(Counter(chain.from_iterable(row["tasks"] for row in rows))),
        "ocr_reference_status": dict(
            Counter(row["ocr_reference_status"] for row in rows)
        ),
        "ocr": arms,
        "production_cer_delta": bootstrap_groups(scored),
        "selection": candidate_summary(rows),
        "geometry": geom,
        "extraction": {
            mode: summarize_extraction([row["extraction"][mode] for row in rows])
            for mode in ("clean", "production")
        },
        "classification": {
            mode: classification_summary(
                [pair for row in rows for pair in row["classification"][mode]],
                CLASS_LABELS,
            )
            for mode in MODES
        },
        "pipeline": {
            "acquired": sum(row["acquired"] for row in pipelines),
            "status": dict(Counter(row["status"] for row in pipelines)),
            "failures_by_stage": dict(
                Counter(stage for row in pipelines for stage in row["failures"])
            ),
            "failures_by_kind": dict(
                Counter(
                    f"{stage}:{kind}"
                    for row in pipelines
                    for stage, kind in row["failures"].items()
                )
            ),
            "accepted_any": sum(row["geometry"]["accepted"] for row in rows),
            "fallback_any": sum(
                row["geometry"]["status"] == "fallback" for row in rows
            ),
            "timings_ms": stage_timings(pipelines),
            "repeated_panel_images": len(repeat_rows),
            "repetition_status": dict(
                Counter(row["status"] for block in repeat_rows for row in block["runs"])
            ),
            "repeated_timings_ms": stage_timings(
                [row for block in repeat_rows for row in block["runs"]]
            ),
            "input_bytes": distribution(row["input_bytes"] for row in rows),
            "input_pixels": distribution(
                row["image_size"][0] * row["image_size"][1] for row in rows
            ),
        },
    }


def robustness_pairs(rows):
    families = defaultdict(list)
    for row in rows:
        families[row["group_id"]].append(row)
    paired = []
    for family in sorted(families):
        members = families[family]
        # The frozen generator emits an explicit control and one degraded counterpart.
        clean = [row for row in members if row["scenario"] == "clean"]
        degraded = [row for row in members if row["scenario"] != "clean"]
        if len(clean) != 1 or len(degraded) != 1:
            raise DatasetError(
                "Robustness requires exactly one clean and one degraded image per family."
            )
        clean, degraded = clean[0], degraded[0]

        def values(row):
            result = row["arms"]["production"]
            record = row["extraction"]["production"]
            categories = classification_summary(
                row["classification"]["end_to_end"], CLASS_LABELS
            )
            return {
                **{metric: score(result, metric) for metric in METRICS},
                "geometry": row["geometry"]["status"],
                "fields": tally_outcomes(record["fields"].values()),
                "items": {key: record["line_items"][key] for key in ("tp", "fp", "fn")},
                "categories": {
                    "eligible": categories["eligible"],
                    "correct": categories["micro"]["tp"],
                },
                "latency_ms": row["pipeline"]["timings_ms"]["end_to_end"],
            }

        first, second = values(clean), values(degraded)
        paired.append(
            {
                "scenario": degraded["scenario"],
                "family": family,
                "clean": first,
                "degraded": second,
                "delta": {
                    key: second[key] - first[key]
                    if None not in (first[key], second[key])
                    else None
                    for key in (*METRICS, "latency_ms")
                },
            }
        )
    return {
        "pairs": paired,
        "ocr_pairable": sum(row["delta"]["cer"] is not None for row in paired),
        "cer_delta": bootstrap_groups(
            (row["family"], row["delta"]["cer"])
            for row in paired
            if row["delta"]["cer"] is not None
        ),
    }


def _failure_cases(rows):
    # Only original project-authored fiction may be used for individual examples.
    cases = sorted(rows, key=lambda row: row["sample_id"])
    chosen = {}
    for outcome, predicate in (
        (
            "incorrect_boundary",
            lambda row: (
                row["geometry"]["status"] == "incorrect" and row["geometry"]["accepted"]
            ),
        ),
        ("fallback", lambda row: row["geometry"]["status"] == "fallback"),
        (
            "incorrect_total",
            lambda row: (
                row["extraction"]["production"]["fields"]["grand_total"] == "incorrect"
            ),
        ),
        (
            "incorrect_date",
            lambda row: (
                row["extraction"]["production"]["fields"]["transaction_date"]
                == "incorrect"
            ),
        ),
        (
            "missing_items",
            lambda row: row["extraction"]["production"]["line_items"]["fn"] > 0,
        ),
        (
            "incorrect_quantity",
            lambda row: (
                row["extraction"]["production"]["line_items"]["attributes"][
                    "quantity"
                ].get("incorrect", 0)
                > 0
            ),
        ),
        (
            "ambiguous_category",
            lambda row: any(
                pair[2] == "ambiguous" for pair in row["classification"]["end_to_end"]
            ),
        ),
        (
            "category_mismatch",
            lambda row: any(
                pair[0] != pair[1] for pair in row["classification"]["conditional"]
            ),
        ),
        (
            "heuristic_deterioration",
            lambda row: (
                score(row["arms"]["heuristic"], "cer") is not None
                and score(row["arms"]["heuristic"], "cer")
                > score(row["arms"]["original"], "cer")
            ),
        ),
    ):
        if case := next((row for row in cases if predicate(row)), None):
            chosen[outcome] = case
    comparable = [
        row for row in cases if score(row["arms"]["original"], "cer") is not None
    ]
    if comparable:
        chosen["largest_production_cer_deterioration"] = max(
            comparable,
            key=lambda row: (
                score(row["arms"]["production"], "cer")
                - score(row["arms"]["original"], "cer")
            ),
        )
    return {
        reason: {
            "synthetic_sample": row["sample_id"],
            "scenario": row["scenario"],
            "geometry": row["geometry"]["status"],
            "original_cer": score(row["arms"]["original"], "cer"),
            "production_cer": score(row["arms"]["production"], "cer"),
            "heuristic_cer": score(row["arms"]["heuristic"], "cer"),
            "confidence": row["arms"]["production"]["mean_confidence"],
            "field_outcomes": row["extraction"]["production"]["fields"],
            "missed_items": row["extraction"]["production"]["line_items"]["fn"],
        }
        for reason, row in chosen.items()
    }


def assemble(
    rows,
    repeats,
    identity,
    sessions,
    source_identity,
    excluded_count,
    *,
    verification=None,
):
    groups = {
        group: summarize_group(
            [row for row in rows if row["group"] == group],
            [row for row in repeats if row["group"] == group],
        )
        for group in GROUPS
    }
    synthetic = [
        row
        for row in rows
        if row["source_type"] == "synthetic"
        and row["group"] in ("synthetic", "robustness")
    ]
    configuration = {
        key: value
        for key, value in identity["configuration"].items()
        if key != "repeat_panel"
    }
    points = {
        group: [
            [
                round(stage["mean_confidence"], 4),
                score(stage, "cer"),
                score(stage, "wer"),
            ]
            for stage in (
                row["arms"]["production"] for row in synthetic if row["group"] == group
            )
            if stage["mean_confidence"] is not None and stage["score"]
        ]
        for group in ("synthetic", "robustness")
    }
    return {
        "experiment": "phase13-v1",
        "checkpoint_identity_sha256": fingerprint(identity),
        "configuration": configuration,
        "environment": identity["environment"],
        "evaluator_sources_sha256": source_identity,
        "verification": verification_summary(verification),
        "groups": groups,
        "evaluation_images": sum(groups[group]["images"] for group in GROUPS[1:]),
        "evaluation_families": sum(groups[group]["families"] for group in GROUPS[1:]),
        "preparation_exclusions": excluded_count,
        "resource_sessions": sessions,
        "class_labels": CLASS_LABELS,
        "deskew": [
            {"scenario": row["scenario"], **record}
            for row in synthetic
            for record in row["deskew"]
        ],
        "robustness": robustness_pairs(
            [row for row in rows if row["group"] == "robustness"]
        ),
        "synthetic_confidence_points": points,
        "synthetic_failure_cases": _failure_cases(synthetic),
    }


def gather(path: Path, verification=None):
    raw, samples = load_frozen()
    if (path / "run.lock").exists():
        raise DatasetError("The evaluator is still writing checkpoints.")
    identity = json.loads((path / "identity.json").read_bytes())
    store = RunStore(path, identity)
    panel = repeat_panel(samples)
    rows, repeats = [], []
    for sample in samples:
        row = store.read("samples", sample.sample_id)
        if (
            row is None
            or row["group"] != group_of(sample)
            or set(row["arms"]) != set(ARMS)
        ):
            raise DatasetError(
                "The frozen accuracy matrix is incomplete or inconsistent."
            )
        rows.append(row)
        if sample.sample_id in panel:
            block = store.read("repeats", sample.sample_id)
            if block is None or len(block["runs"]) != REPETITIONS:
                raise DatasetError(
                    "The predeclared production repeat panel is incomplete."
                )
            repeats.append(block)
    sessions = [
        json.loads(file.read_text(encoding="utf-8"))
        for file in sorted(path.glob("session-*.json"))
    ]
    source_hashes = {
        **identity["runner_hashes"],
        **{
            file: sha256((ROOT / file).read_bytes()).hexdigest()
            for file in (
                "scripts/run_scientific_evaluation.py",
                "evaluation/scientific_summary.py",
            )
        },
    }
    return assemble(
        rows,
        repeats,
        identity,
        sessions,
        source_hashes,
        len(raw["excluded"]),
        verification=verification,
    )


def write_public(report, output):
    output.mkdir(parents=True, exist_ok=True)
    (output / "phase13-v1.json").write_bytes(json_bytes(report))
    with (output / "phase13-ocr-ablation.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        fields = (
            "group",
            "arm",
            "eligible",
            "mean_cer",
            "median_cer",
            "pooled_cer",
            "mean_wer",
            "median_wer",
            "pooled_wer",
            "mean_confidence",
            "median_ocr_ms",
            "median_preprocessing_ms",
            "cer_improved",
            "cer_unchanged",
            "cer_worsened",
            "wer_improved",
            "wer_unchanged",
            "wer_worsened",
            "empty",
            "timeout",
            "error",
            "skipped",
        )
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(fields)
        for group in GROUPS:
            for arm in ARMS:
                row = report["groups"][group]["ocr"][arm]
                writer.writerow(
                    [
                        group,
                        arm,
                        row["eligible"],
                        row["cer"]["mean"],
                        row["cer"]["median"],
                        row["pooled_cer"],
                        row["wer"]["mean"],
                        row["wer"]["median"],
                        row["pooled_wer"],
                        row["mean_confidence"]["mean"],
                        row["latency_ms"]["median"],
                        row["preprocessing_ms"]["median"],
                        *(
                            row["vs_original"][metric][status]
                            for metric in METRICS
                            for status in ("improved", "unchanged", "worsened")
                        ),
                        *(
                            row["statuses"].get(status, 0)
                            for status in ("empty", "timeout", "error", "skipped")
                        ),
                    ]
                )
