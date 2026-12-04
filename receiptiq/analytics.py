"""Read-only financial snapshots over saved ReceiptIQ records."""

import json
import sqlite3
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from itertools import groupby
from pathlib import Path
from time import perf_counter_ns
from zoneinfo import ZoneInfo

from receiptiq.analytics_money import ZERO, exact_add, ratio
from receiptiq.category_rules import labels
from receiptiq.storage import EXPORT_BYTES_LIMIT, EXPORT_ITEM_LIMIT, EXPORT_RECORD_LIMIT
from receiptiq.storage_schema import StorageError, connect, transaction

LOCAL_ZONE = ZoneInfo("Asia/Karachi")
DATE_PRESETS = (
    "All time",
    "Today",
    "Last 7 days",
    "Last 30 days",
    "This month",
    "Previous month",
    "This year",
    "Custom date range",
)
GROUPINGS = ("Daily", "Weekly", "Monthly", "Yearly")
PAYMENTS = (
    "Cash",
    "Credit card",
    "Debit card",
    "Bank transfer",
    "Mobile wallet",
    "Other",
    "Unknown",
)
PAYMENT_NAMES = {name.casefold(): name for name in PAYMENTS}
PAYMENT_NAMES.update(
    {"card": "Other", "jazzcash": "Mobile wallet", "easypaisa": "Mobile wallet"}
)
QUALITY_OPTIONS = (
    "All records",
    "Needs attention",
    "Complete details",
    "Confirmed",
    "Unconfirmed",
)
MONTH_PAIRS = (
    "This month vs previous month",
    "This week vs previous week",
    "Custom periods",
)
GAP_LIMIT = 400
REF_LIMIT = 12


@dataclass(frozen=True, slots=True)
class Period:
    start: date | None = None
    end: date | None = None

    def __post_init__(self):
        if any(
            value is not None and type(value) is not date
            for value in (self.start, self.end)
        ):
            raise ValueError("Use calendar dates for the reporting period.")
        if self.start and self.end and self.start > self.end:
            raise ValueError("The start date must be on or before the end date.")

    @property
    def days(self) -> int | None:
        return (self.end - self.start).days + 1 if self.start and self.end else None

    def __str__(self):
        if self.start is None and self.end is None:
            return "All time"
        if self.start is None:
            return f"Through {self.end}"
        if self.end is None:
            return f"From {self.start}"
        return f"{self.start} through {self.end}"


def today_local() -> date:
    return datetime.now(LOCAL_ZONE).date()


def preset_period(name: str, today: date, custom: Period | None = None) -> Period:
    month = today.replace(day=1)
    previous = month - timedelta(days=1)
    choices = {
        "All time": Period(),
        "Today": Period(today, today),
        "Last 7 days": Period(today - timedelta(days=6), today),
        "Last 30 days": Period(today - timedelta(days=29), today),
        "This month": Period(month, today),
        "Previous month": Period(previous.replace(day=1), previous),
        "This year": Period(today.replace(month=1, day=1), today),
    }
    if name == "Custom date range" and custom is not None and custom.days is not None:
        return custom
    if name not in choices:
        raise ValueError("Choose a date preset or enter both custom dates.")
    return choices[name]


def comparison_periods(name: str, today: date) -> tuple[Period, Period]:
    if name == MONTH_PAIRS[0]:
        return preset_period("This month", today), preset_period(
            "Previous month", today
        )
    if name == MONTH_PAIRS[1]:
        monday = today - timedelta(days=today.weekday())
        return Period(monday, today), Period(
            monday - timedelta(days=7), monday - timedelta(days=1)
        )
    raise ValueError("Enter both custom periods.")


