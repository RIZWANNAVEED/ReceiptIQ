# Install ReceiptIQ on Windows

Use 64-bit Windows 11, a local browser, Git, uv, Python 3.12 and Tesseract 5 with English data. The verified host used an i7-10750H and approximately 16 GiB RAM. A CPU and ordinary local storage suffice for operation. The project’s source checkout is private, so use an authorized GitHub account. A clean OS image was not provisioned for Phase 15. The locked sync, startup and English OCR procedures below were verified on the project host.

Install [Git for Windows](https://git-scm.com/download/win) and [uv](https://docs.astral.sh/uv/getting-started/installation/) if needed. Install Tesseract using the [upstream Windows guidance](https://tesseract-ocr.github.io/tessdoc/Installation.html) and include eng.traineddata. Use a project-drive location where practical. Tesseract must be accessible by TESSERACT_CMD, .tools/tesseract/tesseract.exe, or PATH.

```powershell
git clone --branch main https://github.com/RIZWANNAVEED/ReceiptIQ.git
Set-Location ReceiptIQ
git switch --detach v1.0.0
$env:UV_CACHE_DIR = Join-Path $PWD.Path '.uv-cache'
$env:UV_PYTHON_INSTALL_DIR = Join-Path $PWD.Path '.tools\python'
uv sync --locked --python 3.12
# Only for a custom OCR installation, substitute the actual executable
# $env:TESSERACT_CMD = 'D:\Tools\Tesseract-OCR\tesseract.exe'
uv run --locked python -m scripts.check_ocr
uv run --locked streamlit run app.py
```

Open [ReceiptIQ locally](http://127.0.0.1:8501). To use another port add --server.port 8502 and open that port. The smoke check should recognize TOTAL 1250 PKR. For Tesseract setup errors, check the executable path and run tesseract --list-langs from the installation location. For unavailable locked packages, perform the first sync with network access. Subsequent verified runs can use --offline after caching. Use the offline database restore while the app is stopped.

```powershell
uv run --locked --offline pytest
uv run --locked --offline ruff check .
uv run --locked --offline ruff format --check .
```

Bundled fictional samples are available immediately. Only [dataset reproduction](DATASET_DOCUMENTATION.md) requires the optional local CORD archive. Follow the [user guide](USER_GUIDE.md) after setup.
