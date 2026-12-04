"""Session-only editor for the active OCR extraction."""

import streamlit as st

from receiptiq.categorization import categorized_json
from receiptiq.category_view import clear_categories, render_categories
from receiptiq.frontend import markdown_text
from receiptiq.receipt_data import ITEM_FIELDS
from receiptiq.receipt_parser import parse_receipt
from receiptiq.receipt_review import review_receipt
from receiptiq.recognition import OCRResult
from receiptiq.storage_view import clear_save, render_save

STATE = "receipt_structured_review"
REVISION = "receipt_review_revision"


def clear_review():
    st.session_state.pop(STATE, None)
    clear_categories()
    clear_save()


def show_value(field):
    return "" if field.value is None else str(field.value)


def render_review(
    result: OCRResult,
    image_sha256: str,
    *,
    automatic_data=None,
    saved_id=None,
    on_saved=None,
):
    st.divider()
    st.subheader("Review Extracted Receipt", anchor="scan-review")
    if STATE not in st.session_state:
        with st.spinner("Extracting receipt fields and line items…"):
            st.session_state[STATE] = (
                automatic_data if automatic_data is not None else parse_receipt(result),
                None,
            )
        st.session_state[REVISION] = st.session_state.get(REVISION, 0) + 1
    if st.button("Reset extracted receipt"):
        clear_review()
        st.rerun()
    automatic, saved = st.session_state[STATE]
    key = f"receipt_review_{st.session_state[REVISION]}"
    editor, evidence = st.columns([3, 2])
    with evidence.container(border=True):
        st.markdown("**Original OCR text**")
        st.code(automatic.raw_ocr_text, language=None, wrap_lines=True)
    with editor:
        with st.form(f"{key}_form"):
            values = {}
            for heading, pairs in (
                (
                    "Receipt details",
                    (
                        ("merchant", "receipt_number"),
                        ("transaction_date", "transaction_time"),
                        ("currency", "payment_method"),
                    ),
                ),
                (
                    "Amounts",
                    (
                        ("subtotal", "tax"),
                        ("discount", "service_charge"),
                        ("grand_total",),
                    ),
                ),
            ):
                st.markdown(f"**{heading}**")
                for pair in pairs:
                    for column, name in zip(st.columns(2), pair):
                        field = automatic.fields[name]
                        values[name] = column.text_input(
                            name.replace("_", " ").capitalize(),
                            show_value(field),
                            placeholder="Missing",
                            key=f"{key}_{name}",
                            help=" · ".join((field.status, *field.warnings)),
                        )
            st.markdown("**Itemized purchases**")
            st.caption(
                "Add rows with the table controls. Check Remove to omit a row. On small screens, scroll inside the table for prices and totals."
            )
            rows = [
                {
                    "original": str(i),
                    "remove": False,
                    **{name: show_value(getattr(item, name)) for name in ITEM_FIELDS},
                }
                for i, item in enumerate(automatic.items)
            ]
            if not rows:
                rows = [
                    {
                        "original": None,
                        "remove": False,
                        **dict.fromkeys(ITEM_FIELDS, ""),
                    }
                ]
            edited = st.data_editor(
                rows,
                key=f"{key}_items",
                num_rows="dynamic",
                hide_index=True,
                column_config={
                    "original": None,
                    "remove": st.column_config.CheckboxColumn("Remove", default=False),
                    **{
                        name: st.column_config.TextColumn(
                            name.replace("_", " ").capitalize()
                        )
                        for name in ITEM_FIELDS
                    },
                },
            )
            validate = st.form_submit_button("Validate edits")
            confirm = st.form_submit_button("Confirm reviewed receipt", type="primary")
    if validate or confirm:
        try:
            saved = review_receipt(automatic, values, edited, confirmed=confirm)
        except ValueError as exc:
            st.session_state[STATE] = (automatic, None)
            st.error(str(exc))
            return
        st.session_state[STATE] = (automatic, saved)
    active = saved or automatic
    if active.confirmed:
        st.success(
            "Reviewed receipt confirmed. Submit future changes to update the export."
        )
    elif saved:
        st.info("Edits validated. Confirm reviewed receipt to enable JSON download.")
    for check in active.checks:
        if check.status == "inconsistent":
            st.warning(f"{check.name} · inconsistent. {check.detail}")
    with st.expander("Field provenance and arithmetic validation"):
        st.table(
            [
                {
                    "Field": name.replace("_", " "),
                    "Value": markdown_text(show_value(field)),
                    "Status": field.status,
                    "Rule": field.rule,
                    "OCR evidence": markdown_text(field.evidence.raw_text)
                    if field.evidence
                    else "",
                    "Warnings": markdown_text(" ".join(field.warnings)),
                }
                for name, field in active.fields.items()
            ]
        )
        for index, item in enumerate(active.items, 1):
            for name in ITEM_FIELDS:
                field = getattr(item, name)
                if field.warnings or field.status in ("missing", "manual"):
                    st.caption(
                        f"Item {index} · {name.replace('_', ' ')} · {field.status}. "
                        + " ".join(field.warnings)
                    )
        for check in active.checks:
            message = f"{check.name} · {check.status.replace('_', ' ')}. {check.detail}"
            if check.status != "inconsistent":
                st.caption(message)
        if active.unrecognized_lines:
            st.text("Unrecognized lines")
            st.code("\n".join(active.unrecognized_lines), language=None)
    if active.confirmed:
        categories = render_categories(active)
        st.download_button(
            "Download reviewed receipt JSON",
            categorized_json(active, categories),
            "receiptiq-review.json",
            "application/json",
            on_click="ignore",
        )
        if saved_id is None:
            render_save(
                active,
                categories,
                image_sha256,
                st.session_state[REVISION],
                on_saved=on_saved,
            )
        else:
            st.success(
                f"This batch receipt is saved as #{saved_id}. Open Expense History to edit it."
            )
    elif saved_id is not None:
        st.success(
            f"This batch receipt is saved as #{saved_id}. Open Expense History to edit it."
        )
