"""Validate corpus preparation with small local fixtures and no external downloads."""

import json
import subprocess
from collections import Counter
from dataclasses import asdict, replace
from datetime import date
from hashlib import sha256

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from evaluation import cord
from evaluation.dataset import (
    FROZEN,
    ROOT,
    SCHEMA,
    DatasetError,
    annotation,
    coverage,
    fields,
    image_info,
    json_bytes,
    label,
    load_manifest,
    manifest,
    quad,
    read_json,
    resolve_path,
    sample_from_json,
    write_immutable,
)
from evaluation.development import prepare_development
from evaluation.synthetic import build_image, generate
from evaluation.validation import validate, validate_reference


@pytest.fixture(scope="module")
def local_corpus(tmp_path_factory):
    location = tmp_path_factory.mktemp("small-corpus")
    entries = [
        *prepare_development(location),
        *generate(location, heldout_count=2, robustness=("rotation", "partial")),
    ]
    return location, manifest(entries)


def _word(text, row, x):
    return {
        "text": text,
        "row_id": row,
        "is_key": 0,
        "quad": {
            "x1": x,
            "y1": 12 + row * 14,
            "x2": x + 22,
            "y2": 12 + row * 14,
            "x3": x + 22,
            "y3": 22 + row * 14,
            "x4": x,
            "y4": 22 + row * 14,
        },
    }


def _cord(width=750, height=750):
    return {
        "meta": {
            "version": "2.0.0",
            "split": "test",
            "image_id": 4,
            "image_size": {"width": width, "height": height},
        },
        "valid_line": [
            {
                "category": "menu.price",
                "group_id": 7,
                "sub_group_id": 0,
                "words": [_word("Rp 13.000", 0, 70)],
            },
            {
                "category": "menu.nm",
                "group_id": 7,
                "sub_group_id": 0,
                "words": [_word("Teh", 0, 10)],
            },
            {"category": "total.total_price", "words": [_word("13.000", 1, 70)]},
        ],
        "roi": _word("unused", 0, 8)["quad"],
        "gt_parse": {
            "menu": {
                "nm": "Teh",
                "cnt": "2x",
                "unitprice": "6,000",
                "price": "13.000",
                "sub": {"nm": "Es", "price": "1.000"},
            },
            "total": {"total_price": "Rp 13.000"},
            "sub_total": {"tax_price": ["100", "200"]},
        },
    }


@pytest.mark.parametrize(
    ("text", "expected"),
    (
        ("1.250,50", "1250.50"),
        ("1,250.50", "1250.50"),
        ("@6000.00", "6000.00"),
        ("RP 2.000", "2000"),
        ("0", "0"),
        ("-100", "-100"),
        ("1,234,000", "1234000"),
    ),
)
def test_cord_money_uses_decimal_strings(text, expected):
    result = cord.money_label(text, "publisher")
    assert result == {
        "value": expected,
        "status": "annotated",
        "raw": text,
        "origin": "publisher",
    }


@pytest.mark.parametrize("text", ("1,234,50", "Rp O.500", "11.11.11", ["50", "100"]))
def test_uncertain_amount_keeps_raw_value(text):
    value = cord.money_label(text, "publisher")
    assert (
        value["value"] is None
        and value["status"] == "ambiguous"
        and value["raw"] == text
    )


def test_cord_regions_use_row_order_and_hierarchy():
    result = cord.adapt_cord(_cord(), "cord-test-000004", 750, 750)
    assert result["ocr"]["reference_text"]["value"] == "Teh Rp 13.000\n13.000"
    assert result["ocr"]["normalized_text"] == "Teh Rp 13.000 13.000"
    assert result["items"][1]["parent"] == result["items"][0]["id"]
    assert result["items"][0]["fields"]["quantity"]["value"] == "2"
    assert result["receipt"]["grand_total"]["value"] == "13000"
    assert result["receipt"]["tax"]["status"] == "ambiguous"
    assert result["receipt"]["transaction_date"]["status"] == "unsupported"
    assert result["receipt"]["currency"]["value"] is None
    assert (
        result["geometry"]["source_roi"] and "corner_error" not in coverage(result)[1]
    )
    assert result["items"][0]["fields"]["category"]["status"] == "unsupported"


