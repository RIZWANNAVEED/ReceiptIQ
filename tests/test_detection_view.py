"""Exercise boundary correction and dependent preprocessing using Streamlit."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"


def element(items, label):
    return next(item for item in items if item.label == label)


def sample(name):
    app = AppTest.from_file(APP, default_timeout=10).run()
    app.sidebar.radio[0].set_value("Scan Receipt").run()
    element(app.radio, "Image source").set_value("Sample receipts").run()
    element(app.selectbox, "Sample receipt").select(name + " (detection sample)").run()
    return app


def test_automatic_manual_correction_and_preprocessing():
    app = sample("Perspective")
    element(app.button, "Detect receipt").click().run()
    assert not app.exception
    assert any(s.value == "Automatic boundary detected" for s in app.success)
    element(app.selectbox, "Detection visualization").select("Contours").run()
    element(app.button, "Apply manual corners").click().run()
    assert any(s.value == "Manual perspective correction applied" for s in app.success)
    element(app.button, "Process image").click().run()
    assert any(s.value == "Preprocessing complete" for s in app.success)
    element(app.number_input, "Corner 1 x").set_value(280.0).run()
    assert all(s.value != "Preprocessing complete" for s in app.success)
    element(app.button, "Reset to automatic corners").click().run()
    element(app.checkbox, "Enable conservative deskew").check().run()
    assert all(item.label != "Detection visualization" for item in app.selectbox)
    element(app.button, "Detect receipt").click().run()
    assert not app.exception
    element(app.checkbox, "Bypass boundary correction").check().run()
    element(app.button, "Reset boundary correction").click().run()
    assert all(item.label != "Detection visualization" for item in app.selectbox)


def test_fallback_manual_error_and_image_replacement():
    app = sample("No Receipt")
    element(app.button, "Detect receipt").click().run()
    assert any("unsuccessful" in w.value for w in app.warning)
    for label in ("Corner 2 x", "Corner 2 y"):
        element(app.number_input, label).set_value(0.0).run()
    element(app.button, "Apply manual corners").click().run()
    assert not app.exception and any("distinct" in e.value for e in app.error)
    element(app.selectbox, "Sample receipt").select("Straight (detection sample)").run()
    assert "receipt_geometry" not in app.session_state
    element(app.button, "Detect receipt").click().run()
    element(app.button, "Clear image").click().run()
    assert "receipt_geometry" not in app.session_state
