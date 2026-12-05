"""Drive confirmed save, duplicates, history edits and deletes in isolated Streamlit sessions."""

from pathlib import Path
from unittest.mock import Mock

from streamlit.testing.v1 import AppTest

from receiptiq import ocr_view, recognition
from receiptiq.recognition import FIELDS
from receiptiq.storage import Repository
from receiptiq.storage_view import SAVE_STATE

APP = Path(__file__).resolve().parents[1] / "app.py"


def element(items, label):
    return next(item for item in items if item.label == label)


def test_confirmed_save_repeat_duplicate_and_source_invalidation(tmp_path, monkeypatch):
    path = tmp_path / "app.db"
    monkeypatch.setenv("RECEIPTIQ_DB_PATH", str(path))
    rows = [
        [5, 1, 1, 1, 1, 1, 10, 10, 80, 20, 92, "Test Grocer"],
        [5, 1, 1, 1, 2, 1, 10, 50, 80, 20, 92, "Milk"],
        [5, 1, 1, 1, 2, 2, 300, 50, 60, 20, 92, "250.00"],
        [5, 1, 1, 1, 3, 1, 10, 90, 80, 20, 92, "TOTAL"],
        [5, 1, 1, 1, 3, 2, 300, 90, 60, 20, 92, "250.00"],
    ]
    monkeypatch.setattr(ocr_view, "installed_languages", lambda: ("eng",))
    monkeypatch.setattr(recognition, "resolve_tesseract", lambda: "test.exe")
    monkeypatch.setattr(recognition, "installed_languages", lambda exe: ("eng",))
    monkeypatch.setattr(
        recognition,
        "_invoke",
        Mock(
            return_value={key: [row[i] for row in rows] for i, key in enumerate(FIELDS)}
        ),
    )
    app = AppTest.from_file(APP).run()
    app.sidebar.radio[0].set_value("Scan Receipt").run()
    element(app.radio, "Image source").set_value("Sample receipts").run()
    element(app.selectbox, "Sample receipt").select("Grocery").run()
    element(app.button, "Run OCR").click().run()
    assert all(button.label != "Save confirmed receipt" for button in app.button)
    element(app.button, "Confirm reviewed receipt").click().run()
    assert not path.exists()
    element(app.button, "Save confirmed receipt").click().run()
    assert not app.exception and SAVE_STATE in app.session_state
    app.run()
    assert Repository(path).list()[1] == 1
    element(app.button, "Run OCR").click().run()
    element(app.button, "Confirm reviewed receipt").click().run()
    element(app.button, "Save confirmed receipt").click().run()
    assert any("Duplicate receipt" in warning.value for warning in app.warning)
    element(app.button, "Cancel duplicate save").click().run()
    assert Repository(path).list()[1] == 1
    element(app.button, "Save confirmed receipt").click().run()
    element(app.button, "Save intentional duplicate").click().run()
    assert Repository(path).list()[1] == 2
    element(app.selectbox, "Sample receipt").select("Restaurant").run()
    assert not app.exception and SAVE_STATE not in app.session_state


def test_history_edit_export_and_confirmed_delete(tmp_path, monkeypatch):
    from scripts.benchmark_storage import fixtures

    path = tmp_path / "history.db"
    monkeypatch.setenv("RECEIPTIQ_DB_PATH", str(path))
    repo = Repository(path)
    [receipt_id] = repo.save_batch(fixtures(1))
    app = AppTest.from_file(APP).run()
    app.sidebar.radio[0].set_value("Expense History").run()
    element(app.text_input, "Search receipts").set_value("Crescent").run()
    element(app.selectbox, "Open saved receipt").select(receipt_id).run()
    assert not app.exception
    element(app.text_input, "Merchant").set_value("Crescent Paper Updated")
    element(app.button, "Save receipt changes").click().run()
    assert (
        not app.exception
        and repo.get(receipt_id).data.fields["merchant"].value
        == "Crescent Paper Updated"
    )
    stored = repo.get(receipt_id)
    app.session_state[f"history_{receipt_id}_{stored.revision}_items"] = {
        "edited_rows": {0: {"unit_price": "49.50", "category": "Healthcare"}},
        "added_rows": [],
        "deleted_rows": [],
    }
    element(app.button, "Save receipt changes").click().run()
    stored = repo.get(receipt_id)
    assert str(stored.data.items[0].unit_price.value) == "49.50"
    assert stored.categories[0].category == "healthcare" and stored.categories[0].manual
    element(app.button, "Prepare page exports").click().run()
    assert len(app.get("download_button")) == 4
    assert element(app.button, "Delete receipt").proto.disabled
    next(
        widget for widget in app.checkbox if widget.label.startswith("Confirm deletion")
    ).check().run()
    element(app.button, "Delete receipt").click().run()
    assert not app.exception and repo.list()[1] == 0
