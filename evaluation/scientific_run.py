"""Run the frozen production functions and collect resumable private evidence."""

import json
import os
from pathlib import Path
from shutil import disk_usage
from time import perf_counter_ns

import cv2

from evaluation.dataset import ROOT, DatasetError, json_bytes
from evaluation.scientific_config import (
    ABLATIONS,
    ARMS,
    COMPARE,
    DESKEW_LIMITS,
    DETECT,
    FIXED,
    MIN_FREE,
    OCR,
    RUN_CAP,
    RUN_ROOT,
    fingerprint,
    group_of,
)
from evaluation.scientific_metrics import (
    EXTRA,
    extraction_record,
    measure_geometry,
    missing_ocr,
    ocr_record,
)
from receiptiq.acquisition import ImageValidationError, acquire_bytes
from receiptiq.categorization import Classifier, categorize_receipt
from receiptiq.detection import detect_receipt
from receiptiq.ocr_candidates import (
    CORRECTED,
    ORIGINAL,
    candidate_names,
    compare_candidates,
    generate_candidates,
)
from receiptiq.preprocessing import preprocess
from receiptiq.receipt_parser import parse_receipt
from receiptiq.recognition import recognize

STAGES = (
    "acquisition",
    "detection_preparation",
    "boundary_search",
    "perspective",
    "detection_total",
    "preprocessing",
    "ocr_invocation",
    "ocr_total",
    "parsing",
    "categorization",
    "end_to_end",
)
EXPECTED_ERRORS = (ValueError, OSError, ArithmeticError, cv2.error)


def elapsed(start):
    return (perf_counter_ns() - start) / 1e6


def _plain(value):
    return (
        value.isoformat()
        if hasattr(value, "isoformat")
        else str(value)
        if value is not None
        else None
    )


def _parsed_result(data):
    return {
        "fields": {name: _plain(field.value) for name, field in data.fields.items()},
        "field_status": {name: field.status for name, field in data.fields.items()},
        "items": [
            {
                name: _plain(getattr(item, name).value)
                for name in ("description", "quantity", "unit_price", "line_total")
            }
            for item in data.items
        ],
    }


def production(content, sample):
    """Contiguous real production calls, including acquisition, OCR, parse and categories."""
    total = perf_counter_ns()
    timings = dict.fromkeys(STAGES)
    failures = {}
    acquisition = perf_counter_ns()
    try:
        receipt = acquire_bytes(
            content, f"{sample.sample_id}.{sample.image.format.lower()}"
        )
    except ImageValidationError as error:
        timings.update(acquisition=elapsed(acquisition), end_to_end=elapsed(total))
        return (
            {
                "acquired": False,
                "status": "acquisition_failed",
                "timings_ms": timings,
                "failures": {"acquisition": str(error)},
            },
            None,
            None,
            None,
            None,
            None,
        )
    timings["acquisition"] = elapsed(acquisition)
    geometry = None
    try:
        geometry = detect_receipt(receipt.rgb, DETECT)
        det = geometry.timings_ms
        timings.update(
            detection_preparation=det.get("preparation"),
            detection_total=det.get("total"),
            boundary_search=det["contours"] + det["candidates"],
            perspective=det.get("perspective") if geometry.warp is not None else None,
        )
    except EXPECTED_ERRORS as error:
        failures["detection"] = type(error).__name__
    corrected = geometry.corrected if geometry is not None else receipt.rgb
    prepared = recognized = parsed = categories = None
    processing = perf_counter_ns()
    try:
        prepared = preprocess(corrected, FIXED).output.image
    except EXPECTED_ERRORS as error:
        failures["preprocessing"] = type(error).__name__
    timings["preprocessing"] = elapsed(processing)
    if prepared is not None:
        recognized = recognize(prepared, OCR, source="production")
        timings.update(
            ocr_invocation=recognized.timings_ms.get("tesseract"),
            ocr_total=recognized.timings_ms.get("total"),
        )
        if recognized.success:
            started = perf_counter_ns()
            try:
                parsed = parse_receipt(recognized)
            except EXPECTED_ERRORS as error:
                failures["parsing"] = type(error).__name__
            timings["parsing"] = elapsed(started)
            if parsed is not None:
                started = perf_counter_ns()
                try:
                    categories = categorize_receipt(parsed, Classifier()).items
                except EXPECTED_ERRORS as error:
                    failures["categorization"] = type(error).__name__
                timings["categorization"] = elapsed(started)
        else:
            failures["ocr"] = "engine_error" if recognized.errors else "empty_output"
    timings["end_to_end"] = elapsed(total)
    pipeline = {
        "acquired": True,
        "status": "completed" if not failures else "stage_failure",
        "timings_ms": timings,
        "failures": failures,
    }
    return pipeline, receipt.rgb, geometry, prepared, recognized, (parsed, categories)


