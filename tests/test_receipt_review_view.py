"""Exercise the active OCR-to-review session lifecycle."""

from pathlib import Path
from unittest.mock import Mock

from streamlit.testing.v1 import AppTest

from receiptiq import ocr_view, recognition
from receiptiq.receipt_review_view import STATE
from receiptiq.recognition import FIELDS


def element(items, label):
    return next(item for item in items if item.label == label)


def test_review_confirmation_edit_reset_and_replacement(monkeypatch):
    rows = [
        [5, 1, 1, 1, 1, 1, 10, 10, 80, 20, 92, "Test Grocer"],
        [5, 1, 1, 1, 2, 1, 10, 70, 50, 20, 92, "TOTAL"],
        [5, 1, 1, 1, 2, 2, 100, 70, 50, 20, 92, "250.00"],
    ]
    backend = Mock(
        return_value={key: [row[i] for row in rows] for i, key in enumerate(FIELDS)}
    )
    monkeypatch.setattr(ocr_view, "installed_languages", lambda: ("eng",))
    monkeypatch.setattr(recognition, "resolve_tesseract", lambda: "test.exe")
    monkeypatch.setattr(recognition, "installed_languages", lambda exe: ("eng",))
    monkeypatch.setattr(recognition, "_invoke", backend)
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py").run()
    app.sidebar.radio[0].set_value("Scan Receipt").run()
    element(app.radio, "Image source").set_value("Sample receipts").run()
    element(app.selectbox, "Sample receipt").select("Grocery").run()
    element(app.button, "Run OCR").click().run()
    assert not app.exception
    element(app.text_input, "Grand total").set_value("249.00")
    element(app.button, "Confirm reviewed receipt").click().run()
    assert not app.exception and app.session_state[STATE][1].confirmed
    assert app.session_state[STATE][1].fields["grand_total"].status == "manual"
    assert any(
        widget.proto.label == "Download reviewed receipt JSON"
        for widget in app.get("download_button")
    )
    element(app.button, "Reset extracted receipt").click().run()
    assert app.session_state[STATE][1] is None
    assert element(app.text_input, "Grand total").value == "250.00"
    element(app.button, "Run OCR").click().run()
    assert backend.call_count == 2 and app.session_state[STATE][1] is None
    element(app.selectbox, "Sample receipt").select("Restaurant").run()
    assert not app.exception and STATE not in app.session_state
