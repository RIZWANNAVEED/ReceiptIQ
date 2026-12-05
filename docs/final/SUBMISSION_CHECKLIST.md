# ReceiptIQ university submission checklist

| Item | Verified submission information |
| --- | --- |
| Student | Rizwan Naveed |
| Roll number | BCSF22M546 |
| Project | Smart Receipt & Expense Categorizer (ReceiptIQ) |
| Repository | [Private ReceiptIQ repository](https://github.com/RIZWANNAVEED/ReceiptIQ) |
| Main | [Final main branch](https://github.com/RIZWANNAVEED/ReceiptIQ/tree/main) |
| Final pull request | [Phase 16 pull request](https://github.com/RIZWANNAVEED/ReceiptIQ/pulls?q=is%3Apr+head%3Adev+base%3Amain) |
| Release | [ReceiptIQ v1.0.0](https://github.com/RIZWANNAVEED/ReceiptIQ/releases/tag/v1.0.0) |
| Final commit | [Immutable release commit](https://github.com/RIZWANNAVEED/ReceiptIQ/commit/v1.0.0). Read its full SHA with `git rev-parse "v1.0.0^{commit}"`. The release notes also record the full merge SHA. |
| Technical report | [33-page PDF](ReceiptIQ_Technical_Report.pdf), [editable DOCX](ReceiptIQ_Technical_Report.docx) |
| User manual | [PDF](ReceiptIQ_User_Manual.pdf), [user guide](../USER_GUIDE.md) |
| Tests | 524 passing (full local Pytest suite), with Ruff lint and formatting, OCR, startup and database checks. |
| Classroom support | [Demonstration guide](../DEMO_GUIDE.md), [Viva handoff](VIVA_HANDOFF.md), [final verification](RELEASE_VERIFICATION.md) |

## Install locally

The recommended platform is Windows 11 with Git, uv, Python 3.12 and Tesseract 5 with `eng.traineddata`. See the [installation guide](../INSTALLATION.md) for configuring Tesseract on PATH or through `TESSERACT_CMD`.

```powershell
git clone --branch main https://github.com/RIZWANNAVEED/ReceiptIQ.git
Set-Location ReceiptIQ
git switch --detach v1.0.0
uv sync --locked --python 3.12
uv run --locked python -m scripts.check_ocr
uv run --locked streamlit run app.py
```

Open [ReceiptIQ locally](http://127.0.0.1:8501). Start with a bundled sample or University Demonstration. Follow the demo guide to use a separate database for saved examples.

## Evaluation and limitations

The original Phase 13 baseline used frozen phase12-v1. Phase 14 repeated that corpus and separately scored six fresh fictional receipts. On repeated Pakistan-style receipts, macro CER improved from 10.51% to 2.62%, item F1 from 31.54% to 80.54%, and exact totals from 8/24 to 22/24. CORD extraction remained weak, several CORD receipts worsened, and Quick Scan increased latency. Neither the repeated cases nor the small fresh synthetic set establishes real-world generalization. The app requires human review and uses local unencrypted storage. Physical webcam capture and manual screen-reader testing remain unverified. [Original results](../scientific-evaluation.md) · [Improvement results](../phase14-evaluation.md)

## Private repository access

If the instructor needs repository access, obtain their exact GitHub username through a known channel. The repository owner can add that confirmed account in **Settings → Collaborators**. The instructor must accept the invitation before accessing the private branch or release. No instructor invitation or university submission is part of this package.
