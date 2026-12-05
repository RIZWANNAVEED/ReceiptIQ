# Phase 13 measured tables

Generated from [the committed aggregate](../evaluation/results/phase13-v1.json). The [scientific report](scientific-evaluation.md) explains the experimental controls and interpretation.

## Summary for the technical report

| Group | Images | Families | Original CER | Original WER | Production CER | Production WER | Heuristic CER | Heuristic WER |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Development | 29 | 10 | 25.09% | 39.57% | 16.87% | 39.28% | 12.23% | 32.19% |
| CORD | 99 | 99 | 65.30% | 88.82% | 64.69% | 85.51% | 56.79% | 76.09% |
| Pakistan-style | 24 | 24 | 2.55% | 23.45% | 10.51% | 47.17% | 2.62% | 23.84% |
| Robustness | 24 | 12 | 21.47% | 38.97% | 27.67% | 58.85% | 16.26% | 36.52% |

| Group | OCR eligible | Correct geometry | Accepted median IoU | Accepted mean normalized corners | Merchant | Date | Grand total | Item P / R / F1 | Category acc. | Macro F1 | Median / P95 ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Development | 26 | 8/9 | 0.990 | 0.26% | 21/26 (80.77%) | 18/23 (78.26%) | 18/23 (78.26%) | 52.17% / 47.06% / 49.48% | 91.18% | 93.27% | 206.85 / 296.77 |
| CORD | 99 | N/A | N/A | N/A | N/A | N/A | 10/94 (10.64%) | 11.39% / 3.72% / 5.61% | N/A | N/A | 250.49 / 487.97 |
| Pakistan-style | 24 | 24/24 | 1.000 | 0.00% | 23/24 (95.83%) | 14/24 (58.33%) | 8/24 (33.33%) | 32.41% / 30.72% / 31.54% | 4.67% | 6.33% | 310.02 / 344.48 |
| Robustness | 23 | 23/23 | 1.000 | 0.02% | 16/23 (69.57%) | 11/23 (47.83%) | 6/23 (26.09%) | 27.36% / 18.83% / 22.31% | 3.95% | 5.33% | 312.59 / 382.06 |

## Development OCR

| Arm | n | CER mean / median / pooled | WER mean / median / pooled | Mean confidence | Median prep / OCR ms | CER better / tied / worse | WER better / tied / worse | Empty / timeout / error / skipped |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| original | 26 | 25.09% / 1.85% / 21.99% | 39.57% / 22.22% / 35.96% | 82.65 | 0.00 / 203.33 | 0 / 26 / 0 | 0 / 26 / 0 | 3 / 0 / 0 / 0 |
| grayscale | 26 | 24.99% / 1.85% / 21.91% | 39.85% / 22.22% / 36.22% | 81.83 | 0.34 / 188.53 | 6 / 14 / 6 | 4 / 16 / 6 | 2 / 0 / 0 / 0 |
| gaussian | 26 | 23.32% / 3.70% / 20.45% | 38.74% / 29.63% / 35.32% | 81.87 | 0.60 / 186.01 | 4 / 12 / 10 | 5 / 11 / 10 | 3 / 0 / 0 / 0 |
| median | 26 | 33.04% / 4.94% / 28.96% | 44.56% / 25.93% / 40.36% | 75.41 | 0.56 / 184.08 | 3 / 8 / 15 | 2 / 12 / 12 | 2 / 0 / 0 / 0 |
| equalization | 26 | 43.13% / 29.32% / 37.47% | 59.01% / 57.41% / 52.91% | 70.56 | 1.19 / 184.97 | 2 / 6 / 18 | 3 / 6 / 17 | 5 / 0 / 0 / 0 |
| clahe | 26 | 28.15% / 3.70% / 24.67% | 43.80% / 33.33% / 39.72% | 82.92 | 3.46 / 188.82 | 4 / 13 / 9 | 4 / 13 / 9 | 4 / 0 / 0 / 0 |
| global | 26 | 35.52% / 28.70% / 31.14% | 49.68% / 62.96% / 45.28% | 74.60 | 0.40 / 179.93 | 3 / 10 / 13 | 4 / 10 / 12 | 4 / 0 / 0 / 0 |
| otsu | 26 | 25.52% / 4.01% / 22.38% | 40.30% / 25.93% / 36.74% | 75.87 | 0.73 / 181.10 | 3 / 9 / 14 | 6 / 11 / 9 | 2 / 0 / 0 / 0 |
| adaptive_mean | 26 | 23.03% / 3.40% / 20.20% | 41.59% / 31.48% / 37.90% | 78.58 | 0.91 / 190.03 | 6 / 6 / 14 | 7 / 6 / 13 | 3 / 0 / 0 / 0 |
| adaptive_gaussian | 26 | 22.70% / 4.94% / 19.91% | 44.05% / 37.04% / 40.10% | 79.68 | 3.00 / 189.17 | 6 / 4 / 16 | 4 / 4 / 18 | 2 / 0 / 0 / 0 |
| perspective | 26 | 14.00% / 1.23% / 12.27% | 32.45% / 14.81% / 29.50% | 78.32 | 5.66 / 203.62 | 7 / 18 / 1 | 7 / 18 / 1 | 1 / 0 / 0 / 0 |
| production | 26 | 16.87% / 6.79% / 14.79% | 39.28% / 37.04% / 35.58% | 75.94 | 0.69 / 185.00 | 8 / 5 / 13 | 6 / 6 / 14 | 1 / 0 / 0 / 0 |
| heuristic | 26 | 12.23% / 2.47% / 10.71% | 32.19% / 23.11% / 29.11% | 82.51 | N/A / 750.16 | 9 / 12 / 5 | 8 / 12 / 6 | 1 / 0 / 0 / 0 |

## CORD OCR