@dataclass(frozen=True, slots=True)
class AnalyticsFilters:
    currency: str = "PKR"
    period: Period = Period()
    merchant: str | None = None
    category: str | None = None
    payment: str | None = None
    amount_min: Decimal | None = None
    amount_max: Decimal | None = None
    quality: str = QUALITY_OPTIONS[0]

    def __post_init__(self):
        if self.currency != self.currency.upper() or not (
            len(self.currency) == 3
            and self.currency.isascii()
            and self.currency.isalpha()
        ):
            raise ValueError("Select a valid three-letter currency code.")
        if not isinstance(self.period, Period):
            raise ValueError("Select a valid reporting period.")
        if self.category is not None and self.category not in labels():
            raise ValueError("Select an existing item category.")
        if self.payment is not None and self.payment not in PAYMENTS:
            raise ValueError("Select a supported payment method.")
        if self.quality not in QUALITY_OPTIONS:
            raise ValueError("Select a supported record status.")
        for value in (self.amount_min, self.amount_max):
            if value is not None and (
                not isinstance(value, Decimal) or not value.is_finite()
            ):
                raise ValueError("Amount filters must be finite decimal values.")
        if (
            self.amount_min is not None
            and self.amount_max is not None
            and self.amount_min > self.amount_max
        ):
            raise ValueError("Minimum receipt amount must be at most the maximum.")


@dataclass(frozen=True, slots=True)
class Catalog:
    currencies: tuple[str, ...] = ()
    merchants: tuple[tuple[str, str], ...] = ()
    unknown_currency: int = 0


@dataclass(frozen=True, slots=True)
class Line:
    position: int
    description: str
    quantity: Decimal | None
    unit_price: Decimal | None
    unit_inferred: bool
    amount: Decimal | None
    state: str
    category: str
    classification: str
    manual: bool

    @property
    def known(self) -> Decimal | None:
        return self.amount if self.state == "Known" else None

    @property
    def unresolved(self) -> bool:
        return self.classification == "ambiguous" or (
            self.category == "other" and not self.manual
        )


@dataclass(frozen=True, slots=True)
class Receipt:
    id: int
    merchant_key: str
    merchant: str
    day: date | None
    number: str | None
    currency: str
    payment: str
    total: Decimal | None
    total_inferred: bool
    subtotal: Decimal | None
    tax: Decimal | None
    discount: Decimal | None
    service: Decimal | None
    inferred_fields: tuple[str, ...]
    confirmed: bool
    problems: tuple[str, ...]
    items: tuple[Line, ...]


@dataclass(slots=True)
class Amounts:
    total: Decimal = ZERO
    count: int = 0
    priced: int = 0
    highest: Decimal | None = None
    latest: date | None = None
    negative: bool = False

    def include(self, amount: Decimal | None, day: date | None = None):
        self.count += 1
        if amount is not None:
            self.priced += 1
            self.total = exact_add(self.total, amount)
            self.highest = amount if self.highest is None else max(amount, self.highest)
            self.negative |= amount < 0
        if day is not None:
            self.latest = day if self.latest is None else max(day, self.latest)

    @property
    def average(self):
        return ratio(self.total, self.priced) if self.priced else None


@dataclass(slots=True)
class Category:
    amounts: Amounts = field(default_factory=Amounts)
    missing: int = 0
    inferred: int = 0
    conflicting: int = 0
    unresolved: int = 0

    def include(self, line: Line):
        self.amounts.include(line.known)
        self.missing += line.state == "Missing"
        self.inferred += line.state == "Inferred"
        self.conflicting += line.state == "Conflicting"
        self.unresolved += line.unresolved


@dataclass(slots=True)
class Finding:
    receipts: int = 0
    items: int = 0
    references: list[int] = field(default_factory=list)

    def include(self, receipt_id: int, items: int):
        self.receipts += 1
        self.items += items
        if len(self.references) < REF_LIMIT:
            self.references.append(receipt_id)


@dataclass(slots=True)
class Reconciliation:
    items: Amounts = field(default_factory=Amounts)
    categorized: Amounts = field(default_factory=Amounts)
    other: Amounts = field(default_factory=Amounts)
    missing_items: int = 0
    inferred_items: int = 0
    conflicting_items: int = 0
    subtotal: Amounts = field(default_factory=Amounts)
    tax: Amounts = field(default_factory=Amounts)
    discount: Amounts = field(default_factory=Amounts)
    service: Amounts = field(default_factory=Amounts)
    difference: Amounts = field(default_factory=Amounts)
    items_without_total: Decimal = ZERO