def _category_pairs(reference, parsed, predictions, scores):
    truth = [item["fields"] for item in reference["items"] if item["parent"] is None]
    classifier = Classifier()
    merchant = reference["receipt"]["merchant"]["value"] or ""
    matches = dict(scores["matches"]["pairs"])
    labeled = [
        index
        for index, item in enumerate(truth)
        if item["category"]["status"] == "annotated"
    ]
    clean, matched, end = [], [], []
    for index in labeled:
        item = truth[index]
        expected = item["category"]["value"]
        category = classifier.classify(item["description"]["value"] or "", merchant)
        clean.append([expected, category.category, category.status])
        position = matches.get(index)
        if position is None or not predictions:
            end.append([expected, None, "missing"])
        else:
            category = predictions[position]
            recorded = [expected, category.category, category.status]
            matched.append(recorded)
            end.append(recorded)
    if parsed is not None and predictions and labeled:
        for index in scores["matches"]["extras"]:
            category = predictions[index]
            end.append([EXTRA, category.category, category.status])
    return {"clean": clean, "conditional": matched, "end_to_end": end}


def _deskew(acquired, sample):
    if sample.split != "robustness" or sample.group_id != "pk-r008":
        return []
    from receiptiq.geometry import deskew_receipt

    expected = 11.0 if sample.scenario == "rotation" else 0.0
    output = []
    for cap in DESKEW_LIMITS:
        start = perf_counter_ns()
        result = deskew_receipt(acquired, cap, trace=True)
        millis = elapsed(start)
        estimate = result.angle if result.evidence_count >= 5 else None
        applied = result.angle if result.applied else 0.0
        output.append(
            {
                "angle_limit": cap,
                "expected": expected,
                "estimate": estimate,
                "applied_angle": applied,
                "absolute_estimate_error": abs(estimate - expected)
                if estimate is not None
                else None,
                "affine_model_residual": abs(expected - applied),
                "applied": result.applied,
                "evidence_count": result.evidence_count,
                "decision": result.reason,
                "time_ms": millis,
            }
        )
    return output


def _ocr_arms(original, geometry, prepared, recognized, reference, timings):
    arms = {
        "production": ocr_record(
            recognized, reference, preprocessing_ms=timings["preprocessing"]
        )
        if recognized is not None
        else missing_ocr(reference, "skipped", "Production preprocessing failed.")
    }
    if original is None:
        return {
            name: missing_ocr(reference, "skipped", "Acquisition failed.")
            for name in ARMS
        }, {}
    correction = geometry.corrected if geometry else original
    arms["original"] = ocr_record(
        recognize(original, OCR, source="original"), reference, preprocessing_ms=0.0
    )
    for name, config in ABLATIONS.items():
        start = perf_counter_ns()
        try:
            image = preprocess(original, config).output.image
            used = elapsed(start)
            arms[name] = ocr_record(
                recognize(image, OCR, source=name), reference, preprocessing_ms=used
            )
        except EXPECTED_ERRORS as error:
            arms[name] = missing_ocr(reference, "error", type(error).__name__)
    arms["perspective"] = ocr_record(
        recognize(correction, OCR, source="perspective"),
        reference,
        preprocessing_ms=timings["detection_total"],
    )
    good_geometry = geometry is not None and geometry.success
    default = CORRECTED if good_geometry else ORIGINAL
    options = candidate_names(corrected=good_geometry, selected=prepared is not None)
    names = tuple(dict.fromkeys((default, *options)))[: COMPARE.max_candidates]
    comparison = compare_candidates(
        generate_candidates(
            original,
            corrected=correction if good_geometry else None,
            selected=prepared,
            names=names,
        ),
        COMPARE,
    )
    trials = [
        dict(
            ocr_record(result, reference),
            name=result.source,
            selection_score=score.score,
        )
        for result, score in comparison.results
    ]
    selected = comparison.selected_result
    if selected is not None:
        heuristic = ocr_record(selected, reference)
    else:
        status = (
            "timeout"
            if any(row["status"] == "timeout" for row in trials)
            else (
                "empty"
                if trials and all(row["status"] == "empty" for row in trials)
                else "error"
            )
        )
        heuristic = missing_ocr(
            reference, status, "Candidate selection produced no text."
        )
    heuristic["timings_ms"]["total"] = comparison.total_ms
    arms["heuristic"] = heuristic
    scored = [row for row in trials if row["score"] is not None]
    oracle = (
        min(scored, key=lambda row: (row["score"]["cer"], row["score"]["wer"]))
        if scored
        else None
    )
    return arms, {
        "selected_name": selected.source if selected else None,
        "oracle": oracle,
        "candidates": trials,
        "requested": names,
        "time_ms": comparison.total_ms,
        "generation_ms": comparison.generation_ms,
        "warnings": comparison.warnings,
    }


