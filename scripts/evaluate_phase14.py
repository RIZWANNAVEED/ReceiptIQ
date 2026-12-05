"""Compare Phase 14 against frozen Phase 13 evidence on the same local receipts."""

import argparse
import json
import os
from collections import Counter
from dataclasses import replace
from time import perf_counter_ns

from evaluation.dataset import DATA, ROOT, DatasetError, json_bytes
from evaluation.scientific_config import GROUPS, SEED, group_of, load_frozen
from evaluation.scientific_metrics import (
    change_counts,
    classification_summary,
    distribution,
    extraction_record,
    geometry_summary,
    measure_geometry,
    missing_ocr,
    ocr_record,
    summarize_extraction,
    summarize_ocr,
)
from evaluation.scientific_run import (
    RunStore,
    _category_pairs,
    _parsed_result,
    check_record,
)
from evaluation.validation import iter_media
from receiptiq.acquisition import acquire_bytes
from receiptiq.category_rules import labels
from receiptiq.ocr_candidates import CandidateScore, score_candidate
from receiptiq.receipt_parser import SUMMARY, TAIL
from receiptiq.recognition import OCRResult
from receiptiq.scan_automation import scan_automatically

ROOT_RUN = ROOT / "data" / "evaluation"
OUTPUT = ROOT / "evaluation" / "results" / "phase14-repeat-v1.json"


def quality_score(result: OCRResult) -> CandidateScore:
    """Reward distinct readable lines and recognized totals alongside engine confidence."""
    baseline = score_candidate(result)
    if not result.success or not result.words:
        return baseline
    readable = {
        line.text.casefold().strip()
        for line in result.lines
        if sum(character.isalnum() for character in line.text) >= 4
    }
    plausible_total = any(
        (match := SUMMARY.fullmatch(line.text.strip()))
        and match["label"].casefold()
        in (
            "total",
            "total amount",
            "grand total",
            "net total",
            "amount due",
            "total payable",
        )
        and TAIL.fullmatch(match["rest"])
        for line in result.lines
    )
    line_coverage = min(len(readable) / 14, 1.0)
    score = 0.78 * baseline.score + 0.15 * line_coverage + 0.07 * plausible_total
    return replace(baseline, score=score)


def run_one(sample, content, reference):
    started = perf_counter_ns()
    image = acquire_bytes(content, f"{sample.sample_id}.{sample.image.format.lower()}")
    scan = scan_automatically(image)
    elapsed = (perf_counter_ns() - started) / 1e6
    truth = reference["ocr"]["reference_text"]["value"]
    if scan.result:
        result = ocr_record(scan.result, truth)
    else:
        status = (
            "error"
            if any(result.errors for result, _ in scan.comparison.results)
            else "empty"
        )
        result = missing_ocr(truth, status, "No recognized candidate.")
    comparable = [
        candidate for candidate, _ in scan.comparison.results if candidate.success
    ]
    experimental_selection = max(
        comparable, key=lambda row: quality_score(row).score, default=None
    )
    experimental = (
        ocr_record(experimental_selection, truth) if experimental_selection else result
    )
    parsed = _parsed_result(scan.data) if scan.data else None
    extraction = extraction_record(parsed, reference)
    classification = _category_pairs(
        reference, parsed, scan.categories.items if scan.categories else (), extraction
    )
    return {
        "ocr": result,
        "experimental_rank_same_inputs": experimental,
        "geometry": measure_geometry(
            scan.geometry,
            reference["geometry"],
            (sample.image.width, sample.image.height),
        ),
        "extraction": extraction,
        "classification": classification,
        "elapsed_ms": elapsed,
        "selected": scan.result.source if scan.result else None,
        "attempts": len(scan.comparison.results),
    }


def score(row, key):
    return row["score"][key] if row["score"] else None


