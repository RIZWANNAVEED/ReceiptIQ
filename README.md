# ReceiptIQ

**Smart Receipt & Expense Categorizer**

Rizwan Naveed · BCSF22M546 · Undergraduate Computer Vision project

ReceiptIQ is a Windows local web application for turning receipt images into expense records. The planned workflow uses OpenCV for image processing, Tesseract for text recognition, and configurable rules for parsing and categorization. The default currency is Pakistani Rupees (PKR).

Phase 1 provides the Python environment, a Streamlit landing page with an OCR setup check, and a real English OCR smoke check. The [project roadmap](PROJECT_ROADMAP.md) tracks the remaining work.

## Windows setup

Run the following in PowerShell from the repository root. Use an existing Python 3.12 installation if you have one. To install Python on the project drive, set the local uv directories shown below and run `uv python install --no-bin 3.12` before syncing.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD.Path '.uv-cache'
$env:UV_PYTHON_INSTALL_DIR = Join-Path $PWD.Path '.tools\python'
uv sync --locked
```

Install [Tesseract for Windows](https://github.com/tesseract-ocr/tesseract/releases/tag/5.5.3) with the English language data. ReceiptIQ checks these executable locations in order:

1. A file path in the `TESSERACT_CMD` environment variable.
2. `.tools/tesseract/tesseract.exe` relative to the project root.
3. `tesseract` on `PATH`.

For a custom installation, set the variable in the same PowerShell session before opening the app. Replace the example path with the location of your executable.

```powershell
$env:TESSERACT_CMD = 'E:\Tools\Tesseract-OCR\tesseract.exe'
```

## Run and verify

Run the app and select **Check OCR setup** to verify that the executable and English data are available.

```powershell
uv run --locked streamlit run app.py
```

Run the standalone smoke check to render a synthetic text line with OpenCV and verify that PyTesseract recognizes it as `TOTAL 1250 PKR`.

```powershell
uv run --locked python -m scripts.check_ocr
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest
```