| Arm | n | CER mean / median / pooled | WER mean / median / pooled | Mean confidence | Median prep / OCR ms | CER better / tied / worse | WER better / tied / worse | Empty / timeout / error / skipped |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| original | 99 | 65.30% / 68.29% / 61.80% | 88.82% / 93.33% / 84.14% | 63.84 | 0.00 / 333.18 | 0 / 99 / 0 | 0 / 99 / 0 | 21 / 0 / 0 / 0 |
| grayscale | 99 | 62.30% / 61.76% / 57.87% | 79.04% / 81.82% / 72.98% | 66.80 | 0.64 / 230.83 | 35 / 26 / 38 | 35 / 35 / 29 | 25 / 0 / 0 / 0 |
| gaussian | 99 | 63.01% / 65.89% / 60.90% | 78.65% / 84.21% / 75.12% | 67.01 | 1.23 / 239.46 | 37 / 20 / 42 | 33 / 31 / 35 | 29 / 0 / 0 / 0 |
| median | 99 | 65.25% / 66.67% / 63.52% | 79.85% / 89.19% / 76.02% | 66.77 | 0.82 / 229.98 | 41 / 20 / 38 | 37 / 29 / 33 | 28 / 0 / 0 / 0 |
| equalization | 99 | 76.41% / 87.50% / 72.87% | 87.15% / 100.00% / 84.05% | 63.76 | 1.46 / 220.92 | 24 / 17 / 58 | 28 / 23 / 48 | 34 / 0 / 0 / 0 |
| clahe | 99 | 64.31% / 62.40% / 60.39% | 86.52% / 88.89% / 81.87% | 61.57 | 5.84 / 269.83 | 43 / 13 / 43 | 34 / 26 / 39 | 16 / 0 / 0 / 0 |
| global | 99 | 66.42% / 77.42% / 66.22% | 88.56% / 95.00% / 85.16% | 58.03 | 0.75 / 192.14 | 37 / 17 / 45 | 31 / 24 / 44 | 26 / 0 / 0 / 0 |
| otsu | 99 | 64.13% / 63.95% / 60.36% | 82.34% / 92.31% / 77.55% | 61.78 | 1.12 / 195.44 | 28 / 24 / 47 | 28 / 34 / 37 | 25 / 0 / 0 / 0 |
| adaptive_mean | 99 | 111.36% / 85.16% / 96.00% | 177.46% / 115.79% / 153.40% | 43.45 | 1.64 / 308.53 | 30 / 2 / 67 | 16 / 8 / 75 | 5 / 0 / 0 / 0 |
| adaptive_gaussian | 99 | 84.38% / 75.27% / 72.58% | 131.85% / 100.00% / 112.27% | 48.93 | 5.94 / 269.55 | 43 / 5 / 51 | 30 / 15 / 54 | 6 / 0 / 0 / 0 |
| perspective | 99 | 64.45% / 68.06% / 60.34% | 88.12% / 93.33% / 83.07% | 63.47 | 12.82 / 330.21 | 3 / 96 / 0 | 3 / 96 / 0 | 21 / 0 / 0 / 0 |
| production | 99 | 64.69% / 68.64% / 62.41% | 85.51% / 97.56% / 81.87% | 57.67 | 1.61 / 202.57 | 34 / 18 / 47 | 26 / 30 / 43 | 27 / 0 / 0 / 0 |
| heuristic | 99 | 56.79% / 48.09% / 53.43% | 76.09% / 72.92% / 70.12% | 69.11 | N/A / 1,020.26 | 35 / 49 / 15 | 33 / 57 / 9 | 17 / 0 / 0 / 0 |

## Pakistan-style OCR

| Arm | n | CER mean / median / pooled | WER mean / median / pooled | Mean confidence | Median prep / OCR ms | CER better / tied / worse | WER better / tied / worse | Empty / timeout / error / skipped |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| original | 24 | 2.55% / 2.62% / 2.60% | 23.45% / 23.70% / 23.79% | 85.10 | 0.00 / 291.85 | 0 / 24 / 0 | 0 / 24 / 0 | 0 / 0 / 0 / 0 |
| grayscale | 24 | 2.52% / 2.54% / 2.58% | 22.59% / 23.18% / 22.98% | 84.84 | 0.39 / 281.51 | 9 / 8 / 7 | 12 / 8 / 4 | 0 / 0 / 0 / 0 |
| gaussian | 24 | 2.77% / 2.51% / 2.85% | 21.85% / 23.08% / 22.24% | 84.86 | 0.61 / 271.76 | 10 / 4 / 10 | 11 / 5 / 8 | 0 / 0 / 0 / 0 |
| median | 24 | 38.42% / 25.51% / 39.71% | 72.67% / 70.28% / 73.41% | 67.73 | 0.50 / 268.00 | 0 / 0 / 24 | 0 / 0 / 24 | 0 / 0 / 0 / 0 |
| equalization | 24 | 8.74% / 5.29% / 8.99% | 31.99% / 33.29% / 32.65% | 82.26 | 1.20 / 265.12 | 2 / 1 / 21 | 3 / 1 / 20 | 0 / 0 / 0 / 0 |
| clahe | 24 | 2.48% / 2.64% / 2.53% | 22.64% / 22.96% / 23.04% | 85.08 | 3.52 / 278.54 | 13 / 5 / 6 | 12 / 6 / 6 | 0 / 0 / 0 / 0 |
| global | 24 | 3.42% / 3.12% / 3.49% | 24.59% / 25.72% / 24.93% | 81.86 | 0.41 / 272.62 | 8 / 1 / 15 | 10 / 1 / 13 | 0 / 0 / 0 / 0 |
| otsu | 24 | 3.21% / 2.92% / 3.25% | 24.79% / 24.81% / 25.10% | 82.43 | 0.77 / 275.55 | 4 / 3 / 17 | 7 / 3 / 14 | 0 / 0 / 0 / 0 |
| adaptive_mean | 24 | 6.97% / 5.50% / 7.05% | 30.93% / 33.29% / 31.56% | 80.44 | 0.96 / 271.52 | 0 / 3 / 21 | 3 / 1 / 20 | 0 / 0 / 0 / 0 |
| adaptive_gaussian | 24 | 3.56% / 3.28% / 3.63% | 26.85% / 26.48% / 27.39% | 80.51 | 3.13 / 271.19 | 4 / 2 / 18 | 5 / 3 / 16 | 0 / 0 / 0 / 0 |
| perspective | 24 | 2.54% / 2.53% / 2.60% | 23.58% / 23.89% / 23.90% | 85.03 | 28.91 / 275.56 | 7 / 13 / 4 | 7 / 13 / 4 | 0 / 0 / 0 / 0 |
| production | 24 | 10.51% / 11.96% / 10.76% | 47.17% / 49.59% / 47.86% | 71.40 | 0.52 / 271.04 | 0 / 0 / 24 | 0 / 0 / 24 | 0 / 0 / 0 / 0 |
| heuristic | 24 | 2.62% / 2.64% / 2.67% | 23.84% / 24.17% / 24.13% | 85.53 | N/A / 1,102.07 | 5 / 12 / 7 | 6 / 11 / 7 | 0 / 0 / 0 / 0 |

## Robustness OCR

