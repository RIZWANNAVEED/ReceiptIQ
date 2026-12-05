"""Independent examples for Phase 13 metrics, checkpoints, and aggregate safety."""

import csv
import json
from types import SimpleNamespace

import numpy as np
import pytest

from evaluation import scientific_run
from evaluation.dataset import DatasetError, fields, item_fields, label
from evaluation.scientific_config import (
    ARMS,
    GROUPS,
    group_of,
    load_frozen,
    repeat_panel,
    run_directory,
)
from evaluation.scientific_metrics import (
    EXTRA,
    MISSING,
    association,
    bootstrap_groups,
    change_counts,
    classification_summary,
    distribution,
    extraction_record,
    geometry_summary,
    match_items,
    measure_geometry,
    missing_ocr,
    ocr_record,
    score_value,
    summarize_extraction,
    summarize_ocr,
)
from evaluation.scientific_run import RunStore
from evaluation.scientific_summary import (
    VERIFICATION_COUNTS,
    VERIFICATION_FLAGS,
    assemble,
    robustness_pairs,
    verification_summary,
    write_public,
)
from receiptiq.category_rules import labels
from receiptiq.recognition import OCRConfig, OCRResult


def test_frozen_group_eligibility_and_repeat_design():
    raw, samples = load_frozen()
    assert len(raw["excluded"]) == 1
    assert {
        group: sum(group_of(row) == group for row in samples) for group in GROUPS
    } == {
        "development": 29,
        "cord": 99,
        "synthetic": 24,
        "robustness": 24,
    }
    selected = [row for row in samples if row.sample_id in repeat_panel(samples)]
    assert len(selected) == 12 and repeat_panel(samples) == repeat_panel(
        tuple(reversed(samples))
    )
    for group in GROUPS:
        subset = [row for row in selected if group_of(row) == group]
        assert len({row.group_id for row in subset}) == 3
        assert all("cer" in row.tasks for row in subset)
    assert len(ARMS) == len(set(ARMS)) == 13


@pytest.mark.parametrize("name", ["", "..", "a/../b", "A", "file.json", "z" * 41])
def test_unsafe_run_ids(name):
    with pytest.raises(DatasetError, match="run ID"):
        run_directory(name)


def test_ocr_macro_pooled_empty_and_missing_references():
    exact = OCRResult("test", OCRConfig(), success=True, text="abc def")
    wrong = OCRResult("test", OCRConfig(), success=True, text="x yz")
    cases = [
        ocr_record(exact, "abc def"),
        ocr_record(wrong, "x"),
        missing_ocr("red milk", "timeout", "timed out"),
        ocr_record(exact, None),
        ocr_record(exact, " \n "),
    ]
    summary = summarize_ocr(cases)
    assert summary["eligible"] == 3
    assert summary["cer"]["mean"] == pytest.approx((0 + 3 + 1) / 3)
    assert summary["pooled_cer"] == pytest.approx(11 / 16)
    assert summary["wer"]["mean"] == pytest.approx(2 / 3)
    assert summary["pooled_wer"] == pytest.approx(3 / 5)
    assert summary["statuses"]["timeout"] == 1
    assert summary["statuses"]["ok"] == 4
    assert cases[2]["score"]["cer"] == 1
    assert cases[3]["score"] is cases[4]["score"] is None


def test_ocr_outcome_classification():
    config = OCRConfig()
    empty = OCRResult("fixture", config)
    failed = OCRResult("fixture", config, errors=["OCR failed"])
    timed = OCRResult("fixture", config, errors=["Tesseract timed out"])
    assert [ocr_record(row, "example")["status"] for row in (empty, failed, timed)] == [
        "empty",
        "error",
        "timeout",
    ]


def test_distribution_confidence_and_independent_family_bootstrap():
    latency = distribution([1, 2, None, 3, 4, 5])
    assert latency == {
        "n": 5,
        "min": 1,
        "mean": 3,
        "median": 3,
        "max": 5,
        "p90": 4.6,
        "p95": 4.8,
    }
    assert distribution([])["p95"] is None
    ranks = association([(10, 0.4), (20, 0.2), (20, 0.2), (30, 0)])
    assert ranks["pearson"] == pytest.approx(-1)
    assert ranks["spearman"] == pytest.approx(-1)
    assert association([(10, 0.2), (10, 0.3)])["spearman"] is None
    pairs = [("a", 0.2), ("a", 0.4), ("b", 0.1)]
    paired = bootstrap_groups(pairs)
    assert paired == bootstrap_groups(reversed(pairs))
    assert paired == {
        "groups": 2,
        "mean": pytest.approx(0.2),
        "ci95": pytest.approx([0.1, 0.3]),
    }
    assert change_counts([(0.5, 0.4), (0.5, 0.5), (0.5, 0.8), (None, 0.3)]) == {
        "improved": 1,
        "unchanged": 1,
        "worsened": 1,
    }


