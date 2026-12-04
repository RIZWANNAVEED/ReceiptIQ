"""ReceiptIQ lab experiments built on the production OpenCV functions."""

from dataclasses import asdict, dataclass, field
from time import perf_counter_ns

import cv2
import numpy as np

from receiptiq.acquisition import AcquiredImage
from receiptiq.detection import DetectionConfig, corner_overlay, detect_receipt
from receiptiq.geometry import WarpResult, deskew_receipt, warp_receipt
from receiptiq.preprocessing import (
    PRESETS,
    Contrast,
    Morphology,
    Noise,
    Pixels,
    Polarity,
    PreprocessingConfig,
    StageName,
    Threshold,
    apply_morphology,
    canny_edges,
    enhance_contrast,
    morphology_kernel,
    preprocess,
    reduce_noise,
    resize_image,
    resize_pixels,
    threshold_image,
    to_grayscale,
)

WORK_SIZE = 1600
MAX_PREVIEW = 1000
INTERPOLATIONS = {
    "Nearest neighbor": cv2.INTER_NEAREST,
    "Bilinear": cv2.INTER_LINEAR,
    "Bicubic": cv2.INTER_CUBIC,
    "Area": cv2.INTER_AREA,
}
PROFILES = (
    "Original RGB",
    "Grayscale",
    "Gaussian (5 × 5)",
    "Median (5 × 5)",
    "Histogram equalization",
    "CLAHE",
    "Global (128)",
    "Otsu",
    "Adaptive mean",
    "Adaptive Gaussian",
    "Erosion",
    "Dilation",
    "Opening",
    "Closing",
    "Standard printed receipt",
    "Uneven lighting",
    "Noisy receipt",
    "Perspective corrected",
)


def size(image):
    return image.shape[1], image.shape[0]


def dimensions(image):
    return f"{image.shape[1]} × {image.shape[0]}"


@dataclass(frozen=True, slots=True, eq=False)
class Frame:
    name: str
    image: Pixels | None
    status: str = "Executed"
    ms: float | None = None
    input_size: tuple[int, int] | None = None
    settings: dict = field(default_factory=dict)
    detail: str = ""

    def evidence(self):
        return {
            "stage": self.name,
            "status": self.status,
            "elapsed_ms": self.ms,
            "input_size": self.input_size,
            "output_size": size(self.image) if self.image is not None else None,
            "settings": self.settings,
            "detail": self.detail,
        }


@dataclass(slots=True)
class Experiment:
    title: str
    before: Pixels
    after: Pixels
    frames: list[Frame] = field(default_factory=list)
    details: dict = field(default_factory=dict)
    cutoff: float | None = None
    kernel: list | None = None
    alt: Pixels | None = None
    notices: list[str] = field(default_factory=list)


def timed(name, image, operation, **settings):
    start = perf_counter_ns()
    output = operation(image)
    return Frame(
        name,
        output,
        ms=(perf_counter_ns() - start) / 1e6,
        input_size=size(image),
        settings=settings,
    )


def working(image):
    return resize_image(image, WORK_SIZE)


def resize_experiment(image, target, preserve, interpolation, target_height=None):
    if (
        type(target) is not int
        or not 1 <= target <= WORK_SIZE
        or interpolation not in INTERPOLATIONS
    ):
        raise ValueError(
            "Choose a target width from 1 to 1600 and a listed interpolation."
        )
    width, height = size(image)
    if preserve:
        scale = target / max(width, height)
        output_size = (max(1, round(width * scale)), max(1, round(height * scale)))
    else:
        if type(target_height) is not int or not 1 <= target_height <= WORK_SIZE:
            raise ValueError("Choose a target height from 1 to 1600.")
        output_size = (target, target_height)
    stage = timed(
        "Resize",
        image,
        lambda a: resize_pixels(a, output_size, INTERPOLATIONS[interpolation]),
        interpolation=interpolation,
        preserve_aspect_ratio=preserve,
    )
    return Experiment(
        "Resize",
        image,
        stage.image,
        [stage],
        {
            "Input pixels": width * height,
            "Output pixels": output_size[0] * output_size[1],
            "Pixel-count change": output_size[0] * output_size[1] - width * height,
        },
    )