| Arm | n | CER mean / median / pooled | WER mean / median / pooled | Mean confidence | Median prep / OCR ms | CER better / tied / worse | WER better / tied / worse | Empty / timeout / error / skipped |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| original | 23 | 21.47% / 3.06% / 23.70% | 38.97% / 23.75% / 40.82% | 79.82 | 0.00 / 277.58 | 0 / 23 / 0 | 0 / 23 / 0 | 1 / 0 / 0 / 0 |
| grayscale | 23 | 20.99% / 3.15% / 23.18% | 38.62% / 23.68% / 40.47% | 77.54 | 0.32 / 264.40 | 11 / 5 / 7 | 9 / 7 / 7 | 1 / 0 / 0 / 0 |
| gaussian | 23 | 21.55% / 3.46% / 24.02% | 39.24% / 26.97% / 41.34% | 81.75 | 0.60 / 262.19 | 4 / 6 / 13 | 5 / 5 / 13 | 2 / 0 / 0 / 0 |
| median | 23 | 52.75% / 43.41% / 55.32% | 78.05% / 79.75% / 79.39% | 69.58 | 0.47 / 241.91 | 0 / 2 / 21 | 0 / 2 / 21 | 3 / 0 / 0 / 0 |
| equalization | 23 | 37.51% / 22.84% / 39.00% | 55.28% / 48.10% / 56.81% | 78.44 | 1.14 / 240.04 | 0 / 2 / 21 | 1 / 2 / 20 | 5 / 0 / 0 / 0 |
| clahe | 23 | 18.93% / 3.19% / 20.57% | 39.15% / 27.40% / 40.82% | 76.17 | 3.61 / 269.69 | 9 / 7 / 7 | 7 / 9 / 7 | 0 / 0 / 0 / 0 |
| global | 23 | 25.43% / 4.90% / 26.61% | 45.43% / 31.58% / 46.13% | 72.95 | 0.43 / 267.08 | 7 / 2 / 14 | 7 / 1 / 15 | 3 / 0 / 0 / 0 |
| otsu | 23 | 21.72% / 3.83% / 23.98% | 40.76% / 27.50% / 42.61% | 73.90 | 0.75 / 261.01 | 5 / 3 / 15 | 4 / 8 / 11 | 1 / 0 / 0 / 0 |
| adaptive_mean | 23 | 24.07% / 6.24% / 25.74% | 47.20% / 38.16% / 48.50% | 72.51 | 0.95 / 289.08 | 4 / 1 / 18 | 2 / 2 / 19 | 2 / 0 / 0 / 0 |
| adaptive_gaussian | 23 | 21.20% / 5.26% / 22.34% | 45.03% / 34.21% / 46.30% | 73.57 | 2.91 / 273.33 | 5 / 2 / 16 | 4 / 2 / 17 | 2 / 0 / 0 / 0 |
| perspective | 23 | 17.46% / 3.06% / 18.09% | 40.07% / 25.00% / 40.65% | 77.52 | 30.80 / 282.34 | 7 / 8 / 8 | 4 / 9 / 10 | 0 / 0 / 0 / 0 |
| production | 23 | 27.67% / 14.63% / 28.78% | 58.85% / 56.58% / 60.33% | 63.08 | 0.54 / 271.61 | 4 / 0 / 19 | 2 / 1 / 20 | 0 / 0 / 0 / 0 |
| heuristic | 23 | 16.26% / 2.96% / 17.71% | 36.52% / 25.00% / 37.82% | 80.99 | N/A / 1,087.30 | 7 / 10 / 6 | 3 / 12 / 8 | 0 / 0 / 0 / 0 |

## Candidate selection and confidence

| Group | Original CER/WER | Fixed CER/WER | Selected CER/WER | Oracle CER/WER | Mean CER / WER gap to oracle (pp) | Median search ms | Selected counts |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Development | 25.09% / 39.57% | 16.87% / 39.28% | 12.23% / 32.19% | 11.41% / 27.17% | 0.82 / 5.01 | 750.16 | Corrected RGB 3, Grayscale 7, Original RGB 9, Selected preprocessing 9, no_selection 1 |
| CORD | 65.30% / 88.82% | 64.69% / 85.51% | 56.79% / 76.09% | 52.66% / 71.13% | 4.12 / 4.96 | 1,020.26 | Corrected RGB 1, Grayscale 28, Original RGB 31, Selected preprocessing 22, no_selection 17 |
| Pakistan-style | 2.55% / 23.45% | 10.51% / 47.17% | 2.62% / 23.84% | 2.36% / 21.84% | 0.26 / 2.00 | 1,102.07 | Corrected RGB 14, Grayscale 10 |
| Robustness | 21.47% / 38.97% | 27.67% / 58.85% | 16.26% / 36.52% | 13.77% / 34.50% | 2.49 / 2.02 | 1,087.30 | Corrected RGB 10, Grayscale 10, Original RGB 4 |

| Group | Arm | OCR word confidence | Median receipt confidence | Low-confidence words | CER n / Pearson / Spearman | WER n / Pearson / Spearman |
| --- | --- | --- | --- | --- | --- | --- |
| Development | original | 82.65 | 95.58 | 15.33% | 24 / -0.042 / -0.216 | 24 / -0.482 / -0.265 |
| Development | production | 75.94 | 85.92 | 20.20% | 26 / -0.423 / -0.813 | 26 / -0.751 / -0.825 |
| Development | heuristic | 82.51 | 95.03 | 14.68% | 26 / -0.193 / -0.638 | 26 / -0.618 / -0.654 |
| CORD | original | 63.84 | 74.86 | 41.00% | 78 / -0.659 / -0.629 | 78 / -0.665 / -0.763 |
| CORD | production | 57.67 | 66.17 | 44.67% | 72 / -0.674 / -0.665 | 72 / -0.686 / -0.777 |
| CORD | heuristic | 69.11 | 85.85 | 29.44% | 82 / -0.590 / -0.478 | 82 / -0.599 / -0.632 |
| Pakistan-style | original | 85.10 | 93.52 | 11.25% | 24 / -0.682 / -0.693 | 24 / -0.701 / -0.744 |
| Pakistan-style | production | 71.40 | 75.97 | 25.36% | 24 / -0.893 / -0.839 | 24 / -0.895 / -0.842 |
| Pakistan-style | heuristic | 85.53 | 93.27 | 10.67% | 24 / -0.644 / -0.657 | 24 / -0.570 / -0.636 |
| Robustness | original | 79.82 | 92.76 | 13.58% | 22 / -0.615 / -0.557 | 22 / -0.742 / -0.607 |
| Robustness | production | 63.08 | 72.97 | 33.83% | 23 / -0.923 / -0.921 | 23 / -0.933 / -0.920 |
| Robustness | heuristic | 80.99 | 92.76 | 14.90% | 23 / -0.497 / -0.658 | 23 / -0.702 / -0.694 |