def test_known_box_translation_and_fallback_accounting():
    points = np.array([[10, 10], [30, 10], [30, 30], [10, 30]], np.float32)
    truth = {"target": "document", "receipt_corners": label(points.tolist())}
    outcomes = [
        measure_geometry(
            SimpleNamespace(success=True, corners=points), truth, (100, 100)
        ),
        measure_geometry(
            SimpleNamespace(success=True, corners=points + [5, 0]), truth, (100, 100)
        ),
        measure_geometry(SimpleNamespace(success=False), truth, (100, 100)),
        measure_geometry(None, truth, (100, 100)),
    ]
    translated = outcomes[1]
    assert translated["corner_error"] == pytest.approx(5)
    assert translated["normalized_error"] == pytest.approx(5 / np.hypot(100, 100))
    assert translated["iou"] == pytest.approx(0.6)
    assert translated["maximum_corner_error"] == pytest.approx(5)
    summary = geometry_summary(outcomes)
    assert (
        summary["correct"],
        summary["incorrect_accepted"],
        summary["fallback"],
        summary["runtime_failure"],
    ) == (1, 1, 1, 1)
    assert summary["accepted_metrics"]["iou"]["mean"] == pytest.approx(0.8)
    assert summary["correct_metrics"]["iou"]["mean"] == 1


def test_exact_currency_and_date_values():
    assert score_value("grand_total", label("1250.00"), "1250") == "correct"
    assert score_value("grand_total", label("1250.00"), "1250.001") == "incorrect"
    assert score_value("grand_total", label("1250.00"), "NaN") == "incorrect"
    assert (
        score_value("transaction_date", label("2026-02-05"), "05-02-2026")
        == "incorrect"
    )
    assert (
        score_value("merchant", label("CafÉ Lahore"), "cafe\u0301    lahore")
        == "correct"
    )
    assert score_value("subtotal", label(status="unsupported"), "123") == "unsupported"


def test_item_one_to_one_and_field_denominators():
    pairs = match_items(["Tea", "tea", "Coffee"], ["TEA", "  tea  ", "Cake"])
    assert pairs.pairs == ((0, 0), (1, 1))
    assert pairs.missed == (2,)
    assert pairs.extras == (2,)
    reference = {
        "receipt": fields({"merchant": "Fiction Store", "grand_total": "1250.00"}),
        "items": [
            {
                "parent": None,
                "fields": item_fields(
                    {"description": "Tea", "quantity": "2", "line_total": "9"}
                ),
            },
            {
                "parent": None,
                "fields": item_fields({"description": "Coffee", "quantity": "1"}),
            },
            {"parent": "item-1", "fields": item_fields({"description": "Ice"})},
        ],
    }
    prediction = {
        "fields": {"merchant": "fiction store"},
        "items": [
            {"description": "TEA", "quantity": "3", "line_total": "9.0"},
            {"description": "Extra"},
        ],
    }
    result = summarize_extraction([extraction_record(prediction, reference)])
    assert result["fields"]["grand_total"]["missing"] == 1
    assert result["fields"]["merchant"]["accuracy"] == 1
    assert result["fields"]["tax"]["eligible"] == 0
    items = result["line_items"]
    assert (items["tp"], items["fp"], items["fn"], items["child_rows"]) == (1, 1, 1, 1)
    assert items["f1"] == items["precision"] == items["recall"] == 0.5
    assert items["exact_surface_matches"] == 0
    assert items["attributes"]["quantity"]["eligible"] == 2
    assert items["attributes"]["quantity"]["missing"] == 1


def test_classification_missing_other_and_extras():
    stats = classification_summary(
        [
            ("food", "food", "matched"),
            ("food", None, "missing"),
            ("other", "food", "ambiguous"),
            (EXTRA, "food", "matched"),
        ],
        ("food", "other", "unused"),
    )
    assert stats["matrix"]["food"][MISSING] == 1
    assert stats["matrix"][EXTRA]["food"] == 1
    assert stats["eligible"] == 3
    assert stats["accuracy"] == pytest.approx(1 / 3)
    assert stats["by_class"]["food"]["precision"] == pytest.approx(1 / 3)
    assert stats["by_class"]["food"]["recall"] == 0.5
    assert stats["by_class"]["food"]["f1"] == 0.4
    assert stats["by_class"]["unused"]["support"] == 0
    assert stats["macro_f1"] == 0.2
    assert stats["weighted_f1"] == pytest.approx(0.4 * 2 / 3)
    assert stats["ambiguous_rate"] == 0.25
    assert stats["other_rate"] == 0