def aggregate(rows):
    baseline, improved = zip(*rows, strict=True)
    before = [r["arms"]["production"] for r in baseline]
    after = [r["ocr"] for r in improved]
    same = [r["experimental_rank_same_inputs"] for r in improved]
    report = {
        "images": len(rows),
        "phase13_fixed": {
            "ocr": summarize_ocr(before),
            "geometry": geometry_summary([r["geometry"] for r in baseline]),
            "extraction": summarize_extraction(
                [r["extraction"]["production"] for r in baseline]
            ),
            "latency_ms": distribution(
                r["pipeline"]["timings_ms"]["end_to_end"] for r in baseline
            ),
        },
        "phase14_quick": {
            "ocr": summarize_ocr(after),
            "geometry": geometry_summary([r["geometry"] for r in improved]),
            "extraction": summarize_extraction([r["extraction"] for r in improved]),
            "latency_ms": distribution(r["elapsed_ms"] for r in improved),
            "sources": dict(Counter(r["selected"] or "no_selection" for r in improved)),
            "candidate_attempts": sum(r["attempts"] for r in improved),
        },
        "experimental_rank_same_phase14_inputs": summarize_ocr(same),
        "paired_vs_phase13_fixed": {
            metric: change_counts(
                (score(a, metric), score(b, metric))
                for a, b in zip(before, after, strict=True)
            )
            for metric in ("cer", "wer")
        },
        "paired_vs_experimental_rank": {
            metric: change_counts(
                (score(a, metric), score(b, metric))
                for a, b in zip(same, after, strict=True)
            )
            for metric in ("cer", "wer")
        },
    }
    for name, source in (("phase13_fixed", baseline), ("phase14_quick", improved)):
        report[name]["classification"] = {
            mode: classification_summary(
                [pair for row in source for pair in row["classification"][mode]],
                labels(),
            )
            for mode in ("clean", "conditional", "end_to_end")
        }
    return report


def run(groups):
    import cv2

    os.environ["OMP_THREAD_LIMIT"] = "1"
    os.environ["OMP_NUM_THREADS"] = "1"
    cv2.setNumThreads(1)
    cv2.setRNGSeed(SEED)
    evidence = ROOT_RUN / "phase13-v1"
    old = RunStore(evidence, json.loads((evidence / "identity.json").read_bytes()))
    _, samples = load_frozen()
    selected = [sample for sample in samples if group_of(sample) in groups]
    target = ROOT_RUN / "phase14-repeat-v1"
    target.mkdir(exist_ok=True, parents=True)
    measures = {group: [] for group in groups}
    for index, (sample, content) in enumerate(iter_media(selected, DATA), 1):
        reference = check_record(content, sample, DATA)
        baseline = old.read("samples", sample.sample_id)
        if baseline is None:
            raise DatasetError("Phase 13 sample checkpoint is missing.")
        updated = run_one(sample, content, reference)
        temporary = target / (sample.sample_id + ".part")
        temporary.write_bytes(json_bytes(updated))
        temporary.replace(temporary.with_suffix(".json"))
        measures[group_of(sample)].append((baseline, updated))
        if index % 10 == 0 or index == len(selected):
            print(f"{index}/{len(selected)} receipts measured.", flush=True)
    report = {
        "protocol": "phase14-repeat-v1",
        "baseline_application": "dfe085a90ff9143282f0b650ff21e8190052ade7",
        "phase13_evidence_commit": "62e9c316d1b3d936137d02136837c079e5b04d7c",
        "source_manifest": "phase12-v1",
        "design": "Paired development and repeated Phase 12 evaluation with previously examined fixtures.",
        "groups": {group: aggregate(rows) for group, rows in measures.items()},
    }
    path = (
        OUTPUT if set(groups) == set(GROUPS) else target / f"{groups[0]}-aggregate.json"
    )
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(json_bytes(report))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", choices=GROUPS)
    args = parser.parse_args()
    report = run((args.group,) if args.group else GROUPS)
    for group, values in report["groups"].items():
        print(
            group,
            "OCR baseline/current CER",
            values["phase13_fixed"]["ocr"]["cer"]["mean"],
            values["phase14_quick"]["ocr"]["cer"]["mean"],
            "experimental rank CER",
            values["experimental_rank_same_phase14_inputs"]["cer"]["mean"],
            flush=True,
        )


if __name__ == "__main__":
    main()
