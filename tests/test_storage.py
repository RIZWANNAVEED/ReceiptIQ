"""Isolated SQLite persistence, transaction, filter, backup and export checks."""

import csv
import io
import json
import sqlite3
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest

from receiptiq.acquisition import acquire_file
from receiptiq.categorization import (
    Classifier,
    categorize_receipt,
    summarize_categories,
)
from receiptiq.ocr import OCRSetupError, resolve_tesseract
from receiptiq.receipt_parser import parse_receipt
from receiptiq.recognition import recognize
from receiptiq.storage import DuplicateError, Filters, Repository
from receiptiq.storage_backup import backup_bytes, restore_backup
from receiptiq.storage_export import csv_export, json_export, safe_csv_cell, xlsx_export
from receiptiq.storage_schema import (
    APPLICATION_ID,
    MIGRATIONS,
    SCHEMA_VERSION,
    StorageError,
    connect,
    identity,
)


def digest(label):
    return sha256(label.encode()).hexdigest()


def sample(
    merchant="Fern Grocer",
    number="FG-42",
    total="34.60",
    date_value="2026-11-24",
    currency="PKR",
):
    return replace(
        parse_receipt(
            f"{merchant}\nDate: {date_value}\nReceipt No: {number}\nITEM {currency}\nMilk 10.10\nPrinter paper 24.50\nGrand Total {total}\nPaid By: Cash"
        ),
        confirmed=True,
    )


def categories(data):
    return categorize_receipt(data, Classifier(), {1: "education"}).items


@pytest.fixture
def repo(tmp_path):
    return Repository(tmp_path / "receipts.db")


def test_initialize_foreign_keys_and_migrate_v1(tmp_path):
    target = tmp_path / "migration.db"
    with connect(target) as db, db:
        for sql in MIGRATIONS[0]:
            db.execute(sql)
        db.execute(f"PRAGMA application_id={APPLICATION_ID}")
        db.execute("PRAGMA user_version=1")
        db.execute(
            """INSERT INTO receipts
            (id,image_sha256,ocr_source,confirmed,created_at,updated_at,review_json)
            VALUES(7,?,'Text',1,'then','then','{}')""",
            (digest("v1"),),
        )
    migrated = Repository(target)
    assert migrated.integrity()
    Repository(target)
    with connect(target) as db:
        assert identity(db) == (APPLICATION_ID, SCHEMA_VERSION)
        assert db.execute("SELECT id,notes FROM receipts").fetchone()[:] == (7, "")
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("""INSERT INTO receipt_items(receipt_id,position,description,category,category_source,status,manual,explanation,item_json)
                          VALUES(999,0,'test','other','unresolved','no_match',0,'','{}')""")


def test_foreign_schema_is_not_overwritten(tmp_path):
    path = tmp_path / "foreign.db"
    with connect(path) as db, db:
        db.execute("CREATE TABLE keep_me(value TEXT)")
    with pytest.raises(StorageError, match="different application"):
        Repository(path)
    with connect(path) as db:
        assert db.execute("SELECT name FROM sqlite_schema").fetchone()[0] == "keep_me"


def test_roundtrip_preserves_status_precision_and_evidence(repo):
    data = sample()
    id_ = repo.save(data, categories(data), digest("test"), notes="Local note")
    reopened = Repository(repo.path).get(id_)
    assert reopened.data.raw_ocr_text == data.raw_ocr_text
    assert (
        reopened.data.fields["grand_total"].value.as_tuple()
        == Decimal("34.60").as_tuple()
    )
    assert reopened.data.fields["transaction_date"].value == date(2026, 11, 24)
    assert reopened.data.fields["tax"].value is None
    assert (
        reopened.data.items[1].description.evidence
        == data.items[1].description.evidence
    )
    assert (
        reopened.categories[1].manual and reopened.categories[1].category == "education"
    )
    assert (
        reopened.notes == "Local note"
        and datetime.fromisoformat(reopened.created_at).utcoffset().total_seconds() == 0
    )
    assert summarize_categories(
        reopened.data, reopened.categories
    ).unallocated == Decimal("0.00")
    with pytest.raises(StorageError, match="Confirm"):
        repo.save(
            replace(data, confirmed=False), categories(data), digest("unconfirmed")
        )


