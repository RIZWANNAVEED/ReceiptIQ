"""Keep active Scan Receipt inputs and explicitly requested lab handoffs in session."""

import streamlit as st

ACTIVE = "scan_active_image"
HANDOFF = "scan_lab_handoff"
RESUME = "scan_resume_image"
SOURCE = "scan_image_source"
INPUT_ID = "scan_input_identity"

# Streamlit cleans widgets when their page leaves the script. Preserve the
# named Scan settings while a user is working on another page in this session.
PREFIXES = (
    "sample_receipt_",
    "detect_",
    "corner_x_",
    "corner_y_",
    "bypass_",
    "preprocess_",
    "preprocessing_stage_",
    "receipt_review_",
    "category_",
    "save_notes_",
    "scan_setting_",
)


def _retain_controls(*, retain_editor=False):
    for key in tuple(st.session_state):
        if key.startswith("receipt_review_") and key.endswith("_items"):
            if retain_editor:
                st.session_state[key] = st.session_state[key]
            continue
        if (
            key == SOURCE
            or key == "receipt_preprocessing_preset"
            or key.startswith(PREFIXES)
        ):
            # Assigning a value detaches this setting from widget cleanup for this run.
            st.session_state[key] = st.session_state[key]


def preserve_scan_controls():
    _retain_controls(retain_editor=True)
    st.session_state["scan_restore_controls"] = True
    if ACTIVE in st.session_state:
        st.session_state[RESUME] = True


def restore_scan_controls():
    if st.session_state.pop("scan_restore_controls", False):
        # Update remounted browser widgets with the retained server values.
        _retain_controls()


def clear_active_image():
    st.session_state.pop(ACTIVE, None)
    st.session_state.pop(RESUME, None)
    st.session_state.pop(INPUT_ID, None)


def offer_to_lab():
    active = st.session_state.get(ACTIVE)
    if active is not None:
        # Arrays are shared read-only by convention. All lab mutations allocate output.
        st.session_state[HANDOFF] = active