def test_invalid_source_boxes_keep_reference_and_wrong_source_split_is_rejected():
    data = _cord()
    data["valid_line"][0]["words"][0]["quad"]["x4"] = -8
    record = cord.adapt_cord(data, "cord-test-000004", 750, 750)
    assert record["ocr"]["regions"][0]["quad"] is None
    assert "Rp 13.000" in record["ocr"]["reference_text"]["value"]
    data["meta"]["split"] = "train"
    with pytest.raises(DatasetError, match="test"):
        cord.adapt_cord(data, "cord-test-000004", 750, 750)


def test_small_official_shape_adapter_preserves_source_bytes(tmp_path, monkeypatch):
    pixels, _ = build_image(1, "held-out", "clean", "capture")
    size = image_info(pixels)
    target = tmp_path / cord.RELATIVE
    target.parent.mkdir(parents=True)
    payload = json.dumps(_cord(size.width, size.height))
    pq.write_table(
        pa.table(
            {"image": [{"bytes": pixels, "path": None}], "ground_truth": [payload]}
        ),
        target,
    )
    original = target.read_bytes()
    monkeypatch.setattr(cord, "ROWS", 1)
    monkeypatch.setattr(cord, "SIZE", len(original))
    monkeypatch.setattr(cord, "HASH", sha256(original).hexdigest())
    items, rejected = cord.prepare_cord(tmp_path)
    assert not rejected and len(items) == 1
    assert items[0].original_id == "000004" and items[0].image.parquet_row == 0
    assert items[0].image.sha256 == sha256(pixels).hexdigest()
    assert target.read_bytes() == original
    assert list(tmp_path.rglob("*.png")) == []


@pytest.mark.parametrize(
    "where",
    (
        "../truth.json",
        "raw/../../x",
        "/external.png",
        "C:/private.png",
        "E:stream",
        "cache\\file",
        "safe/NUL.txt",
        "dir./test.png",
        "raw//file",
    ),
)
def test_rejects_path_escape_and_windows_unsafe_names(tmp_path, where):
    with pytest.raises(DatasetError):
        resolve_path(tmp_path, where)


def test_deterministic_generation_grouping_and_reference_scope(tmp_path):
    left, right = tmp_path / "left", tmp_path / "right"
    first = generate(left, heldout_count=2, robustness=("motion-blur", "partial"))
    second = generate(right, heldout_count=2, robustness=("motion-blur", "partial"))
    assert first == second
    families = Counter(sample.group_id for sample in first)
    assert sorted(families.values()) == [1, 1, 2, 2]
    partial = next(sample for sample in first if sample.scenario == "partial")
    assert partial.tasks == ("boundary", "latency")
    reference = read_json(left / first[0].annotation_path)
    assert date.fromisoformat(reference["receipt"]["transaction_date"]["value"])
    assert not validate_reference(reference, first[0])
    assert all(
        a.split == b.split for a in first for b in first if a.group_id == b.group_id
    )


def test_manifest_schema_and_safe_metadata():
    raw = load_manifest(FROZEN)
    entries = [sample_from_json(row) for row in raw["samples"]]
    assert len({entry.sample_id for entry in entries}) == len(entries)
    assert {entry.split for entry in entries} == {
        "development",
        "held-out",
        "robustness",
    }
    assert all(
        entry.source_split == "test"
        for entry in entries
        if entry.source_dataset == "cord-v2"
    )
    text = json_bytes(raw).decode()
    assert "reference_text" not in text and "merchant_name" not in text
    with pytest.raises(DatasetError):
        sample_from_json({"sample_id": "incomplete"})
    record = asdict(entries[0])
    with pytest.raises(DatasetError):
        sample_from_json({**record, "split": []})


