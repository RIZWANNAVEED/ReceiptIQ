"""Interactive, session-local Computer Vision Lab."""

from dataclasses import asdict
from math import ceil

import cv2
import numpy as np
import streamlit as st
from PIL import Image

from receiptiq.acquisition import DEFAULT_LIMITS, ImageValidationError, acquire_bytes
from receiptiq.frontend import empty, lead
from receiptiq.geometry import GeometryError
from receiptiq.lab_controls import canny_controls, detector_controls, image_controls
from receiptiq.lab_lessons import LESSONS
from receiptiq.lab_ocr import add_pipeline_ocr, run_trials
from receiptiq.lab_panels import (
    display_ocr,
    downloads,
    image_pair,
    image_panel,
    plot_histogram,
    show_kernel,
    table_frames,
    zoom_pair,
)
from receiptiq.lab_processing import (
    PROFILES,
    Experiment,
    Frame,
    binary_experiment,
    channels,
    complete_pipeline,
    contrast_experiment,
    corner_preview,
    deskew_experiment,
    edges_experiment,
    filter_experiment,
    geometry_details,
    inspect_pixel,
    lab_detect,
    manual_warp,
    profile_experiment,
    resize_experiment,
    size,
    working,
)
from receiptiq.lab_session import RESUME, discard_lab_resume
from receiptiq.lab_sources import LINE_FIXTURE, LabInput, load_sample, sample_paths
from receiptiq.preprocessing import PRESETS, PreprocessingConfig, to_grayscale
from receiptiq.scan_session import HANDOFF

SOURCE = "lab_source"
INPUT = "lab_input"
RUN = "lab_run_result"
VERSION = "lab_widget_revision"
SOURCE_VERSION = "lab_source_revision"
OPTIONS = ("Bundled samples", "Upload local image", "Scan Receipt handoff")


def reset_experiment():
    st.session_state[VERSION] = st.session_state.get(VERSION, 0) + 1
    for key in (RUN, "lab_prepared", "lab_secondary", "lab_manual"):
        st.session_state.pop(key, None)


def clear_image():
    discard_lab_resume()
    st.session_state.pop(INPUT, None)
    st.session_state[SOURCE_VERSION] = st.session_state.get(SOURCE_VERSION, 0) + 1
    reset_experiment()


def _load_viva(mode, sample, choice):
    clear_image()
    st.session_state[SOURCE] = OPTIONS[0]
    st.session_state["lab_experiment"] = mode
    version = st.session_state[SOURCE_VERSION]
    st.session_state[f"lab_sample_{version}"] = sample
    st.session_state["lab_viva_choice"] = choice


def _guide():
    with st.expander("Guided viva demonstrations"):
        topic = st.selectbox(
            "Viva demonstration", [*LESSONS, "Perspective correction"], key="lab_viva"
        )
        mode = "Geometric Correction" if topic == "Perspective correction" else topic
        lesson = LESSONS[mode]
        if topic == "Perspective correction":
            sample, choice = "Geometry · Perspective", ("geometry", "Perspective")
            observation = "Compare the numbered corners and trapezoidal photo with the rectangular warp and its homography."
            question = "Why does the lab warp the full-resolution image?"
        else:
            sample = lesson.sample
            choice = {
                "Geometric Correction": ("geometry", "Deskew"),
                "Edges and Contours": ("edges", "Contours"),
            }.get(mode)
            observation, question = lesson.observe, lesson.question
        st.caption(f"Synthetic sample: {sample}")
        st.markdown(f"**Expected observation.** {observation}")
        st.markdown(f"**Viva question.** {question}")
        st.button(
            "Load viva demonstration", on_click=_load_viva, args=(mode, sample, choice)
        )


