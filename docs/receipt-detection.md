# Receipt boundary detection and perspective correction

ReceiptIQ uses classical OpenCV geometry on the upright RGB image from acquisition. The [detector](../receiptiq/detection.py) calls the Phase 3 pipeline to resize, convert to grayscale, apply a light Gaussian filter, and produce Canny edges. The [geometry module](../receiptiq/geometry.py) validates corners, maps coordinates, warps the original RGB image, and optionally estimates residual rotation. The [view](../receiptiq/detection_view.py) provides automatic detection, numbered corners, manual editing, bypass, and the handoff to Phase 3 preprocessing.

## Edges, contours, and geometric filtering

An edge is a local change in intensity. A contour is an ordered sequence of boundary points. A receipt can produce both an outer contour and contours around the printed characters. OpenCV follows boundaries in the binary edge map. ReceiptIQ uses RETR_LIST to retain nested contours and CHAIN_APPROX_SIMPLE to compress straight runs. A default 3 × 3 morphological closing connects small gaps. This can improve continuity, but can also merge nearby boundaries. Set the closing kernel to 1 to disable it. [OpenCV contours](https://docs.opencv.org/4.x/d4/d73/tutorial_py_contours_begin.html)

Contour area estimates the enclosed region in square pixels. Perimeter sums distances along its boundary. A bounding rectangle is the smallest axis-aligned box enclosing it. Relative coverage divides contour area by image area, allowing the same threshold across resolutions. The detector filters contours below 8% coverage and evaluates up to 40 of the remaining contours. This reduces work on individual letters. A small or distant receipt can fall below that threshold.

The convex hull is an outer envelope around contour points. Douglas–Peucker approximation simplifies this envelope by retaining vertices needed to keep the maximum deviation within epsilon. The detector tries epsilon ratios 0.01, 0.02, and 0.035 of hull perimeter. For example, a 1,000-pixel perimeter uses tolerances of 10, 20, and 35 pixels. Small epsilon retains more detail. Large epsilon can erase real corners. Only four-vertex approximations continue to scoring. [OpenCV contour features](https://docs.opencv.org/4.x/dd/d49/tutorial_py_contour_features.html)

**Viva — Why use a hull?** It can bridge small concave gaps in an otherwise rectangular boundary. It can also encompass unrelated objects, so the candidate is checked against contour area and original edges.

**Viva — Why inspect several epsilon values?** Edge noise changes how many vertices a single tolerance produces. A small bounded set gives several approximations while limiting CPU work.

## Quadrilateral validity and corner ordering

The geometry module rejects non-finite coordinates, duplicates, concave sets, sides shorter than two pixels, area below four square pixels, and nearly collinear adjacent sides. A minimum sine of 0.04 for corner angles rejects extreme collapse while allowing perspective distortion.

Corner ordering first sorts points by angle around their centroid. This produces a cyclic perimeter. It then chooses the edge with the smallest midpoint y coordinate as the top edge, breaking ties by midpoint x. The resulting image-coordinate order is top-left, top-right, bottom-right, bottom-left. This rule is tested across all 24 point permutations of three representative quads, including a diamond and strong perspective distortion. The cyclic polygon is checked for convexity.

This convention supplies consistent geometric correspondence. A nearly diamond-shaped receipt can switch which side is treated as the top when its angle crosses the tie. Recovering the semantic reading direction of arbitrary rotated text belongs to later recognition work.

**Viva — Why avoid assigning each point independently by coordinate sums?** Ties can assign the same point twice. Cyclic ordering visits every distinct corner exactly once.

## Candidate score and rejection

The score is a geometric heuristic in the range 0–1. Its formula is

`0.25 × min(coverage / 0.5, 1) + 0.25 × area_agreement + 0.35 × average_edge_support + 0.15 × weakest_side_support`

Area agreement is the smaller of contour and quad area divided by the larger. Each side is sampled along its length. Support is the fraction of samples within three detection-image pixels of an original Canny edge. Average support summarizes all sides and weakest-side support penalizes a missing boundary.

Candidates are rejected if coverage is too small, area agreement is below 0.75, a side has less than 0.45 support, corners touch the image frame, or the score is below 0.70. A score of 0.80 indicates that these geometric terms combine to 0.80. The score has no probability calibration.

The detector ranks accepted candidates by score. Candidates overlapping the best candidate at IoU ≥ 0.90 are treated as duplicate approximations. A distinct candidate within 0.06 score triggers ambiguous fallback. A large background rectangle can still resemble a receipt because geometry alone does not identify paper or financial content.

**Viva — Why use the weakest side?** An otherwise well-supported contour can have one side inferred across a large gap. The minimum makes that weakness visible.

**Viva — Why can the largest contour be wrong?** A table mat, picture frame, or box can occupy more area than the receipt. Area is one term among several checks.

## Coordinates and perspective correction

Detection defaults to a maximum side of 1,000 pixels. Its corners are mapped to the original RGB array using separate actual x and y scale factors. Integer rounding during resizing can make those factors slightly different. Pixel centers use `(coordinate + 0.5) × scale − 0.5`, with a final clamp to valid source bounds. Full-resolution warping retains the detail available in the uploaded image.

Perspective distortion changes apparent angles and relative side lengths when a planar document is viewed obliquely. A homography is a 3 × 3 projective matrix. It maps `[x, y, 1]` to homogeneous coordinates, which are divided by their third component to obtain destination x and y. Four non-degenerate point correspondences determine its eight independent ratios. OpenCV getPerspectiveTransform computes the matrix, and warpPerspective resamples the RGB source with bilinear interpolation and a white border.

The destination width uses the longer of the top and bottom sides, and height uses the longer of the left and right sides. Both include an endpoint pixel. This estimates a practical rectangle from the photo. True physical document dimensions require additional calibration or geometric knowledge. Output is capped at 4,000 pixels per side and 12 million pixels in total using uniform scaling. A homography computed on normalized coordinates must have condition number ≤ 1,000,000. This helps reject nearly singular geometry. [OpenCV homography](https://docs.opencv.org/4.x/d9/dab/tutorial_homography.html)

**Viva — How does a perspective warp differ from rotation?** Rotation changes the in-plane angle uniformly. A projective warp can also correct converging sides and varying apparent scale across a plane.

**Viva — Why check the normalized matrix?** Large pixel-coordinate offsets alone can inflate numerical condition estimates. Normalization makes the check more meaningful across resolutions.

## Optional deskewing

EXIF correction interprets the camera's orientation metadata during acquisition. Perspective correction maps a detected quadrilateral to a rectangle. Deskew estimates residual in-plane rotation after that warp.

ReceiptIQ uses probabilistic Hough lines because their directions and locations are directly inspectable. Edge pixels vote for line parameters, and HoughLinesP returns supported segments. Near-horizontal interior segments supply their angles. At least five segments must span 20% of image height, and their median absolute angular deviation must be at most 1.5°. The median angle is applied only between 0.4° and the configured limit, which defaults to 8°. The canvas expands to avoid clipping, using white fill. An expansion exceeding the output limits is skipped. Sparse text, inconsistent directions, or large skew produces a recorded reason and keeps the current image.

For example, parallel lines rising four degrees in image coordinates yield an estimate near four degrees and are rotated toward horizontal. This method can be influenced by non-text rules and background lines. It starts disabled, and automatic fallback retains the original image even if deskew was requested. [OpenCV Hough transform](https://docs.opencv.org/4.x/d9/db0/tutorial_hough_lines.html)

**Viva — Why use the median direction?** A few outlying segments have less influence than they would on a simple average.

## Manual correction and fallback

After detection, users can edit each numbered corner in full-resolution coordinates. Applying corners validates and reorders the point set before generating a fresh warp. The form shows a numbered overlay, can restore automatic corners, and offers a bypass option. Invalid manual input produces a visible message. Automatic rejection always records success as false and returns the original RGB image. It never counts as a successful automatic detection.

Changing image content, source, filename, or detection settings clears dependent corrections. Changing manual coordinates invalidates the previously applied manual result. The Phase 3 result identity includes the geometry revision so that stale thresholding or Canny previews disappear when geometry changes.

**Viva — Why keep a fallback?** Missing or ambiguous boundaries provide insufficient evidence for a crop. The full image can still be inspected and preprocessed.

## Synthetic verification and limitations

The generator creates 13 deterministic local scenes from the fictional grocery receipt. They cover straight, rotated, perspective, narrow, textured, uneven-lighting, shadow, partial, weak-contrast, distractor, full-frame, empty, and ambiguous cases. The JSON manifest records pixel corners, eligibility, and expected behavior.

Corner localization error averages four Euclidean distances, allowing equivalent cyclic starting corners. Normalized error divides by the image diagonal. Polygon IoU divides overlap area by union area, giving one for identical polygons and zero for disjoint polygons. A correct automatic detection requires IoU ≥ 0.90 and mean corner error ≤ 2% of the diagonal. Rejected cases return fallback. Accepted results failing the geometric criteria are recorded as incorrect. Manual results are excluded from the automatic score.

The observed results are in [the evaluation report](phase4-evaluation.md) and [raw timings and metrics](phase4-results.json). They reflect this small synthetic development set. Similar background objects, weak boundaries, incomplete frames, severe blur, curved receipts, and semantic text orientation remain limitations. Camera hardware capture remains unverified.

**Viva — Can fallback improve detection success rate?** Fallback is recorded separately as unsuccessful automatic detection.

![Actual synthetic detection stages and failure cases](examples/phase4-detection.png)