def test_empty_item_iterator_and_missing_status_are_explicit():
    record = annotation("fixture", receipt=fields({}), items=iter(()))
    assert record["items_status"] == "unsupported"
    assert record["receipt"]["grand_total"] == label()
    assert record["schema"] == SCHEMA
    assert coverage(record)[1] == ("latency",)


def test_geometry_rejects_crossed_out_of_frame_and_duplicate_vertices():
    assert quad([[1, 1], [10, 1], [10, 10], [1, 10]], 11, 11)
    assert not quad([[1, 1], [10, 10], [10, 1], [1, 10]], 11, 11)
    assert not quad([[1, 1], [20, 1], [10, 10], [1, 10]], 11, 11)
    assert not quad([[1, 1], [10, 1], [10, 1], [1, 10]], 11, 11)


def test_invalid_categories_dates_and_annotation_ids(local_corpus):
    root, raw = local_corpus
    sample = next(
        sample_from_json(row) for row in raw["samples"] if row["sample_id"] == "pk-h001"
    )
    reference = read_json(root / sample.annotation_path)
    reference["receipt"]["transaction_date"]["value"] = "2026-02-31"
    reference["items"][0]["fields"]["category"] = label("fake-label")
    messages = validate_reference(reference, sample)
    assert any("receipt field" in issue for issue in messages)
    assert any("category" in issue for issue in messages)
    assert validate_reference(reference, replace(sample, sample_id="unrelated"))


def test_validation_reports_statistics_and_leakage(local_corpus):
    root, raw = local_corpus
    result = validate(raw, root)
    assert not result.errors
    groups = result.statistics["groups"]
    assert groups["receiptiq-development/development"]["images"] == 29
    assert groups["receiptiq-synthetic/held-out"]["tasks"]["cer"] == 2
    assert result.statistics["exact_duplicate_images"] == 0
    heldout = next(row for row in raw["samples"] if row["split"] == "held-out")
    duplicate = {
        **heldout,
        "split": "robustness",
        "sample_id": "pk-intrusion",
        "original_id": "pk-intrusion",
        "annotation_path": "annotations/receiptiq-synthetic/pk-intrusion.json",
    }
    result = validate({**raw, "samples": [*raw["samples"], duplicate]}, root)
    assert any("crosses partitions" in issue for issue in result.errors)
    assert any("duplicate of" in issue for issue in result.errors)


def test_image_hash_missing_and_corrupt_samples_are_reported(tmp_path):
    entries = [
        *prepare_development(tmp_path),
        *generate(tmp_path, heldout_count=2, robustness=("shadow",)),
    ]
    sample = next(entry for entry in entries if entry.sample_id == "pk-h001")
    raw = manifest(
        [
            replace(entry, image=replace(entry.image, sha256="0" * 64))
            if entry is sample
            else entry
            for entry in entries
        ]
    )
    assert any(
        "Image SHA-256 mismatch" in error for error in validate(raw, tmp_path).errors
    )
    image = tmp_path / sample.image.path
    image.write_bytes(b"not a receipt")
    assert any(
        "cannot be decoded safely" in error
        for error in validate(manifest(entries), tmp_path).errors
    )
    image.unlink()
    assert any(
        "Media scan stopped" in error
        for error in validate(manifest(entries), tmp_path).errors
    )


def test_immutable_artifacts_and_git_ignores(tmp_path):
    write_immutable(tmp_path, "generated/check.txt", b"fixed")
    write_immutable(tmp_path, "generated/check.txt", b"fixed")
    with pytest.raises(DatasetError, match="Existing file differs"):
        write_immutable(tmp_path, "generated/check.txt", b"new")
    names = [
        "data/datasets/raw/cord-v2/external.parquet",
        "data/datasets/annotations/personal.json",
        "private-receipt.png",
        "data/datasets/private/sensitive.txt",
    ]
    result = subprocess.run(
        ["git", "check-ignore", *names],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    assert set(result.stdout.splitlines()) == set(names)