def _source():
    kind = st.radio(
        "Lab image source", OPTIONS, key=SOURCE, on_change=clear_image, horizontal=True
    )
    version = st.session_state.get(SOURCE_VERSION, 0)
    saved = st.session_state.get(INPUT)
    if kind == OPTIONS[0]:
        options = [*sample_paths(), LINE_FIXTURE]
        label = st.selectbox(
            "Lab sample",
            options,
            index=None,
            placeholder="Choose a synthetic sample",
            key=f"lab_sample_{version}",
        )
        if label is None:
            return None
        if saved is None or saved.label != label:
            reset_experiment()
            saved = load_sample(label)
    elif kind == OPTIONS[1]:
        file = st.file_uploader(
            "Lab receipt image",
            type=["png", "jpg", "jpeg"],
            max_upload_size=ceil(DEFAULT_LIMITS.max_file_bytes / 1024**2),
            key=f"lab_file_{version}",
            on_change=discard_lab_resume,
        )
        if file is not None:
            data = file.getvalue()
            if (
                saved is None
                or saved.receipt.original_bytes != data
                or saved.receipt.metadata.filename != file.name
            ):
                reset_experiment()
                saved = None
                st.session_state.pop(INPUT, None)
                saved = LabInput(acquire_bytes(data, file.name), "Local upload")
        elif not st.session_state.get(RESUME):
            if saved is not None:
                st.session_state.pop(INPUT, None)
                reset_experiment()
            saved = None
        elif saved is not None:
            st.caption("The previous lab image is still available in this session.")
    else:
        offer = st.session_state.get(HANDOFF)
        if st.button("Load Scan Receipt image", disabled=offer is None):
            reset_experiment()
            saved = LabInput(
                offer,
                "Scan Receipt handoff",
                offer.metadata.source.value == "Sample receipt",
            )
        if offer is None and saved is None:
            st.caption(
                'In Scan Receipt, select "Make image available in Computer Vision Lab" first.'
            )
    if saved is not None:
        st.session_state[INPUT] = saved
    return saved


def _execute(identity, job, label="Run experiment"):
    cached = st.session_state.get(RUN)
    if cached and cached[0] != identity:
        for name in (RUN, "lab_prepared", "lab_secondary", "lab_manual"):
            st.session_state.pop(name, None)
        cached = None
    if st.button(label, type="primary"):
        with st.spinner("Running this experiment locally…"):
            output = job()
        version = st.session_state.get("lab_run_serial", 0) + 1
        st.session_state["lab_run_serial"] = version
        cached = identity, output, version
        st.session_state[RUN] = cached
        for name in ("lab_prepared", "lab_secondary", "lab_manual"):
            st.session_state.pop(name, None)
    if not cached:
        st.caption("Run the experiment to inspect results for the current settings.")
        return None, None
    return cached[1], f"lab_result_{cached[2]}"


def _description(mode):
    lesson = LESSONS[mode]
    with st.expander(f"How it works · {mode}"):
        st.write(lesson.idea)
        st.write(lesson.how)
        st.markdown(f"**What to look for.** {lesson.observe}")
        st.markdown(f"**Limitations.** {lesson.limitation}")
        st.caption(f"Implementation: {lesson.code}")


def _meta(source):
    meta = source.receipt.metadata
    image = source.receipt.rgb
    width, height = size(image)
    st.success(
        "Synthetic development sample"
        if source.synthetic
        else "Image validated for this session"
    )
    with st.expander("Source preview and image metadata"):
        image_panel(image, meta.filename)
        st.table(
            [
                {
                    "Width": width,
                    "Height": height,
                    "Pixels": width * height,
                    "Channels": image.shape[2],
                    "Data type": str(image.dtype),
                    "Aspect ratio": f"{width / height:.3f}:1",
                    "Original bytes": meta.file_size,
                    "Decoded RGB bytes": image.nbytes,
                    "EXIF corrected": "Yes" if meta.orientation_corrected else "No",
                }
            ]
        )


def _show_experiment(item, source, key, *, chart=False, zoom=False):
    image_pair(item.before, item.after)
    for warning in item.notices:
        st.warning(warning)
    if item.alt is not None:
        image_panel(item.alt, "Comparison output")
    artificial = next(
        (frame for frame in item.frames if frame.name == "Artificial noise"), None
    )
    if artificial is not None:
        with st.expander("Artificial noise input"):
            image_pair(
                source.receipt.rgb,
                artificial.image,
                ("Original", "Added artificial noise"),
            )
    if zoom:
        zoom_pair(item.before, item.after, key)
    if item.kernel is not None:
        show_kernel(item.kernel)
    if item.details:
        st.table([item.details])
    csv = plot_histogram(item, key=key, allow_rgb=False) if chart else None
    st.subheader("Measured execution")
    table_frames(item.frames)
    downloads(item, source, key, histogram_csv=csv)