def test_duplicate_exact_possible_override_and_missing_fields(repo):
    data = sample()
    first = repo.save(data, categories(data), digest("one"))
    with pytest.raises(DuplicateError) as duplicate:
        repo.save(data, categories(data), digest("one"))
    assert duplicate.value.matches[0].kind == "Exact image duplicate"
    assert (
        repo.duplicate_matches(data, digest("two"))[0].kind
        == "Possible transaction duplicate"
    )
    with pytest.raises(DuplicateError):
        repo.save(data, categories(data), digest("two"), acknowledged=(999,))
    assert (
        repo.save(data, categories(data), digest("two"), acknowledged=(first,)) != first
    )
    distinct = sample(number="FG-273")
    assert not repo.duplicate_matches(distinct, digest("third"))
    no_date = replace(
        data,
        fields={
            **data.fields,
            "transaction_date": replace(data.fields["transaction_date"], value=None),
        },
    )
    assert not repo.duplicate_matches(no_date, digest("fourth"))


def test_update_children_revision_and_confirmed_cascade(repo):
    data = sample()
    id_ = repo.save(data, categories(data), digest("one"))
    other = sample(merchant="Different Grocer")
    other_id = repo.save(other, categories(other), digest("two"))
    stored = repo.get(id_)
    edited = replace(stored.data, items=(stored.data.items[0],))
    repo.update(stored, edited, (stored.categories[0],), "updated")
    current = repo.get(id_)
    assert current.notes == "updated" and current.revision == stored.revision + 1
    assert len(current.data.items) == 1 and current.updated_at > stored.updated_at
    assert current.created_at == stored.created_at
    with pytest.raises(StorageError, match="changed"):
        repo.update(stored, edited, (stored.categories[0],), "")
    with pytest.raises(StorageError, match="Confirm"):
        repo.delete(id_, current.revision)
    repo.delete(id_, current.revision, confirmed=True)
    with connect(repo.path) as db:
        assert (
            db.execute(
                "SELECT COUNT(*) FROM receipt_items WHERE receipt_id=?", (id_,)
            ).fetchone()[0]
            == 0
        )
    assert len(repo.get(other_id).data.items) == 2


def test_parent_and_child_write_roll_back(repo, monkeypatch):
    data = sample()
    saved = repo.save(data, categories(data), digest("first"))
    stored = repo.get(saved)
    old_insert = repo._insert_items

    def fail(conn, receipt_id, items):
        old_insert(conn, receipt_id, items)
        raise sqlite3.IntegrityError("Simulated failure after children")

    monkeypatch.setattr(repo, "_insert_items", fail)
    other = sample(merchant="New Merchant")
    with pytest.raises(sqlite3.IntegrityError):
        repo.save(other, categories(other), digest("second"))
    with pytest.raises(sqlite3.IntegrityError):
        repo.update(stored, other, categories(other), "must roll back")
    assert repo.list()[1] == 1 and repo.get(saved) == stored


def test_filters_sorting_binding_and_pagination(repo):
    for index, amount in enumerate(("2.00", "99.00", "100.00")):
        data = sample(
            merchant=f"Fern Branch {chr(65 + index)}",
            number=f"A-{index}",
            date_value=f"2026-11-{24 + index}",
            total=amount,
            currency="USD" if index == 2 else "PKR",
        )
        repo.save(data, categories(data), digest(str(index)))
    assert repo.list(Filters(search="FERN BRANCH B"))[1] == 1
    assert repo.list(Filters(search="A-2"))[1] == 1
    assert repo.list(Filters(search="printer paper"))[1] == 3
    assert repo.list(Filters(search="' OR 1=1 --"))[1] == 0
    assert repo.list(Filters(search="%"))[1] == 0
    assert (
        repo.list(
            Filters(
                category="education", currency="PKR", payment="cash", confirmed=True
            )
        )[1]
        == 2
    )
    assert (
        repo.list(Filters(date_from=date(2026, 11, 25), date_to=date(2026, 11, 26)))[1]
        == 2
    )
    assert (
        repo.list(Filters(amount_min=Decimal("99"), amount_max=Decimal("100")))[1] == 2
    )
    rows, count = repo.list(Filters(sort="amount", descending=False), offset=1, limit=1)
    assert count == 3 and rows[0]["grand_total"] == "99.00"
    assert repo.list(Filters(confirmed=False))[1] == 0
    assert repo.integrity()


