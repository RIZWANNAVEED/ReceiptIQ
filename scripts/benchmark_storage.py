"""Measure synthetic SQLite workloads in temporary project-local databases."""

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from receiptiq.categorization import Classifier, categorize_receipt
from receiptiq.receipt_parser import parse_receipt
from receiptiq.storage import Filters, Repository
from receiptiq.storage_schema import connect

ROOT = Path(__file__).resolve().parents[1]


def fixture(index):
    merchant = ("Crescent Paper Shop", "Meadow Supermarket", "Indigo Fuel Station")[
        index % 3
    ]
    day = date(2025, 1, 1) + timedelta(days=index % 500)
    currency = ("PKR", "USD", "EUR")[index % 3]
    amount = Decimal("300.00") + index
    discount = "\nDiscount 20.00" if index % 9 == 0 else ""
    unit = "Milk 2 x 50.00 100.00" if index % 7 else "Milk 2 x 55.00 100.00"
    reviewed = replace(
        parse_receipt(
            f"{merchant}\nDate: {day}\nReceipt No: BM-{index}\nITEM {currency}\n{unit}\nNotebook {amount}\nGrand Total {amount + 100}{discount}"
        ),
        confirmed=True,
    )
    return reviewed, sha256(f"synthetic-{index}".encode()).hexdigest()


def fixtures(count):
    classifier = Classifier()
    entries = []
    for index in range(count):
        data, digest = fixture(index)
        assignments = categorize_receipt(
            data, classifier, {1: "office_supplies"} if index % 11 == 0 else {}
        ).items
        entries.append((data, assignments, digest, f"Synthetic record {index}"))
    return entries


def timed(operation):
    start = perf_counter_ns()
    result = operation()
    return result, (perf_counter_ns() - start) / 1e6


def main():
    parent = ROOT / ".tools" / "tmp"
    parent.mkdir(parents=True, exist_ok=True)
    rows = []
    with TemporaryDirectory(prefix="phase8-bench-", dir=parent) as temp:
        for size in (100, 1000, 5000):
            repo = Repository(Path(temp) / f"bench-{size}.db")
            items = fixtures(size)
            first, insert = timed(lambda: repo.save(*items[0][:3], notes=items[0][3]))
            _, batch = timed(lambda: repo.save_batch(items[1:]))
            stored, read = timed(lambda: repo.get(first))
            _, update = timed(
                lambda: repo.update(
                    stored, stored.data, stored.categories, "Synthetic update"
                )
            )
            _, merchant = timed(lambda: repo.list(Filters(search="Crescent"), limit=25))
            _, dates = timed(
                lambda: repo.list(
                    Filters(date_from=date(2025, 2, 1), date_to=date(2025, 2, 28)),
                    limit=25,
                )
            )
            _, category = timed(
                lambda: repo.list(Filters(category="education"), limit=25)
            )
            _, pages = timed(
                lambda: repo.list(
                    Filters(sort="date"), offset=min(size - 25, 250), limit=25
                )
            )
            data, _, digest, _ = items[0]
            exact, duplicate = timed(lambda: repo.duplicate_matches(data, digest))
            possible, transaction_match = timed(
                lambda: repo.duplicate_matches(data, "b" * 64)
            )
            assert exact and possible and repo.integrity()
            with connect(repo.path) as db:
                plan = db.execute(
                    "EXPLAIN QUERY PLAN SELECT id FROM receipts WHERE image_sha256=?",
                    (digest,),
                ).fetchone()[3]
            current = repo.get(first)
            _, delete = timed(
                lambda: repo.delete(first, current.revision, confirmed=True)
            )
            rows.append(
                (
                    size,
                    insert,
                    batch,
                    read,
                    update,
                    delete,
                    merchant,
                    dates,
                    category,
                    pages,
                    duplicate,
                    transaction_match,
                    plan,
                )
            )
    table = [
        "# Phase 8 SQLite performance",
        "",
        "A single observed local run on fresh temporary project-local databases. Each receipt has two synthetic items. Categories, conflicting arithmetic and absent optional fields vary. Fixture construction is excluded. Query timings include opening the connection, materializing up to 25 rows, and counting matches. Batch inserts the remaining receipts in one transaction.",
        "",
        "| Receipts | Insert 1 ms | Batch ms | Read ms | Update ms | Delete ms | Search ms | Date filter ms | Category filter ms | Page ms | Exact duplicate ms | Possible duplicate ms |",
        "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for size, *values, plan in rows:
        table.append(
            f"| {size:,} | " + " | ".join(f"{value:.2f}" for value in values) + " |"
        )
    table += [
        "",
        f"SQLite reported `{rows[-1][-1]}` for the indexed image-hash lookup. Substring search can scan rows. These figures are local synthetic measurements and include neither OCR nor GUI work.",
        "",
    ]
    report = "\n".join(table)
    (ROOT / "docs/phase8-performance.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
