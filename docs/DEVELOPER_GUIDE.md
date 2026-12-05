# Developer guide

| Area | Source and responsibility |
| --- | --- |
| Entry and state | app.py, frontend.py, scan_session.py, lab_session.py manage navigation and session-local evidence. |
| Input and vision | acquisition.py canonicalizes RGB, preprocessing.py applies image operations, detection.py evaluates quadrilaterals and geometry.py warps and deskews. |
| Recognition and extraction | recognition.py manages local Tesseract, ocr_candidates.py bounds and compares inputs, receipt_parser.py maps text and coordinates, and receipt_review.py validates edits. |
| Categorization | category_rules.py validates literal rules, categorization.py ranks evidence and category_view.py exposes corrections. |
| Storage and reporting | storage_schema.py migrates SQLite, storage.py implements repository operations, storage_backup.py validates restores, analytics.py and analytics_report.py generate currency-scoped results, and budgets.py compares reviewed amounts. |
| Quick and batch | scan_automation.py shares the core path and automatic_scan_view.py exposes it with per-file status. demo_view.py isolates the fictional demonstration. |
| Evaluation | evaluation/ contains frozen manifests, scoring methods and aggregate outputs. scripts/validate_datasets.py checks local data. |

Use the locked Python 3.12 environment. Run with .streamlit/config.toml loopback configuration and keep RECEIPTIQ_DB_PATH set to an isolated test location when testing write paths. TESSERACT_CMD selects a local executable. Manage built-in rules in the JSON rule files or use Settings for local overrides. Add a specific literal rule and test both true and false matches. Add a preprocessing experiment as a named bounded configuration, preserve fallback behavior and recheck RGB and box coordinate conventions.

Run uv sync --locked, pytest, and both Ruff checks. Work on dev and keep the stable main branch for release approval. Preserve the source revision and manifest when reproducing an experiment. Use python -m scripts.run_scientific_evaluation on the Phase 13 source and python -m scripts.evaluate_phase14 on the Phase 14 baseline with private original checkpoints. Detailed benchmark documentation remains linked below.

[Installation](INSTALLATION.md) · [User guide](USER_GUIDE.md) · [Demo guide](DEMO_GUIDE.md) · [Architecture diagrams](diagrams/README.md) · [Traceability](REQUIREMENTS_TRACEABILITY.md) · [Validation](TESTING_SUMMARY.md) · [Data and licenses](DATASET_DOCUMENTATION.md) · [Dependency inventory](DEPENDENCIES.md) · [Privacy](SECURITY_AND_PRIVACY.md) · [Technical report source](final/report-source.md)
