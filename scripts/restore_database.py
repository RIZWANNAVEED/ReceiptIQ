"""Offline restore command. Stop Streamlit before invoking."""

import argparse
from pathlib import Path

from receiptiq.storage_backup import restore_backup
from receiptiq.storage_schema import StorageError, configured_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    parser.add_argument(
        "--confirm-replace",
        action="store_true",
        help="Replace records in the configured database.",
    )
    args = parser.parse_args()
    if not args.confirm_replace:
        parser.error(
            "Restore replaces existing records. Stop Streamlit, then use --confirm-replace."
        )
    try:
        safety = restore_backup(configured_path(), args.backup, confirmed=True)
    except (StorageError, OSError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"Restored the database. Safety backup saved to {safety}.")


if __name__ == "__main__":
    main()
