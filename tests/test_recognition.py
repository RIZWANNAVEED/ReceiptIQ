"""Structured-output unit tests plus genuine local Tesseract integration."""

from pathlib import Path
from unittest.mock import Mock

import cv2
import numpy as np
import pytesseract
import pytest

from receiptiq import ocr
from receiptiq import recognition as engine
from receiptiq.recognition import (
    FIELDS,
    OCRConfig,
    OCRError,
    draw_word_boxes,
    parse_data,
    recognize,
)


def table(rows=None):
    rows = (
        rows
        if rows is not None
        else [
            [1, 1, 0, 0, 0, 0, 0, 0, 200, 100, -1, ""],
            [5, 1, 1, 1, 1, 2, 70, 10, 50, 20, "95.5", "1250"],
            [5, 1, 1, 1, 1, 1, 10, 10, 50, 20, "80", "TOTAL"],
            [5, 1, 2, 1, 1, 1, 10, 50, 40, 20, "40", "PKR"],
        ]
    )
    return {key: [row[i] for row in rows] for i, key in enumerate(FIELDS)}


@pytest.fixture
def backend(monkeypatch):
    monkeypatch.setattr(engine, "resolve_tesseract", lambda: "fake.exe")
    monkeypatch.setattr(engine, "installed_languages", lambda exe: ("eng",))
    invoke = Mock(return_value=table())
    monkeypatch.setattr(engine, "_invoke", invoke)
    return invoke


@pytest.mark.parametrize(
    "change",
    [
        {"psm": 0},
        {"psm": True},
        {"oem": 0},
        {"oem": 3},
        {"language": "eng --psm 0"},
        {"language": "osd"},
        {"language": "eng+fra"},
        {"timeout": 0},
        {"timeout": float("nan")},
        {"timeout": 61},
        {"overall_timeout": 121},
        {"low_confidence": -1},
        {"max_candidates": 7},
        {"max_candidates": True},
        {"max_pixels": 25_000_001},
    ],
)
def test_configuration_rejects_invalid_parameters(change):
    with pytest.raises(OCRError):
        OCRConfig(**change)


@pytest.mark.parametrize("psm", [3, 4, 6, 11])
def test_supported_segmentation(psm):
    assert OCRConfig(psm=psm).psm == psm


@pytest.mark.parametrize(
    "image",
    [
        np.zeros((10, 10), np.float32),
        np.zeros((10, 10, 4), np.uint8),
        np.zeros((0, 0), np.uint8),
        np.zeros((1, 20), np.uint8),
        "image.png",
    ],
)
def test_invalid_images_never_invoke_tesseract(backend, image):
    result = recognize(image)
    assert not result.success and result.errors
    backend.assert_not_called()


@pytest.mark.parametrize("channels", [1, 3])
def test_genuine_structured_values_and_input_preservation(backend, channels):
    shape = (100, 200) if channels == 1 else (100, 200, 3)
    image = np.full(shape, 255, np.uint8)
    before = image.copy()
    result = recognize(image)
    assert result.success and result.text == "TOTAL 1250\nPKR"
    assert result.word_count == 3 and result.low_confidence_count == 1
    assert result.mean_confidence == pytest.approx((80 + 95.5 + 40) / 3)
    assert result.median_confidence == 80
    assert result.lines[0].box == (10, 10, 110, 20)
    assert result.image_size == (200, 100)
    assert set(result.timings_ms) == {
        "image_preparation",
        "setup",
        "tesseract",
        "parsing",
        "total",
    }
    assert all(time >= 0 for time in result.timings_ms.values())
    assert np.array_equal(image, before)
    overlay = draw_word_boxes(image, result, labels=True)
    assert tuple(overlay[50, 10]) == (190, 50, 40)
    assert tuple(overlay[10, 10]) == (0, 130, 85)
    assert np.array_equal(image, before) and overlay.shape == (100, 200, 3)
    backend.assert_called_once()


