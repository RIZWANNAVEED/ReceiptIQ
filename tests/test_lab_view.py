"""Exercise lab state and the existing Scan Receipt workflow through Streamlit."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from receiptiq.lab_view import INPUT, RUN
from receiptiq.scan_session import ACTIVE, HANDOFF

APP = Path(__file__).resolve().parents[1] / "app.py"


def el(elements, label):
    return next(e for e in elements if e.label == label)


def navigate(app, page):
    return app.sidebar.radio[0].set_value(page).run()


def lab(app, sample="Receipt · Grocery"):
    navigate(app, "Computer Vision Lab")
    return el(app.selectbox, "Lab sample").select(sample).run()


def test_lab_acquires_and_invalidates_without_sqlite(tmp_path, monkeypatch):
    path = tmp_path / "empty.db"
    monkeypatch.setenv("RECEIPTIQ_DB_PATH", str(path))
    app = lab(AppTest.from_file(APP).run())
    assert app.session_state[INPUT].synthetic
    el(app.selectbox, "Image channel").select("Red").run()
    el(app.number_input, "Pixel X").set_value(2).run()
    el(app.button, "Run grayscale experiment").click().run()
    assert RUN in app.session_state and not app.exception
    assert any(
        e.proto.label == "Download histogram CSV" for e in app.get("download_button")
    )
    el(app.selectbox, "Lab experiment").select("Resize").run()
    assert RUN not in app.session_state
    el(app.button, "Run experiment").click().run()
    assert RUN in app.session_state
    el(app.slider, "Target long side (px)").set_value(310).run()
    assert RUN not in app.session_state
    el(app.button, "Run experiment").click().run()
    assert max(app.session_state[RUN][1].after.shape) == 310
    el(app.button, "Reset experiment").click().run()
    assert el(app.slider, "Target long side (px)").value == 400
    assert RUN not in app.session_state
    el(app.button, "Clear lab image").click().run()
    assert INPUT not in app.session_state and RUN not in app.session_state
    assert not app.exception and not path.exists()


def test_guided_viva_loads_correct_mode_and_deskew_sample():
    app = navigate(AppTest.from_file(APP).run(), "Computer Vision Lab")
    el(app.selectbox, "Viva demonstration").select("Geometric Correction").run()
    el(app.button, "Load viva demonstration").click().run()
    assert el(app.selectbox, "Geometry experiment").value == "Deskew"
    assert "Synthetic skew lines" in app.session_state[INPUT].label
    el(app.button, "Run experiment").click().run()
    assert app.session_state[RUN][1].details["Applied correction (degrees)"] != 0
    el(app.selectbox, "Viva demonstration").select("Perspective correction").run()
    el(app.button, "Load viva demonstration").click().run()
    assert el(app.selectbox, "Geometry experiment").value == "Perspective"
    assert app.session_state[INPUT].label == "Geometry · Perspective"
    assert not app.exception


def test_explicit_handoff_keeps_scan_session_and_original(tmp_path, monkeypatch):
    path = tmp_path / "unused.sqlite"
    monkeypatch.setenv("RECEIPTIQ_DB_PATH", str(path))
    app = navigate(AppTest.from_file(APP).run(), "Scan Receipt")
    el(app.radio, "Image source").set_value("Sample receipts").run()
    el(app.selectbox, "Sample receipt").select("Grocery").run()
    el(app.selectbox, "Preprocessing preset").select("Edge detection").run()
    el(app.button, "Process image").click().run()
    el(app.selectbox, "OCR source").select("Selected preprocessing").run()
    el(app.button, "Run OCR").click().run()
    assert any(e.value == "OCR complete" for e in app.success)
    original = app.session_state[ACTIVE]
    assert HANDOFF not in app.session_state
    el(app.button, "Make image available in Computer Vision Lab").click().run()
    assert app.session_state[HANDOFF] is original
    navigate(app, "Computer Vision Lab")
    el(app.radio, "Lab image source").set_value("Scan Receipt handoff").run()
    el(app.button, "Load Scan Receipt image").click().run()
    assert app.session_state[INPUT].receipt.original_bytes == original.original_bytes
    el(app.button, "Run grayscale experiment").click().run()
    el(app.button, "Clear lab image").click().run()
    navigate(app, "Scan Receipt")
    assert el(app.selectbox, "Sample receipt").value == "Grocery"
    assert el(app.selectbox, "Preprocessing preset").value == "Edge detection"
    assert "Canny edges" in el(app.selectbox, "Intermediate stage").options
    assert el(app.selectbox, "OCR source").value == "Selected preprocessing"
    el(app.button, "Confirm reviewed receipt").click().run()
    assert any(e.value == "Expense categories" for e in app.subheader)
    assert app.session_state[ACTIVE].metadata.sha256 == original.metadata.sha256
    assert not app.exception and not path.exists()


def test_pipeline_ocr_runs_only_on_request(monkeypatch):
    from receiptiq import lab_ocr

    actual = lab_ocr.recognize
    calls = []

    def record(*args, **kwargs):
        calls.append(args[1].psm)
        return actual(*args, **kwargs)

    monkeypatch.setattr(lab_ocr, "recognize", record)
    app = lab(
        AppTest.from_file(APP, default_timeout=12).run(), "Geometry · Perspective"
    )
    el(app.selectbox, "Lab experiment").select("Complete Pipeline").run()
    el(app.button, "Run image pipeline").click().run()
    assert calls == []
    opt = el(app.selectbox, "Pipeline image stage")
    opt.select(
        next(label for label in opt.options if label.endswith("Canny edges"))
    ).run()
    assert calls == []
    el(app.button, "Run pipeline OCR").click().run()
    assert calls == [4] and not app.exception
    el(app.checkbox, "Show confidence on boxes").check().run()
    assert calls == [4]
    el(app.selectbox, "Pipeline OCR page segmentation").select(6).run()
    assert "lab_secondary" not in app.session_state and calls == [4]
