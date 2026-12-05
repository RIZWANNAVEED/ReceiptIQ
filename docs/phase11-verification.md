# Phase 11 local verification

## Controlled financial correctness

The nine receipts in `scripts/analytics_fixtures.py` are fictional. Expected figures were calculated from the fixture values and independently compared with SQLite analytics and exported values. All amounts retain their stored precision.

| Measure | Independently expected | Actual |
| --- | ---: | ---: |
| PKR recorded spending | 605.000 | 605.000 |
| Known PKR line spending | 545.2484 | 545.2484 |
| Known PKR Inventory spending | 320.1234 | 320.1234 |
| Signed PKR unallocated balance | 79.875 | 79.875 |
| USD recorded spending | 117.7250 | 117.7250 |
| October PKR receipt spending | 435.000 | 435.000 |
| November PKR receipt spending | 90.000 | 90.000 |
| November versus October absolute change | −345.000 | −345.000 |
| Grocery filter item spending | 79.880 | 79.880 |
| Grand totals of matching grocery receipts | 125.000 | 125.000 |

The exact October amount is 150.125 + 310.00 − 25.125. November contains a missing grand total, a 90.000 total and a real zero total. The 80.00 undated receipt is included in all-time PKR spending and excluded from both months. Known lines on receipts with a total sum to 525.125, so the unallocated balance is 605.000 − 525.125 = 79.875. The missing-total receipt contains another 20.1234 of known Inventory lines. Spreadsheet tests opened actual workbooks and compared exact text cells, including a negative amount, missing values and formula-like text.

## Performance

Local Windows CPU measurements from `scripts/benchmark_analytics.py`. Each value is the median of three measurements. Full summaries use every PKR receipt in the database. Report-generation rows use the PKR January 2025 subset so detailed reports respect the documented limits. Period comparison includes both dated periods and the displayed summary. The timings exclude browser rendering. These results describe isolated development fixtures.

| Operation (ms) | 100 saved receipts | 1,000 saved receipts | 5,000 saved receipts |
| --- | ---: | ---: | ---: |
| Full PKR receipt count | 60 | 600 | 3,000 |
| PKR January detailed report receipt count | 18 | 49 | 206 |
| SQLite query and row projection | 6.99 | 68.75 | 339.67 |
| Overview and reconciliation aggregation | 1.21 | 12.85 | 62.22 |
| Category and inventory aggregation | 3.03 | 30.95 | 154.62 |
| Merchant and payment aggregation | 0.74 | 7.72 | 37.85 |
| Trend generation | 0.53 | 5.35 | 26.03 |
| Total full summary wall time | 15.65 | 148.54 | 715.72 |
| Filtered summary with receipt details | 6.10 | 14.34 | 54.49 |
| Summary and period comparison | 12.83 | 29.86 | 129.55 |
| Category CSV | 0.39 | 0.45 | 0.57 |
| Excel with details | 221.58 | 274.35 | 711.73 |
| JSON with details | 3.07 | 6.28 | 21.43 |
| Printable HTML summary | 0.92 | 1.07 | 1.48 |

To reproduce from an already synced project-local environment:

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD.Path '.uv-cache'
uv run --locked --offline python -m scripts.benchmark_analytics --output .tools/phase11-timings.json
```

Unknown dates and amounts remain unavailable. Merchant grouping is limited to case and whitespace variants of reviewed names. Reports stay in the selected currency, and the printable output uses the browser’s print or save-as-PDF feature.

## Browser verification

Local headless Chrome verified empty and populated states, date presets and custom date ranges, item and merchant filters, currency changes, charts, period comparison, inventory, quality, and all four report formats. Chrome read the downloaded HTML and rendered it through the browser print engine. I inspected the overview at 1440, 1024, 768 and 390 px. The tested views had no page-level horizontal overflow.

The synthetic production scan raised the PKR total from 605.000 to 2,060.000 after save. Editing that receipt's grand total to 1,600.00 raised it to 2,205.000. Confirmed deletion returned it to 605.000. The lab retained its loaded receipt and histogram when navigating through Analytics.

![The Analytics overview and monthly trend using fictional receipts](examples/phase11-overview.png)

[Category and reconciliation view](examples/phase11-categories.png) · [Period comparison](examples/phase11-comparison.png) · [Report controls](examples/phase11-reports.png) · [1024 px](examples/phase11-analytics-1024.png) · [768 px](examples/phase11-analytics-768.png) · [390 px](examples/phase11-analytics-390.png)
