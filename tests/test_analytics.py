"""Verify exact SQLite aggregation with independent financial expectations."""

from datetime import date
from decimal import Decimal

import pytest

from receiptiq.analytics import (
    AnalyticsFilters,
    Period,
    analyze,
    catalog,
    comparison_periods,
    preset_period,
)
from receiptiq.analytics_report import (
    category_table,
    merchant_table,
    payment_table,
    trend_table,
)
from receiptiq.dashboard_data import snapshot
from receiptiq.storage import Repository
from receiptiq.storage_backup import backup_bytes, restore_backup
from scripts.analytics_fixtures import (
    benchmark_receipts,
    controlled_receipts,
    corrected_grand,
    line,
    receipt,
)

D = Decimal
OCT = Period(date(2026, 10, 1), date(2026, 10, 31))
NOV = Period(date(2026, 11, 1), date(2026, 11, 30))


@pytest.fixture
def ledger(tmp_path):
    repo = Repository(tmp_path / "synthetic.db")
    repo.save_batch(controlled_receipts())
    return repo


def test_exact_receipt_spending_counts_and_reconciliation(ledger):
    summary = analyze(ledger.path, details=True, profile=True).summary
    assert summary.receipts.total == D("605.000")
    assert summary.receipts.count == 7
    assert summary.receipts.priced == 6
    assert summary.receipts.average == D("100.8333333333333333333333333333333333333")
    assert summary.receipts.highest == D("310.00")
    assert summary.undated.count == 1 and summary.undated.total == D("80.00")
    assert summary.merchant_count == 4
    assert summary.item_count == 13
    assert summary.incomplete == 3
    assert summary.reconciliation.items.total == D("545.2484")
    assert summary.reconciliation.categorized.total == D("535.2484")
    assert summary.reconciliation.other.total == D("10.000")
    assert summary.reconciliation.items_without_total == D("20.1234")
    assert summary.reconciliation.difference.total == D("79.875")
    assert summary.reconciliation.tax.total == D("12.675")
    assert summary.reconciliation.discount.total == D("1.00")
    assert summary.reconciliation.service.total == D("5.00")
    assert summary.reconciliation.missing_items == 1
    assert summary.reconciliation.inferred_items == 1
    assert summary.reconciliation.conflicting_items == 1
    assert summary.timings_ms["database_and_projection"] > 0
    assert (
        summary.timings_ms["query_and_aggregation_total"]
        >= summary.timings_ms["trend_generation"]
    )
    assert ledger.integrity()


@pytest.mark.parametrize(
    ("name", "start", "end"),
    (
        ("Today", "2028-03-01", "2028-03-01"),
        ("Last 7 days", "2028-02-24", "2028-03-01"),
        ("Last 30 days", "2028-02-01", "2028-03-01"),
        ("This month", "2028-03-01", "2028-03-01"),
        ("Previous month", "2028-02-01", "2028-02-29"),
        ("This year", "2028-01-01", "2028-03-01"),
    ),
)
def test_date_presets_are_inclusive_and_respect_leap_days(name, start, end):
    selected = preset_period(name, date(2028, 3, 1))
    assert selected == Period(date.fromisoformat(start), date.fromisoformat(end))
    assert preset_period("All time", date(2028, 3, 1)) == Period()


@pytest.mark.parametrize(
    "kwargs",
    (
        {"currency": "pkr"},
        {"category": "fake"},
        {"payment": "wallet"},
        {"quality": "fake"},
        {"amount_min": D("NaN")},
        {"amount_min": D("2"), "amount_max": D("1")},
    ),
)
def test_filter_validation(kwargs):
    with pytest.raises(ValueError):
        AnalyticsFilters(**kwargs)


def test_bad_period_rejected():
    with pytest.raises(ValueError, match="start"):
        Period(date(2026, 12, 1), date(2026, 11, 30))
    with pytest.raises(ValueError, match="custom dates"):
        preset_period("Custom date range", date(2026, 12, 4))


