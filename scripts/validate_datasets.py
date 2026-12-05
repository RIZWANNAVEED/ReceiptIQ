"""Verify the frozen ReceiptIQ corpus and optionally reproduce its public statistics."""

import argparse
import sys
from pathlib import Path

from evaluation.dataset import (
    DATA,
    FROZEN,
    STATISTICS,
    DatasetError,
    json_bytes,
    load_manifest,
)
from evaluation.validation import validate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root", type=Path, default=DATA, help="Local dataset directory"
    )
    parser.add_argument("--manifest", type=Path, default=FROZEN)
    parser.add_argument("--print-stats", action="store_true")
    args = parser.parse_args()
    try:
        raw = load_manifest(args.manifest)
        result = validate(raw, args.root)
        for error in result.errors:
            print(f"ERROR {error}", file=sys.stderr)
        for warning in result.warnings:
            print(f"WARNING {warning}", file=sys.stderr)
        stats = json_bytes(result.statistics)
        if args.print_stats:
            print(stats.decode("utf-8"), end="")
        if (
            not result.errors
            and args.manifest.resolve() == FROZEN
            and stats != STATISTICS.read_bytes()
        ):
            raise DatasetError("Recomputed statistics differ from the frozen record.")
        print(
            f"{result.statistics['decoded_images']} decoded images; {len(result.errors)} errors; "
            f"{len(result.warnings)} warnings; {result.statistics['exact_duplicate_images']} duplicate images."
        )
        return int(bool(result.errors))
    except (DatasetError, OSError) as error:
        print(f"ERROR {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