## Geometry and perspective

| Group | Positive | Correct | Incorrect accepted | Positive fallback | Positive runtime failure | Negative | Negative accepted | Negative fallback | Unlabeled accepted / attempted | Median detection ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Development | 9 | 8 | 0 | 1 | 0 | 3 | 0 | 3 | 0/17 | 5.66 |
| CORD | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3/99 | 12.82 |
| Pakistan-style | 24 | 24 | 0 | 0 | 0 | 0 | 0 | 0 | 0/0 | 28.91 |
| Robustness | 23 | 23 | 0 | 0 | 0 | 1 | 0 | 1 | 0/0 | 30.80 |

| Development | Scope | n | Min | Mean | Median | P90 | P95 | Max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IoU | accepted | 8 | 0.98 | 0.99 | 0.99 | 1.00 | 1.00 | 1.00 |
| Mean corner distance per image (px) | accepted | 8 | 0.35 | 2.90 | 3.10 | 5.08 | 5.17 | 5.26 |
| Maximum corner distance per image (px) | accepted | 8 | 1.00 | 5.93 | 6.32 | 10.30 | 10.65 | 11.00 |
| Normalized mean distance | accepted | 8 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| IoU | correct | 8 | 0.98 | 0.99 | 0.99 | 1.00 | 1.00 | 1.00 |
| Mean corner distance per image (px) | correct | 8 | 0.35 | 2.90 | 3.10 | 5.08 | 5.17 | 5.26 |
| Maximum corner distance per image (px) | correct | 8 | 1.00 | 5.93 | 6.32 | 10.30 | 10.65 | 11.00 |
| Normalized mean distance | correct | 8 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |

| CORD | Scope | n | Min | Mean | Median | P90 | P95 | Max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |

| Pakistan-style | Scope | n | Min | Mean | Median | P90 | P95 | Max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IoU | accepted | 24 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| Mean corner distance per image (px) | accepted | 24 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Maximum corner distance per image (px) | accepted | 24 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Normalized mean distance | accepted | 24 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| IoU | correct | 24 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| Mean corner distance per image (px) | correct | 24 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Maximum corner distance per image (px) | correct | 24 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Normalized mean distance | correct | 24 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |

| Robustness | Scope | n | Min | Mean | Median | P90 | P95 | Max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| IoU | accepted | 23 | 0.99 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| Mean corner distance per image (px) | accepted | 23 | 0.00 | 0.20 | 0.00 | 0.76 | 0.92 | 2.00 |
| Maximum corner distance per image (px) | accepted | 23 | 0.00 | 0.30 | 0.00 | 1.41 | 1.48 | 2.00 |
| Normalized mean distance | accepted | 23 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| IoU | correct | 23 | 0.99 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| Mean corner distance per image (px) | correct | 23 | 0.00 | 0.20 | 0.00 | 0.76 | 0.92 | 2.00 |
| Maximum corner distance per image (px) | correct | 23 | 0.00 | 0.30 | 0.00 | 1.41 | 1.48 | 2.00 |
| Normalized mean distance | correct | 23 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |

| Group | Perspective scope | Images | OCR eligible | Original CER / WER | Perspective CER / WER |
| --- | --- | --- | --- | --- | --- |
| Development | accepted | 8 | 8 | 56.94% / 70.37% | 20.91% / 47.22% |
| Development | correct annotated | 8 | 8 | 56.94% / 70.37% | 20.91% / 47.22% |
| Development | fallback | 21 | 18 | 10.93% / 25.88% | 10.93% / 25.88% |
| CORD | accepted | 3 | 3 | 39.93% / 53.79% | 11.82% / 30.61% |
| CORD | fallback | 96 | 96 | 66.09% / 89.92% | 66.09% / 89.92% |
| Pakistan-style | accepted | 24 | 24 | 2.55% / 23.45% | 2.54% / 23.58% |
| Pakistan-style | correct annotated | 24 | 24 | 2.55% / 23.45% | 2.54% / 23.58% |
| Robustness | accepted | 23 | 23 | 21.47% / 38.97% | 17.46% / 40.07% |
| Robustness | correct annotated | 23 | 23 | 21.47% / 38.97% | 17.46% / 40.07% |
| Robustness | fallback | 1 | 0 | N/A / N/A | N/A / N/A |

| Group | Accepted output dimensions (median W × H px) | Warp invocations | Median warp ms |
| --- | --- | --- | --- |
| Development | 391 × 536 | 8 | 1.96 |
| CORD | 372 × 870 | 3 | 2.53 |
| Pakistan-style | 578 × 570 | 24 | 2.30 |
| Robustness | 560 × 573 | 23 | 2.37 |

## Structured receipt and line-item extraction

Field cells contain **correct / annotated (%)** followed by **wrong / missing** in brackets. The aggregate JSON also reports unsupported, explicitly absent and other reference-status counts.

| Field | CORD clean | CORD OCR | Pakistan-style clean | Pakistan-style OCR | Robustness clean | Robustness OCR |
| --- | --- | --- | --- | --- | --- | --- |
| Merchant | N/A | N/A | 24/24 (100.00%) [0/0] | 23/24 (95.83%) [1/0] | 23/23 (100.00%) [0/0] | 16/23 (69.57%) [6/1] |
| Transaction Date | N/A | N/A | 24/24 (100.00%) [0/0] | 14/24 (58.33%) [5/5] | 23/23 (100.00%) [0/0] | 11/23 (47.83%) [1/11] |
| Transaction Time | N/A | N/A | 16/16 (100.00%) [0/0] | 5/16 (31.25%) [2/9] | 15/15 (100.00%) [0/0] | 5/15 (33.33%) [1/9] |
| Receipt Number | N/A | N/A | 20/20 (100.00%) [0/0] | 8/20 (40.00%) [7/5] | 19/19 (100.00%) [0/0] | 1/19 (5.26%) [8/10] |
| Currency | N/A | N/A | 24/24 (100.00%) [0/0] | 23/24 (95.83%) [0/1] | 23/23 (100.00%) [0/0] | 22/23 (95.65%) [0/1] |
| Subtotal | 35/63 (55.56%) [0/28] | 8/63 (12.70%) [1/54] | 24/24 (100.00%) [0/0] | 6/24 (25.00%) [7/11] | 23/23 (100.00%) [0/0] | 6/23 (26.09%) [2/15] |
| Tax | 9/39 (23.08%) [0/30] | 2/39 (5.13%) [0/37] | 16/16 (100.00%) [0/0] | 5/16 (31.25%) [0/11] | 16/16 (100.00%) [0/0] | 4/16 (25.00%) [1/11] |
| Discount | 2/5 (40.00%) [0/3] | 1/5 (20.00%) [0/4] | 6/6 (100.00%) [0/0] | 0/6 (0.00%) [6/0] | 6/6 (100.00%) [0/0] | 1/6 (16.67%) [4/1] |
| Service Charge | 4/12 (33.33%) [0/8] | 0/12 (0.00%) [0/12] | 4/4 (100.00%) [0/0] | 1/4 (25.00%) [2/1] | 4/4 (100.00%) [0/0] | 2/4 (50.00%) [0/2] |
| Grand Total | 50/94 (53.19%) [0/44] | 10/94 (10.64%) [1/83] | 24/24 (100.00%) [0/0] | 8/24 (33.33%) [6/10] | 23/23 (100.00%) [0/0] | 6/23 (26.09%) [3/14] |
| Payment Method | N/A | N/A | 20/20 (100.00%) [0/0] | 6/20 (30.00%) [0/14] | 19/19 (100.00%) [0/0] | 6/19 (31.58%) [0/13] |