@pytest.mark.parametrize(
    ("grouping", "first_day", "first_amount", "expected_last"),
    (
        ("Daily", date(2026, 10, 4), "150.125", date(2026, 11, 8)),
        ("Weekly", date(2026, 9, 28), "150.125", date(2026, 11, 2)),
        ("Monthly", date(2026, 10, 1), "435.000", date(2026, 11, 1)),
        ("Yearly", date(2026, 1, 1), "525.000", date(2026, 1, 1)),
    ),
)
def test_calendar_grouping(ledger, grouping, first_day, first_amount, expected_last):
    summary = analyze(ledger.path, grouping=grouping).summary
    assert summary.trends[0].start == first_day
    assert summary.trends[0].amounts.total == D(first_amount)
    assert summary.trends[-1].start == expected_last
    if grouping == "Daily":
        series = {row[0]: row for row in trend_table(summary).rows}
        assert series[date(2026, 10, 5)][2:5] == (D(0), 0, 0)
        assert series[date(2026, 11, 1)][2:5] == (None, 1, 0)
        assert series[date(2026, 11, 8)][2:5] == (D("0.00"), 1, 1)


def test_category_filter_uses_line_amounts_and_preserves_receipt_context(ledger):
    summary = analyze(ledger.path, AnalyticsFilters(category="groceries")).summary
    assert summary.receipts.count == 2
    assert summary.receipts.total == D("125.000")
    assert summary.spending.total == D("79.880")
    assert summary.item_count == 2 and summary.categorized == 2
    assert list(summary.categories) == ["groceries"]
    assert summary.trends[0].amounts.total == D("79.880")
    assert summary.merchants["scenic grocer"][1].total == D("79.880")
    assert summary.payments["Cash"].total == D("79.880")
    assert summary.reconciliation.difference.total == D("10.000")
    assert category_table(summary).rows[0][-1] is None
    assert payment_table(summary).rows[0][-1] is None


def test_payment_currency_merchant_range_and_status_filters(ledger):
    assert catalog(ledger.path).currencies == ("PKR", "USD")
    usd = analyze(ledger.path, AnalyticsFilters(currency="USD")).summary
    assert usd.receipts.count == 2 and usd.receipts.average == D("117.7250")
    assert usd.payments["Mobile wallet"].count == 1
    wallet = analyze(
        ledger.path, AnalyticsFilters("USD", payment="Mobile wallet")
    ).summary
    assert wallet.receipts.count == 1 and wallet.receipts.priced == 0
    cash = analyze(
        ledger.path, AnalyticsFilters(payment="Cash", merchant="scenic grocer")
    ).summary
    assert cash.receipts.count == 2 and cash.receipts.total == D("125.000")
    assert merchant_table(cash).rows[0][-1] == date(2026, 10, 13)
    unknown = analyze(ledger.path, AnalyticsFilters(payment="Unknown")).summary
    assert unknown.receipts.count == 2 and unknown.receipts.total == D("80.00")
    ranged = analyze(ledger.path, AnalyticsFilters(amount_max=D("0"))).summary
    assert ranged.receipts.count == 2 and ranged.receipts.total == D("-25.125")
    complete = analyze(
        ledger.path, AnalyticsFilters(quality="Complete details")
    ).summary
    assert complete.receipts.count == 4
    assert complete.incomplete == 0


def test_inventory_and_quality_keep_saved_decisions(ledger):
    summary = analyze(
        ledger.path, AnalyticsFilters(period=Period()), details=True
    ).summary
    assert summary.inventory.count == 2
    assert summary.inventory.total == D("320.1234")
    assert summary.inventory_merchants["alloy supply"][1].total == D("320.1234")
    assert [period.amounts.total for period in summary.inventory_trends] == [
        D("300"),
        D("20.1234"),
    ]
    assert summary.inventory_references == [2, 4]
    assert summary.details[1].items[0].manual
    assert summary.findings["Missing grand total"].receipts == 1
    assert summary.findings["Missing transaction date"].references == [5]
    assert summary.findings["Arithmetic inconsistency"].items == 1
    assert summary.findings["Inferred price or summary"].receipts == 1
    assert summary.findings["Ambiguous category"].items == 1
    analysis = analyze(
        ledger.path, AnalyticsFilters(period=NOV, category="inventory")
    ).summary
    assert analysis.receipts.count == 1 and analysis.receipts.priced == 0
    assert analysis.inventory.total == D("20.1234")
    assert category_table(analysis).rows[0][-1] == D(100)