def test_backup_restore_and_rejection(repo, tmp_path):
    original = sample()
    repo.save(original, categories(original), digest("one"))
    backup = tmp_path / "backup.db"
    backup.write_bytes(backup_bytes(repo.path))
    extra = sample(merchant="Another Shop")
    repo.save(extra, categories(extra), digest("two"))
    with pytest.raises(StorageError, match="confirmation"):
        restore_backup(repo.path, backup)
    safety = restore_backup(repo.path, backup, confirmed=True)
    assert Repository(safety).list()[1] == 2
    assert repo.list()[1] == 1 and repo.integrity()
    junk = tmp_path / "corrupt.db"
    junk.write_bytes(b"not sqlite")
    with pytest.raises(StorageError):
        restore_backup(repo.path, junk, confirmed=True)
    unsupported = tmp_path / "unsupported.db"
    unsupported.write_bytes(backup.read_bytes())
    with connect(unsupported) as connection, connection:
        connection.execute("PRAGMA user_version=99")
    with pytest.raises(StorageError, match="schema"):
        restore_backup(repo.path, unsupported, confirmed=True)
    with pytest.raises(StorageError, match="separate"):
        restore_backup(repo.path, repo.path, confirmed=True)
    assert repo.list()[1] == 1


@pytest.mark.parametrize(
    "value", ["=1+1", " +1+1", "-1+1", "@SUM(A1)", "\tthing", "＝1+1"]
)
def test_csv_formula_escape(value):
    assert safe_csv_cell(value) == "'" + value


def test_formats_and_exact_amount(repo):
    data = sample()
    receipt_id = repo.save(
        data, categories(data), digest("one"), notes='=HYPERLINK("x")'
    )
    records = [repo.get(receipt_id)]
    result = json.loads(json_export(records))
    assert result[0]["fields"]["grand_total"]["value"] == "34.60"
    assert result[0]["items"][1]["categorization"]["manual"]
    csv_rows = list(
        csv.DictReader(io.StringIO(csv_export(records).decode("utf-8-sig")))
    )
    assert csv_rows[0]["notes"].startswith("'=")
    assert csv_rows[0]["grand_total"] == "34.60"
    assert safe_csv_cell("-3.20") == "-3.20"
    with ZipFile(io.BytesIO(xlsx_export(records))) as book:
        assert book.testzip() is None
        page = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
        assert all(cell.attrib["t"] == "inlineStr" for cell in page.findall(".//{*}c"))
        assert not page.findall(".//{*}f")
        assert {"34.60", '=HYPERLINK("x")'} <= {
            cell.text for cell in page.findall(".//{*}t")
        }


def test_real_ocr_to_storage(repo):
    from scripts.evaluate_extraction import SAMPLE, SAMPLE_DIR

    try:
        resolve_tesseract()
    except OCRSetupError:
        pytest.skip("Tesseract unavailable")
    image = acquire_file(SAMPLE_DIR / SAMPLE)
    before = image.original_bytes
    ocr = recognize(image.rgb)
    assert ocr.success
    data = replace(parse_receipt(ocr), confirmed=True)
    result = categorize_receipt(data, Classifier())
    id_ = repo.save(data, result.items, image.metadata.sha256)
    assert Repository(repo.path).get(id_).data.fields["grand_total"].value == Decimal(
        "635.50"
    )
    assert (
        len(Repository(repo.path).get(id_).data.items) == 2
        and image.original_bytes == before
    )