@dataclass(frozen=True, slots=True)
class Trend:
    start: date
    amounts: Amounts


@dataclass(slots=True)
class Analytics:
    filters: AnalyticsFilters
    grouping: str
    receipts: Amounts = field(default_factory=Amounts)
    spending: Amounts = field(default_factory=Amounts)
    categories: dict[str, Category] = field(default_factory=dict)
    merchants: dict[str, tuple[str, Amounts]] = field(default_factory=dict)
    payments: dict[str, Amounts] = field(default_factory=dict)
    trends: list[Trend] = field(default_factory=list)
    inventory: Amounts = field(default_factory=Amounts)
    inventory_merchants: dict[str, tuple[str, Amounts]] = field(default_factory=dict)
    inventory_trends: list[Trend] = field(default_factory=list)
    inventory_undated: Amounts = field(default_factory=Amounts)
    inventory_references: list[int] = field(default_factory=list)
    undated: Amounts = field(default_factory=Amounts)
    reconciliation: Reconciliation = field(default_factory=Reconciliation)
    findings: dict[str, Finding] = field(default_factory=dict)
    incomplete: int = 0
    categorized: int = 0
    uncategorized: int = 0
    inferred_totals: int = 0
    has_gaps: bool = False
    details: list[Receipt] = field(default_factory=list)
    detail_error: str | None = None
    fingerprint: str = ""
    timings_ms: dict[str, float] = field(default_factory=dict)

    @property
    def item_count(self) -> int:
        return self.categorized + self.uncategorized

    @property
    def merchant_count(self) -> int:
        return len(self.merchants) - ("" in self.merchants)

    @property
    def basis(self) -> str:
        return (
            "Known selected-category item amounts"
            if self.filters.category
            else "Recorded receipt grand totals"
        )


@dataclass(frozen=True, slots=True)
class Comparison:
    current: Analytics
    previous: Analytics

    @property
    def difference(self):
        if not (comparable(self.current) and comparable(self.previous)):
            return None
        return exact_add(
            self.current.spending.total, self.previous.spending.total.copy_negate()
        )

    @property
    def change(self):
        delta = self.difference
        base = self.previous.spending.total
        if delta is None or base <= 0 or self.current.spending.total < 0:
            return None
        return ratio(delta, base, percent=True)


def comparable(summary: Analytics) -> bool:
    # An empty dated period has known zero activity. A populated period can lack all prices.
    return not summary.receipts.count or bool(summary.spending.priced)


@dataclass(frozen=True, slots=True)
class Report:
    summary: Analytics
    comparison: Comparison | None = None


@contextmanager
def read_connection(path: Path):
    """Open a SQLite read snapshot, leaving an absent database untouched."""
    if not path.is_file():
        yield None
        return
    with connect(path, readonly=True) as db, transaction(db):
        db.execute("PRAGMA query_only=ON")
        yield db


def catalog(path: Path) -> Catalog:
    with read_connection(path) as db:
        if db is None:
            return Catalog()
        rows = db.execute("""SELECT upper(currency) AS code, count(*) AS receipts
            FROM receipts GROUP BY upper(currency) ORDER BY upper(currency)""")
        currencies, unknown = [], 0
        for code, count in rows:
            if code and len(code) == 3 and code.isascii() and code.isalpha():
                currencies.append(code)
            else:
                unknown += count
        merchants = tuple(
            (key, name)
            for key, name in db.execute("""SELECT coalesce(merchant_key,''), min(merchant)
                FROM receipts GROUP BY coalesce(merchant_key,'') ORDER BY min(merchant) COLLATE NOCASE""")
        )
        return Catalog(
            tuple(currencies),
            tuple((key, name or "Unknown merchant") for key, name in merchants),
            unknown,
        )


