"""Short in-app explanations and reproducible viva suggestions."""

from dataclasses import dataclass

from receiptiq.lab_sources import LINE_FIXTURE


@dataclass(frozen=True)
class Lesson:
    sample: str
    idea: str
    how: str
    observe: str
    code: str
    limitation: str
    question: str


LESSONS = {
    "Image Fundamentals": Lesson(
        "Receipt · Grocery",
        "An RGB image stores three intensity values at each pixel. Pixel coordinates start at the top left.",
        "OpenCV converts RGB with approximately Y = 0.299R + 0.587G + 0.114B. The result has one channel and 256 possible intensity levels.",
        "Inspect a colored pixel, then a white paper pixel. Compare each channel histogram and the gray value.",
        "acquisition.py and preprocessing.to_grayscale",
        "A grayscale value loses color information. Encoded file size depends on compression.",
        "Why can two images with the same resolution occupy different file sizes?",
    ),
    "Resize": Lesson(
        "Receipt · Grocery",
        "Resize changes the pixel grid and can reduce the work done by later algorithms.",
        "Choose a target and compare area averaging, nearest pixel, bilinear neighbors and bicubic interpolation.",
        "Reduce the long side to 200 px. Look for lost detail around small receipt characters.",
        "preprocessing.resize_image and resize_pixels",
        "Large downscales can erase characters. Upscaling adds samples without recovering missing detail.",
        "When is area interpolation useful?",
    ),
    "Noise Reduction": Lesson(
        "Variation · Salt And Pepper",
        "Filters reduce unwanted intensity variation before thresholding or edge detection.",
        "Gaussian blur uses a weighted average with weights proportional to exp(−r²/(2σ²)). The nonlinear median filter selects the middle neighborhood value.",
        "Use a 5 × 5 kernel and enable the other filter for comparison. Try artificial noise with a fixed seed.",
        "preprocessing.reduce_noise",
        "A wide kernel blurs text. Median filters can remove thin strokes along with impulse noise.",
        "Why is the median less affected by isolated extreme values?",
    ),
    "Contrast Enhancement": Lesson(
        "Variation · Low Contrast",
        "Contrast enhancement spreads intensities to make faint strokes easier to distinguish.",
        "Equalization uses the global cumulative histogram. CLAHE clips local tile histograms and blends neighboring mappings.",
        "Compare the same grayscale input with CLAHE and global equalization. Start at clip limit 2 and an 8 × 8 grid.",
        "preprocessing.enhance_contrast",
        "Changing the histogram can also amplify background texture and noise.",
        "How does a clipped local histogram differ from a global histogram?",
    ),
    "Thresholding": Lesson(
        "Variation · Uneven Lighting",
        "Thresholding separates foreground from background. Binary pixels have only two values.",
        "Global uses one cutoff, Otsu minimizes weighted within-class variance, and adaptive methods use local mean or Gaussian-weighted mean minus C.",
        "Use adaptive Gaussian with a 31-pixel block and C = 7, then compare the fixed global reference.",
        "preprocessing.threshold_image",
        "Shadows can defeat a global cutoff. Local methods can introduce small islands or remove text.",
        "Why does uneven lighting make a single threshold harder to choose?",
    ),
    "Morphological Operations": Lesson(
        "Variation · Salt And Pepper",
        "Morphology changes foreground structures using a small structuring element.",
        "Erosion shrinks foreground, dilation expands it, opening erodes then dilates, and closing dilates then erodes. The production implementation accounts for text polarity.",
        "Try a 3 × 3 cross and one iteration. Read the signed foreground-pixel change.",
        "preprocessing.morphology_kernel and apply_morphology",
        "Large kernels can join characters or erase punctuation.",
        "What happens when erosion is applied to dark text on light paper?",
    ),
    "Edges and Contours": Lesson(
        "Geometry · Perspective",
        "Canny finds boundaries between contrasting regions. Contours trace connected edging into point sequences.",
        "Canny uses gradient magnitude, non-maximum suppression and double-threshold hysteresis. Detection scores convex quadrilaterals from contours simplified with Douglas–Peucker.",
        "Inspect Canny with thresholds 40 and 120, then run contours and compare the area and score for candidates.",
        "preprocessing.canny_edges and detection.detect_receipt",
        "Textures and weak borders can create distracting edges. Scores rank geometry and are not probabilities.",
        "Why can the largest contour be the wrong document boundary?",
    ),
    "Geometric Correction": Lesson(
        LINE_FIXTURE,
        "Perspective correction maps a planar quadrilateral to a rectangle. Deskew compensates for small in-plane rotation.",
        "A homography maps four point correspondences with a 3 × 3 matrix. Deskew uses the median direction of eligible Hough line segments and rejects inconsistent evidence.",
        "Try the synthetic lines at an 8° limit. Switch to Geometry · Perspective for auto corners and the homography.",
        "geometry.warp_receipt and deskew_receipt",
        "A homography assumes planar paper. Deskew can decline when lines are insufficient or the angle is too large.",
        "Which coordinate system should be used for a manual corner?",
    ),
    "OCR Analysis": Lesson(
        "Receipt · Grocery",
        "Tesseract reads characters and locates words in the pixels supplied to it.",
        "Run two profiles with the same page segmentation mode. CER divides character edit distance by reference characters. WER does the same for words.",
        "Compare Original RGB and Otsu with PSM 4. Read the text, confidence and reference-based errors separately.",
        "recognition.recognize and ocr_evaluation.error_rates",
        "Confidence is a model score. CER and WER need independently known reference text.",
        "Can a higher mean confidence accompany a worse WER?",
    ),
    "Algorithm Comparison": Lesson(
        "Variation · Uneven Lighting",
        "A controlled comparison uses the same source and records the settings and elapsed time for each profile.",
        "Compare outputs at the same display scale where practical and inspect each profile's actual stage timings.",
        "Try Otsu versus adaptive Gaussian. Check where text disappears and where false foreground appears.",
        "lab_processing.profile_experiment",
        "Image statistics alone do not measure readability or OCR accuracy.",
        "Which variables should stay fixed when comparing methods?",
    ),
    "Complete Pipeline": Lesson(
        "Geometry · Perspective",
        "The pipeline combines acquisition, detection, correction and preprocessing before optional OCR and extraction.",
        "The stage ledger marks skipped, failed and fallback stages. Inspect actual arrays and compare image processing time with OCR time.",
        "Run with the Standard printed receipt preset and boundary detection on. Then explicitly run OCR and optionally request extraction and categories.",
        "lab_processing.complete_pipeline and lab_ocr.add_pipeline_ocr",
        "Weak boundaries can fall back to the upright image. Lab previews never save an expense.",
        "At which stage is a change to the output coordinate system introduced?",
    ),
}
