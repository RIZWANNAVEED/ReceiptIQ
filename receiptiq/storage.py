"""Transactional repository for confirmed expenses and their categorized items."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from receiptiq.categorization import (
    CategoryMatch,
    categorized_json,
    summarize_categories,
)
from receiptiq.category_rules import labels
from receiptiq.receipt_codec import decode_match, decode_receipt
from receiptiq.receipt_data import ReceiptData
from receiptiq.storage_schema import (
    StorageError,
    configured_path,
    connect,
    migrate,
    transaction,
)

FIELDS = (
    "merchant",
    "transaction_date",
    "transaction_time",
    "receipt_number",
    "currency",
    "payment_method",
    "subtotal",
    "tax",
    "discount",
    "service_charge",
    "grand_total",
)
SORT = {
    "date": "transaction_date",
    "created": "created_at",
    "merchant": "merchant COLLATE NOCASE",
    "amount": "grand_total COLLATE DECIMAL_AMOUNT",
}
MAX_PAGE = 100
EXPORT_RECORD_LIMIT = 250
EXPORT_ITEM_LIMIT = 5000
EXPORT_BYTES_LIMIT = 8 * 1024 * 1024


@dataclass(frozen=True)
class Filters:
    search: str = ""
    category: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    amount_min: Decimal | None = None
    amount_max: Decimal | None = None
    currency: str | None = None
    payment: str = ""
    confirmed: bool | None = None
    sort: str = "created"
    descending: bool = True


@dataclass(frozen=True)
class Duplicate:
    id: int
    merchant: str | None
    transaction_date: str | None
    grand_total: str | None
    currency: str | None
    kind: str
    reason: str


class DuplicateError(StorageError):
    def __init__(self, matches):
        super().__init__("An exact or possible duplicate already exists.")
        self.matches = matches


@dataclass(frozen=True)
class StoredReceipt:
    id: int
    revision: int
    image_sha256: str
    notes: str
    created_at: str
    updated_at: str
    data: ReceiptData
    categories: tuple[CategoryMatch, ...]


def fold(text):
    return " ".join(unicodedata.normalize("NFKC", str(text or "")).casefold().split())


def _stamp():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _plain(value):
    return (
        format(value, "f")
        if isinstance(value, Decimal)
        else value.isoformat()
        if hasattr(value, "isoformat")
        else value
    )


class Repository:
    def __init__(self, path: Path | None = None):
        self.path = Path(path).resolve() if path is not None else configured_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with connect(self.path) as connection:
            migrate(connection)

    def duplicate_matches(
        self, data: ReceiptData, image_sha256: str
    ) -> tuple[Duplicate, ...]:
        with connect(self.path) as connection:
            return self._duplicates(connection, data, image_sha256)

    @staticmethod
    def _duplicates(connection, data, digest):
        head = "SELECT id,merchant,transaction_date,grand_total,currency FROM receipts"
        records = connection.execute(
            head + " WHERE image_sha256=? ORDER BY id DESC LIMIT 10", (digest,)
        ).fetchall()
        exact = [
            Duplicate(
                *row, "Exact image duplicate", "The original image SHA-256 matches."
            )
            for row in records
        ]
        merchant, day, total, currency, number = (
            data.fields[key].value
            for key in (
                "merchant",
                "transaction_date",
                "grand_total",
                "currency",
                "receipt_number",
            )
        )
        if not (fold(merchant) and day and total is not None and currency):
            return tuple(exact)
        candidates = connection.execute(
            head
            + """ WHERE merchant_key=? AND transaction_date=? AND currency=?
            AND grand_total COLLATE DECIMAL_AMOUNT=? AND image_sha256<>?
            AND (?='' OR number_key='' OR number_key=?)
            ORDER BY id DESC LIMIT 10""",
            (
                fold(merchant),
                day.isoformat(),
                currency,
                _plain(total),
                digest,
                fold(number),
                fold(number),
            ),
        )
        possible = [
            Duplicate(
                *row,
                "Possible transaction duplicate",
                "Merchant, date, currency and total match. Printed receipt numbers do not conflict.",
            )
            for row in candidates
        ]
        return tuple((*exact, *possible))

    @staticmethod
    def _prepare(data, matches, digest, notes):
        if not data.confirmed:
            raise StorageError("Confirm the reviewed receipt before saving.")
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise StorageError("The original image hash is invalid.")
        if (
            len(notes) > 4000
            or len(data.items) > 500
            or len(matches) != len(data.items)
        ):
            raise StorageError(
                "Check receipt size, note length and item category assignments."
            )
        for field in (
            *data.fields.values(),
            *(
                getattr(item, name)
                for item in data.items
                for name in ("quantity", "unit_price", "line_total")
            ),
        ):
            if isinstance(field.value, Decimal) and not field.value.is_finite():
                raise StorageError("Financial values must be finite decimals.")
        for item, match in zip(data.items, matches, strict=True):
            if (
                item.description.value != match.description
                or match.category not in labels()
            ):
                raise StorageError(
                    "An item does not have a valid category assignment for its current description."
                )
        summary = summarize_categories(data, matches)
        payload = json.loads(categorized_json(data, summary))
        items = payload.pop("items")
        payload.pop("category_summary")
        values = (
            *(_plain(data.fields[name].value) for name in FIELDS),
            fold(data.fields["merchant"].value),
            fold(data.fields["receipt_number"].value),
            digest,
            data.source,
            int(data.confirmed),
            summary.dominant,
            notes,
            json.dumps(payload, ensure_ascii=False, allow_nan=False),
        )
        return values, items

    @staticmethod
    def _insert_items(connection, receipt_id, items):
        params = []
        for position, item in enumerate(items):
            category = item["categorization"]
            source = (
                "manual"
                if category["manual"]
                else (category["matched"] or {}).get("source", "unresolved")
            )
            params.append(
                (
                    receipt_id,
                    position,
                    *(
                        item[name]["value"]
                        for name in (
                            "description",
                            "quantity",
                            "unit_price",
                            "line_total",
                        )
                    ),
                    category["category"],
                    source,
                    category["status"],
                    int(category["manual"]),
                    category["explanation"],
                    json.dumps(item, ensure_ascii=False, allow_nan=False),
                )
            )
        connection.executemany(
            """INSERT INTO receipt_items
            (receipt_id,position,description,quantity,unit_price,line_total,category,category_source,status,manual,explanation,item_json)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            params,
        )

    def save(
        self,
        data: ReceiptData,
        matches: tuple[CategoryMatch, ...],
        image_sha256: str,
        *,
        notes: str = "",
        acknowledged: tuple[int, ...] = (),
    ) -> int:
        return self.save_batch(
            ((data, matches, image_sha256, notes),), acknowledged=acknowledged
        )[0]

    def save_batch(self, entries, *, acknowledged: tuple[int, ...] = ()) -> list[int]:
        """Commit a batch as one unit, checking duplicates under the writer lock."""
        prepared = [
            (data, digest, *self._prepare(data, matches, digest, notes))
            for data, matches, digest, notes in entries
        ]
        ids = []
        columns = (
            *FIELDS,
            "merchant_key",
            "number_key",
            "image_sha256",
            "ocr_source",
            "confirmed",
            "dominant",
            "notes",
            "review_json",
            "created_at",
            "updated_at",
        )
        placeholders = ",".join("?" for _ in columns)
        statement = (
            f"INSERT INTO receipts ({','.join(columns)}) VALUES ({placeholders})"
        )
        with connect(self.path) as connection, transaction(connection, write=True):
            for data, digest, values, items in prepared:
                matches = self._duplicates(connection, data, digest)
                if matches and {match.id for match in matches} != set(acknowledged):
                    raise DuplicateError(matches)
                now = _stamp()
                receipt_id = connection.execute(
                    statement, (*values, now, now)
                ).lastrowid
                self._insert_items(connection, receipt_id, items)
                ids.append(receipt_id)
        return ids

    def get(self, receipt_id: int) -> StoredReceipt:
        with connect(self.path) as connection, transaction(connection):
            return self._get(connection, receipt_id)

    @staticmethod
    def _get(connection, receipt_id: int) -> StoredReceipt:
        record = connection.execute(
            "SELECT * FROM receipts WHERE id=?", (receipt_id,)
        ).fetchone()
        if record is None:
            raise StorageError("This receipt is no longer available.")
        items = [
            json.loads(row[0])
            for row in connection.execute(
                "SELECT item_json FROM receipt_items WHERE receipt_id=? ORDER BY position",
                (receipt_id,),
            )
        ]
        return StoredReceipt(
            receipt_id,
            record["revision"],
            record["image_sha256"],
            record["notes"],
            record["created_at"],
            record["updated_at"],
            decode_receipt(json.loads(record["review_json"]), items),
            tuple(decode_match(item["categorization"]) for item in items),
        )

    def update(
        self,
        stored: StoredReceipt,
        data: ReceiptData,
        matches: tuple[CategoryMatch, ...],
        notes: str,
    ) -> None:
        values, items = self._prepare(data, matches, stored.image_sha256, notes)
        columns = (
            *FIELDS,
            "merchant_key",
            "number_key",
            "image_sha256",
            "ocr_source",
            "confirmed",
            "dominant",
            "notes",
            "review_json",
            "updated_at",
        )
        set_columns = ",".join(f"{key}=?" for key in columns)
        with connect(self.path) as connection, transaction(connection, write=True):
            result = connection.execute(
                f"UPDATE receipts SET {set_columns},revision=revision+1 WHERE id=? AND revision=?",
                (*values, _stamp(), stored.id, stored.revision),
            )
            if result.rowcount != 1:
                raise StorageError("This receipt changed. Reload it before editing.")
            connection.execute(
                "DELETE FROM receipt_items WHERE receipt_id=?", (stored.id,)
            )
            self._insert_items(connection, stored.id, items)

    def delete(
        self, receipt_id: int, revision: int, *, confirmed: bool = False
    ) -> None:
        if not confirmed:
            raise StorageError("Confirm deletion of the selected receipt.")
        with connect(self.path) as connection, transaction(connection, write=True):
            result = connection.execute(
                "DELETE FROM receipts WHERE id=? AND revision=?", (receipt_id, revision)
            )
            if result.rowcount != 1:
                raise StorageError(
                    "The receipt changed or was removed. Reload history."
                )

    def list(
        self, filters: Filters = Filters(), *, limit: int = 25, offset: int = 0
    ) -> tuple[list[dict], int]:
        if not 1 <= limit <= MAX_PAGE or offset < 0 or filters.sort not in SORT:
            raise StorageError("Invalid history page or sort.")
        base, params, sort = self._history_query(filters)
        order = sort + " LIMIT ? OFFSET ?"
        with connect(self.path) as connection, transaction(connection):
            count = connection.execute("SELECT COUNT(*)" + base, params).fetchone()[0]
            rows = connection.execute(
                """SELECT r.id,r.merchant,r.transaction_date,r.receipt_number,r.grand_total,r.currency,
                r.dominant,r.confirmed,r.created_at,r.updated_at,r.payment_method,
                (SELECT COUNT(*) FROM receipt_items i WHERE i.receipt_id=r.id) AS item_count"""
                + base
                + order,
                (*params, limit, offset),
            )
            return [dict(row) for row in rows], count

    @staticmethod
    def _history_query(filters):
        if (
            filters.date_from
            and filters.date_to
            and filters.date_from > filters.date_to
        ):
            raise StorageError(
                "The start date must be before or equal to the end date."
            )
        if any(
            value is not None and not value.is_finite()
            for value in (filters.amount_min, filters.amount_max)
        ):
            raise StorageError("Amount filters must be finite.")
        if (
            filters.amount_min is not None
            and filters.amount_max is not None
            and filters.amount_min > filters.amount_max
        ):
            raise StorageError("Minimum amount must be at most the maximum amount.")
        where, params = [], []
        if search := fold(filters.search):
            where.append("""(instr(r.merchant_key,?)>0 OR instr(r.number_key,?)>0 OR EXISTS
                (SELECT 1 FROM receipt_items i WHERE i.receipt_id=r.id AND instr(lower(i.description),?)>0))""")
            params.extend((search, search, search))
        if filters.category:
            where.append(
                "EXISTS (SELECT 1 FROM receipt_items i WHERE i.receipt_id=r.id AND i.category=?)"
            )
            params.append(filters.category)
        for column, operator, value in (
            ("transaction_date", ">=", filters.date_from),
            ("transaction_date", "<=", filters.date_to),
            ("grand_total COLLATE DECIMAL_AMOUNT", ">=", filters.amount_min),
            ("grand_total COLLATE DECIMAL_AMOUNT", "<=", filters.amount_max),
            ("currency", "=", filters.currency),
            ("confirmed", "=", filters.confirmed),
        ):
            if value is not None:
                where.append(f"r.{column}{operator}?")
                params.append(_plain(value))
        if filters.payment.strip():
            where.append("lower(r.payment_method)=lower(?)")
            params.append(filters.payment.strip())
        base = " FROM receipts r" + (" WHERE " + " AND ".join(where) if where else "")
        direction = "DESC" if filters.descending else "ASC"
        order = (
            f" ORDER BY {SORT[filters.sort]} {direction} NULLS LAST,r.id {direction}"
        )
        return base, params, order

    def export_records(
        self,
        filters: Filters,
        *,
        limit: int = 25,
        offset: int = 0,
        all_matches: bool = False,
    ) -> list[StoredReceipt]:
        """Read one bounded export snapshot, with an upfront serialized-size check."""
        if filters.sort not in SORT or not 1 <= limit <= MAX_PAGE or offset < 0:
            raise StorageError("Invalid export page or sort.")
        base, params, order = self._history_query(filters)
        with connect(self.path) as connection, transaction(connection):
            ids = [
                row[0]
                for row in connection.execute(
                    "SELECT r.id" + base + order + " LIMIT ? OFFSET ?",
                    (
                        *params,
                        EXPORT_RECORD_LIMIT + 1 if all_matches else limit,
                        0 if all_matches else offset,
                    ),
                )
            ]
            if len(ids) > EXPORT_RECORD_LIMIT:
                raise StorageError(
                    "More than 250 receipts match. Narrow the filters or export the current page."
                )
            if not ids:
                return []
            slots = ",".join("?" for _ in ids)
            receipts_size = connection.execute(
                f"SELECT coalesce(sum(length(CAST(review_json AS BLOB))+length(CAST(notes AS BLOB))),0) FROM receipts WHERE id IN ({slots})",
                ids,
            ).fetchone()[0]
            items_size, items_count = connection.execute(
                f"SELECT coalesce(sum(length(CAST(item_json AS BLOB))),0),count(*) FROM receipt_items WHERE receipt_id IN ({slots})",
                ids,
            ).fetchone()
            if (
                receipts_size + items_size > EXPORT_BYTES_LIMIT
                or items_count > EXPORT_ITEM_LIMIT
            ):
                raise StorageError(
                    "This selection exceeds the export size limit. Narrow the filters or use the database backup."
                )
            return [self._get(connection, receipt_id) for receipt_id in ids]

    def integrity(self) -> bool:
        with connect(self.path) as connection:
            return (
                connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
                and not connection.execute("PRAGMA foreign_key_check").fetchone()
            )
