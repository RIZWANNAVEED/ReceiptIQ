"""OCR session invalidation, explicit execution, download and failure UI."""

from pathlib import Path
from unittest.mock import Mock

import pytest
from streamlit.testing.v1 import AppTest

from receiptiq import ocr_view, recognition
from receiptiq.recognition import FIELDS

APP = Path(__file__).resolve().parents[1] / "app.py"


def element(items, label):
    return next(item for item in items if item.label == label)


@pytest.fixture
def backend(monkeypatch):
    monkeypatch.setattr(ocr_view, "installed_languages", lambda: ("eng",))
    monkeypatch.setattr(recognition, "resolve_tesseract", lambda: "unit-test.exe")
    monkeypatch.setattr(recognition, "installed_languages", lambda executable: ("eng",))
    row = [5, 1, 1, 1, 1, 1, 10, 10, 80, 20, 92, "Receipt"]
    invoke = Mock(return_value={key: [row[i]] for i, key in enumerate(FIELDS)})
    monkeypatch.setattr(recognition, "_invoke", invoke)
    return invoke


def sample(name="Grocery"):
    app = AppTest.from_file(APP, default_timeout=15).run()
    app.sidebar.radio[0].set_value("Scan Receipt").run()
    element(app.radio, "Image source").set_value("Sample receipts").run()
    element(app.selectbox, "Sample receipt").select(name).run()
    return app


def run_ocr(app):
    element(app.button, "Run OCR").click().run()
    assert not app.exception
    assert "receipt_ocr_result" in app.session_state


def test_recognition_download_comparison_and_no_rerun_work(backend):
    app = sample()
    run_ocr(app)
    assert backend.call_count == 1 and any(code.value == "Receipt" for code in app.code)
    downloads = app.get("download_button")
    assert downloads[0].proto.label == "Download recognized text"
    assert downloads[0].proto.url
    element(app.checkbox, "Show word confidence labels").check().run()
    assert backend.call_count == 1
    element(app.checkbox, "Compare OCR candidates").check().run()
    assert "receipt_ocr_result" not in app.session_state
    run_ocr(app)
    assert backend.call_count == 5
    element(app.button, "Reset OCR result").click().run()
    assert "receipt_ocr_result" not in app.session_state


@pytest.mark.parametrize(
    "kind,label,value",
    [
        ("selectbox", "OCR page segmentation", 11),
        ("selectbox", "OCR source", "Grayscale"),
        ("slider", "Low-confidence threshold", 80),
        ("number_input", "OCR timeout per candidate (seconds)", 12),
        ("number_input", "Maximum OCR candidates", 5),
        ("number_input", "Detection Canny lower", 50),
        ("checkbox", "Enable conservative deskew", True),
        ("selectbox", "Preprocessing preset", "Uneven lighting"),
        ("number_input", "Maximum dimension (px)", 1200),
        ("selectbox", "Sample receipt", "Restaurant"),
    ],
)
def test_setting_and_source_invalidation(backend, kind, label, value):
    app = sample()
    run_ocr(app)
    element(getattr(app, kind), label).set_value(value).run()
    assert not app.exception and "receipt_ocr_result" not in app.session_state
    assert backend.call_count == 1


def test_corrected_preprocessed_manual_clear_and_timeout(backend):
    app = sample("Perspective (detection sample)")
    element(app.button, "Detect receipt").click().run()
    assert "Corrected RGB" in element(app.selectbox, "OCR source").options
    element(app.button, "Process image").click().run()
    element(app.selectbox, "OCR source").select("Selected preprocessing").run()
    run_ocr(app)
    element(app.number_input, "Corner 1 x").set_value(280.0).run()
    assert "receipt_ocr_result" not in app.session_state
    run_ocr(app)
    element(app.button, "Clear image").click().run()
    assert "receipt_ocr_result" not in app.session_state
    element(app.selectbox, "Sample receipt").select("Grocery").run()
    backend.side_effect = RuntimeError("timeout")
    element(app.button, "Run OCR").click().run()
    assert not app.exception and any("timed out" in e.value for e in app.error)
    assert not app.get("download_button")


def test_language_change_and_missing_engine(backend, monkeypatch):
    from receiptiq.ocr import OCRSetupError

    monkeypatch.setattr(ocr_view, "installed_languages", lambda: ("eng", "fra"))
    app = sample()
    run_ocr(app)
    element(app.selectbox, "OCR language").select("fra").run()
    assert "receipt_ocr_result" not in app.session_state
    monkeypatch.setattr(
        ocr_view,
        "installed_languages",
        Mock(side_effect=OCRSetupError("Missing executable")),
    )
    app.run()
    assert not app.exception and any(e.value == "Missing executable" for e in app.error)
