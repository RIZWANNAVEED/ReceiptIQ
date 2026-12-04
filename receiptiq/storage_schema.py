"""SQLite connection lifecycle and forward-only ReceiptIQ migrations."""

import os
import sqlite3
from contextlib import closing, contextmanager
from decimal import Decimal
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[1] / "data" / "private" / "receiptiq.db"
APPLICATION_ID = 0x52495138
SCHEMA_VERSION = 3
MIGRATIONS = (
    (
        """CREATE TABLE receipts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, merchant TEXT, merchant_key TEXT,
        transaction_date TEXT, transaction_time TEXT, receipt_number TEXT, number_key TEXT,
        currency TEXT, payment_method TEXT, subtotal TEXT, tax TEXT, discount TEXT,
        service_charge TEXT, grand_total TEXT, image_sha256 TEXT NOT NULL CHECK(length(image_sha256)=64),
        ocr_source TEXT NOT NULL, confirmed INTEGER NOT NULL CHECK(confirmed IN (0,1)),
        dominant TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
        revision INTEGER NOT NULL DEFAULT 1, review_json TEXT NOT NULL CHECK(json_valid(review_json))
        ) STRICT""",
        """CREATE TABLE receipt_items (
        id INTEGER PRIMARY KEY, receipt_id INTEGER NOT NULL REFERENCES receipts(id) ON DELETE CASCADE,
        position INTEGER NOT NULL CHECK(position>=0), description TEXT NOT NULL,
        quantity TEXT, unit_price TEXT, line_total TEXT, category TEXT NOT NULL, category_source TEXT NOT NULL,
        status TEXT NOT NULL, manual INTEGER NOT NULL CHECK(manual IN (0,1)), explanation TEXT NOT NULL,
        item_json TEXT NOT NULL CHECK(json_valid(item_json)), UNIQUE(receipt_id, position)
        ) STRICT""",
        "CREATE INDEX receipts_hash_idx ON receipts(image_sha256)",
        "CREATE INDEX receipts_date_idx ON receipts(transaction_date, id)",
        "CREATE INDEX receipts_created_idx ON receipts(created_at, id)",
        "CREATE INDEX receipts_merchant_idx ON receipts(merchant COLLATE NOCASE, id)",
        "CREATE INDEX receipts_match_idx ON receipts(merchant_key, transaction_date, currency, grand_total)",
        "CREATE INDEX items_category_idx ON receipt_items(category, receipt_id)",
    ),
    ("ALTER TABLE receipts ADD COLUMN notes TEXT NOT NULL DEFAULT ''",),
    (
        """CREATE TABLE monthly_budgets (
        month TEXT NOT NULL, currency TEXT NOT NULL, category TEXT NOT NULL,
        amount TEXT NOT NULL, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
        PRIMARY KEY(month, currency, category)
        ) STRICT""",
    ),
)


class StorageError(ValueError):
    """A storage operation cannot proceed safely."""


def configured_path() -> Path:
    return (
        Path(os.environ.get("RECEIPTIQ_DB_PATH") or DEFAULT_PATH).expanduser().resolve()
    )


def decimal_compare(left: str, right: str) -> int:
    left_amount, right_amount = Decimal(left), Decimal(right)
    return (left_amount > right_amount) - (left_amount < right_amount)


def configure(connection: sqlite3.Connection) -> sqlite3.Connection:
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA trusted_schema=OFF")
    connection.execute("PRAGMA busy_timeout=5000")
    connection.create_collation("DECIMAL_AMOUNT", decimal_compare)
    return connection


@contextmanager
def connect(path: Path, *, readonly: bool = False):
    # Each operation owns its connection. A context-managed connection alone
    # would commit/rollback but would leave the underlying connection open.
    target = path.resolve().as_uri() + "?mode=ro" if readonly else path
    with closing(sqlite3.connect(target, timeout=5, uri=readonly)) as connection:
        yield configure(connection)


@contextmanager
def transaction(connection: sqlite3.Connection, *, write: bool = False):
    connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
    with connection:
        yield


def identity(connection):
    return (
        connection.execute("PRAGMA application_id").fetchone()[0],
        connection.execute("PRAGMA user_version").fetchone()[0],
    )


def migrate(connection: sqlite3.Connection, *, target: int = SCHEMA_VERSION) -> None:
    """Initialize empty files and apply known upgrades atomically."""
    app_id, version = identity(connection)
    if type(target) is not int or not 1 <= target <= SCHEMA_VERSION:
        raise StorageError("Unsupported target database version.")
    if (app_id, version) == (APPLICATION_ID, target):
        return
    with transaction(connection, write=True):
        app_id, version = identity(connection)
        if (app_id, version) == (0, 0):
            if connection.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone():
                raise StorageError(
                    "The selected database already belongs to a different application."
                )
            connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
        elif app_id != APPLICATION_ID or not 1 <= version <= target:
            raise StorageError(
                "Unsupported ReceiptIQ database version. Keep a backup and choose a compatible file."
            )
        for index in range(version, target):
            for statement in MIGRATIONS[index]:
                connection.execute(statement)
            connection.execute(f"PRAGMA user_version={index + 1}")
