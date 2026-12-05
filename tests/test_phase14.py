"""Phase 14 regressions for receipt quality, automatic review and budget safety."""

import sqlite3
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

from receiptiq.acquisition import acquire_file
from receiptiq.automatic_scan_view import QUICK
from receiptiq.budgets import (
    Budget,
    budget_statuses,
    delete_budget,
    load_budgets,
    save_budget,
)
from receiptiq.categorization import Classifier
from receiptiq.demo_view import DEMO
from receiptiq.frontend import markdown_text
from receiptiq.ocr import OCRSetupError, check_tesseract
from receiptiq.ocr_candidates import ORIGINAL, score_candidate
from receiptiq.receipt_parser import parse_receipt
from receiptiq.recognition import OCRConfig, OCRLine, OCRResult, OCRWord
from receiptiq.scan_automation import MAX_BATCH, process_batch, scan_automatically
from receiptiq.scan_session import ACTIVE, HANDOFF
from receiptiq.storage import Repository
from receiptiq.storage_backup import backup_bytes, restore_backup, validate_backup
from receiptiq.storage_schema import (
    APPLICATION_ID,
    StorageError,
    connect,
    identity,
    migrate,
)
from scripts.analytics_fixtures import controlled_receipts
from scripts.evaluate_phase14 import quality_score
from scripts.generate_phase14_fresh import generate

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "samples" / "receipts" / "grocery.png"


def browser_widget(widgets, name):
    return next(widget for widget in widgets if widget.label == name)


def require_tesseract():
    try:
        check_tesseract()
    except OCRSetupError:
        pytest.skip("Local English Tesseract is unavailable.")


def test_native_ocr_line_and_glued_cell_retains_evidence():
    values = (
        ("Weekend", 12, 48, 16),
        ("pass", 91, 49, 14),
        ("2627560", 181, 52, 15),
        ("551.20", 248, 44, 12),
    )
    words = tuple(
        OCRWord(text, 80, left, top, 35, height, 1, 1, 1, 1, i)
        for i, (text, left, top, height) in enumerate(values, 1)
    )
    source = OCRResult(
        "Test",
        OCRConfig(),
        (320, 140),
        success=True,
        text="Weekend pass 2627560 551.20",
        words=words,
    )
    data = parse_receipt(source)
    item = data.items[0]
    assert item.description.value == "Weekend pass"
    assert item.quantity.value is item.unit_price.value is None
    assert item.line_total.value == Decimal("551.20")
    assert item.description.warnings and "2627560" in item.line_total.evidence.raw_text
    assert data.raw_ocr_text == source.text
    assert parse_receipt("Shirt 500.00\nTotal Amount 500.00").fields[
        "grand_total"
    ].value == Decimal("500.00")
    assert parse_receipt("Grand Total 12,28082").fields["grand_total"].value is None


@pytest.mark.parametrize(
    "text,category",
    [
        ("Exam registration", "education"),
        ("Heavy desk organizer", "office_supplies"),
        ("Whole chickpeas", "groceries"),
        ("Broadband service", "utilities"),
        ("Password manager renewal", "software_subscriptions"),
        ("Sealed carton", "other"),
    ],
)
def test_literal_category_expansion_and_general_merchant_restraint(text, category):
    assert Classifier().classify(text, "Example Supermarket").category == category
    if category == "other":
        assert (
            Classifier(improved=False).classify(text, "Example Supermarket").category
            == "groceries"
        )


def test_experimental_quality_ranker_keeps_evidence_unmodified():
    word = OCRWord("TOTAL", 95, 12, 20, 30, 10, 1, 1, 1, 1, 1)
    proper = OCRResult(
        "plain",
        OCRConfig(),
        (300, 100),
        text="Grand Total 235.00",
        success=True,
        words=(word,),
        lines=(OCRLine((1, 1, 1, 1), "Grand Total 235.00", (0, 0, 30, 10)),),
        mean_confidence=95,
        median_confidence=95,
    )
    broken = OCRResult(
        "threshold",
        OCRConfig(),
        (300, 100),
        text="Grand Total 23500?",
        success=True,
        words=(word,),
        lines=(OCRLine((1, 1, 1, 1), "Grand Total 23500?", (0, 0, 30, 10)),),
        mean_confidence=95,
        median_confidence=95,
    )
    assert score_candidate(proper) == score_candidate(broken)
    assert quality_score(proper).score > quality_score(broken).score
    assert proper.text == "Grand Total 235.00"


