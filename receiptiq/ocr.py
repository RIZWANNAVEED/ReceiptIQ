"""Locate Tesseract and verify the local English OCR installation."""

import os
import re
import subprocess
from functools import lru_cache
from pathlib import Path
from shutil import which

import pytesseract

PROJECT_TESSERACT = (
    Path(__file__).resolve().parents[1] / ".tools" / "tesseract" / "tesseract.exe"
)


class OCRSetupError(RuntimeError):
    """The local Tesseract installation is unavailable or incomplete."""


def resolve_tesseract() -> str:
    """Resolve an explicit override, the project installation, or a PATH entry."""
    override = os.environ.get("TESSERACT_CMD")
    if override:
        executable = Path(override).expanduser().resolve()
        if executable.is_file():
            return str(executable)
        raise OCRSetupError(f"TESSERACT_CMD points to a missing file: {executable}")

    if PROJECT_TESSERACT.is_file():
        return str(PROJECT_TESSERACT)

    executable = which("tesseract")
    if executable:
        return executable

    raise OCRSetupError("Install Tesseract with English data or set TESSERACT_CMD.")


def check_tesseract() -> tuple[str, str]:
    """Return the executable path and version after checking English data."""
    executable = resolve_tesseract()
    pytesseract.pytesseract.tesseract_cmd = executable

    try:
        version = pytesseract.get_tesseract_version()
        languages = pytesseract.get_languages()
    except (OSError, pytesseract.TesseractError) as exc:
        raise OCRSetupError(f"Could not run Tesseract at {executable}: {exc}") from exc

    if "eng" not in languages:
        raise OCRSetupError(
            "Tesseract is missing English language data (eng.traineddata)."
        )
    return executable, str(version)


@lru_cache(maxsize=8)
def _languages(executable: str, modified_ns: int, data_prefix: str) -> tuple[str, ...]:
    """Cache installation metadata only; never cache private receipt contents."""
    try:
        result = subprocess.run(
            [executable, "--list-langs"],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise OCRSetupError(
            "Could not inspect Tesseract languages within five seconds."
        ) from exc
    return tuple(
        line.strip()
        for line in result.stdout.splitlines()
        if re.fullmatch(r"[A-Za-z0-9_]+", line.strip()) and line.strip() != "osd"
    )


def installed_languages(executable: str | None = None) -> tuple[str, ...]:
    """List recognition languages; osd is orientation data, not a text language."""
    executable = executable or resolve_tesseract()
    try:
        modified_ns = Path(executable).stat().st_mtime_ns
    except OSError as exc:
        raise OCRSetupError(
            "The configured Tesseract executable is unavailable."
        ) from exc
    return _languages(executable, modified_ns, os.environ.get("TESSDATA_PREFIX", ""))