def _projection(db, filters: AnalyticsFilters):
    if db is None:
        return iter(())
    # Existing writes use uppercase codes. Retain case-insensitive matching for imported backups.
    clauses, params = ["r.currency=? COLLATE NOCASE"], [filters.currency]
    for condition, value in (
        ("r.transaction_date>=?", filters.period.start),
        ("r.transaction_date<=?", filters.period.end),
        ("coalesce(r.merchant_key,'')=?", filters.merchant),
        ("r.grand_total COLLATE DECIMAL_AMOUNT>=?", filters.amount_min),
        ("r.grand_total COLLATE DECIMAL_AMOUNT<=?", filters.amount_max),
        (
            "EXISTS (SELECT 1 FROM receipt_items picked WHERE picked.category=? AND picked.receipt_id=r.id)",
            filters.category,
        ),
    ):
        if value is not None:
            clauses.append(condition)
            params.append(str(value))
    if filters.payment:
        key = "lower(trim(coalesce(r.payment_method,'')))"
        if filters.payment == "Unknown":
            clauses.append(f"{key} IN ('','unknown')")
        elif filters.payment == "Other":
            choices = tuple(
                alias
                for alias, name in PAYMENT_NAMES.items()
                if name not in ("Other", "Unknown")
            )
            clauses.append(
                f"{key} NOT IN ('','unknown',{','.join('?' for _ in choices)})"
            )
            params.extend(choices)
        else:
            choices = tuple(
                alias
                for alias, name in PAYMENT_NAMES.items()
                if name == filters.payment
            )
            clauses.append(f"{key} IN ({','.join('?' for _ in choices)})")
            params.extend(choices)
    if filters.quality in ("Confirmed", "Unconfirmed"):
        clauses.append("r.confirmed=?")
        params.append(int(filters.quality == "Confirmed"))

    # Only reviewed financial fields and bookkeeping status are projected. OCR evidence stays out of reports.
    return db.execute(
        """SELECT r.id, r.merchant_key, r.merchant, r.transaction_date, r.receipt_number,
        r.payment_method, r.grand_total, r.subtotal, r.tax, r.discount, r.service_charge, r.confirmed,
        json_extract(r.review_json,'$.checks') AS checks,
        json_extract(r.review_json,'$.fields.grand_total.status') AS grand_status,
        json_extract(r.review_json,'$.fields.subtotal.status') AS subtotal_status,
        json_extract(r.review_json,'$.fields.tax.status') AS tax_status,
        json_extract(r.review_json,'$.fields.discount.status') AS discount_status,
        json_extract(r.review_json,'$.fields.service_charge.status') AS service_status,
        i.position, i.description, i.quantity, i.unit_price, i.line_total, i.category, i.status, i.manual,
        json_extract(i.item_json,'$.line_total.status') AS line_status,
        json_extract(i.item_json,'$.unit_price.status') AS unit_status
        FROM receipts r LEFT JOIN receipt_items i ON i.receipt_id=r.id WHERE """
        + " AND ".join(clauses)
        + " ORDER BY r.id, i.position",
        params,
    )


def _decimal(value):
    return Decimal(value) if value is not None else None


def _line(row, conflicts: set[str]) -> Line:
    state = (
        "Missing"
        if row["line_total"] is None
        else "Inferred"
        if row["line_status"] == "inferred"
        else "Conflicting"
        if f"Item {row['position'] + 1}" in conflicts
        else "Known"
    )
    return Line(
        row["position"] + 1,
        row["description"],
        _decimal(row["quantity"]),
        _decimal(row["unit_price"]),
        row["unit_status"] == "inferred",
        _decimal(row["line_total"]),
        state,
        row["category"],
        row["status"],
        bool(row["manual"]),
    )


