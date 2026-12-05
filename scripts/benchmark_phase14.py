"""Measure Phase 14 workflows and probe perceptual-hash collisions on fictional data."""

import os
from datetime import date
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from types import SimpleNamespace

import cv2
from PIL import Image

from evaluation.dataset import ROOT, image_info, json_bytes
from evaluation.scientific_metrics import distribution
from receiptiq.acquisition import acquire_bytes
from receiptiq.analytics import AnalyticsFilters, Period, analyze
from receiptiq.analytics_report import (
    csv_report,
    json_report,
    printable_report,
    xlsx_report,
)
from receiptiq.budgets import Budget, budget_statuses, save_budget
from receiptiq.dashboard_data import snapshot
from receiptiq.scan_automation import process_batch, scan_automatically
from receiptiq.storage import Repository
from scripts.analytics_fixtures import benchmark_receipts
from scripts.generate_phase14_fresh import TARGET, generate


def timed(operation):
    values = []
    for _ in range(3):
        start = perf_counter_ns()
        operation()
        values.append((perf_counter_ns() - start) / 1e6)
    return distribution(values)


def upload(path):
    data = path.read_bytes()
    return SimpleNamespace(name=path.name, size=len(data), getvalue=lambda: data)


def scan(file):
    result = scan_automatically(acquire_bytes(file.getvalue(), file.name))
    if result.result is None:
        raise RuntimeError(
            "Quick Scan benchmark failed to recognize the synthetic fixture."
        )


def distance(left, right):
    return (
        int(image_info(left).dhash, 16) ^ int(image_info(right).dhash, 16)
    ).bit_count()


def hash_probe(files):
    raws = [file.getvalue() for file in files]
    variants = {"resized": [], "recompressed": []}
    for raw in raws:
        with Image.open(BytesIO(raw)) as photo:
            for name, payload in (
                ("resized", photo.resize((photo.width // 2, photo.height // 2))),
                ("recompressed", photo),
            ):
                encoded = BytesIO()
                payload.save(encoded, format="JPEG", quality=70)
                variants[name].append(distance(raw, encoded.getvalue()))
    distractors = [
        distance(first, second)
        for i, first in enumerate(raws)
        for second in raws[i + 1 :]
    ]
    return {
        "same_image_hamming_distances": variants,
        "different_synthetic_receipt_hamming_distances": distractors,
        "pairs_within_four": {
            "same": sum(value <= 4 for group in variants.values() for value in group),
            "different": sum(value <= 4 for value in distractors),
        },
    }


def ledger_benchmark(path):
    repo = Repository(path)
    repo.save_batch(benchmark_receipts(1000))
    saved = repo.get(10)
    budget = Budget("2025-01", "PKR", "", Decimal("5000"))
    save_budget(path, budget)
    filters = AnalyticsFilters("PKR")
    narrow = AnalyticsFilters("PKR", Period(date(2025, 1, 1), date(2025, 1, 15)))
    details = analyze(path, narrow, details=True)
    if details.summary.detail_error:
        raise RuntimeError(details.summary.detail_error)
    assert repo.integrity()
    return {
        "ledger_records": 1000,
        "duplicate_lookup": timed(
            lambda: repo.duplicate_matches(saved.data, saved.image_sha256)
        ),
        "distinct_image_transaction_lookup": timed(
            lambda: repo.duplicate_matches(saved.data, sha256(b"another").hexdigest())
        ),
        "budget_summary": timed(
            lambda: budget_statuses(path, budget.month, budget.currency, (budget,))
        ),
        "dashboard_snapshot": timed(
            lambda: snapshot(path, date(2025, 1, 1), date(2025, 1, 31))
        ),
        "analytics_summary": timed(lambda: analyze(path, filters)),
        "csv_summary": timed(lambda: csv_report(details, "Categories")),
        "xlsx_details": timed(lambda: xlsx_report(details, include_details=True)),
        "json_details": timed(lambda: json_report(details, include_details=True)),
        "printable_summary": timed(lambda: printable_report(details)),
    }


def main():
    os.environ.update(OMP_THREAD_LIMIT="1", OMP_NUM_THREADS="1")
    cv2.setNumThreads(1)
    fresh = generate(TARGET)
    files = [upload(TARGET / entry["file"]) for entry in fresh["entries"]]
    scan(files[0])
    with TemporaryDirectory(
        prefix="p14-performance-", dir=ROOT / ".tools" / "tmp"
    ) as workspace:
        result = {
            "protocol": "phase14-performance-v1",
            "units": "milliseconds; three warmed repetitions per operation",
            "quick_scan_one": timed(lambda: scan(files[0])),
            "batch_three": timed(lambda: process_batch(files[:3])),
            "batch_six": timed(lambda: process_batch(files)),
            "perceptual_hash_probe": hash_probe(files),
            "storage_and_reporting": ledger_benchmark(
                Path(workspace) / "synthetic.sqlite"
            ),
        }
    output = ROOT / "evaluation" / "results" / "phase14-performance-v1.json"
    output.write_bytes(json_bytes(result))
    print(
        "Measured Quick Scan, both batch sizes, duplicate lookups, budgets, overview, analytics and exports."
    )


if __name__ == "__main__":
    main()
