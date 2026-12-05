"""Render the receipt acquisition workflow in Streamlit."""

from math import ceil
from pathlib import Path

import streamlit as st

from receiptiq.acquisition import (
    DEFAULT_LIMITS,
    AcquiredImage,
    ImageSource,
    ImageValidationError,
    acquire_bytes,
    acquire_file,
    fit_preview,
    rgb_to_pillow,
)
from receiptiq.automatic_scan_view import clear_quick, render_batch, render_quick
from receiptiq.detection_view import clear_detection, render_detection
from receiptiq.frontend import empty, lead, markdown_text
from receiptiq.ocr_view import render_ocr
from receiptiq.preprocessing_view import render_preprocessing
from receiptiq.scan_progress import current_scan_states, progress_states, show_progress
from receiptiq.scan_session import (
    ACTIVE,
    HANDOFF,
    INPUT_ID,
    RESUME,
    SOURCE,
    clear_active_image,
    offer_to_lab,
)

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "samples" / "receipts"
VARIATION_DIR = SAMPLE_DIR.parent / "variations"
RESET_KEY = "scan_input_version"


def _reset_input() -> None:
    st.session_state[RESET_KEY] += 1
    st.session_state.pop(HANDOFF, None)
    clear_active_image()
    clear_detection()
    clear_quick()


def _change_mode():
    clear_quick()


def _read_input(source: str, widget_version: int) -> AcquiredImage | None:
    if source == "Sample receipts":
        samples = {
            path.stem.replace("-", " ").title(): path
            for path in sorted(SAMPLE_DIR.iterdir())
            if path.is_file() and path.suffix in (".jpg", ".jpeg", ".png")
        }
        if VARIATION_DIR.is_dir():
            samples.update(
                {
                    f"{path.stem.replace('-', ' ').title()} (synthetic variation)": path
                    for path in sorted(VARIATION_DIR.glob("*.png"))
                }
            )
        detection_dir = SAMPLE_DIR.parent / "detection"
        if detection_dir.is_dir():
            samples.update(
                {
                    f"{path.stem.replace('-', ' ').title()} (detection sample)": path
                    for path in sorted(detection_dir.glob("*.png"))
                }
            )
        category_dir = SAMPLE_DIR.parent / "categories"
        if category_dir.is_dir():
            samples.update(
                {
                    f"{path.stem.title()} (category sample)": path
                    for path in sorted(category_dir.glob("*.png"))
                }
            )
        selection = st.selectbox(
            "Sample receipt",
            list(samples),
            index=None,
            placeholder="Choose a synthetic receipt",
            key=f"sample_receipt_{widget_version}",
        )
        if selection is not None:
            path = samples[selection]
            identity = (ImageSource.SAMPLE, path, path.stat().st_mtime_ns)
            if st.session_state.get(INPUT_ID) == identity:
                return st.session_state.get(ACTIVE)
            result = acquire_file(path, source=ImageSource.SAMPLE)
            st.session_state[INPUT_ID] = identity
            return result
        return None

    if source == "Upload":
        # Content validation belongs to the acquisition module, including renamed files.
        file = st.file_uploader(
            "Receipt image",
            max_upload_size=ceil(DEFAULT_LIMITS.max_file_bytes / (1024 * 1024)),
            key=f"receipt_upload_{widget_version}",
            on_change=clear_active_image,
        )
        image_source = ImageSource.UPLOAD
    else:
        file = st.camera_input(
            "Capture a receipt",
            key=f"receipt_camera_{widget_version}",
            on_change=clear_active_image,
        )
        image_source = ImageSource.CAMERA

    if file is None:
        return None
    identity = (image_source, file.file_id)
    if st.session_state.get(INPUT_ID) == identity:
        return st.session_state.get(ACTIVE)
    result = acquire_bytes(file.getvalue(), file.name, source=image_source)
    st.session_state[INPUT_ID] = identity
    return result


