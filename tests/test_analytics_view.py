"""Exercise Analytics controls, session isolation and current reports in Streamlit."""

from decimal import Decimal
from pathlib import Path

from streamlit.testing.v1 import AppTest

from receiptiq.analytics_view import PREPARED
from receiptiq.lab_view import RUN
from receiptiq.storage import Repository
from scripts.analytics_fixtures import controlled_receipts, corrected_grand

APP = Path(__file__).resolve().parents[1] / "app.py"


def widget(elements, label):
    return next(e for e in elements if e.label == label)


def html(app):
    return "\n".join(node.proto.body for node in app.get("html"))


def open_page(app, name):
    return app.sidebar.radio[0].set_value(name).run()


def test_analytics_empty_and_populated_controls_are_read_only(tmp_path, monkeypatch):
    path = tmp_path / "ledger.db"
    monkeypatch.setenv("RECEIPTIQ_DB_PATH", str(path))
    app = open_page(AppTest.from_file(APP).run(), "Analytics")
    assert "No matching receipts" in html(app) and not path.exists()
    repo = Repository(path)
    repo.save_batch(controlled_receipts())
    original = path.read_bytes()
    app.run()
    assert "PKR 605.000" in html(app) and not app.exception
    assert app.get("arrow_vega_lite_chart") or app.get("vega_lite_chart")
    widget(app.selectbox, "Analytics currency").select("USD").run()
    assert "USD 117.7250" in html(app)
    widget(app.selectbox, "Analytics currency").select("PKR").run()
    widget(app.selectbox, "Item category filter").select("groceries").run()
    assert "PKR 79.880" in html(app) and "PKR 125.000" in html(app)
    widget(app.selectbox, "Date preset").select("Custom date range").run()
    widget(app.text_input, "Start date").set_value("2026-10-01").run()
    widget(app.text_input, "End date").set_value("2026-10-31").run()
    assert "PKR 79.880" in html(app)
    open_page(app, "Dashboard")
    open_page(app, "Analytics")
    assert widget(app.text_input, "Start date").value == "2026-10-01"
    assert widget(app.selectbox, "Item category filter").value == "groceries"
    widget(app.text_input, "End date").set_value("2026-09-30").run()
    assert any("start date must be on or before" in node.value for node in app.error)
    widget(app.button, "Reset analytics filters").click().run()
    assert "PKR 605.000" in html(app) and not app.error
    assert path.read_bytes() == original


def test_report_disappears_when_saved_data_or_filters_change(tmp_path, monkeypatch):
    path = tmp_path / "ledger.db"
    monkeypatch.setenv("RECEIPTIQ_DB_PATH", str(path))
    repo = Repository(path)
    repo.save_batch(controlled_receipts())
    app = open_page(AppTest.from_file(APP).run(), "Analytics")
    widget(app.selectbox, "Analytics section").select("Reports").run()
    widget(app.button, "Prepare report").click().run()
    assert PREPARED in app.session_state
    assert any(e.proto.label == "Download report" for e in app.get("download_button"))
    record = repo.get(1)
    updated = corrected_grand(record.data, "151.125")
    repo.update(record, updated, record.categories, record.notes)
    app.run()
    assert "PKR 606.000" in html(app) and PREPARED not in app.session_state
    widget(app.button, "Prepare report").click().run()
    assert PREPARED in app.session_state
    widget(app.selectbox, "Analytics currency").select("USD").run()
    assert PREPARED not in app.session_state
    assert repo.get(1).data.fields["grand_total"].value == Decimal("151.125")


def test_lab_experiment_remains_after_analytics_navigation(tmp_path, monkeypatch):
    path = tmp_path / "never-created.db"
    monkeypatch.setenv("RECEIPTIQ_DB_PATH", str(path))
    app = open_page(AppTest.from_file(APP).run(), "Computer Vision Lab")
    widget(app.selectbox, "Lab sample").select("Receipt · Grocery").run()
    widget(app.selectbox, "Lab experiment").select("Resize").run()
    widget(app.slider, "Target long side (px)").set_value(280).run()
    widget(app.button, "Run experiment").click().run()
    before = app.session_state[RUN][1].after
    open_page(app, "Analytics")
    open_page(app, "Computer Vision Lab")
    assert not app.exception
    assert widget(app.selectbox, "Lab sample").value == "Receipt · Grocery"
    assert widget(app.slider, "Target long side (px)").value == 280
    assert app.session_state[RUN][1].after is before and not path.exists()