| Group | Input | Eligible receipts | Matched | Extra | Missed | Exact surface | Child rows excluded | Precision | Recall | F1 | Qty | Unit price | Line total |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Development | clean | 26 | 100 | 2 | 2 | 100 | 0 | 98.04% | 98.04% | 98.04% | 9/9 (100.00%) | 2/2 (100.00%) | 68/68 (100.00%) |
| Development | production | 26 | 48 | 44 | 54 | 48 | 0 | 52.17% | 47.06% | 49.48% | 8/9 (88.89%) | 2/2 (100.00%) | 16/68 (23.53%) |
| CORD | clean | 99 | 37 | 196 | 205 | 37 | 36 | 15.88% | 15.29% | 15.58% | 3/211 (1.42%) | 3/67 (4.48%) | 35/233 (15.02%) |
| CORD | production | 99 | 9 | 70 | 233 | 9 | 36 | 11.39% | 3.72% | 5.61% | 3/211 (1.42%) | 3/67 (4.48%) | 8/233 (3.43%) |
| Pakistan-style | clean | 24 | 146 | 0 | 7 | 146 | 0 | 100.00% | 95.42% | 97.66% | 146/153 (95.42%) | 146/153 (95.42%) | 146/153 (95.42%) |
| Pakistan-style | production | 24 | 47 | 98 | 106 | 47 | 0 | 32.41% | 30.72% | 31.54% | 40/153 (26.14%) | 29/153 (18.95%) | 28/153 (18.30%) |
| Robustness | clean | 23 | 148 | 0 | 6 | 148 | 0 | 100.00% | 96.10% | 98.01% | 148/154 (96.10%) | 148/154 (96.10%) | 148/154 (96.10%) |
| Robustness | production | 23 | 29 | 77 | 125 | 29 | 0 | 27.36% | 18.83% | 22.31% | 26/154 (16.88%) | 21/154 (13.64%) | 16/154 (10.39%) |

## Category classification

| Group | Mode | Eligible | Correct | Missing rate | Extra | Other rate | Ambiguous rate | Accuracy | Micro P / R / F1 | Macro F1 | Weighted F1 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Development | clean | 34 | 32 | 0.00% | 0 | 8.82% | 2.94% | 94.12% | 94.12% / 94.12% / 94.12% | 95.49% | 94.03% |
| Development | conditional | 32 | 31 | 0.00% | 0 | 9.38% | 3.12% | 96.88% | 96.88% / 96.88% / 96.88% | 97.33% | 96.88% |
| Development | end_to_end | 34 | 31 | 5.88% | 2 | 8.82% | 2.78% | 91.18% | 91.18% / 91.18% / 91.18% | 93.27% | 91.09% |
| CORD | clean | 0 | 0 | N/A | 0 | N/A | N/A | N/A | N/A / N/A / N/A | N/A | N/A |
| CORD | conditional | 0 | 0 | N/A | 0 | N/A | N/A | N/A | N/A / N/A / N/A | N/A | N/A |
| CORD | end_to_end | 0 | 0 | N/A | 0 | N/A | N/A | N/A | N/A / N/A / N/A | N/A | N/A |
| Pakistan-style | clean | 150 | 37 | 0.00% | 0 | 81.33% | 0.00% | 24.67% | 24.67% / 24.67% / 24.67% | 23.77% | 21.27% |
| Pakistan-style | conditional | 47 | 7 | 0.00% | 0 | 87.23% | 0.00% | 14.89% | 14.89% / 14.89% / 14.89% | 17.01% | 14.99% |
| Pakistan-style | end_to_end | 150 | 7 | 68.67% | 98 | 27.33% | 0.00% | 4.67% | 4.83% / 4.67% / 4.75% | 6.33% | 5.95% |
| Robustness | clean | 152 | 43 | 0.00% | 0 | 79.61% | 0.00% | 28.29% | 28.29% / 28.29% / 28.29% | 26.40% | 24.96% |
| Robustness | conditional | 29 | 6 | 0.00% | 0 | 79.31% | 0.00% | 20.69% | 20.69% / 20.69% / 20.69% | 13.89% | 22.99% |
| Robustness | end_to_end | 152 | 6 | 80.92% | 77 | 15.13% | 0.00% | 3.95% | 5.66% / 3.95% / 4.65% | 5.33% | 5.79% |

### Pakistan-style per-category metrics

