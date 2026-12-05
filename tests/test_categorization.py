"""Verify category policy, local rule storage, review totals and real OCR integration."""

import json
from dataclasses import asdict, replace
from decimal import Decimal

import pytest

from receiptiq.acquisition import acquire_file
from receiptiq.categorization import Classifier, categorize_receipt, categorized_json
from receiptiq.category_rules import (
    CategoryRule,
    defaults,
    labels,
    load_user_rules,
    normalize,
    save_user_rules,
    validate_rules,
)
from receiptiq.category_view import item_keys
from receiptiq.ocr import OCRSetupError, resolve_tesseract
from receiptiq.receipt_parser import parse_receipt
from receiptiq.recognition import recognize
from scripts.evaluate_categories import generate, metrics


@pytest.mark.parametrize(
    ("item", "category"),
    [
        ("Milk", "groceries"),
        ("Burger", "food_dining"),
        ("Diesel", "transportation"),
        ("NOTE BOOK", "education"),
        ("Sneakers for resale", "inventory"),
        ("Electricity bill", "utilities"),
        ("Prescription", "healthcare"),
        ("Printer-Paper", "office_supplies"),
        ("Software license", "software_subscriptions"),
        ("Sneakers", "clothing_footwear"),
        ("Carpet", "household"),
        ("Concert ticket", "entertainment"),
        ("Shampoo", "personal_care"),
        ("Hotel stay", "travel"),
        ("XQ-91", "other"),
    ],
)
def test_all_categories(item, category):
    result = Classifier().classify(item)
    assert result.category == category and result.description == item
    assert result.explanation
    assert not result.manual


def test_taxonomy_and_rule_ids():
    definitions, rules = defaults()
    assert len(definitions) == len(labels()) == 15
    assert len({r.id for r in rules}) == len(rules)
    assert all(r.category in labels() for r in rules)
    assert normalize("ＢＬＵＥ-PENS") == "blue pen"


@pytest.mark.parametrize(
    "change",
    [
        {"id": "bad ID"},
        {"id": "default.item"},
        {"pattern": "..."},
        {"category": "unsupported"},
        {"priority": True},
        {"priority": 101},
        {"match": "regex"},
        {"enabled": 1},
        {"match": "keyword", "pattern": "two words"},
        {"exclusions": "x"},
        {"merchant": "!!!"},
    ],
)
def test_invalid_local_rules(change):
    valid = asdict(CategoryRule("user.test", "travel", "ticket"))
    with pytest.raises(ValueError):
        validate_rules([{**valid, **change}], labels(), custom=True)


def test_rule_precedence_context_exclusions_and_ties():
    rule = CategoryRule(
        "user.a", "inventory", "sneakers", "exact", 5, "outlet", ("personal",)
    )
    classifier = Classifier((rule,))
    assert classifier.classify("Sneakers", "North Outlet").category == "inventory"
    assert (
        classifier.classify("Sneakers", "North Store").category == "clothing_footwear"
    )
    assert classifier.classify("Shampoo", "Juniper Cafe").category == "personal_care"
    fallback = classifier.classify("Chef special", "Juniper Cafe")
    assert fallback.status == "merchant_fallback" and "Cafe" in fallback.explanation
    assert (
        Classifier(mode="priority").classify("Chef special", "Juniper Cafe").category
        == "other"
    )
    assert classifier.classify("carpet").category == "household"
    assert classifier.classify("cartwheel").category == "other"
    assert classifier.classify("burger and notebook").status == "ambiguous"
    tied = Classifier(
        (
            CategoryRule("user.b", "travel", "x7"),
            CategoryRule("user.a", "inventory", "x7"),
        )
    )
    result = tied.classify("X7")
    assert result.category == "other" and result.matched.rule_id == "user.a"
    assert result.alternatives[0].category == "travel"
    excluded = Classifier(
        (CategoryRule("user.x", "inventory", "sneaker", exclusions=("personal",)),)
    )
    assert excluded.classify("personal sneaker").category == "clothing_footwear"


def test_fuzzy_is_optional_bounded_and_flagged():
    assert Classifier().classify("detergemt").category == "other"
    approximate = Classifier(mode="fuzzy").classify("detergemt")
    assert approximate.status == "approximate" and approximate.category == "household"
    assert Classifier(mode="fuzzy").classify("carf").category == "other"
    assert (
        Classifier(mode="fuzzy", max_edits=0).classify("detergemt").category == "other"
    )