def upload(name, payload):
    return SimpleNamespace(name=name, size=len(payload), getvalue=lambda: payload)


def test_automatic_and_batch_genuine_ocr_pass_through_failures_and_duplicates(
    tmp_path, monkeypatch
):
    require_tesseract()
    live = tmp_path / "never-write.db"
    monkeypatch.setenv("RECEIPTIQ_DB_PATH", str(live))
    original = acquire_file(SAMPLE)
    before = original.rgb.tobytes()
    stages = []
    single = scan_automatically(original, progress=stages.append)
    assert ORIGINAL == single.comparison.results[0][0].source
    assert len(single.comparison.results) <= 3
    assert single.result and single.data and single.categories
    assert single.data.confirmed is False
    assert before == original.rgb.tobytes()
    assert len(stages) == 4
    fixtures = [
        upload("bad.jpg", b"corrupt"),
        upload("authored.png", original.original_bytes),
        upload("copy.jpeg", original.original_bytes),
        upload(
            "another.png",
            (ROOT / "samples" / "receipts" / "business-inventory.png").read_bytes(),
        ),
    ]
    output = process_batch(fixtures)
    assert output[0].error and output[0].data is None
    assert output[1].result and output[2].duplicate_of == "authored.png"
    assert output[2].digest == output[1].digest and output[2].result is None
    assert output[3].result and output[3].digest != output[1].digest
    assert not live.exists()
    with pytest.raises(ValueError, match="Combined"):
        process_batch(fixtures, max_bytes=2)
    with pytest.raises(ValueError, match="between"):
        process_batch(fixtures * MAX_BATCH)


def test_quick_scan_review_replaces_stale_results_and_clears_handoff(
    tmp_path, monkeypatch
):
    require_tesseract()
    live = tmp_path / "private.sqlite"
    monkeypatch.setenv("RECEIPTIQ_DB_PATH", str(live))
    app = AppTest.from_file(ROOT / "app.py", default_timeout=20).run()
    app.sidebar.radio[0].set_value("Scan Receipt").run()
    app.get("button_group")[0].set_value("Quick Scan").run()
    browser_widget(app.radio, "Image source").set_value("Sample receipts").run()
    browser_widget(app.selectbox, "Sample receipt").select("Grocery").run()
    browser_widget(app.button, "Run Quick Scan").click().run()
    assert QUICK in app.session_state and not app.exception
    assert browser_widget(app.button, "Confirm reviewed receipt")
    assert not live.exists()
    browser_widget(app.selectbox, "Sample receipt").select("Transportation").run()
    assert QUICK not in app.session_state
    browser_widget(
        app.button, "Make image available in Computer Vision Lab"
    ).click().run()
    assert HANDOFF in app.session_state and ACTIVE in app.session_state
    browser_widget(app.button, "Clear image").click().run()
    assert HANDOFF not in app.session_state and ACTIVE not in app.session_state


def test_old_database_upgrades_and_restores_budget_values(tmp_path):
    old = tmp_path / "version2.db"
    with connect(old) as db:
        migrate(db, target=2)
        validate_backup(db)
        assert identity(db) == (APPLICATION_ID, 2)
    path = Repository(old).path
    Repository(path).save_batch(controlled_receipts())
    month = "2026-10"
    overall = Budget(month, "PKR", "", Decimal("400.000"))
    category = Budget(month, "PKR", "groceries", Decimal("100.005"))
    zero = Budget(month, "USD", "", Decimal("0"))
    for budget in (overall, category, zero):
        save_budget(path, budget)
    rows, undated = budget_statuses(
        path, month, "PKR", load_budgets(path, month, "PKR")
    )
    assert undated == 1
    assert rows[0].spending == Decimal("435.000") and rows[0].exceeded
    assert rows[0].remaining == Decimal("-35.000")
    assert rows[1].spending == Decimal("79.880") and rows[1].remaining == Decimal(
        "20.125"
    )
    with pytest.raises(StorageError, match="changed"):
        save_budget(path, overall)
    with pytest.raises(StorageError, match="Confirm"):
        delete_budget(path, overall, confirmed=False)
    save_budget(
        path, Budget(month, "PKR", "", Decimal("400.000"), False), expected=overall
    )
    rows, _ = budget_statuses(path, month, "USD", load_budgets(path, month, "USD"))
    assert rows[0].percent_used is None
    unpriced = Budget("2026-11", "USD", "", Decimal("1.23"))
    missing_rows, _ = budget_statuses(path, "2026-11", "USD", (unpriced,))
    assert missing_rows[0].missing == 1
    assert missing_rows[0].spending is missing_rows[0].remaining is None
    copy = tmp_path / "backup.db"
    copy.write_bytes(backup_bytes(path))
    delete_budget(path, category, confirmed=True)
    safety = restore_backup(path, copy, confirmed=True)
    assert safety.is_file() and Repository(path).integrity()
    assert category in load_budgets(path, month, "PKR")


