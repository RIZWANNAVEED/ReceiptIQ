"""Reference-aware metrics for the frozen Phase 13 method."""

import math
from collections import Counter, defaultdict, deque
from dataclasses import asdict
from decimal import Decimal, InvalidOperation
from statistics import mean
from typing import NamedTuple

import numpy as np

from evaluation.dataset import FIELDS, ITEM_FIELDS, MONEY_FIELDS
from receiptiq.ocr_evaluation import error_rates, normalize_text
from scripts.evaluate_detection import geometry_metrics

MISSING = "__missing__"
EXTRA = "__extra__"
BOOTSTRAP_SEED = 130426
BOOTSTRAP_DRAWS = 2000


def ratio(count, total):
    return count / total if total else None


def distribution(values):
    data = [value for value in values if value is not None and math.isfinite(value)]
    if not data:
        return dict(
            n=0, **dict.fromkeys(("min", "mean", "median", "max", "p90", "p95"))
        )
    q50, q90, q95 = np.percentile(data, (50, 90, 95))
    return dict(
        n=len(data),
        min=min(data),
        mean=mean(data),
        median=float(q50),
        max=max(data),
        p90=float(q90),
        p95=float(q95),
    )


def ocr_record(result, reference, *, preprocessing_ms=None):
    if result.errors:
        status = (
            "timeout"
            if any("timed out" in error.lower() for error in result.errors)
            else "error"
        )
    else:
        status = "ok" if result.success and result.text.strip() else "empty"
    expected = reference if reference and normalize_text(reference) else None
    score = (
        asdict(error_rates(expected, result.text if status == "ok" else ""))
        if expected
        else None
    )
    return {
        "status": status,
        "text": result.text,
        "score": score,
        "image_size": list(result.image_size),
        "word_count": result.word_count,
        "valid_confidence_count": sum(
            word.confidence is not None for word in result.words
        ),
        "mean_confidence": result.mean_confidence,
        "median_confidence": result.median_confidence,
        "low_confidence_count": result.low_confidence_count,
        "timings_ms": dict(result.timings_ms),
        "preprocessing_ms": preprocessing_ms,
        "errors": list(result.errors),
        "warnings": list(result.warnings),
    }


def missing_ocr(reference, status, reason):
    return {
        "status": status,
        "text": "",
        "score": asdict(error_rates(reference, ""))
        if reference and normalize_text(reference)
        else None,
        "image_size": None,
        "word_count": 0,
        "valid_confidence_count": 0,
        "mean_confidence": None,
        "median_confidence": None,
        "low_confidence_count": 0,
        "timings_ms": {},
        "preprocessing_ms": None,
        "errors": [reason],
        "warnings": [],
    }


def change_counts(pairs):
    changes = Counter()
    for before, after in pairs:
        if before is not None and after is not None:
            changes[
                "unchanged"
                if after == before
                else "improved"
                if after < before
                else "worsened"
            ] += 1
    return {name: changes[name] for name in ("improved", "unchanged", "worsened")}


def _tied_ranks(values):
    ranks = np.empty(len(values), dtype=float)
    indices = np.argsort(values, kind="stable")
    start = 0
    while start < len(indices):
        stop = start + 1
        while stop < len(indices) and values[indices[start]] == values[indices[stop]]:
            stop += 1
        ranks[indices[start:stop]] = (start + stop - 1) / 2
        start = stop
    return ranks


def association(pairs):
    values = list(pairs)
    if len(values) < 2:
        return {"n": len(values), "pearson": None, "spearman": None}
    first, second = np.asarray(values, dtype=float).T
    if np.ptp(first) == 0 or np.ptp(second) == 0:
        return {"n": len(values), "pearson": None, "spearman": None}
    return {
        "n": len(values),
        "pearson": float(np.corrcoef(first, second)[0, 1]),
        "spearman": float(np.corrcoef(_tied_ranks(first), _tied_ranks(second))[0, 1]),
    }