def _fundamentals(source, identity, key):
    rgb = source.receipt.rgb
    width, height = size(rgb)
    first, second = st.columns(2)
    view = first.selectbox(
        "Image channel",
        ["RGB", "Red", "Green", "Blue", "Grayscale"],
        key=f"{key}_channel_{identity[:12]}",
    )
    x = int(
        first.number_input(
            "Pixel X", 0, width - 1, width // 2, key=f"{key}_x_{identity[:12]}"
        )
    )
    y = int(
        second.number_input(
            "Pixel Y", 0, height - 1, height // 2, key=f"{key}_y_{identity[:12]}"
        )
    )
    actual, gray, hood = inspect_pixel(rgb, x, y)
    pixels = (
        rgb
        if view == "RGB"
        else to_grayscale(working(rgb))
        if view == "Grayscale"
        else channels(rgb)[view]
    )
    image_panel(pixels, view)
    st.table(
        [
            {
                "X": x,
                "Y": y,
                "Red": actual[0],
                "Green": actual[1],
                "Blue": actual[2],
                "Grayscale intensity": gray,
            }
        ]
    )
    hood_image = Image.fromarray(hood)
    second.image(
        hood_image.resize((144, 144), Image.Resampling.NEAREST),
        caption="Magnified pixel neighborhood",
        width="content",
    )
    st.caption(
        f"{width:,} × {height:,} pixels · {rgb.dtype} · 3 decoded channels · {rgb.nbytes:,} decoded bytes vs {source.receipt.metadata.file_size:,} encoded bytes"
    )
    result, revision = _execute(
        (identity, "fundamentals"),
        lambda: filter_experiment(rgb, PreprocessingConfig()),
        "Run grayscale experiment",
    )
    if result:
        image_pair(result.before, result.after, ("Working RGB", "Grayscale"))
        csv = plot_histogram(result, key=revision)
        table_frames(result.frames)
        downloads(result, source, revision, histogram_csv=csv)


def _contour_panel(result):
    labels = list(result.visualizations)
    label = st.selectbox("Detection stage", labels, index=labels.index("Contours"))
    image_panel(result.visualizations[label], label)
    st.table(
        [
            {
                "Detected contours": result.contour_count,
                "Eligible contours": result.eligible_contour_count,
                "Quadrilateral candidates": len(result.candidates),
                "Accepted by candidate checks": sum(
                    not c.reasons for c in result.candidates
                ),
                "Original size": f"{result.original_size[0]} × {result.original_size[1]}",
                "Detection size": f"{result.detection_size[0]} × {result.detection_size[1]}",
            }
        ]
    )
    with st.expander("Contour and candidate measurements"):
        st.dataframe(
            [
                {
                    "Contour area (px²)": round(c.contour.area, 2),
                    "Perimeter (px)": round(c.contour.perimeter, 2),
                    "Vertices": len(c.corners),
                    "Epsilon": c.epsilon,
                    "Geometric score": round(c.score, 4),
                    "Decision": "; ".join(c.reasons) or "Passed candidate checks",
                }
                for c in result.candidates
            ],
            hide_index=True,
            width="stretch",
        )
        for reason in result.rejections[:120]:
            st.caption(reason)
    for warning in result.warnings:
        st.warning(warning)
    st.caption(
        "Candidate checks use resized detection coordinates. Scores are geometric heuristics."
    )