def _receipts(db, filters: AnalyticsFilters):
    for _, group in groupby(_projection(db, filters), lambda row: row["id"]):
        row = next(group)
        check_names = tuple(
            item["name"]
            for item in json.loads(row["checks"] or "[]")
            if item.get("status") == "inconsistent"
        )
        conflicts = {name.split(":", 1)[0] for name in check_names}
        lines = tuple(
            _line(item, conflicts)
            for item in (row, *group)
            if item["position"] is not None
        )
        raw_payment = (row["payment_method"] or "").strip().casefold()
        inferred = tuple(
            name
            for name in ("grand", "subtotal", "tax", "discount", "service")
            if row[f"{name}_status"] == "inferred"
        )
        yield Receipt(
            row["id"],
            row["merchant_key"] or "",
            row["merchant"] or "Unknown merchant",
            date.fromisoformat(row["transaction_date"])
            if row["transaction_date"]
            else None,
            row["receipt_number"],
            filters.currency,
            PAYMENT_NAMES.get(raw_payment, "Other") if raw_payment else "Unknown",
            _decimal(row["grand_total"]),
            "grand" in inferred,
            _decimal(row["subtotal"]),
            _decimal(row["tax"]),
            _decimal(row["discount"]),
            _decimal(row["service_charge"]),
            inferred,
            bool(row["confirmed"]),
            check_names,
            lines,
        )


def bucket(day: date, grouping: str) -> date:
    if grouping == "Daily":
        return day
    if grouping == "Weekly":
        return day - timedelta(days=day.weekday())
    if grouping == "Monthly":
        return day.replace(day=1)
    return day.replace(month=1, day=1)


def _next_bucket(day: date, grouping: str) -> date:
    if grouping in ("Daily", "Weekly"):
        return day + timedelta(days=1 if grouping == "Daily" else 7)
    if grouping == "Yearly" or day.month == 12:
        return date(day.year + 1, 1, 1)
    return date(day.year, day.month + 1, 1)


def _timeline(data, observed, period, grouping):
    if not observed:
        return [Trend(day, total) for day, total in sorted(data.items())], False
    start = bucket(period.start or min(observed), grouping)
    end = bucket(period.end or max(observed), grouping)
    dates = [start]
    while dates[-1] < end and len(dates) < GAP_LIMIT:
        dates.append(_next_bucket(dates[-1], grouping))
    if dates[-1] < end:
        return [Trend(day, total) for day, total in sorted(data.items())], True
    return [Trend(day, data.get(day, Amounts())) for day in dates], False


ISSUES = {
    "Missing merchant": "The reviewed record has no merchant name.",
    "Missing transaction date": "The receipt is excluded from dated trends and comparisons.",
    "Missing grand total": "The receipt is counted. Its unknown total is excluded from spending and the mean.",
    "No items": "The reviewed receipt has no saved lines.",
    "Missing line amount": "The line is counted with no known category amount.",
    "Inferred line amount": "An inferred line amount is excluded from known category spending.",
    "Inferred price or summary": "An inferred unit price or summary amount remains marked in the reviewed record.",
    "Arithmetic inconsistency": "Stored review arithmetic found a mismatch. Conflicting line amounts are excluded.",
    "Unallocated difference": "The signed grand total minus known line amounts is retained separately.",
    "Other or uncategorized": "The item is stored under Other. Its amount stays separate from named categories.",
    "Ambiguous category": "The item's saved category decision is marked ambiguous.",
    "Unconfirmed record": "The record is not marked confirmed in the stored data.",
}

INCOMPLETE = {
    "Missing merchant",
    "Missing transaction date",
    "Missing grand total",
    "No items",
    "Missing line amount",
}


def _financial_coverage(receipt):
    items = Amounts()
    for line in receipt.items:
        items.include(line.known)
    difference = (
        exact_add(receipt.total, items.total.copy_negate())
        if receipt.total is not None
        else None
    )
    flags = {
        "Missing merchant": (not receipt.merchant_key, 0),
        "Missing transaction date": (receipt.day is None, 0),
        "Missing grand total": (receipt.total is None, 0),
        "No items": (not receipt.items, 0),
        "Unallocated difference": (difference not in (None, ZERO), 0),
        "Unconfirmed record": (not receipt.confirmed, 0),
    }
    for name, count in {
        "Missing line amount": sum(line.state == "Missing" for line in receipt.items),
        "Inferred line amount": sum(line.state == "Inferred" for line in receipt.items),
        "Other or uncategorized": sum(
            line.category == "other" for line in receipt.items
        ),
        "Ambiguous category": sum(
            line.classification == "ambiguous" for line in receipt.items
        ),
    }.items():
        flags[name] = (count > 0, count)
    inferred_units = sum(line.unit_inferred for line in receipt.items)
    flags["Inferred price or summary"] = (
        bool(receipt.inferred_fields or inferred_units),
        inferred_units,
    )
    flags["Arithmetic inconsistency"] = (
        bool(receipt.problems),
        sum(line.state == "Conflicting" for line in receipt.items),
    )
    return difference, {name: items for name, (flag, items) in flags.items() if flag}


