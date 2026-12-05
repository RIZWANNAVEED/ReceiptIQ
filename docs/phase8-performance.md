# Phase 8 SQLite performance

A single observed local run on fresh temporary project-local databases. Each receipt has two synthetic items. Categories, conflicting arithmetic and absent optional fields vary. Fixture construction is excluded. Query timings include opening the connection, materializing up to 25 rows, and counting matches. Batch inserts the remaining receipts in one transaction.

| Receipts | Insert 1 ms | Batch ms | Read ms | Update ms | Delete ms | Search ms | Date filter ms | Category filter ms | Page ms | Exact duplicate ms | Possible duplicate ms |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 6.90 | 121.45 | 1.42 | 6.06 | 4.06 | 2.40 | 0.75 | 0.64 | 0.58 | 0.41 | 0.38 |
| 1,000 | 11.73 | 1206.13 | 1.71 | 5.67 | 4.13 | 8.57 | 1.08 | 1.07 | 0.83 | 0.53 | 0.43 |
| 5,000 | 15.96 | 6088.72 | 2.17 | 6.29 | 15.49 | 29.42 | 2.17 | 2.36 | 1.27 | 0.52 | 0.49 |

SQLite reported `SEARCH receipts USING COVERING INDEX receipts_hash_idx (image_sha256=?)` for the indexed image-hash lookup. Substring search can scan rows. These figures are local synthetic measurements and include neither OCR nor GUI work.
