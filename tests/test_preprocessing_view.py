"""Exercise preprocessing controls and invalidation through the Scan Receipt app."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"


def _element(elements, label):
    return next(element for element in elements if element.label == label)


def _open_sample(name="Grocery"):
    app = AppTest.from_file(APP).run()
    app.sidebar.radio[0].set_value("Scan Receipt").run()
    _element(app.radio, "Image source").set_value("Sample receipts").run()
    _element(app.selectbox, "Sample receipt").select(name).run()
    assert not app.exception
    return app


def _process(app):
    return _element(app.button, "Process image").click().run()


def test_change_parameters_preview_canny_and_reset():
    app = _open_sample()
    _element(app.selectbox, "Preprocessing preset").select("Edge detection").run()
    _element(app.number_input, "Canny lower threshold").set_value(65).run()
    _process(app)
    assert not app.exception
    stages = _element(app.selectbox, "Intermediate stage")
    assert "Grayscale" in stages.options
    assert "Canny edges" in stages.options
    stages.select("Canny edges").run()
    assert _element(app.selectbox, "Intermediate stage").value == "Canny edges"
    settings = app.table[-1].value.set_index("Stage")
    assert "lower threshold = 65" in settings.loc["Canny edges", "Settings"]

    _element(app.button, "Reset preprocessing settings").click().run()
    assert not app.exception
    assert _element(app.number_input, "Canny lower threshold").value == 50
    assert all(element.label != "Intermediate stage" for element in app.selectbox)


def test_replacing_and_clearing_image_discards_processed_result():
    app = _open_sample()
    _process(app)
    assert "Thresholded" in _element(app.selectbox, "Intermediate stage").options

    _element(app.selectbox, "Sample receipt").select("Restaurant").run()
    assert all(element.label != "Intermediate stage" for element in app.selectbox)
    _process(app)
    assert _element(app.selectbox, "Intermediate stage").value == "Thresholded"

    _element(app.button, "Clear image").click().run()
    assert not app.exception
    assert _element(app.selectbox, "Sample receipt").value is None
    assert all(element.label != "Intermediate stage" for element in app.selectbox)
    assert "receipt_preprocessing_result" not in app.session_state
