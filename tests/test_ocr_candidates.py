"""Candidate limits, ranking and lazy image generation."""

from dataclasses import replace
from unittest.mock import Mock

import numpy as np
import pytest

from receiptiq import ocr_candidates as candidates
from receiptiq.ocr_candidates import (
    OCRCandidate,
    compare_candidates,
    generate_candidates,
    score_candidate,
)
from receiptiq.recognition import OCRConfig, OCRError, OCRResult, OCRWord


def recognized(count=30, confidence=80, repeated=False):
    words = tuple(
        OCRWord(
            "repeat" if repeated else str(i),
            confidence,
            10,
            10,
            30,
            12,
            1,
            1,
            1,
            1,
            i + 1,
        )
        for i in range(count)
    )
    return OCRResult(
        "Test",
        OCRConfig(),
        (500, 600),
        "RGB",
        bool(count),
        words=words,
        mean_confidence=confidence,
        median_confidence=confidence,
    )


def test_complete_receipt_beats_one_high_confidence_word():
    assert (
        score_candidate(recognized(30, 80)).score
        > score_candidate(recognized(1, 99)).score
    )
    assert score_candidate(recognized(0)).score == 0
    assert (
        score_candidate(recognized(30, repeated=True)).score
        < score_candidate(recognized(30)).score
    )
    assert score_candidate(recognized(10000)).completeness == 1
    assert score_candidate(recognized(10000)).coverage == 1


def test_generation_types_exact_sources_and_no_mutation():
    original = np.full((150, 200, 3), 250, np.uint8)
    corrected = np.full((100, 120, 3), 240, np.uint8)
    selected = np.full((100, 120), 255, np.uint8)
    results = list(
        generate_candidates(original, corrected=corrected, selected=selected)
    )
    assert len(results) == 7
    assert (
        results[0].image is original
        and results[1].image is corrected
        and results[2].image is selected
    )
    assert results[3].image.shape == (100, 120)
    assert all(set(np.unique(c.image)) <= {0, 255} for c in results[4:])
    assert all("edge" not in c.name.lower() for c in results)
    assert np.all(original == 250) and np.all(corrected == 240)
    with pytest.raises(OCRError):
        list(generate_candidates(original, names=("Canny edges",)))


def test_call_limit_ties_failures_and_no_eager_generation(monkeypatch):
    generated = []

    def source():
        for name in ("first", "second", "third"):
            generated.append(name)
            yield OCRCandidate(name, np.zeros((10, 10), np.uint8))

    mock = Mock(
        side_effect=lambda image, config, source, deadline: replace(
            recognized(), source=source
        )
    )
    monkeypatch.setattr(candidates, "recognize", mock)
    result = compare_candidates(source(), OCRConfig(max_candidates=2))
    assert generated == ["first", "second"] and mock.call_count == 2
    assert result.selected.name == "first" and result.selected_result.source == "first"
    assert result.generation_ms >= 0 and result.total_ms >= result.generation_ms
    mock.side_effect = lambda *args, **kwargs: OCRResult(
        "Failed", OCRConfig(), errors=["timeout"]
    )
    failed = compare_candidates(source(), OCRConfig(max_candidates=1))
    assert failed.selected is None and failed.warnings and failed.results[0][0].errors


def test_overall_budget_stops_before_expensive_call(monkeypatch):
    times = iter([0, 0.05, 0.2])
    monkeypatch.setattr(candidates, "perf_counter", lambda: next(times))
    mock = Mock()
    monkeypatch.setattr(candidates, "recognize", mock)
    result = compare_candidates(
        iter([OCRCandidate("one", np.zeros((10, 10), np.uint8))]),
        OCRConfig(overall_timeout=0.1),
    )
    mock.assert_not_called()
    assert result.warnings and not result.results