| Category | Mode | Reference support | TP | FP | FN | Precision | Recall | F1 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Clothing & Footwear | clean | 9 | 4 | 0 | 5 | 100.00% | 44.44% | 61.54% |
| Clothing & Footwear | conditional | 3 | 3 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| Clothing & Footwear | end_to_end | 9 | 3 | 1 | 6 | 75.00% | 33.33% | 46.15% |
| Education | clean | 8 | 0 | 0 | 8 | N/A | 0.00% | 0.00% |
| Education | conditional | 6 | 0 | 0 | 6 | N/A | 0.00% | 0.00% |
| Education | end_to_end | 8 | 0 | 0 | 8 | N/A | 0.00% | 0.00% |
| Entertainment | clean | 13 | 0 | 0 | 13 | N/A | 0.00% | 0.00% |
| Entertainment | conditional | 6 | 0 | 0 | 6 | N/A | 0.00% | 0.00% |
| Entertainment | end_to_end | 13 | 0 | 0 | 13 | N/A | 0.00% | 0.00% |
| Food & Dining | clean | 13 | 0 | 0 | 13 | N/A | 0.00% | 0.00% |
| Food & Dining | conditional | 5 | 0 | 0 | 5 | N/A | 0.00% | 0.00% |
| Food & Dining | end_to_end | 13 | 0 | 0 | 13 | N/A | 0.00% | 0.00% |
| Groceries | clean | 9 | 3 | 0 | 6 | 100.00% | 33.33% | 50.00% |
| Groceries | conditional | 2 | 1 | 0 | 1 | 100.00% | 50.00% | 66.67% |
| Groceries | end_to_end | 9 | 1 | 2 | 8 | 33.33% | 11.11% | 16.67% |
| Healthcare | clean | 9 | 1 | 5 | 8 | 16.67% | 11.11% | 13.33% |
| Healthcare | conditional | 5 | 0 | 0 | 5 | N/A | 0.00% | 0.00% |
| Healthcare | end_to_end | 9 | 0 | 5 | 9 | 0.00% | 0.00% | 0.00% |
| Household | clean | 10 | 0 | 0 | 10 | N/A | 0.00% | 0.00% |
| Household | conditional | 1 | 0 | 0 | 1 | N/A | 0.00% | 0.00% |
| Household | end_to_end | 10 | 0 | 0 | 10 | N/A | 0.00% | 0.00% |
| Inventory | clean | 8 | 8 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| Inventory | conditional | 0 | 0 | 0 | 0 | N/A | N/A | N/A |
| Inventory | end_to_end | 8 | 0 | 3 | 8 | 0.00% | 0.00% | 0.00% |
| Office Supplies | clean | 13 | 0 | 0 | 13 | N/A | 0.00% | 0.00% |
| Office Supplies | conditional | 3 | 0 | 0 | 3 | N/A | 0.00% | 0.00% |
| Office Supplies | end_to_end | 13 | 0 | 0 | 13 | N/A | 0.00% | 0.00% |
| Other | clean | 14 | 14 | 108 | 0 | 11.48% | 100.00% | 20.59% |
| Other | conditional | 1 | 1 | 40 | 0 | 2.44% | 100.00% | 4.76% |
| Other | end_to_end | 14 | 1 | 125 | 13 | 0.79% | 7.14% | 1.43% |
| Personal Care | clean | 10 | 5 | 0 | 5 | 100.00% | 50.00% | 66.67% |
| Personal Care | conditional | 4 | 2 | 0 | 2 | 100.00% | 50.00% | 66.67% |
| Personal Care | end_to_end | 10 | 2 | 1 | 8 | 66.67% | 20.00% | 30.77% |
| Software & Subscriptions | clean | 12 | 0 | 0 | 12 | N/A | 0.00% | 0.00% |
| Software & Subscriptions | conditional | 2 | 0 | 0 | 2 | N/A | 0.00% | 0.00% |
| Software & Subscriptions | end_to_end | 12 | 0 | 0 | 12 | N/A | 0.00% | 0.00% |
| Transportation | clean | 8 | 0 | 0 | 8 | N/A | 0.00% | 0.00% |
| Transportation | conditional | 4 | 0 | 0 | 4 | N/A | 0.00% | 0.00% |
| Transportation | end_to_end | 8 | 0 | 0 | 8 | N/A | 0.00% | 0.00% |
| Travel | clean | 7 | 0 | 0 | 7 | N/A | 0.00% | 0.00% |
| Travel | conditional | 2 | 0 | 0 | 2 | N/A | 0.00% | 0.00% |
| Travel | end_to_end | 7 | 0 | 0 | 7 | N/A | 0.00% | 0.00% |
| Utilities | clean | 7 | 2 | 0 | 5 | 100.00% | 28.57% | 44.44% |
| Utilities | conditional | 3 | 0 | 0 | 3 | N/A | 0.00% | 0.00% |
| Utilities | end_to_end | 7 | 0 | 1 | 7 | 0.00% | 0.00% | 0.00% |

### Robustness per-category metrics

