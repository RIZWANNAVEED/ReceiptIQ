"""Run the local Phase 13 evaluation against the approved frozen dataset."""

import argparse
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from time import perf_counter, process_time

import cv2

from evaluation.dataset import DATA, STATISTICS, DatasetError, json_bytes
from evaluation.scientific_config import (
    GROUPS,
    REPETITIONS,
    SEED,
    THREADS,
    environment,
    group_of,
    load_frozen,
    peak_working_set,
    ram_snapshot,
    repeat_panel,
    run_directory,
    settings,
    verify_application,
)
from evaluation.scientific_run import (
    RunStore,
    check_record,
    evaluate_sample,
    production,
    runner_identity,
)
from evaluation.validation import iter_media, validate

WARMUP = "dev-detection-perspective"
PKT = timezone(timedelta(hours=5))


def run(args):
    start = perf_counter()
    cpu = process_time()
    ram_before = ram_snapshot()
    started_at = datetime.now(PKT)
    os.environ["OMP_THREAD_LIMIT"] = str(THREADS)
    os.environ["OMP_NUM_THREADS"] = str(THREADS)
    cv2.setNumThreads(THREADS)
    cv2.setRNGSeed(SEED)
    verify_application()
    raw, samples = load_frozen()
    integrity = validate(raw, args.data_root)
    if integrity.errors or json_bytes(integrity.statistics) != STATISTICS.read_bytes():
        raise DatasetError(
            "The local corpus does not match the frozen integrity record."
        )
    runtime = environment()
    if "eng" not in runtime["installed_languages"]:
        raise DatasetError("The frozen English OCR language is unavailable.")
    groups = args.group or GROUPS
    selected = tuple(sample for sample in samples if group_of(sample) in groups)
    warm = next(sample for sample in samples if sample.sample_id == WARMUP)
    if args.development_smoke:
        selected = (warm,)
    panel = repeat_panel(samples)
    path = run_directory(args.run_id)
    path.mkdir(parents=True, exist_ok=True)
    lock = path / "run.lock"
    with lock.open("x", encoding="utf-8") as handle:
        handle.write(str(os.getpid()))
    try:
        store = RunStore(
            path,
            {
                "configuration": settings(samples),
                "environment": runtime,
                "runner_hashes": runner_identity(),
            },
        )
        original_size = store.bytes_used
        print(
            f"Run {args.run_id}; {len(selected)} images; configuration {store.key}",
            flush=True,
        )
        for _, content in iter_media((warm,), args.data_root):
            check_record(content, warm, args.data_root)
            if production(content, warm)[0]["status"] != "completed":
                raise DatasetError("The development warm-up pipeline did not complete.")
        added = 0
        for index, (sample, content) in enumerate(
            iter_media(selected, args.data_root), 1
        ):
            reference = check_record(content, sample, args.data_root)
            if store.read("samples", sample.sample_id) is None:
                store.publish(
                    "samples",
                    sample.sample_id,
                    evaluate_sample(content, sample, reference),
                )
                added += 1
            if index == 1 or index % 5 == 0 or index == len(selected):
                print(
                    f"{index}/{len(selected)} checkpoints validated; {perf_counter() - start:.1f}s",
                    flush=True,
                )
        repeated = 0
        if not args.development_smoke and not args.skip_repeats:
            repeated_samples = tuple(
                sample for sample in selected if sample.sample_id in panel
            )
            print(
                f"Warmed production repeats on {len(repeated_samples)} images.",
                flush=True,
            )
            for sample, content in iter_media(repeated_samples, args.data_root):
                check_record(content, sample, args.data_root)
                if store.read("repeats", sample.sample_id) is None:
                    rows = [production(content, sample)[0] for _ in range(REPETITIONS)]
                    store.publish(
                        "repeats",
                        sample.sample_id,
                        {"group": group_of(sample), "runs": rows},
                    )
                    repeated += len(rows)
        now = datetime.now(PKT)
        session = {
            "started_at": started_at.isoformat(),
            "finished_at": now.isoformat(),
            "wall_seconds": perf_counter() - start,
            "python_cpu_seconds_excludes_children": process_time() - cpu,
            "peak_python_working_set_bytes": peak_working_set(),
            "ram_start": ram_before,
            "ram_end": ram_snapshot(),
            "private_checkpoint_bytes": store.bytes_used,
            "new_checkpoint_bytes": store.bytes_used - original_size,
            "new_samples": added,
            "new_production_repetitions": repeated,
            "groups_requested": list(groups),
        }
        store._publish(
            path / f"session-{now.strftime('%Y%m%d-%H%M%S-%f')}.json",
            json_bytes(session),
        )
        print(
            f"Completed {added} new image checkpoints and {repeated} new production repeats.",
            flush=True,
        )
    finally:
        lock.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default="phase13-v1")
    parser.add_argument("--data-root", type=Path, default=DATA)
    parser.add_argument(
        "--group",
        choices=GROUPS,
        action="append",
        help="Run selected groups in an existing or new ID",
    )
    parser.add_argument(
        "--skip-repeats", action="store_true", help="Run the accuracy matrix only"
    )
    parser.add_argument(
        "--development-smoke",
        action="store_true",
        help="Run just one non-held-out fixture",
    )
    args = parser.parse_args()
    try:
        run(args)
    except (DatasetError, OSError, RuntimeError) as error:
        print(f"Evaluation stopped: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