def _detection_experiment(result, source, config, revision, *, manual=False):
    _contour_panel(result)
    rgb = source.receipt.rgb
    warp, elapsed = result.warp, result.timings_ms["perspective"]
    bypass = False
    if manual:
        initial = result.corners
        width, height = size(rgb)
        if initial is None:
            initial = np.array(
                [[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]],
                np.float32,
            )
        active = st.session_state.get("lab_corner_version", 0)
        left, right = st.columns(2)
        if right.button("Reset lab corners to automatic"):
            st.session_state["lab_corner_version"] = active + 1
            st.session_state.pop("lab_manual", None)
            st.rerun()
        bypass = left.checkbox("Bypass lab geometry", key=f"{revision}_bypass")
        with st.expander("Adjust corners in original-image coordinates"):
            points = []
            for i, (x, y) in enumerate(initial, 1):
                c1, c2 = st.columns(2)
                points.append(
                    (
                        c1.number_input(
                            f"Lab corner {i} X",
                            0,
                            width - 1,
                            int(round(float(x))),
                            key=f"{revision}_{active}_x{i}",
                        ),
                        c2.number_input(
                            f"Lab corner {i} Y",
                            0,
                            height - 1,
                            int(round(float(y))),
                            key=f"{revision}_{active}_y{i}",
                        ),
                    )
                )
            points = tuple(points)
            cached = st.session_state.get("lab_manual")
            if cached and cached[0] != points:
                st.session_state.pop("lab_manual", None)
                cached = None
            if st.button("Apply lab corner correction", disabled=bypass):
                with st.spinner("Warping the selected corners…"):
                    custom = manual_warp(rgb, np.array(points, np.float32))
                cached = points, custom
                st.session_state["lab_manual"] = cached
            if cached and not bypass:
                warp, elapsed = cached[1]
        if bypass:
            warp, elapsed = None, 0
    before = corner_preview(rgb, warp.corners) if warp else rgb
    selected = warp.image if warp else working(rgb)
    output_label = "Geometry bypassed" if bypass else "Original fallback"
    image_pair(
        before,
        selected,
        (
            "Numbered original-image corners" if warp else "Original upright image",
            "Perspective corrected" if warp else output_label,
        ),
    )
    details = geometry_details(warp, rgb) if warp else {}
    if details:
        with st.expander("Corner coordinates and homography", expanded=manual):
            st.json(details)
    frames = [
        Frame(
            "Detection " + stage,
            None,
            ms=ms,
            input_size=result.original_size,
            settings=asdict(config),
        )
        for stage, ms in result.timings_ms.items()
        if stage not in ("deskew", "perspective")
    ]
    frames.append(
        Frame(
            "Perspective correction",
            warp.image if warp else None,
            "Executed" if warp else "Skipped" if bypass else "Fallback",
            elapsed or None,
            size(rgb),
            details,
        )
    )
    table_frames(frames)
    item = Experiment("Perspective and contours", before, selected, frames, details)
    tag = f"{revision}_{manual}_{elapsed}_{warp is not None}_{bypass}"
    downloads(item, source, tag)


def _reference(source, key):
    if source.reference:
        return source.reference, "Bundled renderer ground truth"
    with st.expander("Optional verified reference"):
        text = st.text_area(
            "Independently verified reference text",
            max_chars=1500,
            key=f"{key}_reference",
            help="Enter a transcription checked against the image. OCR text is not a reference.",
        )
    return (text, "User-provided verified reference") if text.strip() else (None, None)


