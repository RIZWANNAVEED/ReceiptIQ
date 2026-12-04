"""Known edit operations and references derived from exact rendered strings."""

import json
from pathlib import Path

import pytest

from receiptiq.ocr_evaluation import (
    TextNormalization,
    edit_distance,
    error_rates,
    normalize_text,
)
from scripts.generate_samples import (
    RECEIPTS,
    generate_ground_truth,
    generate_samples,
    reference_text,
    rendered_lines,
)


@pytest.mark.parametrize(
    "reference,hypothesis,distance",
    [
        ("", "", 0),
        ("abc", "abc", 0),
        ("abc", "ab", 1),
        ("abc", "abxc", 1),
        ("abc", "axc", 1),
        ("kitten", "sitting", 3),
        ("", "abc", 3),
        ("abc", "", 3),
        (["TOTAL", "100"], ["TOTAL", "200", "PKR"], 2),
    ],
)
def test_edit_operations(reference, hypothesis, distance):
    assert edit_distance(reference, hypothesis) == distance


def test_rates_and_empty_reference():
    rates = error_rates("AB 10", "AC 10 PKR")
    assert rates.character_edits == 5 and rates.cer == 1
    assert rates.word_edits == 2 and rates.wer == 1
    assert error_rates("a", "a b c").wer == 2
    assert error_rates("a", "a b c").cer == 4
    assert error_rates("", "x").cer is None
    assert error_rates("", "x").wer is None
    assert error_rates("", "").cer == 0
    assert error_rates("abc", "").cer == 1


def test_normalization_preserves_meaningful_characters():
    assert normalize_text(" PKR\n 1,250.00 ") == "PKR 1,250.00"
    assert error_rates("A\nB", "A B").cer == 0
    assert error_rates("A\nB", "A B", None).cer == pytest.approx(1 / 3)
    assert error_rates("PKR 100", "pkr 100").cer > 0
    assert error_rates("PKR 100", "pkr 100", TextNormalization(casefold=True)).cer == 0
    assert error_rates("PKR 100", "PKR 200").cer > 0
    assert normalize_text("e\u0301") == "é"


def test_ground_truth_reproducibility_and_existing_images_unchanged(tmp_path):
    paths = generate_samples(tmp_path)
    root = Path(__file__).resolve().parents[1]
    for path in paths:
        assert path.read_bytes() == (root / "samples/receipts" / path.name).read_bytes()
    target = generate_ground_truth(tmp_path)
    expected = target.read_bytes()
    generate_ground_truth(tmp_path)
    assert target.read_bytes() == expected
    manifest = json.loads(expected)
    for index, receipt in enumerate(RECEIPTS, 1):
        text = reference_text(receipt, index)
        assert manifest["receipts"][receipt.filename] == text
        assert text == "\n".join(
            " ".join(row) for row in rendered_lines(receipt, index)
        )
    assert "partial.png" in manifest["excluded_scenes"]
