"""Measure local Phase 11 computation and report generation on fictional saved receipts."""

import argparse
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from receiptiq.analytics import AnalyticsFilters, Period, analyze
from receiptiq.analytics_report import (
    csv_report,
    json_report,
    printable_report,
    xlsx_report,
)
from receiptiq.storage import Repository
from scripts.analytics_fixtures import benchmark_receipts, controlled_receipts

ROOT = Path(__file__).resolve().parents[1]
JAN = Period(date(2025, 1, 1), date(2025, 1, 31))
FEB = Period(date(2025, 2, 1), date(2025, 2, 28))


def timed(operation, repeats=3):
    times = []
    for _ in range(repeats):
        began = perf_counter_ns()
        result = operation()
        times.append((perf_counter_ns() - began) / 1e6)
    return result, median(times)


def correctness(path):
    repo = Repository(path)
    repo.save_batch(controlled_receipts())
    data = analyze(repo.path).summary
    result = {
        "PKR recorded spending": data.receipts.total,
        "Known line spending": data.reconciliation.items.total,
        "Signed unallocated": data.reconciliation.difference.total,
        "Known inventory": data.inventory.total,
        "USD recorded spending": analyze(
            repo.path, AnalyticsFilters("USD")
        ).summary.receipts.total,
    }
    expected = {
        "PKR recorded spending": Decimal("605.000"),
        "Known line spending": Decimal("545.2484"),
        "Signed unallocated": Decimal("79.875"),
        "Known inventory": Decimal("320.1234"),
        "USD recorded spending": Decimal("117.7250"),
    }
    assert result == expected and repo.integrity()
    return {"expected": expected, "actual": result}


def measure(path, size):
    repo = Repository(path)
    repo.save_batch(benchmark_receipts(size))
    assert repo.integrity()
    summaries = []
    for _ in range(3):
        checked = analyze(repo.path, profile=True).summary
        summaries.append(checked.timings_ms)
    _, overview = timed(lambda: analyze(repo.path))
    selected = AnalyticsFilters(period=JAN)
    filtered, filters_ms = timed(lambda: analyze(repo.path, selected, details=True))
    _, comparison = timed(lambda: analyze(repo.path, selected, periods=(FEB, JAN)))
    _, csv = timed(lambda: csv_report(filtered, "Categories"))
    _, xlsx = timed(lambda: xlsx_report(filtered, include_details=True))
    _, json_time = timed(lambda: json_report(filtered, include_details=True))
    _, html = timed(lambda: printable_report(filtered))
    assert not filtered.summary.detail_error
    return {
        "database_receipts": size,
        "full_pkr_receipts": checked.receipts.count,
        "report_pkr_january_receipts": filtered.summary.receipts.count,
        "summary_profile_ms": {
            key: median(row[key] for row in summaries) for key in summaries[0]
        },
        "full_summary_wall_ms": overview,
        "filtered_details_wall_ms": filters_ms,
        "summary_and_period_comparison_ms": comparison,
        "csv_categories_ms": csv,
        "xlsx_with_details_ms": xlsx,
        "json_with_details_ms": json_time,
        "printable_summary_ms": html,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, help="Optional path for the measured JSON result"
    )
    args = parser.parse_args()
    parent = ROOT / ".tools" / "tmp"
    parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="phase11-benchmark-", dir=parent) as workspace:
        folder = Path(workspace)
        results = {
            "correctness": correctness(folder / "controlled.db"),
            "benchmarks": [
                measure(folder / f"synthetic-{size}.db", size)
                for size in (100, 1000, 5000)
            ],
        }
    data = json.dumps(results, indent=2, default=str)
    if args.output:
        args.output.write_text(data + "\n", encoding="utf-8")
    print(data)


if __name__ == "__main__":
    main()