def _comparison(mode, source, identity, key):
    left, right = st.columns(2)
    ap = left.selectbox(
        "Profile A",
        PROFILES,
        index=0 if mode == "OCR Analysis" else PROFILES.index("Otsu"),
        key=f"{key}_a",
    )
    bp = right.selectbox(
        "Profile B",
        PROFILES,
        index=PROFILES.index("Otsu")
        if mode == "OCR Analysis"
        else PROFILES.index("Adaptive Gaussian"),
        key=f"{key}_b",
    )
    do_ocr = mode == "OCR Analysis" or st.checkbox(
        "Include real OCR with this comparison", key=f"{key}_include"
    )
    psm = (
        st.selectbox(
            "Lab page segmentation mode", [3, 4, 6, 11], index=1, key=f"{key}_psm"
        )
        if do_ocr
        else 4
    )
    reference, ref_source = _reference(source, key) if do_ocr else (None, None)

    def compute():
        panels = tuple(
            profile_experiment(source.receipt.rgb, profile) for profile in (ap, bp)
        )
        return panels, run_trials(panels, psm, reference, ref_source) if do_ocr else ()

    results, revision = _execute(
        (identity, mode, ap, bp, do_ocr, psm, reference),
        compute,
        "Run real OCR comparison" if do_ocr else "Run algorithm comparison",
    )
    if results is None:
        return
    panels, trials = results
    a, b = panels
    image_pair(a.after, b.after, (a.title, b.title))
    frames = []
    for index, exp in enumerate(panels, 1):
        for notice in exp.notices:
            st.warning(f"Profile {index}: {notice}")
        frames.extend(
            Frame(
                f"{index}. {frame.name}",
                frame.image,
                frame.status,
                frame.ms,
                frame.input_size,
                frame.settings,
                frame.detail,
            )
            for frame in exp.frames
        )
        st.caption(
            f"{exp.title}: {exp.after.size:,} intensity samples, mean {float(exp.after.mean()):.2f}"
        )
    zoom_pair(a.after, b.after, revision)
    if trials:
        st.caption(
            "Confidence is a Tesseract score. CER and WER use the independent reference when available."
        )
        for trial, column, tag in zip(
            trials, st.columns(2, gap="medium"), ("a", "b"), strict=True
        ):
            with column:
                display_ocr(trial, f"{revision}_{tag}")
    table_frames(frames)
    item = Experiment(
        "Algorithm comparison",
        a.after,
        b.after,
        frames,
        {"A": a.title, "B": b.title, "A details": a.details, "B details": b.details},
    )
    downloads(item, source, revision, trials=trials)


def _pipeline(source, identity, key):
    preset = st.selectbox(
        "Pipeline preprocessing preset", list(PRESETS), index=1, key=f"{key}_preset"
    )
    left, right = st.columns(2)
    detect = left.checkbox("Run perspective detection", True, key=f"{key}_detect")
    deskew = right.checkbox("Try Hough deskew", False, key=f"{key}_deskew")
    psm = st.selectbox(
        "Pipeline OCR page segmentation", [3, 4, 6, 11], index=1, key=f"{key}_psm"
    )
    fields = left.checkbox(
        "Include structured extraction with OCR", False, key=f"{key}_fields"
    )
    categories = right.checkbox(
        "Include categories with extraction",
        False,
        disabled=not fields,
        key=f"{key}_categories",
    )
    signature = (identity, "pipeline", preset, detect, deskew)
    result, revision = _execute(
        signature,
        lambda: complete_pipeline(source.receipt, preset, detect, deskew),
        "Run image pipeline",
    )
    if result is None:
        return
    signature = (revision, psm, fields, categories)
    saved = st.session_state.get("lab_secondary")
    if saved and saved[0] != signature:
        st.session_state.pop("lab_secondary", None)
        saved = None
    if st.button("Run pipeline OCR", type="primary"):
        with st.spinner("Running local OCR and the selected analysis stages…"):
            (trial,) = run_trials(
                (result,), psm, source.reference, "Bundled renderer ground truth"
            )
            frames, details = add_pipeline_ocr(result, trial, fields, categories)
        saved = (
            signature,
            trial,
            frames,
            details,
            st.session_state.get("lab_ocr_serial", 0) + 1,
        )
        st.session_state["lab_ocr_serial"] = saved[-1]
        st.session_state["lab_secondary"] = saved
        st.session_state.pop("lab_prepared", None)
    frames, details, trials, export_key = result.frames, result.details, (), revision
    if saved:
        frames, details, trials = saved[2], saved[3], (saved[1],)
        export_key += f"_ocr_{saved[-1]}"
    st.caption(
        f"Image pipeline: {result.details['Image pipeline total (ms)']:.2f} ms. OCR and extraction timings are listed separately."
    )
    displayed = {
        f"{i + 1}. {frame.name}": frame
        for i, frame in enumerate(frames)
        if frame.image is not None
    }
    choice = st.selectbox(
        "Pipeline image stage", list(displayed), key=f"{export_key}_stage"
    )
    image_panel(displayed[choice].image, displayed[choice].name)
    table_frames(frames)
    if trials:
        with st.expander("Pipeline OCR, fields and categories", expanded=True):
            display_ocr(trials[0], f"{export_key}_view")
            if fields:
                st.json(
                    {
                        key: details[key]
                        for key in ("Extracted fields", "Categories")
                        if key in details
                    }
                )
    downloads(result, source, export_key, trials=trials, frames=frames, details=details)


