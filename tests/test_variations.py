"""Verify deterministic generation, source retention, and fixture geometry."""

import numpy as np

from receiptiq.acquisition import acquire_file
from scripts.generate_variations import SAMPLE_DIR, VARIATION_NAMES, generate_variations


def test_variations_are_deterministic_and_leave_clean_fixture_untouched(tmp_path):
    source = SAMPLE_DIR / "grocery.png"
    initial = source.read_bytes()
    original = acquire_file(source).rgb
    first = generate_variations(tmp_path / "first")
    second = generate_variations(tmp_path / "second")

    assert [path.stem for path in first] == list(VARIATION_NAMES)
    for path, copy in zip(first, second, strict=True):
        assert path.read_bytes() == copy.read_bytes()
        variant = acquire_file(path).rgb
        assert variant.dtype == original.dtype
        if path.stem == "high-resolution":
            assert variant.shape == (2070, 1560, 3)
        elif path.stem == "low-resolution":
            assert variant.shape == (345, 260, 3)
        else:
            assert variant.shape == original.shape
            assert not np.array_equal(variant, original)
    assert source.read_bytes() == initial
