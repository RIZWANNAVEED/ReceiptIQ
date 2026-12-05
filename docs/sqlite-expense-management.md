# SQLite expense management

After confirming a reviewed receipt, select **Save confirmed receipt**. The saved receipt number appears below the review. Open **Expense History** to search, filter, sort, inspect and edit saved records. Exports cover the current 25-receipt page or a bounded all-matching selection. A database backup contains the full database.

The default database is `data/private/receiptiq.db`, relative to the project. Set `RECEIPTIQ_DB_PATH` before starting Streamlit to use a different local database. ReceiptIQ saves the confirmed fields, items, categories, original image hash, raw OCR text and provenance. Images and their bytes remain session data. The SQLite database, local settings and backup files should be treated as private financial records.

## Architecture and viva concepts

| Concept | What it does in ReceiptIQ | Example, benefit and limit |
| --- | --- | --- |
| Database and SQLite | A database gives reviewed expenses durable, queryable storage. SQLite runs in the app process and stores its database in a local file. Python's built-in `sqlite3` provides connections and transactions. | An expense is available after restarting Streamlit. MySQL and PostgreSQL typically run as separate servers and can support more simultaneous writers. Local SQLite suits the current single-computer workflow. |
| Tables, rows and columns | `storage_schema.py` defines `receipts`, `receipt_items` and the independent `monthly_budgets` table. Receipt rows store searchable fields, timestamps, hash, confirmation, notes and receipt-level evidence. Item rows store their order, description, quantity, amounts, category, explanation and item evidence. | One receipt can have multiple item rows. JSON columns preserve rich provenance without adding many small tables. Queryable columns support history views without decoding every row. |
| Primary and foreign keys | `receipts.id` identifies a receipt. `receipt_items.receipt_id` references it. The position is unique per receipt. Foreign keys are enabled on every connection. | Deleting a receipt cascades to its items. Other receipts are independent. Receipt IDs use AUTOINCREMENT so the app does not reuse a deleted receipt ID in the same database. |
| Normalization | The one-to-many relationship keeps item facts outside the receipt header. Category IDs reference the central taxonomy in the application. | Editing a receipt note does not require changing its item's category. Structured evidence mirrors a few queryable fields for lossless export. Repository transactions keep both representations in step. |
| CRUD and queries | `storage.Repository` implements create, read, update and delete. The history page passes search and filter values as parameters. Fixed choices select SQL identifiers and sort direction. | Search can find printed identifiers, merchant names and item descriptions. Binding keeps apostrophes and SQL-like text as ordinary search input. |
| Transactions and ACID | Writes use one transaction with an immediate writer lock. Atomicity commits all rows or rolls them back together. Consistency enforces schema relationships. Isolation keeps other operations from reading a partially written receipt. Durability keeps committed changes after the app exits. | If an item write fails after the header was written, the entire receipt rolls back. Concurrent edits check a revision, so a stale form cannot replace newer changes. Connections close after each repository operation. |
| Journaling and integrity | The default SQLite rollback journal avoids persistent WAL sidecars. Connections use a five-second busy timeout, foreign keys and disabled trusted schema. Backups use SQLite's snapshot API. | Multiple readers can use the file. Writes serialize briefly. Integrity checks and restore validation help detect corrupt files. The database relies on local filesystem access controls. |
| Dates and amounts | Printed dates and times use ISO string formats. Insert and update timestamps use UTC with offsets. Amounts use Decimal strings in TEXT columns and a Decimal collation for amount range and sorting. | `34.60` retains both decimal places. Unknown values stay NULL. Amount filters operate on printed currency units. Filter by currency when comparing financial amounts across records. |
| Indexes and pagination | The schema indexes hash, dates, creation time, merchant, a transaction fingerprint, category and the unique receipt/position key. Page size is bounded and sorting is deterministic by receipt ID as a secondary key. | Exact hash lookup uses the covering hash index. Substring searches and Decimal sorting can scan records. See the measured benchmark for the local timings. |
| Migrations | SQLite application ID identifies ReceiptIQ. `user_version` tracks schema versions. Version 1 creates the core tables, version 2 adds notes and version 3 adds monthly budgets. Initialization can run repeatedly. | A version 1 database retains existing rows during the upgrade. An unrelated or newer schema is refused. Keep a backup before upgrading structure. |
| Duplicate detection | SHA-256 over the original bytes identifies an exact image duplicate. Merchant, printed date, currency and total identify a possible transaction duplicate when receipt numbers do not conflict. The repository checks again inside the save transaction. | A renamed copy still matches exactly. Two same-day purchases of the same total can produce a possible match. Review the listed existing records or explicitly acknowledge the duplicate. |
| Editing and deletion | The history form uses the reviewed field model, preserves OCR evidence and recalculates arithmetic. Saved categories remain stable on read and can be manually edited or explicitly reclassified. Deletion requires confirmation for the selected ID and revision. | A price change updates category summaries. Manually assigned categories survive rule replay. Confirmed deletion affects only the database record and its items. |
| Data export and privacy | CSV exposes receipt and item tables, Excel provides two worksheets, and JSON includes evidence and the category summary. Formula-like text is neutralized in CSV. Excel uses explicit text cells to preserve identifiers and amounts. | Financial values remain exact strings in JSON and text cells in Excel. Treat exports and backups as private. Keep them outside version control. |

## Backup and offline restore

In **Expense History**, open **Export current page and database backup**. Select **Prepare database backup**, then download the dated SQLite snapshot. The snapshot covers committed records. The download is limited to 128 MiB.

To restore, stop Streamlit and verify that `RECEIPTIQ_DB_PATH` points to the intended ReceiptIQ database. Then run:

```powershell
uv run --locked --offline python -m scripts.restore_database "E:\backups\receiptiq-example.db" --confirm-replace
```

The command accepts a separate SQLite backup file with the current compatible schema. It checks application ID, version, schema, integrity and foreign keys before changing the live database. It creates a timestamped **before-restore** snapshot beside the live file and then uses SQLite's backup API for replacement. Restart the app and inspect Expense History. Keep the safety copy until you have checked the restored records. Restoration replaces the receipts and items in the configured database.

## Viva questions

- **Why use SQLite here?** The data is local and relational. A small embedded database avoids server deployment and supports durable transactions.
- **What prevents orphaned item rows?** The enforced foreign key and its cascade action.
- **Why are amounts stored as text?** Canonical Decimal strings preserve cents and trailing zeroes through storage and export. The Decimal collation compares their numeric values.
- **Why can duplicates be saved intentionally?** A transaction fingerprint is evidence of a possible duplicate. Equal merchant, date and total can arise from separate purchases.
- **What happens if an item insert fails?** The surrounding transaction rolls back its receipt and every item written in that transaction.
- **What keeps a history edit from overwriting a more recent edit?** The update compares both receipt ID and the stored revision.
- **Does a downloaded backup contain all records?** It snapshots the full configured database. CSV, Excel and JSON exports use the current filtered page.

[Actual local benchmark](phase8-performance.md)
