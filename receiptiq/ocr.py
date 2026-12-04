"""Locate Tesseract and verify the local English OCR installation."""

import os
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