def summarize_ocr(records):
    scored = [row["score"] for row in records if row["score"] is not None]
    statuses = Counter(row["status"] for row in records)
    if records:
        statuses = {
            status: statuses.get(status, 0)
            for status in (
                "ok",
                "empty",
                "timeout",
                "error",
                "skipped",
                "not_applicable",
            )
        }
    count = len(records)
    return {
        "attempts": count
        - statuses.get("skipped", 0)
        - statuses.get("not_applicable", 0),
        "rows": count,
        "eligible": len(scored),
        "statuses": dict(statuses),
        "cer": distribution(score["cer"] for score in scored),
        "wer": distribution(score["wer"] for score in scored),
        "pooled_cer": ratio(
            sum(score["character_edits"] for score in scored),
            sum(score["reference_characters"] for score in scored),
        ),
        "pooled_wer": ratio(
            sum(score["word_edits"] for score in scored),
            sum(score["reference_words"] for score in scored),
        ),
        "reference_characters": sum(score["reference_characters"] for score in scored),
        "reference_words": sum(score["reference_words"] for score in scored),
        "mean_confidence": distribution(row["mean_confidence"] for row in records),
        "median_confidence": distribution(row["median_confidence"] for row in records),
        "word_count": distribution(row["word_count"] for row in records),
        "low_confidence_word_share": ratio(
            sum(row["low_confidence_count"] for row in records),
            sum(row["valid_confidence_count"] for row in records),
        ),
        "latency_ms": distribution(row["timings_ms"].get("total") for row in records),
        "tesseract_ms": distribution(
            row["timings_ms"].get("tesseract") for row in records
        ),
        "preprocessing_ms": distribution(row["preprocessing_ms"] for row in records),
        "confidence_associations": {
            metric: association(
                (row["mean_confidence"], row["score"][metric])
                for row in records
                if row["score"]
                and row["mean_confidence"] is not None
                and row["score"][metric] is not None
            )
            for metric in ("cer", "wer")
        },
    }


def bootstrap_groups(pairs):
    groups = defaultdict(list)
    for group, value in pairs:
        groups[group].append(value)
    values = np.array([mean(groups[key]) for key in sorted(groups)], dtype=float)
    if len(values) < 2:
        return {
            "groups": len(values),
            "mean": float(values[0]) if len(values) else None,
            "ci95": None,
        }
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    draws = rng.choice(values, size=(BOOTSTRAP_DRAWS, len(values)), replace=True).mean(
        axis=1
    )
    return {
        "groups": len(values),
        "mean": float(values.mean()),
        "ci95": [float(value) for value in np.percentile(draws, (2.5, 97.5))],
    }


def measure_geometry(result, truth, size):
    target = truth["target"]
    accepted = bool(result and result.success)
    outcome = {
        "target": target,
        "accepted": accepted,
        "status": "fallback" if result else "runtime_failure",
        "corner_error": None,
        "normalized_error": None,
        "iou": None,
        "maximum_corner_error": None,
    }
    if not accepted:
        return outcome
    outcome["status"] = "accepted_unlabeled" if target == "unlabeled" else "incorrect"
    if truth["receipt_corners"]["status"] != "annotated":
        return outcome
    if result.corners is None:
        return outcome
    try:
        expected = np.asarray(truth["receipt_corners"]["value"], dtype=np.float32)
        error, normalized, iou = geometry_metrics(result.corners, expected, size)
        from receiptiq.geometry import order_corners

        actual, expected = order_corners(result.corners), order_corners(expected)
        distances = [
            np.linalg.norm(actual - np.roll(expected, shift, axis=0), axis=1)
            for shift in range(4)
        ]
        maximum = float(min(distances, key=lambda part: float(part.mean())).max())
    except (ValueError, OverflowError, ArithmeticError):
        return outcome
    outcome.update(
        corner_error=error,
        normalized_error=normalized,
        iou=iou,
        maximum_corner_error=maximum,
        status="correct" if normalized <= 0.02 and iou >= 0.90 else "incorrect",
    )
    return outcome


