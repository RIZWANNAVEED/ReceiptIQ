"""Frozen Phase 13 configuration, environment and protocol identities."""

import ctypes
import os
import platform
import re
import subprocess
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

import cv2
import numpy as np
import pyarrow
import pytesseract
from PIL import __version__ as pillow_version

from evaluation.dataset import (
    FROZEN,
    ROOT,
    VERSION,
    DatasetError,
    json_bytes,
    load_manifest,
    sample_from_json,
)
from receiptiq.detection import DetectionConfig
from receiptiq.ocr import check_tesseract, installed_languages
from receiptiq.preprocessing import (
    PRESETS,
    Contrast,
    Noise,
    PreprocessingConfig,
    Threshold,
)
from receiptiq.recognition import OCRConfig

APP_COMMIT = "dfe085a90ff9143282f0b650ff21e8190052ade7"
MANIFEST_HASH = "654d7439c6087147befefb93f9f25d119b216397a29dfded8793558e60791fda"
LOCKFILE = ROOT / "docs" / "phase13-method-lock.md"
RUN_PROTOCOL = "phase13-method-v1"
RUN_ROOT = ROOT / "data" / "evaluation"
SEED = 130426
THREADS = 1
RUN_CAP = 256 * 1024 * 1024
MIN_FREE = 1024 * 1024 * 1024
GROUPS = ("development", "cord", "synthetic", "robustness")
OCR = OCRConfig(max_candidates=1)
COMPARE = OCRConfig(max_candidates=4)
DETECT = DetectionConfig()
FIXED = PRESETS["Standard printed receipt"]
ABLATIONS = {
    "grayscale": PreprocessingConfig(),
    "gaussian": PreprocessingConfig(noise=Noise.GAUSSIAN, noise_kernel=3),
    "median": PreprocessingConfig(noise=Noise.MEDIAN, noise_kernel=3),
    "equalization": PreprocessingConfig(contrast=Contrast.EQUALIZE),
    "clahe": PreprocessingConfig(
        contrast=Contrast.CLAHE, clahe_clip_limit=2.0, clahe_tiles=(8, 8)
    ),
    "global": PreprocessingConfig(threshold=Threshold.GLOBAL, global_threshold=128),
    "otsu": PreprocessingConfig(threshold=Threshold.OTSU),
    "adaptive_mean": PreprocessingConfig(
        threshold=Threshold.ADAPTIVE_MEAN, adaptive_block=31, adaptive_c=7
    ),
    "adaptive_gaussian": PreprocessingConfig(
        threshold=Threshold.ADAPTIVE_GAUSSIAN, adaptive_block=31, adaptive_c=7
    ),
}
ARMS = ("original", *ABLATIONS, "perspective", "production", "heuristic")
DESKEW_LIMITS = (8.0, 15.0)
REPETITIONS = 3
REPEAT_GROUP_SIZE = 3


def group_of(sample):
    if sample.split == "development":
        return "development"
    if sample.source_type == "real":
        return "cord"
    return "robustness" if sample.split == "robustness" else "synthetic"


def load_frozen():
    if sha256(FROZEN.read_bytes()).hexdigest() != MANIFEST_HASH:
        raise DatasetError(
            "Frozen manifest checksum does not match the approved Phase 12 corpus."
        )
    raw = load_manifest(FROZEN)
    return raw, tuple(sample_from_json(entry) for entry in raw["samples"])


def repeat_panel(samples):
    selected = set()
    for group in GROUPS:
        chosen = set()
        ranked = sorted(
            (
                sample
                for sample in samples
                if group_of(sample) == group and "cer" in sample.tasks
            ),
            key=lambda sample: sha256(
                f"{SEED}:{group}:{sample.sample_id}".encode()
            ).digest(),
        )
        for sample in ranked:
            if sample.group_id not in chosen:
                selected.add(sample.sample_id)
                chosen.add(sample.group_id)
            if len(chosen) == REPEAT_GROUP_SIZE:
                break
    return selected


def run_directory(name):
    if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", name):
        raise DatasetError("Use a short lowercase alphanumeric run ID.")
    path = (RUN_ROOT / name).resolve()
    if not path.is_relative_to(RUN_ROOT.resolve()):
        raise DatasetError(
            "Evaluation artifacts must stay inside the ignored local run directory."
        )
    return path