@pytest.mark.parametrize("confidence", [-1, None, "bad", "nan", "inf", 101])
def test_unknown_confidence_is_not_invented(backend, confidence):
    data = table()
    data["conf"][1:] = [confidence] * 3
    backend.return_value = data
    result = recognize(np.zeros((100, 200), np.uint8))
    assert result.success and result.word_count == 3
    assert result.mean_confidence is None and result.median_confidence is None
    assert result.low_confidence_count == 0 and result.warnings


def test_empty_output_and_box_dimension_mismatch(backend):
    backend.return_value = table([])
    image = np.full((100, 200), 255, np.uint8)
    result = recognize(image)
    assert not result.success and not result.errors and result.warnings
    assert result.mean_confidence is None and result.word_count == 0
    assert np.array_equal(draw_word_boxes(image, result)[:, :, 0], image)
    with pytest.raises(OCRError, match="dimensions"):
        draw_word_boxes(image[:50], result)


@pytest.mark.parametrize(
    "mutation", ["missing", "unequal", "invalid_box", "invalid_id"]
)
def test_malformed_output_is_safe(backend, mutation):
    data = table()
    if mutation == "missing":
        data.pop("level")
    elif mutation == "unequal":
        data["text"].pop()
    elif mutation == "invalid_box":
        data["left"][1] = -1
    else:
        data["word_num"][1] = 0
    backend.return_value = data
    result = recognize(np.zeros((100, 200), np.uint8))
    if mutation in ("missing", "unequal"):
        assert not result.success and result.errors
    else:
        assert result.word_count == 2 and result.warnings


def test_multi_paragraph_reading_order_and_empty_word():
    rows = [
        [5, 1, 1, 2, 1, 1, 0, 60, 10, 10, 70, "third"],
        [5, 1, 1, 1, 2, 1, 0, 40, 10, 10, 70, "second"],
        [5, 1, 1, 1, 1, 1, 0, 20, 10, 10, 70, "first"],
        [5, 1, 1, 1, 1, 2, 20, 20, 10, 10, 70, "  "],
    ]
    words, lines, warnings = parse_data(table(rows), (200, 100))
    assert [w.text for w in words] == ["first", "second", "third"]
    assert [line.text for line in lines] == [
        "first",
        "second",
        "third",
    ] and not warnings


@pytest.mark.parametrize(
    "failure,fragment",
    [
        (RuntimeError("timeout"), "timed out"),
        (pytesseract.TesseractNotFoundError(), "unavailable"),
        (
            pytesseract.TesseractError(1, "internal path private detail"),
            "could not recognize",
        ),
        (OSError("private detail"), "temporary output"),
    ],
)
def test_engine_failures_are_reported_without_raw_details(backend, failure, fragment):
    backend.side_effect = failure
    result = recognize(np.zeros((100, 200), np.uint8))
    assert not result.success and fragment in result.errors[0]
    assert "private detail" not in result.errors[0]


def test_language_missing_setup_and_pixel_limit(backend, monkeypatch):
    image = np.zeros((100, 200), np.uint8)
    assert "not installed" in recognize(image, OCRConfig(language="fra")).errors[0]
    assert "limits" in recognize(image, OCRConfig(max_pixels=100)).errors[0]
    monkeypatch.setattr(
        engine,
        "resolve_tesseract",
        Mock(side_effect=ocr.OCRSetupError("Missing executable")),
    )
    assert recognize(image).errors == ["Missing executable"]
    backend.assert_not_called()


def test_installed_languages_excludes_osd_and_uses_bounded_subprocess(
    tmp_path, monkeypatch
):
    executable = tmp_path / "tesseract.exe"
    executable.touch()
    run = Mock(return_value=Mock(stdout="List of languages (3):\neng\nosd\nfra\n"))
    monkeypatch.setattr(ocr.subprocess, "run", run)
    ocr._languages.cache_clear()
    assert ocr.installed_languages(str(executable)) == ("eng", "fra")
    assert run.call_args.kwargs["timeout"] == 5
    assert "shell" not in run.call_args.kwargs
    ocr._languages.cache_clear()