def geometry_summary(rows):
    positive = [row for row in rows if row["target"] == "document"]
    negative = [
        row for row in rows if row["target"] in ("partial", "no_document", "ambiguous")
    ]
    counts = Counter(row["status"] for row in positive)
    accepted = [row for row in positive if row["accepted"]]
    correct = [row for row in accepted if row["status"] == "correct"]
    keys = ("corner_error", "normalized_error", "iou", "maximum_corner_error")
    return {
        "positive": len(positive),
        "negative": len(negative),
        "accepted": len(accepted),
        "correct": counts["correct"],
        "incorrect_accepted": counts["incorrect"],
        "fallback": counts["fallback"],
        "runtime_failure": counts["runtime_failure"],
        "negative_accepted": sum(row["accepted"] for row in negative),
        "negative_fallback": sum(row["status"] == "fallback" for row in negative),
        "negative_runtime_failure": sum(
            row["status"] == "runtime_failure" for row in negative
        ),
        "unlabeled_attempts": sum(row["target"] == "unlabeled" for row in rows),
        "unlabeled_accepted": sum(
            row["target"] == "unlabeled" and row["accepted"] for row in rows
        ),
        "accepted_metrics": {
            key: distribution(row[key] for row in accepted) for key in keys
        },
        "correct_metrics": {
            key: distribution(row[key] for row in correct) for key in keys
        },
        "correct_rate": ratio(counts["correct"], len(positive)),
        "accepted_rate": ratio(len(accepted), len(positive)),
        "fallback_rate": ratio(counts["fallback"], len(positive)),
    }


def normalized(value):
    return normalize_text(str(value)).casefold() if value is not None else ""


def score_value(name, label, predicted):
    if label["status"] != "annotated":
        return label["status"]
    if predicted is None or predicted == "":
        return "missing"
    expected = label["value"]
    if name in MONEY_FIELDS or name == "quantity":
        try:
            parsed, amount = Decimal(str(predicted)), Decimal(expected)
            equals = parsed.is_finite() and parsed == amount
        except (InvalidOperation, ValueError):
            equals = False
    elif name in ("transaction_date", "transaction_time"):
        equals = str(predicted) == expected
    else:
        equals = normalized(predicted) == normalized(expected)
    return "correct" if equals else "incorrect"


class ItemMatches(NamedTuple):
    pairs: tuple
    missed: tuple
    extras: tuple


def match_items(expected, predicted):
    names = defaultdict(deque)
    for index, desc in enumerate(predicted):
        if key := normalized(desc):
            names[key].append(index)
    pairs, missed, used = [], [], set()
    for index, desc in enumerate(expected):
        key = normalized(desc)
        if key and names[key]:
            match = names[key].popleft()
            pairs.append((index, match))
            used.add(match)
        else:
            missed.append(index)
    return ItemMatches(
        tuple(pairs),
        tuple(missed),
        tuple(i for i in range(len(predicted)) if i not in used),
    )


def extraction_record(parsed, reference):
    fields = {
        field: score_value(
            field,
            reference["receipt"][field],
            parsed["fields"].get(field) if parsed else None,
        )
        for field in FIELDS
    }
    item_rows = [item for item in reference["items"] if item["parent"] is None]
    expected = [item["fields"]["description"]["value"] for item in item_rows]
    picked = parsed["items"] if parsed else []
    result = match_items(expected, [item["description"] for item in picked])
    pairs = dict(result.pairs)
    eligible = any(value is not None for value in expected)
    metrics = {
        name: Counter()
        for name in ITEM_FIELDS
        if name not in ("category", "description")
    }
    matched = {name: Counter() for name in metrics}
    for index, row in enumerate(item_rows):
        found = picked[pairs[index]] if index in pairs else {}
        for key in metrics:
            outcome = score_value(key, row["fields"][key], found.get(key))
            metrics[key][outcome] += 1
            if index in pairs:
                matched[key][outcome] += 1
    return {
        "fields": fields,
        "eligible_items": eligible,
        "line_items": {
            "tp": len(result.pairs),
            "fp": len(result.extras) if eligible else 0,
            "fn": sum(expected[i] is not None for i in result.missed),
            "exact_surface_matches": sum(
                expected[a] == picked[b]["description"] for a, b in result.pairs
            ),
            "child_rows": len(reference["items"]) - len(item_rows),
            "unknown_descriptions": sum(value is None for value in expected),
            "attributes": {key: dict(rows) for key, rows in metrics.items()},
            "matched_attributes": {key: dict(rows) for key, rows in matched.items()},
        },
        "matches": result._asdict(),
    }


