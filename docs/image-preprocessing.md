# Receipt image preprocessing

Phase 3 takes the upright array produced by [image acquisition](image-acquisition.md). The preprocessing module and configuration live in [receiptiq/preprocessing.py](../receiptiq/preprocessing.py). The [Streamlit view](../receiptiq/preprocessing_view.py) supplies settings and displays results. It runs the same functions as scripts and tests.

## Image stages and timing

| Stage | Representation | Purpose |
| --- | --- | --- |
| Original | RGB as height × width × 3, or an existing height × width grayscale array | Read-only view of the input pixels |
| Resized | Same layout and channel order as the input | Limit the long side before heavier operations |
| Grayscale, denoised, or contrast enhanced | Height × width with intensities from 0 to 255 | Process brightness and local contrast |
| Thresholded or morphology | Height × width with values 0 and 255 | Separate text and background |
| Canny edges | Height × width with white edge pixels on black | Expose an edge map for later detection |

All stages have unsigned 8-bit pixels. The final image points to the last stage on the intensity path. Canny branches from grayscale or denoised grayscale and has its own result. When denoised input is requested and filtering is disabled, the edge stage uses grayscale and records that choice. The original uploaded bytes and SHA-256 stay with the acquisition result. The preprocessing module borrows the original array without writing to it and allocates new pixels for transformations. Each executed operation uses a monotonic high-resolution timer and records its parameters, dimensions, data type, and elapsed time. The total includes pipeline bookkeeping. Skipped stages are listed separately.

## Resizing and interpolation

Image resolution describes the pixel dimensions and the amount of sampled detail. Aspect ratio is width divided by height. `resize_image` limits the long side to 1,600 pixels by default and multiplies both dimensions by the same factor, rounded to whole pixels. A 2,400 × 1,800 image becomes 1,600 × 1,200. A 520 × 690 image already fits and is reused.

Interpolation estimates the value at each new pixel location. Area interpolation combines contributions from the source area covered by each output pixel, which limits aliasing during downsampling. Nearest-neighbor interpolation picks a single source pixel. Bilinear uses neighboring pixels with distance-based weights, and bicubic uses a wider neighborhood. The synthetic fixture generator uses cubic interpolation to make a higher-resolution variant.