| Category | Mode | Reference support | TP | FP | FN | Precision | Recall | F1 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Clothing & Footwear | clean | 14 | 12 | 0 | 2 | 100.00% | 85.71% | 92.31% |
| Clothing & Footwear | conditional | 4 | 4 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| Clothing & Footwear | end_to_end | 14 | 4 | 2 | 10 | 66.67% | 28.57% | 40.00% |
| Education | clean | 14 | 0 | 0 | 14 | N/A | 0.00% | 0.00% |
| Education | conditional | 5 | 0 | 0 | 5 | N/A | 0.00% | 0.00% |
| Education | end_to_end | 14 | 0 | 0 | 14 | N/A | 0.00% | 0.00% |
| Entertainment | clean | 4 | 0 | 0 | 4 | N/A | 0.00% | 0.00% |
| Entertainment | conditional | 2 | 0 | 0 | 2 | N/A | 0.00% | 0.00% |
| Entertainment | end_to_end | 4 | 0 | 0 | 4 | N/A | 0.00% | 0.00% |
| Food & Dining | clean | 10 | 0 | 0 | 10 | N/A | 0.00% | 0.00% |
| Food & Dining | conditional | 1 | 0 | 0 | 1 | N/A | 0.00% | 0.00% |
| Food & Dining | end_to_end | 10 | 0 | 0 | 10 | N/A | 0.00% | 0.00% |
| Groceries | clean | 6 | 2 | 0 | 4 | 100.00% | 33.33% | 50.00% |
| Groceries | conditional | 1 | 0 | 0 | 1 | N/A | 0.00% | 0.00% |
| Groceries | end_to_end | 6 | 0 | 0 | 6 | N/A | 0.00% | 0.00% |
| Healthcare | clean | 11 | 0 | 0 | 11 | N/A | 0.00% | 0.00% |
| Healthcare | conditional | 3 | 0 | 0 | 3 | N/A | 0.00% | 0.00% |
| Healthcare | end_to_end | 11 | 0 | 0 | 11 | N/A | 0.00% | 0.00% |
| Household | clean | 12 | 0 | 0 | 12 | N/A | 0.00% | 0.00% |
| Household | conditional | 0 | 0 | 0 | 0 | N/A | N/A | N/A |
| Household | end_to_end | 12 | 0 | 0 | 12 | N/A | 0.00% | 0.00% |
| Inventory | clean | 7 | 7 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| Inventory | conditional | 0 | 0 | 0 | 0 | N/A | N/A | N/A |
| Inventory | end_to_end | 7 | 0 | 1 | 7 | 0.00% | 0.00% | 0.00% |
| Office Supplies | clean | 13 | 0 | 0 | 13 | N/A | 0.00% | 0.00% |
| Office Supplies | conditional | 2 | 0 | 0 | 2 | N/A | 0.00% | 0.00% |
| Office Supplies | end_to_end | 13 | 0 | 0 | 13 | N/A | 0.00% | 0.00% |
| Other | clean | 12 | 12 | 109 | 0 | 9.92% | 100.00% | 18.05% |
| Other | conditional | 0 | 0 | 23 | 0 | 0.00% | N/A | 0.00% |
| Other | end_to_end | 12 | 0 | 97 | 12 | 0.00% | 0.00% | 0.00% |
| Personal Care | clean | 8 | 6 | 0 | 2 | 100.00% | 75.00% | 85.71% |
| Personal Care | conditional | 4 | 2 | 0 | 2 | 100.00% | 50.00% | 66.67% |
| Personal Care | end_to_end | 8 | 2 | 0 | 6 | 100.00% | 25.00% | 40.00% |
| Software & Subscriptions | clean | 8 | 0 | 0 | 8 | N/A | 0.00% | 0.00% |
| Software & Subscriptions | conditional | 2 | 0 | 0 | 2 | N/A | 0.00% | 0.00% |
| Software & Subscriptions | end_to_end | 8 | 0 | 0 | 8 | N/A | 0.00% | 0.00% |
| Transportation | clean | 9 | 0 | 0 | 9 | N/A | 0.00% | 0.00% |
| Transportation | conditional | 1 | 0 | 0 | 1 | N/A | 0.00% | 0.00% |
| Transportation | end_to_end | 9 | 0 | 0 | 9 | N/A | 0.00% | 0.00% |
| Travel | clean | 12 | 0 | 0 | 12 | N/A | 0.00% | 0.00% |
| Travel | conditional | 3 | 0 | 0 | 3 | N/A | 0.00% | 0.00% |
| Travel | end_to_end | 12 | 0 | 0 | 12 | N/A | 0.00% | 0.00% |
| Utilities | clean | 12 | 4 | 0 | 8 | 100.00% | 33.33% | 50.00% |
| Utilities | conditional | 1 | 0 | 0 | 1 | N/A | 0.00% | 0.00% |
| Utilities | end_to_end | 12 | 0 | 0 | 12 | N/A | 0.00% | 0.00% |

## Robustness and deskew

| Condition | CER clean → changed | WER clean → changed | Geometry clean → changed | Fields correct / eligible | Categories correct / eligible | End-to-end ms clean → changed |
| --- | --- | --- | --- | --- | --- | --- |
| gaussian-noise | 3.41% → 12.60% | 20.97% → 33.87% | correct → correct | 7/10 (70.00%) → 6/10 (60.00%) | 1/4 → 0/4 | 286.72 → 317.45 |
| salt-pepper | 15.88% → 67.97% | 64.29% → 92.86% | correct → correct | 2/9 (22.22%) → 1/9 (11.11%) | 0/4 → 0/4 | 304.02 → 285.61 |
| uneven-lighting | 14.70% → 71.27% | 56.58% → 94.74% | correct → correct | 3/7 (42.86%) → 1/7 (14.29%) | 0/7 → 0/7 | 331.39 → 235.78 |
| low-contrast | 6.78% → 3.52% | 40.35% → 22.81% | correct → correct | 6/9 (66.67%) → 8/9 (88.89%) | 0/4 → 0/4 | 269.61 → 275.55 |
| motion-blur | 4.55% → 81.59% | 31.82% → 100.00% | correct → correct | 5/8 (62.50%) → 1/8 (12.50%) | 1/9 → 0/9 | 337.94 → 382.91 |
| gaussian-blur | 14.51% → 73.10% | 54.95% → 96.70% | correct → correct | 2/8 (25.00%) → 1/8 (12.50%) | 0/9 → 0/9 | 325.29 → 380.29 |
| reduced-resolution | 14.68% → 97.02% | 56.25% → 100.00% | correct → correct | 3/9 (33.33%) → 1/9 (11.11%) | 1/7 → 0/7 | 303.61 → 151.55 |
| rotation | 6.89% → 12.66% | 46.07% → 58.43% | correct → correct | 6/8 (75.00%) → 2/8 (25.00%) | 1/9 → 0/9 | 318.79 → 338.87 |
| perspective | 2.63% → 6.58% | 23.29% → 39.73% | correct → correct | 8/9 (88.89%) → 4/9 (44.44%) | 1/6 → 0/6 | 308.86 → 316.32 |
| shadow | 14.63% → 70.74% | 59.30% → 94.19% | correct → correct | 2/8 (25.00%) → 1/8 (12.50%) | 1/8 → 0/8 | 382.37 → 240.08 |
| distractors | 16.63% → 16.63% | 60.76% → 60.76% | correct → correct | 3/8 (37.50%) → 3/8 (37.50%) | 0/7 → 0/7 | 323.70 → 358.05 |
| partial | 7.46% → N/A | 44.83% → N/A | correct → fallback | 4/8 (50.00%) → N/A | 0/4 → 0/0 | 284.30 → 228.95 |

| Condition | Angle cap (°) | Expected (°) | Estimated (°) | Applied (°) | Estimate error (°) | Model residual (°) | Evidence lines | Decision | ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| clean | 8.0 | 0.0 | -0.13 | 0.00 | 0.13 | 0.00 | 84 | The estimated rotation is already small. | 154.77 |
| clean | 15.0 | 0.0 | -0.13 | 0.00 | 0.13 | 0.00 | 84 | The estimated rotation is already small. | 143.83 |
| rotation | 8.0 | 11.0 | 10.82 | 0.00 | 0.18 | 11.00 | 98 | Estimated angle exceeds the configured limit. | 155.61 |
| rotation | 15.0 | 11.0 | 10.82 | 10.82 | 0.18 | 0.18 | 98 | Consistent interior line directions. | 162.41 |

## Local processing time

### Development

