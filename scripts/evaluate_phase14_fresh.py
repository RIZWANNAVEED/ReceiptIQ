"""Evaluate the frozen fresh synthetic validation set in two isolated application versions."""

import json
import os
import subprocess
import sys
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from zipfile import ZipFile

import cv2

from evaluation.dataset import ROOT, image_info, json_bytes
from evaluation.scientific_config import APP_COMMIT, SEED
from evaluation.scientific_metrics import (
    extraction_record,
    measure_geometry,
    missing_ocr,
    ocr_record,
)
from evaluation.scientific_run import _category_pairs, _parsed_result, production
from receiptiq.ocr import check_tesseract
from scripts.generate_phase14_fresh import MANIFEST, TARGET, generate

FROZEN = "47a2d4190d76477ce8208771a46400a51f099452f27bdaa0df8b095595faea87"


def examples(manifest):
    for entry in manifest["entries"]:
        path = TARGET / entry["file"]
        content = path.read_bytes()
        if sha256(content).hexdigest() != entry["sha256"]:
            raise ValueError("Fresh receipt image does not match its frozen checksum.")
        yield (
            SimpleNamespace(sample_id=path.stem, image=image_info(content)),
            content,
            entry["truth"],
        )


def fixed_rows(manifest):
    output = []
    for sample, content, truth in examples(manifest):
        pipeline, _, geometry, _, result, extraction = production(content, sample)
        parsed, categories = extraction or (None, None)
        predicted = _parsed_result(parsed) if parsed else None
        measured = extraction_record(predicted, truth)
        target = truth["ocr"]["reference_text"]["value"]
        recognized = (
            ocr_record(result, target)
            if result
            else missing_ocr(target, "skipped", "Production could not run.")
        )
        output.append(
            {
                "arms": {"production": recognized},
                "geometry": measure_geometry(
                    geometry,
                    truth["geometry"],
                    (sample.image.width, sample.image.height),
                ),
                "extraction": {"production": measured},
                "classification": _category_pairs(truth, parsed, categories, measured),
                "pipeline": pipeline,
            }
        )
    return output


def baseline_snapshot(path):
    archived = subprocess.check_output(
        ["git", "archive", "--format=zip", APP_COMMIT, "receiptiq"], cwd=ROOT
    )
    with ZipFile(BytesIO(archived)) as source:
        for item in source.infolist():
            destination = (path / item.filename).resolve()
            if not destination.is_relative_to(path.resolve()):
                raise ValueError("Unexpected path in the approved baseline archive.")
            if not item.is_dir():
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(source.read(item))


def worker(output):
    cv2.setNumThreads(1)
    cv2.setRNGSeed(SEED)
    manifest = json.loads(MANIFEST.read_bytes())
    Path(output).write_bytes(json_bytes(fixed_rows(manifest)))


def main():
    from scripts.evaluate_phase14 import aggregate, run_one

    if sha256(MANIFEST.read_bytes()).hexdigest() != FROZEN:
        raise ValueError("The independent validation manifest changed.")
    manifest = generate(TARGET)
    executable, _ = check_tesseract()
    os.environ.update(
        OMP_THREAD_LIMIT="1", OMP_NUM_THREADS="1", TESSERACT_CMD=str(executable)
    )
    cv2.setNumThreads(1)
    cv2.setRNGSeed(SEED)
    with TemporaryDirectory(
        prefix="p14-baseline-", dir=ROOT / ".tools" / "tmp"
    ) as workspace:
        snapshot = Path(workspace)
        baseline_snapshot(snapshot)
        output = snapshot / "phase13-private.json"
        subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; sys.path.insert(0,sys.argv[1]); from scripts.evaluate_phase14_fresh import worker; worker(sys.argv[2])",
                str(snapshot),
                str(output),
            ],
            cwd=ROOT,
            check=True,
        )
        baseline = json.loads(output.read_bytes())
    improved = [
        run_one(sample, content, truth) for sample, content, truth in examples(manifest)
    ]
    result = {
        "protocol": "phase14-fresh-v1",
        "source_manifest_sha256": FROZEN,
        "baseline_application": APP_COMMIT,
        "synthetic_only": True,
        "results": aggregate(list(zip(baseline, improved, strict=True))),
    }
    path = ROOT / "evaluation" / "results" / "phase14-fresh-v1.json"
    path.write_bytes(json_bytes(result))
    print(
        f"Compared both application versions on {len(improved)} frozen fictional receipts."
    )


if __name__ == "__main__":
    main()