def tally_outcomes(values):
    counts = Counter(values)
    eligible = sum(counts[key] for key in ("correct", "incorrect", "missing"))
    return {
        "eligible": eligible,
        "correct": counts["correct"],
        "incorrect": counts["incorrect"],
        "missing": counts["missing"],
        "accuracy": ratio(counts["correct"], eligible),
        "prediction_coverage": ratio(counts["correct"] + counts["incorrect"], eligible),
        "reference_status_counts": {
            key: value
            for key, value in counts.items()
            if key not in ("correct", "incorrect", "missing")
        },
    }


def prf(tp, fp, fn):
    return dict(
        tp=tp,
        fp=fp,
        fn=fn,
        precision=ratio(tp, tp + fp),
        recall=ratio(tp, tp + fn),
        f1=ratio(2 * tp, 2 * tp + fp + fn),
    )


def summarize_extraction(records):
    items = [rec["line_items"] for rec in records]
    totals = {name: sum(row[name] for row in items) for name in ("tp", "fp", "fn")}
    line = prf(**totals)
    line.update(
        eligible_receipts=sum(rec["eligible_items"] for rec in records),
        exact_surface_matches=sum(row["exact_surface_matches"] for row in items),
        child_rows=sum(row["child_rows"] for row in items),
        unknown_descriptions=sum(row["unknown_descriptions"] for row in items),
    )
    for attribute_set in ("attributes", "matched_attributes"):
        line[attribute_set] = {
            name: tally_outcomes(
                outcome
                for row in items
                for outcome, count in row[attribute_set][name].items()
                for _ in range(count)
            )
            for name in ("quantity", "unit_price", "line_total")
        }
    return {
        "fields": {
            field: tally_outcomes(row["fields"][field] for row in records)
            for field in FIELDS
        },
        "line_items": line,
    }


def classification_summary(pairs, classes):
    classes = tuple(classes)
    matrix = {
        label: dict.fromkeys((*classes, MISSING), 0) for label in (*classes, EXTRA)
    }
    ambiguous = 0
    for truth, emitted, status in pairs:
        matrix[truth][emitted or MISSING] += 1
        ambiguous += status == "ambiguous"
    total = sum(sum(matrix[actual].values()) for actual in classes)
    by_class = {}
    for label in classes:
        tp = matrix[label][label]
        fp = sum(matrix[other][label] for other in matrix if other != label)
        fn = sum(matrix[label].values()) - tp
        by_class[label] = {**prf(tp, fp, fn), "support": tp + fn}
    supported = [row for row in by_class.values() if row["support"]]
    aggregate = prf(
        sum(row["tp"] for row in by_class.values()),
        sum(row["fp"] for row in by_class.values()),
        sum(row["fn"] for row in by_class.values()),
    )
    actual_classes = [row for row in matrix if row != EXTRA]
    return {
        "eligible": total,
        "accuracy": ratio(aggregate["tp"], total),
        "micro": aggregate,
        "macro_f1": mean(row["f1"] or 0.0 for row in supported) if supported else None,
        "weighted_f1": ratio(
            sum((row["f1"] or 0.0) * row["support"] for row in supported), total
        ),
        "other_rate": ratio(sum(matrix[row]["other"] for row in actual_classes), total),
        "unclassified_rate": ratio(
            sum(matrix[row][MISSING] for row in actual_classes), total
        ),
        "ambiguous_rate": ratio(ambiguous, len(pairs)),
        "matrix": matrix,
        "by_class": by_class,
        "extra_items": sum(matrix[EXTRA].values()),
    }