def settings(samples):
    return dict(
        protocol=RUN_PROTOCOL,
        method_sha256=sha256(LOCKFILE.read_bytes()).hexdigest(),
        application_commit=APP_COMMIT,
        manifest_version=VERSION,
        manifest_sha256=MANIFEST_HASH,
        source_lock_sha256=sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
        ocr=asdict(OCR),
        candidate_comparison=asdict(COMPARE),
        detection=asdict(DETECT),
        standard_preprocessing=asdict(FIXED),
        ablations={name: asdict(setting) for name, setting in ABLATIONS.items()},
        deskew_limits=DESKEW_LIMITS,
        category_policy="merchant and packaged rules",
        seed=SEED,
        opencv_threads=THREADS,
        tesseract_omp_limit=THREADS,
        repeat_panel=sorted(repeat_panel(samples)),
        repetitions=REPETITIONS,
        normalization="NFC and collapsed whitespace; case and punctuation retained",
    )


def verify_application():
    root = str(ROOT)
    result = subprocess.run(
        [
            "git",
            "-C",
            root,
            "diff",
            "--name-only",
            APP_COMMIT,
            "--",
            "receiptiq",
            "app.py",
            "uv.lock",
            "pyproject.toml",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    if result.stdout.strip():
        raise DatasetError(
            "Application code or the locked environment differs from the approved baseline."
        )


def ram_snapshot():
    if os.name != "nt":
        return {}

    class Memory(ctypes.Structure):
        _fields_ = [
            ("length", ctypes.c_uint32),
            ("load", ctypes.c_uint32),
            *(
                (key, ctypes.c_uint64)
                for key in (
                    "physical_total",
                    "physical_available",
                    "page_total",
                    "page_available",
                    "virtual_total",
                    "virtual_available",
                    "extended_virtual_available",
                )
            ),
        ]

    info = Memory()
    info.length = ctypes.sizeof(info)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(info)):
        return {
            "physical_total_bytes": info.physical_total,
            "physical_available_bytes": info.physical_available,
        }
    return {}


def peak_working_set():
    if os.name != "nt":
        return None

    class ProcessMemory(ctypes.Structure):
        _fields_ = [
            ("length", ctypes.c_uint32),
            ("page_faults", ctypes.c_uint32),
            *(
                (key, ctypes.c_size_t)
                for key in (
                    "peak_working_set",
                    "working_set",
                    "quota_peak_paged",
                    "quota_paged",
                    "quota_peak_nonpaged",
                    "quota_nonpaged",
                    "pagefile",
                    "peak_pagefile",
                )
            ),
        ]

    info = ProcessMemory()
    info.length = ctypes.sizeof(info)
    kernel = ctypes.windll.kernel32
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    if kernel.K32GetProcessMemoryInfo(
        ctypes.c_void_p(kernel.GetCurrentProcess()), ctypes.byref(info), info.length
    ):
        return info.peak_working_set
    return None


def cpu_name():
    if os.name == "nt":
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as key:
                return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        except OSError:
            pass
    return platform.processor() or "unavailable"


def environment():
    executable, version = check_tesseract()
    train = Path(executable).parent / "tessdata" / "eng.traineddata"
    if (prefix := os.environ.get("TESSDATA_PREFIX")) is not None:
        train = Path(prefix) / "eng.traineddata"
    return {
        "os": platform.platform(),
        "cpu": cpu_name(),
        "logical_processors": os.cpu_count(),
        "python": platform.python_version(),
        "numpy": np.__version__,
        "opencv": cv2.__version__,
        "pillow": pillow_version,
        "pyarrow": pyarrow.__version__,
        "pytesseract": pytesseract.__version__,
        "tesseract": version,
        "installed_languages": list(installed_languages(executable)),
        "tesseract_executable_sha256": sha256(
            Path(executable).read_bytes()
        ).hexdigest(),
        "eng_traineddata_sha256": sha256(train.read_bytes()).hexdigest()
        if train.is_file()
        else None,
    }


def fingerprint(data):
    return sha256(json_bytes(data)).hexdigest()
