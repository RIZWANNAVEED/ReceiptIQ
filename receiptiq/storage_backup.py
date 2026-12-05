"""SQLite snapshots and a validated, explicitly confirmed offline restore."""

import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal, DecimalException
from pathlib import Path
from time import monotonic

from receiptiq.storage_schema import (
    APPLICATION_ID,
    SCHEMA_VERSION,
    StorageError,
    configure,
    connect,
    identity,
    migrate,
)

MAX_BACKUP_BYTES = 128 * 1024 * 1024


def _copy(source, target):
    deadline = monotonic() + 15

    def progress(status, _remaining, _total):
        if status != sqlite3.SQLITE_DONE and monotonic() >= deadline:
            raise StorageError(
                "SQLite backup did not finish in time. Close other database activity and retry."
            )

    source.backup(target, pages=128, progress=progress, sleep=0.05)


def backup_filename(prefix="receiptiq"):
    return f"{prefix}-{datetime.now(timezone.utc):%Y%m%dT%H%M%S%fZ}.db"


def backup_bytes(path: Path) -> bytes:
    with connect(path) as source, closing(sqlite3.connect(":memory:")) as snapshot:
        pages = source.execute("PRAGMA page_count").fetchone()[0]
        size = source.execute("PRAGMA page_size").fetchone()[0]
        if pages * size > MAX_BACKUP_BYTES:
            raise StorageError(
                "This database exceeds the 128 MiB backup download limit."
            )
        _copy(source, snapshot)
        return snapshot.serialize()


def schema(connection):
    return [
        tuple(row)
        for row in connection.execute(
            "SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name"
        )
    ]


def validate_backup(connection):
    app_id, version = identity(connection)
    if app_id != APPLICATION_ID or not 1 <= version <= SCHEMA_VERSION:
        raise StorageError("The backup is not a supported ReceiptIQ schema version.")
    with closing(configure(sqlite3.connect(":memory:"))) as expected:
        migrate(expected, target=version)
        if schema(connection) != schema(expected):
            raise StorageError("The backup schema does not match ReceiptIQ.")
    if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise StorageError("The backup failed SQLite integrity validation.")
    if connection.execute("PRAGMA foreign_key_check").fetchone():
        raise StorageError("The backup contains invalid receipt/item relationships.")
    if version >= 3:
        from receiptiq.budgets import Budget

        for month, currency, category, amount, enabled in connection.execute(
            "SELECT month,currency,category,amount,enabled FROM monthly_budgets"
        ):
            try:
                Budget(month, currency, category, Decimal(amount), bool(enabled))
            except (ValueError, DecimalException) as exc:
                raise StorageError(
                    "The backup contains invalid monthly budget values."
                ) from exc


def restore_backup(live: Path, backup: Path, *, confirmed: bool = False) -> Path:
    """Restore to the configured live database while the application is stopped."""
    if not confirmed:
        raise StorageError(
            "Explicit confirmation is required before replacing saved receipts."
        )
    live, backup = live.resolve(), backup.resolve(strict=True)
    if not live.is_file():
        raise StorageError("Initialize the configured live database before restoring.")
    if not backup.is_file() or backup.samefile(live):
        raise StorageError("Choose a separate SQLite backup file.")
    if not 0 < backup.stat().st_size <= MAX_BACKUP_BYTES:
        raise StorageError("Backup is empty or exceeds the 128 MiB restore limit.")
    try:
        # Freeze and validate the exact snapshot that will be installed.
        with (
            closing(sqlite3.connect(backup.as_uri() + "?mode=ro", uri=True)) as source,
            closing(configure(sqlite3.connect(":memory:"))) as snapshot,
        ):
            _copy(source, snapshot)
            validate_backup(snapshot)
            # Upgrade old backups in memory before touching the destination.
            migrate(snapshot)
            validate_backup(snapshot)
            safety = live.with_name(backup_filename("before-restore"))
            with connect(live) as target:
                validate_backup(target)
                content = backup_bytes(live)
                with safety.open("xb") as file:
                    file.write(content)
                # SQLite's backup API writes one consistent destination transaction.
                _copy(snapshot, target)
                validate_backup(target)
            return safety
    except sqlite3.Error as exc:
        raise StorageError(
            "The backup could not be validated or restored. Check compatibility and stop the app first."
        ) from exc
