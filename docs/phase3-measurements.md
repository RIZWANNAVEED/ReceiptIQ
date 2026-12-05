# Phase 3 preprocessing measurements

Each number is the median of 5 measured local CPU runs per fixture and preset using Python 3.12.15 and OpenCV 5.1.0 on Windows AMD64. Each preset had a warm-up before the measured runs. Decoding, fixture generation, output checks, and rendering are outside these timings.

All 12 inputs ran through all five presets. Checks verified original bytes and pixels, output dimensions and data type, grayscale shape, and both pixel values in binary threshold and edge maps. These are synthetic development samples and preliminary latency measurements. OCR accuracy was outside this check.

| Fixture | Input (px) | Original (ms) | Standard printed receipt (ms) | Uneven lighting (ms) | Noisy receipt (ms) | Edge detection (ms) |
| --- | --- | --- | --- | --- | --- | --- |
| Business Inventory | 660 × 570 | 0.010 | 1.065 | 5.380 | 1.228 | 1.932 |
| Education Stationery | 580 × 740 | 0.009 | 1.251 | 5.790 | 1.288 | 2.041 |
| Grocery | 520 × 690 | 0.011 | 0.711 | 4.317 | 1.084 | 1.938 |
| Restaurant | 560 × 650 | 0.011 | 0.709 | 4.461 | 0.872 | 1.824 |
| Transportation | 460 × 610 | 0.009 | 0.602 | 3.681 | 0.569 | 1.331 |
| Uneven Lighting | 520 × 690 | 0.009 | 0.667 | 3.958 | 0.644 | 1.590 |
| Low Contrast | 520 × 690 | 0.009 | 0.699 | 4.319 | 0.826 | 1.511 |
| Gaussian Noise | 520 × 690 | 0.009 | 0.628 | 4.042 | 0.760 | 1.627 |
| Salt And Pepper | 520 × 690 | 0.009 | 0.674 | 4.417 | 0.827 | 2.605 |
| Mild Blur | 520 × 690 | 0.009 | 0.699 | 4.319 | 0.872 | 1.587 |
| Low Resolution | 260 × 345 | 0.009 | 0.349 | 1.313 | 0.245 | 0.504 |
| High Resolution | 1560 × 2070 | 0.015 | 12.264 | 23.368 | 12.984 | 14.346 |

The comparison sheets resize images for display. The Binary output column uses the preset listed in each row. The Canny column uses the Edge detection preset.

- [Clean receipt comparison](examples/phase3-clean.png)
- [Synthetic variation comparison](examples/phase3-variations.png)