def render_lab():
    st.header("Computer Vision Lab")
    lead(
        "Phase 10 · Explore actual receipt pixels, algorithm settings, and local OCR results."
    )
    _guide()
    c1, c2 = st.columns(2)
    c1.button("Reset experiment", on_click=reset_experiment)
    c2.button("Clear lab image", on_click=clear_image)
    try:
        source = _source()
    except (ImageValidationError, OSError) as exc:
        st.error(
            f"This image could not be loaded. {exc}"
            if isinstance(exc, ImageValidationError)
            else "This lab image could not be loaded."
        )
        return
    if source is None:
        empty(
            "Choose an image to begin",
            "Try a bundled sample, upload a receipt, or load an image offered from Scan Receipt.",
        )
        return
    _meta(source)
    mode = st.selectbox("Lab experiment", list(LESSONS), key="lab_experiment")
    _description(mode)
    key = f"lab_{st.session_state.get(VERSION, 0)}"
    guided = st.session_state.pop("lab_viva_choice", None)
    if guided:
        st.session_state[f"{key}_{guided[0]}"] = guided[1]
    identity = source.receipt.metadata.sha256
    image = source.receipt.rgb
    try:
        if mode == "Image Fundamentals":
            _fundamentals(source, identity, key)
        elif mode in ("OCR Analysis", "Algorithm Comparison"):
            _comparison(mode, source, identity, key)
        elif mode == "Complete Pipeline":
            _pipeline(source, identity, key)
        elif mode in ("Edges and Contours", "Geometric Correction"):
            geometry = mode == "Geometric Correction"
            choice = st.selectbox(
                "Geometry experiment" if geometry else "Edge experiment",
                ["Perspective", "Deskew"] if geometry else ["Canny", "Contours"],
                key=f"{key}_{'geometry' if geometry else 'edges'}",
            )
            if choice == "Canny":
                cfg = canny_controls(key)
                item, revision = _execute(
                    (identity, choice, cfg), lambda: edges_experiment(image, cfg)
                )
                if item:
                    _show_experiment(item, source, revision)
            elif choice == "Deskew":
                limit = st.slider(
                    "Maximum deskew angle", 0.1, 15.0, 8.0, 0.1, key=f"{key}_limit"
                )
                item, revision = _execute(
                    (identity, choice, limit), lambda: deskew_experiment(image, limit)
                )
                if item:
                    _show_experiment(item, source, revision, zoom=True)
                    st.caption(
                        "Blue segments were eligible for the Hough estimate. Zero applied degrees means the algorithm declined or the image was already nearly level."
                    )
            else:
                cfg = detector_controls(key)
                item, revision = _execute(
                    (identity, choice, cfg), lambda: lab_detect(image, cfg)
                )
                if item:
                    _detection_experiment(item, source, cfg, revision, manual=geometry)
        else:
            params = image_controls(mode, key)

            def compute():
                if mode == "Resize":
                    return resize_experiment(image, *params)
                if mode == "Noise Reduction":
                    cfg, noise, companion = params
                    return filter_experiment(
                        image, cfg, noise=noise, companion=companion
                    )
                if mode == "Contrast Enhancement":
                    cfg, compare = params
                    return contrast_experiment(image, cfg, compare=compare)
                return binary_experiment(image, params)

            item, revision = _execute((identity, mode, params), compute)
            if item:
                _show_experiment(
                    item,
                    source,
                    revision,
                    chart=mode in ("Contrast Enhancement", "Thresholding"),
                    zoom=True,
                )
    except (ValueError, GeometryError, cv2.error) as exc:
        st.session_state.pop(RUN, None)
        st.session_state.pop("lab_prepared", None)
        st.error(
            str(exc)
            if isinstance(exc, ValueError)
            else "The image or settings could not be processed. Adjust the values and try again."
        )