| Stage (ms) | n | Min | Mean | Median | P90 | P95 | Max |
| --- | --- | --- | --- | --- | --- | --- | --- |
| acquisition | 29 | 1.78 | 4.83 | 3.94 | 6.81 | 8.49 | 24.99 |
| boundary search | 29 | 0.77 | 11.12 | 2.32 | 25.94 | 39.13 | 50.32 |
| categorization | 28 | 0.33 | 0.69 | 0.64 | 0.97 | 1.37 | 1.52 |
| detection preparation | 29 | 0.84 | 2.69 | 1.86 | 3.35 | 7.83 | 16.28 |
| detection total | 29 | 1.67 | 14.76 | 5.66 | 30.23 | 43.67 | 52.57 |
| end to end | 29 | 139.11 | 217.30 | 206.85 | 270.30 | 296.77 | 310.21 |
| ocr invocation | 29 | 133.29 | 194.15 | 184.50 | 246.10 | 256.36 | 284.71 |
| ocr total | 29 | 133.49 | 194.63 | 185.00 | 246.64 | 256.90 | 285.49 |
| parsing | 28 | 0.18 | 0.82 | 0.72 | 1.26 | 1.33 | 1.61 |
| perspective | 8 | 1.67 | 1.96 | 1.96 | 2.20 | 2.22 | 2.24 |
| preprocessing | 29 | 0.21 | 1.54 | 0.69 | 1.21 | 1.40 | 25.02 |
| Comparison search | 29 | 541.72 | 804.37 | 750.16 | 1,036.29 | 1,136.81 | 1,240.44 |
| Repeated warmed panel, end-to-end | 9 | 194.51 | 253.22 | 243.97 | 318.64 | 321.51 | 324.38 |

### CORD

| Stage (ms) | n | Min | Mean | Median | P90 | P95 | Max |
| --- | --- | --- | --- | --- | --- | --- | --- |
| acquisition | 99 | 1.92 | 37.38 | 22.75 | 105.76 | 167.19 | 177.77 |
| boundary search | 99 | 0.23 | 6.51 | 2.16 | 21.78 | 25.91 | 30.78 |
| categorization | 72 | 0.33 | 0.57 | 0.50 | 0.94 | 1.09 | 2.12 |
| detection preparation | 99 | 0.42 | 11.13 | 9.88 | 24.88 | 32.37 | 44.41 |
| detection total | 99 | 0.97 | 18.28 | 12.82 | 43.58 | 47.90 | 60.30 |
| end to end | 99 | 134.02 | 270.38 | 250.49 | 424.28 | 487.97 | 591.27 |
| ocr invocation | 99 | 127.39 | 205.11 | 202.19 | 265.95 | 298.34 | 380.83 |
| ocr total | 99 | 127.52 | 205.55 | 202.57 | 266.49 | 299.32 | 381.94 |
| parsing | 72 | 0.23 | 0.69 | 0.65 | 1.08 | 1.38 | 1.68 |
| perspective | 3 | 1.95 | 2.40 | 2.53 | 2.67 | 2.69 | 2.71 |
| preprocessing | 99 | 0.16 | 8.14 | 1.61 | 37.69 | 40.69 | 57.27 |
| Comparison search | 99 | 529.07 | 1,119.64 | 1,020.26 | 1,876.03 | 2,154.80 | 2,751.37 |
| Repeated warmed panel, end-to-end | 9 | 167.94 | 343.55 | 413.90 | 441.67 | 454.37 | 467.07 |

### Pakistan-style

| Stage (ms) | n | Min | Mean | Median | P90 | P95 | Max |
| --- | --- | --- | --- | --- | --- | --- | --- |
| acquisition | 24 | 2.10 | 3.57 | 3.55 | 4.37 | 4.61 | 5.03 |
| boundary search | 24 | 21.03 | 25.31 | 24.20 | 29.93 | 30.75 | 32.74 |
| categorization | 24 | 0.63 | 0.96 | 0.94 | 1.21 | 1.26 | 1.39 |
| detection preparation | 24 | 1.46 | 1.96 | 1.80 | 2.53 | 2.81 | 2.90 |
| detection total | 24 | 24.60 | 30.11 | 28.91 | 35.41 | 36.50 | 38.84 |
| end to end | 24 | 262.43 | 306.69 | 310.02 | 342.36 | 344.48 | 349.69 |
| ocr invocation | 24 | 226.42 | 268.82 | 270.13 | 296.99 | 305.27 | 306.64 |
| ocr total | 24 | 227.16 | 269.66 | 271.04 | 298.07 | 306.11 | 307.73 |
| parsing | 24 | 1.12 | 1.75 | 1.63 | 2.54 | 2.65 | 2.79 |
| perspective | 24 | 1.75 | 2.35 | 2.30 | 2.69 | 2.99 | 3.54 |
| preprocessing | 24 | 0.42 | 0.55 | 0.52 | 0.68 | 0.70 | 0.74 |
| Comparison search | 24 | 996.17 | 1,094.69 | 1,102.07 | 1,168.35 | 1,211.68 | 1,240.73 |
| Repeated warmed panel, end-to-end | 9 | 288.56 | 314.69 | 313.20 | 335.20 | 339.95 | 344.70 |

### Robustness

| Stage (ms) | n | Min | Mean | Median | P90 | P95 | Max |
| --- | --- | --- | --- | --- | --- | --- | --- |
| acquisition | 24 | 1.10 | 4.42 | 4.13 | 6.58 | 7.40 | 11.93 |
| boundary search | 24 | 1.21 | 25.92 | 25.42 | 33.30 | 34.73 | 55.97 |
| categorization | 24 | 0.40 | 0.88 | 0.88 | 1.25 | 1.30 | 1.85 |
| detection preparation | 24 | 0.59 | 1.98 | 1.97 | 2.40 | 3.01 | 3.19 |
| detection total | 24 | 2.74 | 30.75 | 30.80 | 38.99 | 41.57 | 62.85 |
| end to end | 24 | 151.55 | 303.67 | 312.59 | 373.62 | 382.06 | 382.91 |
| ocr invocation | 24 | 136.30 | 264.72 | 270.78 | 318.84 | 338.10 | 342.37 |
| ocr total | 24 | 136.52 | 265.44 | 271.61 | 320.06 | 338.89 | 343.04 |
| parsing | 24 | 0.21 | 1.49 | 1.54 | 2.30 | 2.77 | 3.15 |
| perspective | 23 | 1.27 | 2.48 | 2.37 | 3.13 | 3.92 | 4.18 |
| preprocessing | 24 | 0.23 | 0.57 | 0.54 | 0.67 | 0.85 | 1.25 |
| Comparison search | 24 | 566.94 | 1,075.27 | 1,087.30 | 1,236.57 | 1,244.26 | 1,397.93 |
| Repeated warmed panel, end-to-end | 9 | 258.75 | 299.30 | 311.08 | 326.46 | 326.51 | 326.57 |
