"""Keep the lab's editable controls across navigation within one session."""

import re

import streamlit as st

RESUME = "lab_resume_image"
_RESTORE = "lab_restore_controls"
_DISPLAY_CONTROL = re.compile(r"(stage|labels|rgb|bypass|zoom_[xy]|[xy][1-4])$")


def _retain():
    state = st.session_state
    input_revision = state.get("lab_source_revision", 0)
    control_prefix = f"lab_{state.get('lab_widget_revision', 0)}_"
    names = {"lab_source", "lab_experiment", "lab_viva", f"lab_sample_{input_revision}"}
    for key in tuple(state):
        if (
            key in names
            or key.startswith(control_prefix)
            or (key.startswith("lab_result_") and _DISPLAY_CONTROL.search(key))
        ):
            # The upload and download widget keys are deliberately excluded.
            state[key] = state[key]


def preserve_lab_controls():
    if "lab_source" in st.session_state:
        _retain()
        st.session_state[_RESTORE] = True
        if "lab_input" in st.session_state:
            st.session_state[RESUME] = True


def restore_lab_controls():
    if st.session_state.pop(_RESTORE, False):
        _retain()


def discard_lab_resume():
    st.session_state.pop(RESUME, None)