def test_local_store_roundtrip_disable_delete_and_conflicts(tmp_path):
    path = tmp_path / "rules.json"
    rule = CategoryRule("user.test", "travel", "hotel trip", "exact")
    assert load_user_rules(path) == ()
    save_user_rules((rule,), (), path)
    assert load_user_rules(path) == (rule,)
    changed = replace(rule, category="other", enabled=False)
    save_user_rules((changed,), (rule,), path)
    assert Classifier(load_user_rules(path)).classify("hotel trip").category == "other"
    with pytest.raises(ValueError, match="changed"):
        save_user_rules((), (rule,), path)
    assert load_user_rules(path) == (changed,)
    save_user_rules((), (changed,), path)
    assert load_user_rules(path) == ()
    path.write_text("{bad json", encoding="utf-8")
    with pytest.raises(ValueError):
        load_user_rules(path)
    assert not list(tmp_path.glob("*.tmp"))


def test_decimal_totals_override_and_export():
    data = parse_receipt(
        "Fern Shop\nMilk 10.10\nPrinter paper 20.20\nGrand Total 32.00"
    )
    result = categorize_receipt(data, Classifier(), {1: "education"})
    assert result.mixed and result.dominant == "education"
    assert result.unallocated == Decimal("1.70")
    assert (
        result.items[1].manual
        and result.items[1].automatic_category == "office_supplies"
    )
    exported = json.loads(categorized_json(data, result))
    assert exported["items"][1]["line_total"]["value"] == "20.20"
    assert exported["items"][1]["categorization"]["category"] == "education"
    assert exported["category_summary"]["unallocated"] == "1.70"
    assert json.loads(data.to_json())["raw_ocr_text"] == data.raw_ocr_text
    assert categorize_receipt(data, Classifier()).items[1].category == "office_supplies"
    with pytest.raises(ValueError):
        categorize_receipt(data, Classifier(), {3: "education"})


def test_override_keys_follow_item_evidence_and_description_not_price():
    data = parse_receipt(
        "Fern Shop\nMilk 10.10\nPrinter paper 20.20\nGrand Total 32.00"
    )
    first, second = data.items
    keys = item_keys(data)
    price_edit = replace(
        first, line_total=replace(first.line_total, value=Decimal("12.00"))
    )
    assert item_keys(replace(data, items=(price_edit, second))) == keys
    assert item_keys(replace(data, items=(second,))) == keys[1:]
    renamed = replace(first, description=replace(first.description, value="Shampoo"))
    assert item_keys(replace(data, items=(renamed, second)))[0] != keys[0]


def test_unknown_inferred_conflicting_and_tied_amounts():
    data = parse_receipt(
        "Fern Shop\nMilk 10.00\nBurger 10.00\nBread 2 x 2.00 10.00\nTotal 30.00"
    )
    original = data.items[0]
    unknown = replace(
        original, line_total=replace(original.line_total, value=None, status="missing")
    )
    inferred = replace(
        original, line_total=replace(original.line_total, status="inferred")
    )
    data = replace(data, items=(unknown, inferred, data.items[2]))
    result = categorize_receipt(data, Classifier())
    assert result.dominant is None and result.unallocated == Decimal("30")
    assert result.totals[0].known_count == 0
    assert (
        result.totals[0].missing_count,
        result.totals[0].inferred_count,
        result.totals[0].conflicting_count,
    ) == (1, 1, 1)
    tied = parse_receipt("Fern Shop\nMilk 10.00\nBurger 10.00\nTotal 20.00")
    assert categorize_receipt(tied, Classifier()).dominant is None


def test_metrics_and_deterministic_manifest(tmp_path):
    results = metrics(
        ["groceries", "groceries", "other"], ["groceries", "missing", "groceries"]
    )
    assert results["matrix"]["groceries"]["missing"] == 1
    assert (
        results["detail"]["groceries"]["precision"]
        == results["detail"]["groceries"]["recall"]
        == 0.5
    )
    assert results["accuracy"] == pytest.approx(1 / 3)
    assert results["macro_f1"] == 0.25
    manifest = generate(tmp_path)
    before = (tmp_path / "grocer.png").read_bytes()
    assert generate(tmp_path) == manifest
    assert (tmp_path / "grocer.png").read_bytes() == before
    assert {
        item["category"] for receipt in manifest.values() for item in receipt["items"]
    } == set(labels())


def test_real_ocr_parser_categorization(tmp_path):
    try:
        resolve_tesseract()
    except OCRSetupError:
        pytest.skip("Tesseract unavailable")
    generate(tmp_path)
    acquired = acquire_file(tmp_path / "grocer.png")
    ocr = recognize(acquired.rgb)
    assert ocr.success
    data = parse_receipt(ocr)
    categorized = categorize_receipt(data, Classifier())
    assert len(categorized.items) == 10
    assert categorized.items[0].category == "groceries"
    assert categorized.mixed and categorized.items[6].category == "inventory"