def test_migration_rolls_back_when_version_three_fails(tmp_path, monkeypatch):
    import receiptiq.storage_schema as schema

    path = tmp_path / "rollback.db"
    with connect(path) as db:
        migrate(db, target=2)
        broken = (*schema.MIGRATIONS[:2], (*schema.MIGRATIONS[2], "INVALID SQL HERE"))
        monkeypatch.setattr(schema, "MIGRATIONS", broken)
        with pytest.raises(sqlite3.OperationalError):
            migrate(db)
        assert identity(db) == (APPLICATION_ID, 2)
        assert not db.execute(
            "SELECT 1 FROM sqlite_schema WHERE name='monthly_budgets'"
        ).fetchone()


def test_budget_backup_rejects_unsound_decimal(tmp_path):
    path = Repository(tmp_path / "corrupt-budget.db").path
    with connect(path) as db:
        db.execute(
            "INSERT INTO monthly_budgets VALUES ('2026-03','PKR','','invalid',1)"
        )
        with pytest.raises(StorageError, match="invalid monthly budget"):
            validate_backup(db)


def test_restoring_version_two_backup_upgrades_snapshot(tmp_path):
    legacy = Repository(tmp_path / "legacy.db")
    old_ids = legacy.save_batch(controlled_receipts())
    with connect(legacy.path) as db, db:
        db.execute("DROP TABLE monthly_budgets")
        db.execute("PRAGMA user_version=2")
        validate_backup(db)
    target = Repository(tmp_path / "target.db")
    budget = Budget("2026-10", "PKR", "", Decimal("10"))
    save_budget(target.path, budget)
    safety = restore_backup(target.path, legacy.path, confirmed=True)
    assert load_budgets(safety, "2026-10", "PKR") == (budget,)
    assert load_budgets(target.path, "2026-10", "PKR") == ()
    assert target.get(old_ids[0]).data.fields["grand_total"].value == Decimal("150.125")


def test_demo_is_isolated_and_budget_interface_persists(tmp_path, monkeypatch):
    require_tesseract()
    live = tmp_path / "private.db"
    monkeypatch.setenv("RECEIPTIQ_DB_PATH", str(live))
    app = AppTest.from_file(ROOT / "app.py", default_timeout=20).run()
    app.sidebar.radio[0].set_value("University Demonstration").run()
    browser_widget(app.button, "Run demonstration").click().run()
    assert not app.exception and DEMO in app.session_state and not live.exists()
    browser_widget(app.button, "Exit demonstration").click().run()
    assert DEMO not in app.session_state and app.sidebar.radio[0].value == "Dashboard"
    app.sidebar.radio[0].set_value("Monthly Budgets").run()
    month = browser_widget(app.text_input, "Budget month").value
    browser_widget(app.text_input, "Budget amount").set_value("111.225")
    browser_widget(app.button, "Save budget").click().run()
    assert not app.exception and load_budgets(live, month, "PKR")[0].amount == Decimal(
        "111.225"
    )


def test_fresh_validation_is_reproducible(tmp_path):
    manifest = generate(tmp_path)
    assert len(manifest["entries"]) == 6
    assert len({row["sha256"] for row in manifest["entries"]}) == 6


def test_private_text_in_markdown_widgets_is_literal():
    text = markdown_text("![receipt](https://example.test/image)")
    assert text.startswith(r"\!\[receipt\]\(")
    assert "![" not in text
