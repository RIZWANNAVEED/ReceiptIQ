"""Rebuild the frozen Phase 12 corpus from approved sources and local generators."""

import argparse
import json
import sys
from pathlib import Path

from evaluation.cord import download_cord, prepare_cord
from evaluation.dataset import (
    DATA,
    FROZEN,
    STATISTICS,
    VERSION,
    DatasetError,
    json_bytes,
    manifest,
    write_immutable,
)
from evaluation.development import prepare_development
from evaluation.synthetic import generate
from evaluation.validation import validate


def run(root: Path, *, get_cord=False):
    if get_cord:
        download_cord(root)
    local = generate(root)
    dev = prepare_development(root)
    cord, excluded = prepare_cord(root)
    return manifest((*dev, *local, *cord), excluded=excluded)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root", type=Path, default=DATA, help="Local dataset directory"
    )
    parser.add_argument(
        "--download-cord",
        action="store_true",
        help="Fetch only the pinned public test shard",
    )
    parser.add_argument(
        "--freeze",
        action="store_true",
        help="Create versioned evidence, or verify the existing bytes",
    )
    args = parser.parse_args()
    try:
        output = run(args.root, get_cord=args.download_cord)
        check = validate(output, args.root)
        if check.errors:
            for error in check.errors:
                print(f"ERROR {error}", file=sys.stderr)
            return 1
        for warning in check.warnings:
            print(f"WARNING {warning}", file=sys.stderr)
        contents, stats = json_bytes(output), json_bytes(check.statistics)
        if args.freeze:
            write_immutable(FROZEN.parent, FROZEN.name, contents)
            write_immutable(STATISTICS.parent, STATISTICS.name, stats)
        elif FROZEN.read_bytes() != contents or STATISTICS.read_bytes() != stats:
            raise DatasetError(
                "The rebuilt corpus differs from the frozen manifest or statistics."
            )
        write_immutable(args.root, f"manifests/{VERSION}.json", contents)
        write_immutable(args.root, f"manifests/{VERSION}.stats.json", stats)
        print(
            f"{VERSION}: {check.statistics['decoded_images']} decoded images; {len(output['excluded'])} exclusions."
        )
        return 0
    except (DatasetError, OSError, json.JSONDecodeError) as error:
        print(f"ERROR {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
