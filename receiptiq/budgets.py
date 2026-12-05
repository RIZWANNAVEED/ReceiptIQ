"""Monthly budgets over the same reviewed values used by Analytics."""

import re
from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from receiptiq.analytics import AnalyticsFilters, Period, analyze
from receiptiq.analytics_money import ZERO, exact_add, ratio
from receiptiq.category_rules import labels
from receiptiq.storage_schema import StorageError, connect, transaction


@dataclass(frozen=True, slots=True)
class Budget:
    month: str
    currency: str
    category: str
    amount: Decimal
    enabled: bool = True

    def __post_init__(self):
        month_period(self.month)
        if not re.fullmatch(r"[A-Z]{3}", self.currency):
            raise ValueError("Enter a three-letter currency code such as PKR.")
        if self.category and self.category not in labels():
            raise ValueError("Choose a supported category.")
        if (
            not self.amount.is_finite()
            or self.amount < 0
            or self.amount.adjusted() >= 12
            or self.amount.as_tuple().exponent < -6
        ):
            raise ValueError(
                "Use a nonnegative budget with up to 12 integer and 6 fractional digits."
            )
        if type(self.enabled) is not bool:
            raise ValueError("Budget status must be enabled or disabled.")


@dataclass(frozen=True, slots=True)
class BudgetStatus:
    budget: Budget
    spending: Decimal | None
    remaining: Decimal | None
    percent_used: Decimal | None
    missing: int
    exceeded: bool


def month_period(month: str) -> Period:
    if not re.fullmatch(r"[0-9]{4}-(?:0[1-9]|1[0-2])", month):
        raise ValueError("Enter a month as YYYY-MM.")
    year, number = map(int, month.split("-"))
    return Period(
        date(year, number, 1), date(year, number, monthrange(year, number)[1])
    )


def load_budgets(path, month: str, currency: str):
    with connect(path, readonly=True) as db:
        rows = db.execute(
            """SELECT month,currency,category,amount,enabled FROM monthly_budgets
               WHERE month=? AND currency=? ORDER BY category""",
            (month, currency),
        )
        return tuple(
            Budget(row[0], row[1], row[2], Decimal(row[3]), bool(row[4]))
            for row in rows
        )


def save_budget(path, budget: Budget, *, expected: Budget | None = None):
    key = (budget.month, budget.currency, budget.category)
    if (
        expected is not None
        and (expected.month, expected.currency, expected.category) != key
    ):
        raise StorageError(
            "The previous budget does not match this month, currency and category."
        )
    with connect(path) as db, transaction(db, write=True):
        row = db.execute(
            "SELECT amount,enabled FROM monthly_budgets WHERE month=? AND currency=? AND category=?",
            key,
        ).fetchone()
        if (tuple(row) if row else None) != (
            (format(expected.amount, "f"), int(expected.enabled)) if expected else None
        ):
            raise StorageError(
                "The budget changed in another session. Refresh and try again."
            )
        db.execute(
            """INSERT INTO monthly_budgets(month,currency,category,amount,enabled) VALUES(?,?,?,?,?)
               ON CONFLICT(month,currency,category) DO UPDATE SET amount=excluded.amount,enabled=excluded.enabled""",
            (*key, format(budget.amount, "f"), int(budget.enabled)),
        )


def delete_budget(path, budget: Budget, *, confirmed: bool):
    if not confirmed:
        raise StorageError("Confirm deletion of this budget.")
    with connect(path) as db, transaction(db, write=True):
        changed = db.execute(
            """DELETE FROM monthly_budgets WHERE month=? AND currency=? AND category=?
               AND amount=? AND enabled=?""",
            (
                budget.month,
                budget.currency,
                budget.category,
                format(budget.amount, "f"),
                int(budget.enabled),
            ),
        ).rowcount
        if changed != 1:
            raise StorageError(
                "The budget changed in another session. Refresh and try again."
            )


def budget_statuses(path, month: str, currency: str, budgets):
    report = analyze(path, AnalyticsFilters(currency, month_period(month))).summary
    with connect(path, readonly=True) as db:
        undated = db.execute(
            "SELECT count(*) FROM receipts WHERE currency=? COLLATE NOCASE AND transaction_date IS NULL",
            (currency,),
        ).fetchone()[0]
    output = []
    for budget in budgets:
        if (budget.month, budget.currency) != (month, currency):
            raise ValueError(
                "Budgets must match the selected reporting month and currency."
            )
        category = report.categories.get(budget.category)
        figures = (
            (category.amounts if category else None)
            if budget.category
            else report.receipts
        )
        count = figures.count if figures is not None else 0
        priced = figures.priced if figures is not None else 0
        spent = figures.total if priced else None if count else ZERO
        output.append(
            BudgetStatus(
                budget,
                spent,
                exact_add(budget.amount, spent.copy_negate())
                if spent is not None
                else None,
                ratio(spent, budget.amount, percent=True)
                if spent is not None and budget.amount
                else None,
                count - priced,
                spent is not None and spent > budget.amount and budget.enabled,
            )
        )
    return tuple(output), undated