Reducing pixel count can lower memory use and processing time. Excessive downsampling can erase decimal points and thin strokes. OCR readability depends on how much character detail survives. [OpenCV scaling and interpolation](https://docs.opencv.org/4.x/da/d6e/tutorial_py_geometric_transformations.html)

**Viva — Why scale both dimensions together?** It preserves the proportions of characters and the receipt, apart from rounding to whole pixels.

## Grayscale conversion

`to_grayscale` uses `cv2.COLOR_RGB2GRAY` for a color image and reuses an existing two-dimensional grayscale array. It replaces each RGB pixel with one weighted intensity, approximately 0.299 × red + 0.587 × green + 0.114 × blue. Pure red becomes about 76 and pure blue about 29. Grayscale reduces the data used by the intensity algorithms and keeps up to 256 levels. Colors with similar grayscale intensities can become indistinguishable.

**Viva — How is grayscale different from binary?** A grayscale receipt can contain many shades, including shadows. Binary thresholding gives each pixel one of two values.

## Noise, convolution, and filtering

Noise is an unwanted variation in the recorded signal. Fine speckle can come from the sensor or compression. Salt-and-pepper noise appears as isolated bright or dark dots. ReceiptIQ selects one filter in `reduce_noise`. The None setting skips the operation entirely.

| Method | How it works and important parameters | Example, advantages, and limitations |
| --- | --- | --- |
| Gaussian | `cv2.GaussianBlur` uses a weighted convolution. A kernel slides over the image and combines neighborhood values, with greater weight near the center. The odd kernel size controls the neighborhood. Sigma controls spread, and zero lets OpenCV derive it from kernel size. | A 3 × 3 filter softens a bright speck and spreads some intensity to its neighbors. It reduces fine fluctuations. Larger kernels or sigma can soften thin letters and punctuation. |
| Median | `cv2.medianBlur` sorts or selects from an odd-sized neighborhood and returns its middle value. It uses no weighted sum. | In a 3 × 3 patch with eight gray pixels and one white outlier, the median is gray. This removes isolated spikes. Too large a window can erase narrow strokes. |

**Viva — What is convolution here?** The filter kernel supplies weights. Multiply the neighborhood samples by their weights and add them to form the output pixel.

**Viva — When would you choose median instead of Gaussian?** Median is useful for isolated dark or bright impulses. Gaussian is useful for gentler smoothing of distributed noise. [OpenCV smoothing](https://docs.opencv.org/4.x/d4/d13/tutorial_py_filtering.html)

## Histograms and contrast

A histogram counts how many pixels have each intensity. Contrast is the separation between darker and lighter regions. `enhance_contrast` can leave those intensities alone or apply one of the following methods.

| Method | How it works and important parameters | Example, advantages, and limitations |
| --- | --- | --- |
| Histogram equalization | `cv2.equalizeHist` uses the cumulative histogram of the whole image to remap input intensities. There is no separate clip or tile setting for this method. | A receipt with most intensities in a narrow band can occupy a wider range. The global remap is simple and can still leave shaded regions unclear or make noise more obvious. |
| CLAHE | `cv2.createCLAHE` equalizes local tile histograms, clips high bins, redistributes their excess, and interpolates neighboring tile mappings. The clip limit controls how strongly peaks can contribute. The grid gives tile columns and rows. Defaults are 2.0 and 8 × 8. | Local tiles can distinguish faded print within a shadow. Many small tiles or a high clip limit can emphasize texture and noise. |

**Viva — Why can a global histogram miss a shadow?** It pools frequencies across the whole image and has no record of which region contained a given pixel.

**Viva — What does the clip limit do?** It limits how much a concentrated bin can affect local remapping, helping restrain noise amplification. [OpenCV histogram equalization and CLAHE](https://docs.opencv.org/4.x/d5/daf/tutorial_py_histogram_equalization.html)

## Thresholding

`threshold_image` can keep grayscale or map each intensity to 0 or 255. With the default dark-text polarity, a pixel at or below the cutoff becomes black. Inverse polarity swaps the two output values. The thresholded view can make character shapes easier to inspect. It discards intermediate shades, so it can erase faint text.

| Method | How it works and important parameters | Example, advantages, and limitations |
| --- | --- | --- |
| Global | `cv2.threshold` applies a fixed cutoff from 0 to 255 everywhere. | At cutoff 128, intensity 120 becomes black and 140 becomes white. It is predictable under uniform lighting. A shadow can turn some background black too. |
| Otsu | `cv2.threshold` with `THRESH_OTSU` tests global splits of the histogram and selects one that minimizes the combined within-class variance. The chosen cutoff is recorded. | With dark samples near 20 and bright samples near 220, Otsu can separate the groups automatically. A single split can struggle with overlapping classes under uneven lighting. |
| Adaptive mean | `cv2.adaptiveThreshold` uses the local mean minus C. The odd block size selects the neighborhood and C shifts the cutoff. | Each side of a shaded receipt gets a different cutoff. Too small a block may follow individual strokes and create artifacts. |
| Adaptive Gaussian | The adaptive calculation gives more weight to pixels near the center and subtracts C. The same block and C controls apply. | A shadow near one corner can have less effect on a pixel farther from it. The result can still emphasize texture or damage weak marks with unsuitable settings. |

**Viva — Why can Otsu fail on a shadowed receipt?** Otsu still uses one threshold. Paper in shadow and ink in well-lit areas can overlap in intensity.

**Viva — What is the difference between the two adaptive methods?** Mean gives the neighborhood equal weights. Gaussian gives closer pixels greater weights. [OpenCV thresholding](https://docs.opencv.org/4.x/d7/d4d/tutorial_py_thresholding.html)

## Morphology

A structuring element marks which neighbors participate in a shape operation. `apply_morphology` uses OpenCV with a configurable odd kernel size, rectangle, cross, or ellipse shape, and iteration count. It treats text as foreground. For dark text, it temporarily flips the binary image to make text white for OpenCV and restores the polarity afterward. Morphology starts disabled.

| Method | How it works | Example, advantages, and limitations |
| --- | --- | --- |
| Erosion | Retains foreground where the structuring element fits inside it. | A 3 × 3 text block shrinks to one pixel with a 3 × 3 rectangular kernel. Small specks can disappear. Thin glyph strokes can disappear too. |
| Dilation | Adds foreground around existing foreground according to the structuring element. | A single pixel grows to a 3 × 3 block with that kernel. Nearby fragments can touch. Closely spaced letters can merge. |
| Opening | Erodes and then dilates with the same element. | An isolated foreground dot can vanish while a sufficiently large block survives. Small characters can vanish with the dot. |
| Closing | Dilates and then erodes with the same element. | A small background hole in a foreground shape can fill. An aggressive setting can bridge separate letters. |

**Viva — What happens when the kernel or iteration count increases?** The operations affect a larger neighborhood or repeat more times. Stronger cleanup can also deform text.

**Viva — Which operation removes specks and which fills small gaps?** Opening usually removes small foreground specks. Closing usually fills small background gaps. [OpenCV morphology](https://docs.opencv.org/4.x/d9/d61/tutorial_py_morphological_ops.html)

## Canny edges

An edge is a sharp change in brightness over space. `canny_edges` uses OpenCV's Canny implementation on grayscale or denoised grayscale. The edge preset smooths with a light Gaussian first. OpenCV measures horizontal and vertical intensity gradients, then applies non-maximum suppression to keep local gradient peaks along the gradient direction. Double thresholding identifies strong and weak responses. Hysteresis retains weak responses connected to strong edges. The default lower and upper thresholds are 50 and 150, and the gradient magnitude uses the L2 norm.

For a dark rectangle on light paper, edges appear near its perimeter. A receipt boundary can create such changes, but so can letters, shadows, and texture. The edge map is a separate image for later geometry work.

**Viva — Why use two thresholds?** The upper threshold identifies reliable edge pixels. The lower threshold lets weaker connected parts of those edges survive. [OpenCV Canny](https://docs.opencv.org/4.x/da/d22/tutorial_py_canny.html)

## Presets and generated examples

| Preset | Starting settings |
| --- | --- |
| Original | Upright acquisition pixels without enhancement or resizing |
| Standard printed receipt | 1,600-pixel cap, grayscale, 3 × 3 Gaussian, and Otsu |
| Uneven lighting | 1,600-pixel cap, grayscale, CLAHE, and adaptive Gaussian thresholding with block size 31 and C = 7 |
| Noisy receipt | 1,600-pixel cap, grayscale, 3 × 3 median, and Otsu |
| Edge detection | 1,600-pixel cap, grayscale, 3 × 3 Gaussian, and a Canny map from the denoised stage |

These are adjustable starting points. None of the presets enables morphology by default. The seven generated variations depict uneven lighting, low contrast, Gaussian noise, salt-and-pepper noise, mild blur, and low and high resolution. They derive from the fictional grocery receipt with a fixed random seed. The comparison sheets contain actual pipeline pixels scaled for display.

![Synthetic receipts shown as original RGB, grayscale, threshold, and Canny](examples/phase3-clean.png)

[View the seven variation comparisons](examples/phase3-variations.png) · [Measured local latency](phase3-measurements.md)
