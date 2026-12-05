"""Streamlit receipt lifecycle, local settings and explicit suggestion saves."""

from functools import partial
from pathlib import Path
from unittest.mock import Mock

from streamlit.testing.v1 import AppTest

from receiptiq import category_view, ocr_view, recognition
from receiptiq.category_rules import load_user_rules, save_user_rules
from receiptiq.recognition import FIELDS

APP = Path(__file__).resolve().parents[1] / "app.py"


def element(items, label):
    return next(item for item in items if item.label == label)


def local_store(monkeypatch, tmp_path):
    path = tmp_path / "rules.json"
    monkeypatch.setattr(
        category_view, "load_user_rules", partial(load_user_rules, path=path)
    )
    monkeypatch.setattr(
        category_view, "save_user_rules", partial(save_user_rules, path=path)
    )
    return path


def test_rule_settings_test_save_edit_disable_delete(tmp_path, monkeypatch):
    path = local_store(monkeypatch, tmp_path)
    app = AppTest.from_file(APP).run()
    app.sidebar.radio[0].set_value("Settings").run()
    element(app.text_input, "Rule pattern").set_value("Atlas X9")
    element(app.selectbox, "Target category").select("office_supplies")
    element(app.text_input, "Test description").set_value("Atlas X9")
    element(app.button, "Test rule").click().run()
    assert not app.exception and not path.exists()
    assert any("Office Supplies" in item.value for item in app.markdown)
    element(app.button, "Save rule").click().run()
    (rule,) = load_user_rules(path)
    assert rule.category == "office_supplies"
    element(app.selectbox, "Custom rule").select(rule.id).run()
    element(app.checkbox, "Rule enabled").uncheck()
    element(app.button, "Save rule").click().run()
    assert not load_user_rules(path)[0].enabled
    element(app.button, "Delete rule").click().run()
    assert load_user_rules(path) == ()


def test_overrides_suggestion_reapply_reset_and_receipt_clear(tmp_path, monkeypatch):
    path = local_store(monkeypatch, tmp_path)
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
    element(app.button, "Confirm reviewed receipt").click().run()
    assert not app.exception

    def result():
        return app.session_state[category_view.STATE]["cache"][1]

    assert result().items[0].category == "groceries"
    element(app.selectbox, "Category for item 1 (Milk)").select("inventory").run()
    assert result().items[0].manual and not path.exists()
    element(app.button, "Confirm reviewed receipt").click().run()
    assert result().items[0].category == "inventory" and result().items[0].manual
    element(app.button, "Save suggested rule").click().run()
    assert load_user_rules(path)[0].pattern == "Milk"
    element(app.button, "Reset manual category overrides").click().run()
    assert result().items[0].category == "groceries"
    element(app.button, "Reapply category rules").click().run()
    assert result().items[0].category == "inventory" and not result().items[0].manual
    element(app.selectbox, "Sample receipt").select("Restaurant").run()
    assert not app.exception and category_view.STATE not in app.session_state
