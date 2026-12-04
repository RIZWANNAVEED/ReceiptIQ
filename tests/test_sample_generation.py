"""Check that all five synthetic receipts are reproducible and usable."""

from receiptiq.acquisition import acquire_file
from scripts.generate_samples import RECEIPTS, generate_samples


def test_sample_generation_is_deterministic(tmp_path):
    first = generate_samples(tmp_path / "first")
    second = generate_samples(tmp_path / "second")

    assert [path.name for path in first] == [receipt.filename for receipt in RECEIPTS]
    assert len(first) == len(second) == 5
    assert len({receipt.size for receipt in RECEIPTS}) == 5
    for path, copy, receipt in zip(first, second, RECEIPTS, strict=True):
        assert path.read_bytes() == copy.read_bytes()
        result = acquire_file(path)
        assert result.rgb.shape == (receipt.size[1], receipt.size[0], 3)
        assert result.metadata.orientation_corrected == receipt.orientation_demo
