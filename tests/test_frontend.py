"""Phase 9 dashboard, navigation, progress and bounded export verification."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from receiptiq.dashboard_data import snapshot
from receiptiq.scan_progress import progress_states
from receiptiq.storage import Filters, Repository
from receiptiq.storage_schema import StorageError
from scripts.benchmark_storage import fixtures

APP = Path(__file__).resolve().parents[1] / "app.py"


def widget(widgets, label):
    return next(element for element in widgets if element.label == label)


def html(app):
    return "\n".join(node.proto.body for node in app.get("html"))


def test_dashboard_empty_navigation_and_no_database_side_effect(tmp_path, monkeypatch):
    path = tmp_path / "empty.db"
    monkeypatch.setenv("RECEIPTIQ_DB_PATH", str(path))
    app = AppTest.from_file(APP).run()
    assert not app.exception and not path.exists()
    assert "No receipts saved yet" in html(app)
    widget(app.button, "Scan a receipt").click().run()
    assert app.sidebar.radio[0].value == "Scan Receipt"
    assert "Ready for a receipt" in html(app)
    for page, title in (("Analytics", "Phase 11"), ("Computer Vision Lab", "Phase 10")):
        app.sidebar.radio[0].set_value(page).run()
        assert not app.exception and title in html(app)
    app.sidebar.radio[0].set_value("Settings").run()
    assert not app.exception and "Category rule settings" in [
        h.value for h in app.header
    ]


def test_dashboard_exact_currency_period_attention_and_live_edits(
    tmp_path, monkeypatch
):
    path = tmp_path / "dashboard.db"
    monkeypatch.setenv("RECEIPTIQ_DB_PATH", str(path))
    repo = Repository(path)
    ids = repo.save_batch(fixtures(3))
    data = snapshot(path, date(2025, 1, 2), date(2025, 1, 2))
    assert data.receipts == 3 and len(data.recent) == 3
    amounts = {row["currency"]: row for row in data.currencies}
    assert set(amounts) == {"PKR", "USD", "EUR"}
    assert Decimal(amounts["USD"]["period_total"]) == Decimal("401.00")
    assert amounts["PKR"]["period_count"] == 0
    assert data.attention > 0
    assert all(
        row["category"] != "groceries"
        for row in snapshot(path, date(2025, 1, 1), date(2025, 1, 1)).spending
    )
    app = AppTest.from_file(APP).run()
    assert not app.exception and "PKR 400.00" in html(app)
    widget(app.selectbox, "Spending currency").select("USD").run()
    assert "USD 401.00" in html(app) and "PKR 400.00" not in html(app)
    saved = repo.get(ids[1])
    repo.delete(saved.id, saved.revision, confirmed=True)
    app.run()
    assert "USD 401.00" not in html(app)


def test_progress_states_show_optional_stages_and_failed_attempts():
    assert progress_states() == ("Current", *("Pending",) * 6)
    assert progress_states(invalid=True)[0] == "Review"
    assert progress_states(
        uploaded=True, geometry="failed", enhance_failed=True, ocr="failed"
    )[:4] == ("Complete", "Review", "Review", "Review")
    assert progress_states(uploaded=True, ocr="recognized")[1:5] == (
        "Optional",
        "Optional",
        "Complete",
        "Current",
    )
    assert (
        progress_states(
            uploaded=True,
            geometry="corrected",
            enhanced=True,
            ocr="recognized",
            confirmed=True,
            categorized=True,
            saved=True,
        )
        == ("Complete",) * 7
    )


def test_scan_progress_follows_real_session_state(tmp_path, monkeypatch):
    monkeypatch.setenv("RECEIPTIQ_DB_PATH", str(tmp_path / "scan.db"))
    app = AppTest.from_file(APP).run()
    app.sidebar.radio[0].set_value("Scan Receipt").run()
    widget(app.radio, "Image source").set_value("Sample receipts").run()
    widget(app.selectbox, "Sample receipt").select("Grocery").run()
    assert not app.exception and 'href="#scan-upload" data-status="Complete"' in html(
        app
    )
    assert 'href="#scan-ocr" data-status="Current"' in html(app)
    widget(app.button, "Process image").click().run()
    assert 'href="#scan-enhance" data-status="Complete"' in html(app)
    widget(app.button, "Clear image").click().run()
    assert 'href="#scan-upload" data-status="Current"' in html(app)
    assert 'href="#scan-enhance"' not in html(app)


def test_export_all_honors_filters_pagination_and_limits(tmp_path, monkeypatch):
    path = tmp_path / "history.db"
    monkeypatch.setenv("RECEIPTIQ_DB_PATH", str(path))
    repo = Repository(path)
    repo.save_batch(fixtures(30))
    page = repo.export_records(Filters(sort="date"), limit=25)
    records = repo.export_records(Filters(sort="date"), all_matches=True)
    assert len(page) == 25 and len(records) == 30 and records[:25] == page
    filtered = repo.export_records(Filters(currency="USD"), all_matches=True)
    assert len(filtered) == 10 and all(
        row.data.fields["currency"].value == "USD" for row in filtered
    )
    app = AppTest.from_file(APP).run()
    app.sidebar.radio[0].set_value("Expense History").run()
    widget(app.button, "Prepare all matching exports").click().run()
    assert not app.exception
    assert any("Prepared 30 receipts" in status.value for status in app.success)
    widget(app.text_input, "Search receipts").set_value("Crescent").run()
    assert not app.get("download_button")
    app.sidebar.radio[0].set_value("Settings").run()
    app.sidebar.radio[0].set_value("Expense History").run()
    assert widget(app.text_input, "Search receipts").value == "Crescent"
    widget(app.button, "Reset history filters").click().run()
    assert widget(app.text_input, "Search receipts").value == ""
    monkeypatch.setattr("receiptiq.storage.EXPORT_RECORD_LIMIT", 29)
    with pytest.raises(StorageError, match="Narrow"):
        repo.export_records(Filters(), all_matches=True)
    monkeypatch.setattr("receiptiq.storage.EXPORT_BYTES_LIMIT", 10)
    with pytest.raises(StorageError, match="size limit"):
        repo.export_records(Filters(), limit=1)