def test_period_comparison_and_undefined_change(ledger):
    comparison = analyze(ledger.path, periods=(NOV, OCT)).comparison
    assert comparison.current.receipts.count == comparison.previous.receipts.count == 3
    assert comparison.current.receipts.total == D("90.000")
    assert comparison.previous.receipts.total == D("435.000")
    assert comparison.difference == D("-345.000")
    assert comparison.change.quantize(D(".01")) == D("-79.31")
    assert (
        comparison.current.filters.period.days == 30
        and comparison.previous.filters.period.days == 31
    )
    empty = Period(date(2026, 9, 1), date(2026, 9, 30))
    comparison = analyze(ledger.path, periods=(OCT, empty)).comparison
    assert comparison.difference == D("435") and comparison.change is None
    refund = Period(date(2026, 10, 13), date(2026, 10, 13))
    assert analyze(ledger.path, periods=(refund, OCT)).comparison.change is None
    unknown_total = Period(date(2026, 11, 1), date(2026, 11, 1))
    assert (
        analyze(ledger.path, periods=(OCT, unknown_total)).comparison.difference is None
    )
    week, previous = comparison_periods("This week vs previous week", date(2026, 12, 4))
    assert week.start == date(2026, 11, 30) and week.days == 5 and previous.days == 7


def test_long_period_reports_observed_dates_and_empty_reads_do_not_write(
    ledger, tmp_path
):
    none = tmp_path / "absent.db"
    report = analyze(none)
    assert not report.summary.receipts.count and not none.exists()
    assert analyze(
        ledger.path,
        AnalyticsFilters(period=Period(date(2020, 1, 1), date(2026, 12, 1))),
        grouping="Daily",
    ).summary.has_gaps
    assert (
        analyze(ledger.path, AnalyticsFilters(currency="EUR")).summary.receipts.count
        == 0
    )


def test_totals_are_exact_past_decimal_context_and_match_dashboard(ledger):
    ref = "1234567890123456789012345678901234567890.000000000000001"
    ledger.save_batch(
        [
            receipt(
                71,
                "Exact Decimal Test",
                "2026-10-06",
                "PKR",
                "Cash",
                ref,
                (line("Precise line", "inventory", ref),),
            )
        ]
    )
    main = analyze(ledger.path, AnalyticsFilters(period=OCT)).summary
    assert main.receipts.total == D(
        "1234567890123456789012345678901234568325.000000000000001"
    )
    dashboard = snapshot(ledger.path, OCT.start, OCT.end)
    row = next(row for row in dashboard.currencies if row["currency"] == "PKR")
    assert D(row["period_total"]) == main.receipts.total
    assert main.inventory.total == D(
        "1234567890123456789012345678901234568190.000000000000001"
    )


def test_fresh_snapshots_track_updates_deletion_and_restore(ledger, tmp_path):
    before = analyze(ledger.path, details=True).summary
    backup = backup_bytes(ledger.path)
    backup_path = tmp_path / "snapshot.db"
    backup_path.write_bytes(backup)
    saved = ledger.get(1)
    ledger.update(
        saved, corrected_grand(saved.data, "200.125"), saved.categories, saved.notes
    )
    changed = analyze(ledger.path, details=True).summary
    assert (
        changed.receipts.total == D("655") and changed.fingerprint != before.fingerprint
    )
    saved = ledger.get(1)
    ledger.delete(saved.id, saved.revision, confirmed=True)
    assert analyze(ledger.path).summary.receipts.total == D("454.875")
    restore_backup(ledger.path, backup_path, confirmed=True)
    assert analyze(ledger.path, details=True).summary.fingerprint == before.fingerprint


def test_detailed_limit_does_not_reduce_summary(ledger, monkeypatch):
    ledger.save_batch(benchmark_receipts(40))
    monkeypatch.setattr("receiptiq.analytics.EXPORT_RECORD_LIMIT", 10)
    summary = analyze(ledger.path, details=True).summary
    assert summary.receipts.count > 25
    assert summary.details == [] and "Narrow" in summary.detail_error
    assert (
        sum(row.amounts.count for row in summary.categories.values())
        == summary.item_count
    )
    monkeypatch.setattr("receiptiq.analytics.EXPORT_RECORD_LIMIT", 250)
    monkeypatch.setattr("receiptiq.analytics.EXPORT_ITEM_LIMIT", 1)
    assert analyze(ledger.path, details=True).summary.detail_error
    monkeypatch.setattr("receiptiq.analytics.EXPORT_ITEM_LIMIT", 5000)
    monkeypatch.setattr("receiptiq.analytics.EXPORT_BYTES_LIMIT", 1)
    assert analyze(ledger.path, details=True).summary.detail_error