def test_checkpoint_integrity_and_no_overwrite(tmp_path, monkeypatch):
    monkeypatch.setattr(scientific_run, "RUN_ROOT", tmp_path)
    monkeypatch.setattr(scientific_run, "MIN_FREE", 1)
    path = tmp_path / "example"
    original = {"locked": True}
    store = RunStore(path, original)
    assert store.read("samples", "test-case") is None
    store.publish("samples", "test-case", {"data": 1})
    same = RunStore(path, original)
    assert same.read("samples", "test-case") == {"data": 1}
    with pytest.raises(DatasetError, match="cannot be overwritten"):
        same.publish("samples", "test-case", {"data": 2})
    with pytest.raises(DatasetError, match="identity differs"):
        RunStore(path, {"locked": False})
    target = path / "samples" / "test-case.json"
    tampered = json.loads(target.read_bytes())
    tampered["payload"]["data"] = 2
    target.write_text(json.dumps(tampered))
    with pytest.raises(DatasetError, match="checksum"):
        same.read("samples", "test-case")
    with pytest.raises(DatasetError, match="Unsafe"):
        same.read("samples", "../test-case")


def _stub(group, scenario, truth, prediction, category=None):
    ocr = ocr_record(
        OCRResult("test", OCRConfig(), success=True, text=prediction), truth
    )
    geom = measure_geometry(None, {"target": "unlabeled"}, (100, 100))
    extract = extraction_record(None, {"receipt": fields({}), "items": []})
    from evaluation.scientific_run import STAGES

    return {
        "sample_id": "private-id-placeholder",
        "group": group,
        "group_id": "sample-family",
        "source_type": "real" if group == "cord" else "synthetic",
        "scenario": scenario,
        "tasks": ["cer"],
        "ocr_reference_status": "annotated",
        "reference_text": "private-reference-placeholder",
        "predictions": "private-prediction-placeholder",
        "image_size": [100, 100],
        "input_bytes": 321,
        "deskew": [],
        "geometry": geom,
        "extraction": {"clean": extract, "production": extract},
        "arms": dict.fromkeys(ARMS, ocr),
        "classification": {
            "clean": [],
            "conditional": [],
            "end_to_end": [category] if category else [],
        },
        "selection": {},
        "pipeline": {
            "acquired": True,
            "status": "completed",
            "failures": {},
            "timings_ms": dict.fromkeys(STAGES, 25),
        },
    }


def test_paired_robustness_uses_direction_and_requires_control():
    clean = _stub("robustness", "clean", "AB", "AB")
    noisy = _stub("robustness", "gaussian-noise", "AB", "AC")
    paired = robustness_pairs([noisy, clean])
    assert paired["ocr_pairable"] == 1
    assert paired["pairs"][0]["delta"] == {"cer": 0.5, "wer": 1, "latency_ms": 0}
    with pytest.raises(DatasetError, match="one clean"):
        robustness_pairs([noisy])


def test_public_summary_excludes_real_identifiers_and_predictions(tmp_path):
    cord = _stub("cord", "reference", "private-source-ocr", "actual-raw-prediction")
    report = assemble(
        [cord],
        [],
        {
            "configuration": {"repeat_panel": ["private-id-placeholder"]},
            "environment": {},
        },
        [],
        {},
        1,
    )
    write_public(report, tmp_path)
    payload = (tmp_path / "phase13-v1.json").read_text()
    for value in (
        "private-id-placeholder",
        "sample-family",
        "private-reference-placeholder",
        "private-prediction-placeholder",
        "private-source-ocr",
        "actual-raw-prediction",
    ):
        assert value not in payload
    assert report["groups"]["cord"]["classification"]["clean"]["accuracy"] is None
    assert len(report["class_labels"]) == len(labels()) == 15
    with (tmp_path / "phase13-ocr-ablation.csv").open() as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 52
    assert next(row for row in rows if row["group"] == "cord")["eligible"] == "1"


def test_public_verification_schema_excludes_free_text():
    facts = dict.fromkeys(VERIFICATION_COUNTS, 1) | dict.fromkeys(
        VERIFICATION_FLAGS, True
    )
    assert verification_summary(facts) == facts
    with pytest.raises(DatasetError, match="public schema"):
        verification_summary({**facts, "raw_receipt": "private OCR text"})
    with pytest.raises(DatasetError, match="nonnegative integers"):
        verification_summary({**facts, "final_tests": "raw input"})