def _merchant(group, receipt: Receipt, amount):
    name, amounts = group.setdefault(
        receipt.merchant_key, (receipt.merchant, Amounts())
    )
    amounts.include(amount, receipt.day)
    if receipt.merchant < name:
        group[receipt.merchant_key] = receipt.merchant, amounts


def _receipt_groups(summary, receipt, scoped_amount):
    summary.receipts.include(receipt.total, receipt.day)
    summary.spending.include(scoped_amount, receipt.day)
    summary.inferred_totals += receipt.total_inferred


def _category_groups(summary, receipt, inventory_periods):
    reconcile = summary.reconciliation
    selected = Amounts()
    saw_inventory = False
    for line in receipt.items:
        reconcile.items.include(line.known)
        group = reconcile.other if line.category == "other" else reconcile.categorized
        group.include(line.known)
        reconcile.missing_items += line.state == "Missing"
        reconcile.inferred_items += line.state == "Inferred"
        reconcile.conflicting_items += line.state == "Conflicting"
        if summary.filters.category and line.category != summary.filters.category:
            continue
        summary.categories.setdefault(line.category, Category()).include(line)
        summary.categorized += line.category != "other"
        summary.uncategorized += line.category == "other"
        selected.include(line.known)
        if line.category == "inventory":
            saw_inventory = True
            summary.inventory.include(line.known, receipt.day)
            _merchant(summary.inventory_merchants, receipt, line.known)
            if receipt.day:
                inventory_periods[bucket(receipt.day, summary.grouping)].include(
                    line.known, receipt.day
                )
            else:
                summary.inventory_undated.include(line.known)
    if saw_inventory and len(summary.inventory_references) < REF_LIMIT:
        summary.inventory_references.append(receipt.id)
    return (
        (selected.total if selected.priced else None)
        if summary.filters.category
        else receipt.total
    )


def _reflect_quality(summary, receipt, difference, flags):
    summary.incomplete += bool(INCOMPLETE.intersection(flags))
    for name, item_count in flags.items():
        summary.findings.setdefault(name, Finding()).include(receipt.id, item_count)
    reconciliation = summary.reconciliation
    for key in ("subtotal", "tax", "discount", "service"):
        getattr(reconciliation, key).include(getattr(receipt, key))
    reconciliation.difference.include(difference)
    if receipt.total is None:
        for line in receipt.items:
            if line.known is not None:
                reconciliation.items_without_total = exact_add(
                    reconciliation.items_without_total, line.known
                )


def _retain_detail(summary, receipt, item_count, byte_count, serialized_size):
    item_count += len(receipt.items)
    byte_count += serialized_size
    if (
        summary.receipts.count > EXPORT_RECORD_LIMIT
        or item_count > EXPORT_ITEM_LIMIT
        or byte_count > EXPORT_BYTES_LIMIT
    ):
        summary.details.clear()
        summary.detail_error = (
            "Detailed exports allow 250 receipts, 5,000 items and 8 MiB. "
            "Narrow the Analytics filters or export the current page from Expense History. "
            "The complete filtered summary is still available."
        )
    else:
        summary.details.append(receipt)
    return item_count, byte_count


def _accept_status(filters, flags):
    if filters.quality == "Needs attention":
        return bool(flags)
    if filters.quality == "Complete details":
        return not bool(INCOMPLETE.intersection(flags))
    return True


