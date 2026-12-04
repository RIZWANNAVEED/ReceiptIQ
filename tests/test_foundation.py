"""Checks for the app entry point and Tesseract resolution."""

from pathlib import Path
from unittest.mock import Mock

import pytest
from streamlit.testing.v1 import AppTest

from receiptiq import ocr


def test_override_has_priority(tmp_path, monkeypatch):
    executable = tmp_path / "configured tesseract.exe"
    executable.touch()
    monkeypatch.setenv("TESSERACT_CMD", str(executable))
    monkeypatch.setattr(
        ocr, "which", Mock(side_effect=AssertionError("Unexpected PATH lookup"))
    )

    assert ocr.resolve_tesseract() == str(executable)


def test_invalid_override_is_reported(tmp_path, monkeypatch):
    monkeypatch.setenv("TESSERACT_CMD", str(tmp_path / "missing.exe"))

    with pytest.raises(
        ocr.OCRSetupError, match="TESSERACT_CMD points to a missing file"
    ):
        ocr.resolve_tesseract()


def test_project_tesseract_has_priority_over_path(tmp_path, monkeypatch):
    executable = tmp_path / "tesseract.exe"
    executable.touch()
    monkeypatch.delenv("TESSERACT_CMD", raising=False)
    monkeypatch.setattr(ocr, "PROJECT_TESSERACT", executable)
    monkeypatch.setattr(
        ocr, "which", Mock(side_effect=AssertionError("Unexpected PATH lookup"))
    )

    assert ocr.resolve_tesseract() == str(executable)


def test_resolves_tesseract_from_path(tmp_path, monkeypatch):
    monkeypatch.delenv("TESSERACT_CMD", raising=False)
    monkeypatch.setattr(ocr, "PROJECT_TESSERACT", tmp_path / "missing.exe")
    monkeypatch.setattr(ocr, "which", Mock(return_value="tesseract.exe"))

    assert ocr.resolve_tesseract() == "tesseract.exe"


def test_missing_english_language_is_reported(monkeypatch):
    monkeypatch.setattr(ocr, "resolve_tesseract", lambda: "tesseract.exe")
    monkeypatch.setattr(ocr.pytesseract, "get_tesseract_version", lambda: "5.5.3")
    monkeypatch.setattr(ocr.pytesseract, "get_languages", lambda: ["osd"])
    monkeypatch.setattr(ocr.pytesseract.pytesseract, "tesseract_cmd", "tesseract")

    with pytest.raises(ocr.OCRSetupError, match="missing English language data"):
        ocr.check_tesseract()


def test_streamlit_shows_ocr_status(monkeypatch):
    monkeypatch.setattr(ocr, "check_tesseract", lambda: ("tesseract.exe", "5.5.3"))

    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py").run()
    assert not app.exception
    assert app.title[0].value == "ReceiptIQ"

    app.button[0].click().run()
    assert not app.exception
    assert (
        app.success[0].value == "Tesseract 5.5.3 is ready with English language data."
    )
