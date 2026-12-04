"""Verify Streamlit navigation, sample selection, previews, and reset."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def test_scan_sample_and_clear():
    app = AppTest.from_file(APP_PATH).run()
    app.sidebar.radio[0].set_value("Scan Receipt").run()
    assert not app.exception
    assert app.header[0].value == "Scan Receipt"

    app.radio[0].set_value("Sample receipts").run()
    app.selectbox[0].select("Transportation").run()

    assert not app.exception
    assert app.success[0].value == "Image validated"
    assert "Corrected from EXIF" in app.table[0].value["Value"].tolist()
    assert len(app.code[0].value) == 64

    app.button[0].click().run()

    assert not app.exception
    assert app.selectbox[0].value is None
    assert not app.success
    assert not app.table


def test_camera_source_renders():
    app = AppTest.from_file(APP_PATH).run()
    app.sidebar.radio[0].set_value("Scan Receipt").run()
    app.radio[0].set_value("Camera").run()
    assert not app.exception
    assert len(app.get("camera_input")) == 1