def evaluate_sample(content, sample, reference):
    truth = reference["ocr"]["reference_text"]["value"]
    pipeline, original, geometry, prepared, recognized, extraction = production(
        content, sample
    )
    data, predictions = extraction or (None, None)
    parsed = _parsed_result(data) if data is not None else None
    clean = _parsed_result(parse_receipt(truth)) if truth else None
    end_scores = extraction_record(parsed, reference)
    clean_scores = extraction_record(clean, reference)
    geometry_stats = measure_geometry(
        geometry, reference["geometry"], (sample.image.width, sample.image.height)
    )
    if geometry:
        geometry_stats.update(
            timings_ms=geometry.timings_ms,
            warnings=geometry.warnings,
            method=geometry.method,
            output_size=list(geometry.corrected_size),
            candidate_count=len(geometry.candidates),
        )
    arms, selection = _ocr_arms(
        original, geometry, prepared, recognized, truth, pipeline["timings_ms"]
    )
    return {
        "sample_id": sample.sample_id,
        "group": group_of(sample),
        "group_id": sample.group_id,
        "source_type": sample.source_type,
        "scenario": sample.scenario,
        "tasks": sample.tasks,
        "ocr_reference_status": reference["ocr"]["reference_text"]["status"],
        "reference_text": truth,
        "input_bytes": len(content),
        "image_size": [sample.image.width, sample.image.height],
        "geometry": geometry_stats,
        "deskew": _deskew(original, sample) if original is not None else [],
        "pipeline": pipeline,
        "arms": arms,
        "selection": selection,
        "extraction": {"clean": clean_scores, "production": end_scores},
        "predictions": {"clean": clean, "production": parsed},
        "classification": _category_pairs(reference, parsed, predictions, end_scores),
    }


def runner_identity():
    names = ("scientific_config.py", "scientific_metrics.py", "scientific_run.py")
    return {
        name: fingerprint((ROOT / "evaluation" / name).read_text(encoding="utf-8"))
        for name in names
    }


class RunStore:
    """One atomic checkpoint per sample, bound to config, runtime and runner sources."""

    def __init__(self, path: Path, identity):
        self.path = path.resolve()
        if not self.path.is_relative_to(RUN_ROOT.resolve()):
            raise DatasetError(
                "Checkpoint storage must stay in the ignored local run directory."
            )
        self.identity = json.loads(json_bytes(identity))
        self.key = fingerprint(self.identity)
        self.path.mkdir(parents=True, exist_ok=True)
        self.bytes_used = sum(item.stat().st_size for item in self.path.rglob("*.json"))
        descriptor = self.path / "identity.json"
        if descriptor.exists():
            if json.loads(descriptor.read_bytes()) != self.identity:
                raise DatasetError("Checkpoint identity differs. Choose a new run ID.")
        else:
            self._publish(descriptor, json_bytes(self.identity))

    def _publish(self, target, contents):
        if (
            self.bytes_used + len(contents) > RUN_CAP
            or disk_usage(self.path).free < MIN_FREE
        ):
            raise DatasetError(
                "Local result storage reached the evaluation safety limit."
            )
        target.parent.mkdir(exist_ok=True)
        temporary = target.with_suffix(".part")
        with temporary.open("wb") as output:
            output.write(contents)
            output.flush()
            os.fsync(output.fileno())
        temporary.replace(target)
        self.bytes_used += len(contents)

    def _result_path(self, section, sample_id):
        from evaluation.dataset import IDENTIFIER

        if section not in ("samples", "repeats") or not IDENTIFIER.fullmatch(sample_id):
            raise DatasetError("Unsafe checkpoint locator.")
        return self.path / section / f"{sample_id}.json"

    def read(self, section, sample_id):
        target = self._result_path(section, sample_id)
        if not target.exists():
            return None
        loaded = json.loads(target.read_bytes())
        if (
            loaded.get("identity") != self.key
            or loaded.get("sample_id") != sample_id
            or loaded.get("payload_sha256") != fingerprint(loaded.get("payload"))
        ):
            raise DatasetError("Checkpoint checksum or identity mismatch.")
        return loaded["payload"]

    def publish(self, section, sample_id, payload):
        path = self._result_path(section, sample_id)
        if path.exists():
            raise DatasetError("A completed result cannot be overwritten.")
        self._publish(
            path,
            json_bytes(
                {
                    "identity": self.key,
                    "sample_id": sample_id,
                    "payload_sha256": fingerprint(payload),
                    "payload": payload,
                }
            ),
        )


def check_record(content, sample, root):
    from hashlib import sha256

    from evaluation.dataset import resolve_path

    if sha256(content).hexdigest() != sample.image.sha256:
        raise DatasetError(f"{sample.sample_id}: original image bytes changed.")
    source = resolve_path(root, sample.annotation_path).read_bytes()
    if sha256(source).hexdigest() != sample.annotation_sha256:
        raise DatasetError(f"{sample.sample_id}: annotation bytes changed.")
    return json.loads(source)