def _summary(db, filters, grouping, *, details, profile=False):
    summary = Analytics(filters, grouping)
    totals, inventory = defaultdict(Amounts), defaultdict(Amounts)
    dates = set()
    digest = sha256()
    item_count, byte_count = 0, 0
    ticks = defaultdict(int)
    started = checkpoint = perf_counter_ns() if profile else 0

    def mark(name):
        nonlocal checkpoint
        ts = perf_counter_ns()
        ticks[name] += ts - checkpoint
        checkpoint = ts

    for receipt in _receipts(db, filters):
        if profile:
            mark("database_and_projection")
        difference, flags = _financial_coverage(receipt)
        if not _accept_status(filters, flags):
            if profile:
                mark("quality_and_report_scope")
            continue
        if details:
            # The fingerprint covers current financial fields so edits and restores invalidate downloads.
            serialized = repr(receipt).encode("utf-8")
            digest.update(serialized + b"\n")
        if profile:
            mark("quality_and_report_scope")
        scoped_amount = _category_groups(summary, receipt, inventory)
        if profile:
            mark("category_and_inventory_aggregation")
        _receipt_groups(summary, receipt, scoped_amount)
        _reflect_quality(summary, receipt, difference, flags)
        if profile:
            mark("overview_and_reconciliation")
        _merchant(summary.merchants, receipt, scoped_amount)
        summary.payments.setdefault(receipt.payment, Amounts()).include(
            scoped_amount, receipt.day
        )
        if profile:
            mark("merchant_and_payment_aggregation")
        if receipt.day is not None:
            dates.add(receipt.day)
            totals[bucket(receipt.day, grouping)].include(scoped_amount, receipt.day)
        else:
            summary.undated.include(scoped_amount)
        if profile:
            mark("trend_generation")
        if details and not summary.detail_error:
            item_count, byte_count = _retain_detail(
                summary, receipt, item_count, byte_count, len(serialized)
            )
        if profile:
            mark("quality_and_report_scope")
    if profile:
        mark("database_and_projection")
    summary.trends, summary.has_gaps = _timeline(
        totals, dates, filters.period, grouping
    )
    summary.inventory_trends, _ = _timeline(inventory, dates, filters.period, grouping)
    if details:
        summary.fingerprint = digest.hexdigest()
    if profile:
        mark("trend_generation")
        ticks["query_and_aggregation_total"] = checkpoint - started
        summary.timings_ms = {name: ns / 1e6 for name, ns in ticks.items()}
    return summary


def analyze(
    path: Path,
    filters: AnalyticsFilters = AnalyticsFilters(),
    grouping: str = "Monthly",
    periods: tuple[Period, Period] | None = None,
    *,
    details: bool = False,
    profile: bool = False,
) -> Report:
    """Read all matching records from one consistent local SQLite snapshot."""
    if grouping not in GROUPINGS:
        raise ValueError("Choose a supported time grouping.")
    if periods is not None and any(period.days is None for period in periods):
        raise ValueError("Both comparison periods must have a start and end date.")
    try:
        with read_connection(path) as db:
            summary = _summary(db, filters, grouping, details=details, profile=profile)
            comparison = (
                Comparison(
                    *(
                        _summary(
                            db, replace(filters, period=limit), grouping, details=False
                        )
                        for limit in periods
                    )
                )
                if periods
                else None
            )
            return Report(summary, comparison)
    except (ValueError, sqlite3.Error, ArithmeticError) as error:
        raise StorageError(
            "Could not analyze the saved financial records. Check the local database in Expense History."
        ) from error


def share(part: Amounts, whole: Amounts):
    """A signed mixture or unknown/zero denominator has no meaningful share."""
    return (
        ratio(part.total, whole.total, percent=True)
        if (part.priced and whole.priced and not whole.negative and whole.total > 0)
        else None
    )


def named_categories(summary: Analytics) -> Amounts:
    total = Amounts()
    for name, row in summary.categories.items():
        if name != "other" and row.amounts.priced:
            total.include(row.amounts.total)
            total.negative |= row.amounts.negative
    return total