def channels(rgb):
    return {
        name: rgb[..., channel] for channel, name in enumerate(("Red", "Green", "Blue"))
    }


def inspect_pixel(rgb, x, y):
    width, height = size(rgb)
    if (
        type(x) is not int
        or type(y) is not int
        or not 0 <= x < width
        or not 0 <= y < height
    ):
        raise ValueError("Choose coordinates inside the image.")
    tile = rgb[max(0, y - 4) : y + 5, max(0, x - 4) : x + 5]
    return (
        tuple(map(int, rgb[y, x])),
        int(to_grayscale(rgb[y : y + 1, x : x + 1])[0, 0]),
        tile,
    )


def histogram(image, rgb=False):
    planes = (
        channels(image) if rgb and image.ndim == 3 else {"Gray": to_grayscale(image)}
    )
    counts = {}
    for name, plane in planes.items():
        bins = np.zeros(256, dtype=np.int64)
        rows = max(1, 1_000_000 // plane.shape[1])
        for y in range(0, plane.shape[0], rows):
            bins += np.bincount(plane[y : y + rows].ravel(), minlength=256)
        counts[name] = bins
    return counts


def add_noise(image, kind, amount, seed):
    if not 0 <= seed <= 999999 or kind not in ("Gaussian", "Salt and pepper"):
        raise ValueError("Choose a supported noise method and seed.")
    if not 0 <= amount <= (60 if kind == "Gaussian" else 0.30):
        raise ValueError("Noise intensity is outside the experiment limits.")
    image = working(image)
    rng = np.random.default_rng(seed)
    if kind == "Gaussian":
        signal = rng.standard_normal(image.shape, dtype=np.float32)
        signal *= amount
        signal += image
        return np.clip(np.rint(signal), 0, 255).astype(np.uint8)
    selection = rng.random(image.shape[:2], dtype=np.float32)
    result = image.copy()
    result[selection < amount / 2] = 0
    result[selection > 1 - amount / 2] = 255
    return result


def foreground_count(binary, polarity):
    foreground = 0 if polarity is Polarity.DARK_TEXT else 255
    return int(np.count_nonzero(binary == foreground))


def preprocess_frames(result):
    frames, previous = [], result.stages[0].image
    for stage in result.stages[1:]:
        frames.append(
            Frame(
                stage.name.value,
                stage.image,
                ms=stage.elapsed_ms,
                input_size=size(previous),
                settings=dict(stage.parameters),
            )
        )
        if stage.name is not StageName.EDGES:
            previous = stage.image
    return frames


def filter_experiment(image, config, *, noise=None, companion=False):
    base = working(image)
    stages = []
    if noise is not None:
        kind, amount, seed = noise
        noisy = timed(
            "Artificial noise",
            base,
            lambda source: add_noise(source, kind, amount, seed),
            distribution=kind,
            intensity=amount,
            seed=seed,
        )
        stages.append(noisy)
        base = noisy.image
    gray_stage = timed("Grayscale", base, to_grayscale)
    gray = gray_stage.image
    stages.append(gray_stage)
    if config.noise is Noise.NONE:
        return Experiment(
            "RGB to grayscale", base, gray, stages, {"Grayscale pixel levels": 256}
        )
    stage = timed(
        config.noise.value + " filter",
        gray,
        lambda x: reduce_noise(x, config),
        kernel=config.noise_kernel,
        sigma=config.gaussian_sigma if config.noise is Noise.GAUSSIAN else None,
    )
    stages.append(stage)
    kernel = None
    if config.noise is Noise.GAUSSIAN:
        weights = cv2.getGaussianKernel(config.noise_kernel, config.gaussian_sigma)
        kernel = (weights @ weights.T).tolist()
    other = None
    if companion:
        choice = Noise.MEDIAN if config.noise is Noise.GAUSSIAN else Noise.GAUSSIAN
        other_config = PreprocessingConfig(
            noise=choice, noise_kernel=config.noise_kernel
        )
        other = timed(
            choice.value + " filter",
            gray,
            lambda x: reduce_noise(x, other_config),
            kernel=config.noise_kernel,
        )
        stages.append(other)
    return Experiment(
        "Noise reduction",
        gray,
        stage.image,
        stages,
        kernel=kernel,
        alt=other.image if other else None,
    )


def contrast_experiment(image, config, *, compare=False):
    gray = to_grayscale(working(image))
    stage = timed(
        config.contrast.value,
        gray,
        lambda x: enhance_contrast(x, config),
        clip_limit=config.clahe_clip_limit
        if config.contrast is Contrast.CLAHE
        else None,
        tiles=config.clahe_tiles if config.contrast is Contrast.CLAHE else None,
    )
    frames = [stage]
    alternate = None
    if compare:
        other = (
            Contrast.EQUALIZE if config.contrast is Contrast.CLAHE else Contrast.CLAHE
        )
        other_config = PreprocessingConfig(contrast=other)
        alt = timed(
            other.value,
            gray,
            lambda x: enhance_contrast(x, other_config),
            **(
                {
                    "clip_limit": other_config.clahe_clip_limit,
                    "tiles": other_config.clahe_tiles,
                }
                if other is Contrast.CLAHE
                else {}
            ),
        )
        frames.append(alt)
        alternate = alt.image
    return Experiment("Contrast enhancement", gray, stage.image, frames, alt=alternate)


def binary_experiment(image, config):
    gray = to_grayscale(working(image))
    start = perf_counter_ns()
    binary, cutoff = threshold_image(gray, config)
    stage = Frame(
        config.threshold.value,
        binary,
        ms=(perf_counter_ns() - start) / 1e6,
        input_size=size(gray),
        settings={
            "threshold": cutoff,
            "polarity": config.polarity.value,
            **(
                {"block_size": config.adaptive_block, "constant_c": config.adaptive_c}
                if cutoff is None
                else {}
            ),
        },
    )
    count = foreground_count(binary, config.polarity)
    details = {
        "Foreground count": count,
        "Background count": binary.size - count,
        "Foreground proportion": count / binary.size,
        "Background proportion": 1 - count / binary.size,
        "Foreground intensity": 0 if config.polarity is Polarity.DARK_TEXT else 255,
    }
    if config.morphology is not Morphology.NONE:
        final = timed(
            config.morphology.value,
            binary,
            lambda x: apply_morphology(x, config),
            kernel=config.morphology_kernel,
            shape=config.morphology_shape.value,
            iterations=config.morphology_iterations,
        )
        difference = foreground_count(final.image, config.polarity) - count
        return Experiment(
            "Morphological operations",
            binary,
            final.image,
            [stage, final],
            {**details, "Foreground pixel change": difference},
            kernel=morphology_kernel(config).tolist(),
        )
    alternate = None
    stages = [stage]
    if config.threshold in (Threshold.ADAPTIVE_MEAN, Threshold.ADAPTIVE_GAUSSIAN):
        global_cfg = PreprocessingConfig(
            threshold=Threshold.GLOBAL,
            global_threshold=config.global_threshold,
            polarity=config.polarity,
        )
        alt = timed(
            "Global reference",
            gray,
            lambda a: threshold_image(a, global_cfg)[0],
            threshold=config.global_threshold,
            polarity=config.polarity.value,
        )
        stages.append(alt)
        alternate = alt.image
    return Experiment(
        "Thresholding", gray, binary, stages, details, cutoff=cutoff, alt=alternate
    )


def edges_experiment(image, config):
    gray = timed("Grayscale", working(image), to_grayscale)
    denoised = timed(
        "Gaussian smoothing",
        gray.image,
        lambda x: reduce_noise(x, config),
        kernel=config.noise_kernel,
        sigma=config.gaussian_sigma,
    )
    edges = timed(
        "Canny edges",
        denoised.image,
        lambda x: canny_edges(x, config),
        lower=config.canny_low,
        upper=config.canny_high,
        gradient="L2",
    )
    count = int(np.count_nonzero(edges.image))
    return Experiment(
        "Canny edge detection",
        image,
        edges.image,
        [gray, denoised, edges],
        {"Edge pixels": count, "Edge density": count / edges.image.size},
        alt=denoised.image,
    )


def lab_detect(image, config=None):
    return detect_receipt(
        image,
        config
        or DetectionConfig(
            max_output_dimension=WORK_SIZE, max_output_pixels=WORK_SIZE**2
        ),
        trace=True,
    )


def geometry_details(warp: WarpResult, image):
    width, height = size(warp.image)
    return {
        "Source coordinate space": "Original upright RGB pixels",
        "Source size": size(image),
        "Destination size": size(warp.image),
        "Source corners TL, TR, BR, BL": warp.corners.tolist(),
        "Destination corners TL, TR, BR, BL": [
            [0, 0],
            [width - 1, 0],
            [width - 1, height - 1],
            [0, height - 1],
        ],
        "Homography": warp.matrix.tolist(),
    }


def corner_preview(image, points):
    small = resize_image(image, MAX_PREVIEW)
    scale = np.array(size(small), dtype=np.float32) / size(image)
    return corner_overlay(small, (points + 0.5) * scale - 0.5)


def manual_warp(image, points):
    start = perf_counter_ns()
    warp = warp_receipt(image, points, max_dimension=WORK_SIZE, max_pixels=WORK_SIZE**2)
    return warp, (perf_counter_ns() - start) / 1e6


def deskew_experiment(image, maximum):
    image = working(image)
    start = perf_counter_ns()
    result = deskew_receipt(
        image, maximum, max_dimension=WORK_SIZE, max_pixels=WORK_SIZE**2, trace=True
    )
    elapsed = (perf_counter_ns() - start) / 1e6
    evidence = image.copy()
    for x1, y1, x2, y2 in result.evidence:
        cv2.line(evidence, (x1, y1), (x2, y2), (36, 72, 197), 1, cv2.LINE_AA)
    stage = Frame(
        "Hough deskew",
        result.image,
        "Executed" if result.applied else "Fallback",
        elapsed,
        size(image),
        {"max_angle": maximum},
        result.reason,
    )
    return Experiment(
        "Deskew",
        image,
        result.image,
        [stage],
        {
            "Estimated skew (degrees)": result.angle
            if result.evidence_count >= 5
            else None,
            "Applied correction (degrees)": result.angle if result.applied else 0.0,
            "Eligible interior segments": result.evidence_count,
            "Shown segments": len(result.evidence),
            "Decision": result.reason,
        },
        alt=evidence,
    )


def profile_experiment(image, profile):
    if profile not in PROFILES:
        raise ValueError("Choose a listed processing profile.")
    if profile == "Perspective corrected":
        result = lab_detect(image)
        output = result.warp.image if result.warp else working(image)
        frame = Frame(
            profile,
            output,
            "Executed" if result.warp else "Fallback",
            result.timings_ms["total"],
            size(image),
            detail=" ".join(result.warnings),
        )
        return Experiment(profile, image, output, [frame], notices=result.warnings)
    bound = working_frame(image)
    base = bound.image if bound else image
    configs = {
        "Original RGB": PreprocessingConfig(grayscale=False),
        "Grayscale": PreprocessingConfig(),
        "Gaussian (5 × 5)": PreprocessingConfig(noise=Noise.GAUSSIAN, noise_kernel=5),
        "Median (5 × 5)": PreprocessingConfig(noise=Noise.MEDIAN, noise_kernel=5),
        **{
            mode.value: PreprocessingConfig(contrast=mode)
            for mode in (Contrast.EQUALIZE, Contrast.CLAHE)
        },
        **{
            label: PreprocessingConfig(threshold=mode)
            for label, mode in (
                ("Global (128)", Threshold.GLOBAL),
                ("Otsu", Threshold.OTSU),
                ("Adaptive mean", Threshold.ADAPTIVE_MEAN),
                ("Adaptive Gaussian", Threshold.ADAPTIVE_GAUSSIAN),
            )
        },
        **{
            mode.value: PreprocessingConfig(threshold=Threshold.OTSU, morphology=mode)
            for mode in Morphology
            if mode is not Morphology.NONE
        },
    }
    config = configs.get(profile) or PRESETS[profile]
    result = preprocess(base, config)
    frames = preprocess_frames(result)
    if bound:
        frames.insert(0, bound)
    return Experiment(
        profile,
        base,
        result.output.image,
        frames,
        {"Configuration": asdict(config), "Preprocessing time (ms)": result.total_ms},
    )


def working_frame(image):
    if max(size(image)) <= WORK_SIZE:
        return None
    return timed("Bounded working input", image, working, max_dimension=WORK_SIZE)


def complete_pipeline(receipt: AcquiredImage, preset, detect=True, deskew=False):
    start = perf_counter_ns()
    raw = receipt.rgb
    stages = [
        Frame(
            "Original file preview",
            receipt.original_orientation_preview
            if receipt.original_orientation_preview is not None
            else raw,
            "Input",
            detail="Source bytes are preserved separately.",
        )
    ]
    stages.append(
        Frame(
            "EXIF orientation correction",
            raw if receipt.metadata.orientation_corrected else None,
            "Executed" if receipt.metadata.orientation_corrected else "Skipped",
            detail="Orientation is applied during image acquisition.",
        )
    )
    data = raw
    if detect:
        detection = lab_detect(raw)
        stage_timings = {
            "Canny edges": "preparation",
            "Contours": "contours",
            "Candidate boundaries": "candidates",
        }
        stages.extend(
            Frame(
                name,
                image,
                ms=detection.timings_ms.get(stage_timings.get(name, "")),
                input_size=detection.original_size
                if name == "Canny edges"
                else detection.detection_size,
                detail="Detection preparation timing includes resize, grayscale, smoothing and Canny."
                if name == "Canny edges"
                else "",
            )
            for name, image in detection.visualizations.items()
        )
        stages.append(
            Frame(
                "Perspective correction",
                detection.warp.image if detection.warp else None,
                "Executed" if detection.warp else "Fallback",
                detection.timings_ms["perspective"] or None,
                size(raw),
                geometry_details(detection.warp, raw) if detection.warp else {},
                " ".join(detection.warnings),
            )
        )
        data = detection.corrected
    else:
        stages.append(
            Frame(
                "Boundary and perspective correction",
                None,
                "Skipped",
                detail="Geometry bypassed by the user.",
            )
        )
    if deskew:
        section = deskew_experiment(data, 8.0)
        stages.extend(section.frames)
        data = section.after
    else:
        stages.append(Frame("Hough deskew", None, "Skipped"))
    bound = working_frame(data)
    if bound:
        stages.append(bound)
        data = bound.image
    result = preprocess(data, PRESETS[preset])
    stages.extend(preprocess_frames(result))
    stages.extend(
        Frame(
            name.value,
            None,
            "Skipped",
            detail="Stage inactive or unnecessary for this input.",
        )
        for name in result.skipped
        if name is not StageName.ORIGINAL
    )
    stages.append(
        Frame(
            "OCR, fields and categories",
            None,
            "Skipped",
            detail="Run OCR explicitly to add these stages.",
        )
    )
    return Experiment(
        "Complete pipeline",
        raw,
        result.output.image,
        stages,
        {
            "Preset": preset,
            "Image pipeline total (ms)": (perf_counter_ns() - start) / 1e6,
        },
    )
