# Dependencies and licenses

The authoritative project specification is [pyproject.toml](../pyproject.toml). Exact resolved distributions are recorded in [uv.lock](../uv.lock). Versions below were queried from the verified local environment.

| Component | Verified version | Role and license |
| --- | --- | --- |
| Python | 3.12.15 | PSF License, local execution and Decimal |
| NumPy | 2.5.5 | BSD-3-Clause with bundled notices, image arrays |
| opencv-python-headless | 5.1.0.95 | Apache-2.0 package metadata, filtering and geometry |
| Pillow | 13.0.0 | MIT-CMU metadata, image decoding and assets |
| PyTesseract | 0.3.13 | Apache-2.0, local OCR wrapper |
| Tesseract | 5.5.3.20260724 | Apache-2.0, system OCR and separately supplied language data |
| Streamlit | 1.68.0 | Apache-2.0, browser UI |
| SQLite | 3.53.1 | Public domain, accessed via Python sqlite3 |
| pandas | 3.1.2 | BSD-3-Clause, resolved table dependency |
| Altair | 6.3.0 | BSD-3-Clause, resolved declarative chart dependency |
| PyArrow | 26.0.1 | Apache-2.0, Parquet and table support |
| OpenPyXL | 3.1.5 | MIT, Excel export and test validation |
| Pytest | 9.2.0 | MIT, development testing |
| Ruff | 0.17.6 | MIT, linting and formatting |
| uv | 0.12.23 | MIT or Apache-2.0, environment and lock resolution |

OpenCV and NumPy distributions include notices for bundled components. Report scripts use Pillow for diagrams and a separate local tooling environment containing python-docx and ReportLab. Those authoring tools are independent of the application lock. No repository license was added or changed. CORD terms are in the [dataset source register](dataset-sources.md).

[OpenCV licensing](https://opencv.org/license/) · [Tesseract source license](https://github.com/tesseract-ocr/tesseract/blob/main/LICENSE) · [SQLite copyright](https://sqlite.org/copyright.html) · [Altair license](https://github.com/vega/altair/blob/main/LICENSE)