def test_temporary_outputs_cleanup_and_executable_restoration(tmp_path, monkeypatch):
    monkeypatch.setattr(engine, "TEMP_ROOT", tmp_path / "private")
    previous = pytesseract.pytesseract.tesseract_cmd

    def fail(input_filename, output_filename_base, extension, **kwargs):
        assert Path(input_filename).is_file()
        Path(output_filename_base + ".tsv").write_text("temporary private output")
        raise RuntimeError("timeout")

    monkeypatch.setattr(pytesseract.pytesseract, "run_tesseract", fail)
    with pytest.raises(RuntimeError):
        engine._invoke(
            engine.Image.fromarray(np.zeros((20, 20), np.uint8)),
            "fake.exe",
            OCRConfig(),
            1,
        )
    assert not list(engine.TEMP_ROOT.iterdir())
    assert pytesseract.pytesseract.tesseract_cmd == previous
    assert not engine.OCR_LOCK.locked()


def test_real_tesseract_rgb_grayscale_and_binary():
    try:
        ocr.resolve_tesseract()
    except ocr.OCRSetupError:
        pytest.skip("Local Tesseract is required for the real integration check.")
    image = np.full((150, 640, 3), 255, np.uint8)
    cv2.putText(
        image,
        "TOTAL 1250 PKR",
        (24, 95),
        cv2.FONT_HERSHEY_SIMPLEX,
        2,
        (0, 0, 0),
        3,
        cv2.LINE_AA,
    )
    before = image.copy()
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    for source in (image, gray, cv2.threshold(gray, 128, 255, cv2.THRESH_BINARY)[1]):
        result = recognize(source)
        assert result.success and result.text == "TOTAL 1250 PKR", result.errors
        assert result.word_count == 3 and result.mean_confidence > 70
        assert all(
            w.left + w.width <= 640 and w.top + w.height <= 150 for w in result.words
        )
    assert np.array_equal(image, before)


def test_zero_confidence_is_valid_and_low(backend):
    data = table()
    data["conf"][1:] = [0] * 3
    backend.return_value = data
    result = recognize(np.zeros((100, 200), np.uint8))
    assert result.mean_confidence == 0 and result.low_confidence_count == 3
    assert result.warnings


def test_expired_overall_deadline_never_starts_engine(backend):
    result = recognize(np.zeros((100, 200), np.uint8), deadline=0)
    assert not result.success and "timed out" in result.errors[0]
    backend.assert_not_called()


def test_language_inspection_failure_is_bounded(tmp_path, monkeypatch):
    executable = tmp_path / "tesseract.exe"
    executable.touch()
    monkeypatch.setattr(
        ocr.subprocess,
        "run",
        Mock(side_effect=ocr.subprocess.TimeoutExpired("tesseract", 5)),
    )
    ocr._languages.cache_clear()
    with pytest.raises(ocr.OCRSetupError, match="five seconds"):
        ocr.installed_languages(str(executable))
    ocr._languages.cache_clear()


def test_command_arguments_and_tsv_cleanup(tmp_path, monkeypatch):
    monkeypatch.setattr(engine, "TEMP_ROOT", tmp_path / "ocr")

    def run(input_filename, output_filename_base, extension, **kwargs):
        assert extension == "tsv" and kwargs["lang"] == "eng"
        assert kwargs["config"] == "--psm 4 --oem 1 -c tessedit_create_tsv=1"
        assert 0 < kwargs["timeout"] <= 1
        data = table()
        rows = ["\t".join(FIELDS)] + [
            "\t".join(str(data[key][i]) for key in FIELDS)
            for i in range(len(data["text"]))
        ]
        Path(output_filename_base + ".tsv").write_text(
            "\n".join(rows), encoding="utf-8"
        )

    monkeypatch.setattr(pytesseract.pytesseract, "run_tesseract", run)
    result = engine._invoke(
        engine.Image.fromarray(np.zeros((100, 200), np.uint8)),
        "fake.exe",
        OCRConfig(),
        1,
    )
    assert parse_data(result, (200, 100))[0][0].text == "TOTAL"
    assert not list(engine.TEMP_ROOT.iterdir())