def _show_image(result: AcquiredImage) -> None:
    metadata = result.metadata
    st.success("Image validated")
    if metadata.extension_mismatch:
        st.warning(
            f"The filename extension differs from the detected {metadata.detected_format} format."
        )

    preview, details = st.columns([3, 2], gap="large")
    with preview:
        if result.original_orientation_preview is not None:
            before, after = st.columns(2)
            before.image(
                result.original_orientation_preview,
                caption="Original orientation",
                width="stretch",
            )
            after.image(
                fit_preview(rgb_to_pillow(result.rgb)),
                caption="EXIF-corrected",
                width="stretch",
            )
        else:
            st.image(
                fit_preview(rgb_to_pillow(result.rgb)),
                caption="Original orientation",
                width="stretch",
            )

    with details.container(border=True):
        st.subheader("Image details")
        height, width, channels = result.rgb.shape
        st.table(
            {
                "Property": [
                    "Filename",
                    "Detected format",
                    "File size",
                    "Original dimensions",
                    "Original mode",
                    "Original channels",
                    "Working dimensions",
                    "Working channels",
                    "Orientation",
                    "Source",
                ],
                "Value": [
                    markdown_text(metadata.filename),
                    metadata.detected_format,
                    f"{metadata.file_size:,} bytes",
                    f"{metadata.width} × {metadata.height} px",
                    metadata.original_mode,
                    str(metadata.original_channels),
                    f"{width} × {height} px",
                    f"{channels} (RGB)",
                    "Corrected from EXIF"
                    if metadata.orientation_corrected
                    else "No correction needed",
                    metadata.source.value,
                ],
            }
        )
        st.caption("SHA-256 of original bytes")
        st.code(metadata.sha256, language=None, wrap_lines=True)


def render_scan_page() -> None:
    """Present uploads, camera input, and synthetic samples with a shared preview."""
    st.header("Scan Receipt")
    lead(
        "Choose an image, check the extracted details, then save the reviewed receipt."
    )
    mode = st.segmented_control(
        "Scan workflow",
        ("Advanced Scan", "Quick Scan", "Batch"),
        default="Advanced Scan",
        key="scan_setting_workflow",
        on_change=_change_mode,
    )
    if mode == "Batch":
        render_batch()
        return
    progress = st.empty()
    st.subheader("Add a receipt", anchor="scan-upload")
    st.caption(
        "JPG, JPEG, or PNG · Up to 15 MiB and 25 megapixels · At least 100 × 100 px"
    )
    st.caption(
        "Use a photo, the camera, or a labeled synthetic sample. Processing stays on this computer."
    )

    if RESET_KEY not in st.session_state:
        st.session_state[RESET_KEY] = 0
    source = st.radio(
        "Image source",
        ["Upload", "Camera", "Sample receipts"],
        horizontal=True,
        key=SOURCE,
        on_change=clear_active_image,
    )
    st.button("Clear image", on_click=_reset_input)

    try:
        result = _read_input(source, st.session_state[RESET_KEY])
    except ImageValidationError as exc:
        clear_active_image()
        clear_detection()
        clear_quick()
        show_progress(progress, progress_states(invalid=True))
        st.error(str(exc))
        return

    if result is None and source != "Sample receipts" and st.session_state.get(RESUME):
        result = st.session_state.get(ACTIVE)
        if result is not None:
            st.caption("The previous scan image is still available in this session.")
    if result is None:
        clear_active_image()
        clear_detection()
        clear_quick()
        show_progress(progress, progress_states())
        empty(
            "Ready for a receipt",
            "Choose a supported image or switch to Sample receipts to try the workflow.",
        )
        return

    st.session_state[ACTIVE] = result
    _show_image(result)
    st.button("Make image available in Computer Vision Lab", on_click=offer_to_lab)
    handoff = st.session_state.get(HANDOFF)
    if handoff and handoff.metadata.sha256 == result.metadata.sha256:
        st.caption("Image ready in the lab under Scan Receipt handoff.")
    if mode == "Quick Scan":
        render_quick(result)
        return
    corrected, geometry_key = render_detection(result)
    processed, preprocessing_key = render_preprocessing(result, corrected, geometry_key)
    render_ocr(result, corrected, geometry_key, processed, preprocessing_key)
    show_progress(
        progress,
        current_scan_states(
            corrected=corrected,
            receipt=result,
            geometry_key=geometry_key,
            processed=processed,
            preprocess_key=preprocessing_key,
        ),
        uploaded=True,
    )
