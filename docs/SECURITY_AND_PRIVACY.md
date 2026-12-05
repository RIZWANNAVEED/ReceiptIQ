# Security and privacy

Images and OCR are processed locally. The server binds to loopback and disables Streamlit usage telemetry. Supported image content is validated before decoding. File limits, dimension and decompression safeguards apply. Original bytes remain in session memory. Temporary OCR files are created under ignored project tooling and cleaned after execution. Git excludes private ledgers, private OCR data, exports, and restricted datasets.

SQLite operations bind user values. Save and deletion require explicit user actions. Duplicate warnings identify exact image hashes and possible transaction duplicates. CSV protects formula-like text, spreadsheet output types text appropriately, and printable HTML escapes data. User-controlled Markdown displays use literal escaping where applied. Validated backups and offline restore preserve a safety copy. Budget schema v3 and compatible older backups are checked by isolated database tests.

The project uses local unencrypted SQLite files and backups. The host’s account, disk and file controls determine access. Security checks are implementation tests and review, without formal penetration or certification claims. Avoid sharing private exports, backup files, receipt screenshots or controlled CORD assets. [Storage details](sqlite-expense-management.md) · [Testing](TESTING_SUMMARY.md)
