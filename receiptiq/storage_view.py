"""Streamlit save and Expense History controls backed by the repository."""

import sqlite3
from dataclasses import asdict, replace
from datetime import date

import streamlit as st

from receiptiq.categorization import CategoryMatch, Classifier, summarize_categories
from receiptiq.category_rules import labels, load_user_rules
from receiptiq.receipt_data import FIELD_NAMES, ITEM_FIELDS
from receiptiq.receipt_parser import parse_money
from receiptiq.receipt_review import review_receipt
from receiptiq.storage import DuplicateError, Filters, Repository, StoredReceipt
from receiptiq.storage_backup import backup_bytes, backup_filename
from receiptiq.storage_export import csv_export, json_export, xlsx_export
from receiptiq.storage_schema import StorageError

SAVE_STATE = "receipt_storage_save"
PAGE_SIZE = 25


def clear_save():
    st.session_state.pop(SAVE_STATE, None)
    st.session_state.pop("receipt_duplicate_attempt", None)


def _error(error):
    if isinstance(error, ValueError):
        st.error(str(error))
    else:
        st.error(
            "The local database operation failed. Check available disk space, permissions and database integrity."
        )


def render_save(data, categories, digest, revision):
    st.subheader("Save to Expense History")
    state = st.session_state.get(SAVE_STATE)
    identity = (digest, revision)
    if state and state[0] == identity:
        st.success(
            f"Saved receipt #{state[1]}. Open Expense History to edit the stored record."
        )
        return
    notes = st.text_input(
        "Notes for saved receipt", max_chars=4000, key=f"save_notes_{revision}"
    )
    attempt_key = (identity, data, categories.items, notes)
    if st.button("Save confirmed receipt", type="primary"):
        try:
            receipt_id = Repository().save(data, categories.items, digest, notes=notes)
        except DuplicateError as exc:
            st.session_state["receipt_duplicate_attempt"] = (attempt_key, exc.matches)
        except (StorageError, sqlite3.Error, OSError) as exc:
            _error(exc)
        else:
            st.session_state[SAVE_STATE] = identity, receipt_id
            st.session_state.pop("receipt_duplicate_attempt", None)
            st.rerun()
    pending = st.session_state.get("receipt_duplicate_attempt")
    if pending and pending[0] != attempt_key:
        st.session_state.pop("receipt_duplicate_attempt", None)
        return
    if not pending:
        return
    matches = pending[1]
    st.warning(
        "Duplicate receipt detected. Review the existing records before saving another copy."
    )
    st.table([asdict(match) for match in matches])
    left, right = st.columns(2)
    if left.button("Cancel duplicate save"):
        st.session_state.pop("receipt_duplicate_attempt", None)
        st.rerun()
    if right.button("Save intentional duplicate"):
        try:
            receipt_id = Repository().save(
                data,
                categories.items,
                digest,
                notes=notes,
                acknowledged=tuple(match.id for match in matches),
            )
        except DuplicateError as exc:
            st.session_state["receipt_duplicate_attempt"] = (attempt_key, exc.matches)
            st.rerun()
        except (StorageError, sqlite3.Error, OSError) as exc:
            _error(exc)
        else:
            st.session_state[SAVE_STATE] = identity, receipt_id
            st.session_state.pop("receipt_duplicate_attempt", None)
            st.rerun()


def _shown(value):
    return "" if value is None else str(value)


def _edit(repo: Repository, record: StoredReceipt):
    names = labels()
    inverse = {label: code for code, label in names.items()}
    key = f"history_{record.id}_{record.revision}"
    with st.expander("Edit stored receipt"):
        with st.form(f"{key}_edit"):
            fields = {}
            cols = st.columns(3)
            for index, name in enumerate(FIELD_NAMES):
                fields[name] = cols[index % 3].text_input(
                    name.replace("_", " ").capitalize(),
                    _shown(record.data.fields[name].value),
                    key=f"{key}_{name}",
                    max_chars=1000,
                )
            notes = st.text_area("Receipt notes", record.notes, max_chars=4000)
            rows = [
                {
                    "original": str(i),
                    "remove": False,
                    **{
                        field: _shown(getattr(item, field).value)
                        for field in ITEM_FIELDS
                    },
                    "category": names.get(
                        record.categories[i].category, record.categories[i].category
                    ),
                }
                for i, item in enumerate(record.data.items)
            ] or [
                {
                    "original": None,
                    "remove": False,
                    **dict.fromkeys(ITEM_FIELDS, ""),
                    "category": None,
                }
            ]
            edited = st.data_editor(
                rows,
                key=f"{key}_items",
                hide_index=True,
                num_rows="dynamic",
                column_config={
                    "original": None,
                    "remove": st.column_config.CheckboxColumn("Remove", default=False),
                    "category": st.column_config.SelectboxColumn(
                        "Category", options=list(names.values())
                    ),
                    **{
                        field: st.column_config.TextColumn(
                            field.replace("_", " ").capitalize()
                        )
                        for field in ITEM_FIELDS
                    },
                },
            )
            save = st.form_submit_button("Save receipt changes", type="primary")
        if save:
            data = review_receipt(record.data, fields, edited, confirmed=True)
            data = replace(
                data, removed_items=(*record.data.removed_items, *data.removed_items)
            )
            classifier = Classifier(load_user_rules())
            matches = []
            active_rows = [
                row
                for row in edited
                if not row.get("remove")
                and (
                    row.get("original") is not None
                    or any(row.get(field) for field in ITEM_FIELDS)
                )
            ]
            for row, item in zip(active_rows, data.items, strict=True):
                desc = str(item.description.value)
                original = row.get("original")
                previous = (
                    record.categories[int(original)]
                    if isinstance(original, str)
                    and original.isdecimal()
                    and int(original) < len(record.categories)
                    else None
                )
                chosen = inverse.get(row.get("category"))
                if (
                    previous
                    and (chosen is None or previous.category == chosen)
                    and (previous.description == desc or previous.manual)
                ):
                    match = replace(previous, description=desc)
                elif chosen and (previous is None or chosen != previous.category):
                    match = CategoryMatch(
                        desc,
                        chosen,
                        "manual_override",
                        f"Manually selected {names[chosen]} in Expense History.",
                        previous.matched if previous else None,
                        manual=True,
                        automatic_category=previous.category if previous else None,
                    )
                else:
                    match = classifier.classify(
                        desc, str(data.fields["merchant"].value or "")
                    )
                matches.append(match)
            repo.update(record, data, tuple(matches), notes)
            st.session_state["history_notice"] = f"Receipt #{record.id} updated."
            st.rerun()

        if st.button("Reapply rules to saved items", key=f"{key}_reapply"):
            classifier = Classifier(load_user_rules())
            shop = str(record.data.fields["merchant"].value or "")
            matches = tuple(
                match if match.manual else classifier.classify(match.description, shop)
                for match in record.categories
            )
            repo.update(record, record.data, matches, record.notes)
            st.session_state["history_notice"] = (
                f"Categories updated for receipt #{record.id}."
            )
            st.rerun()


def _details(repo, record):
    names = labels()
    st.subheader(f"Receipt #{record.id}")
    st.caption(f"Created {record.created_at} · Updated {record.updated_at}")
    st.table(
        [
            {
                "Field": name.replace("_", " "),
                "Value": _shown(field.value),
                "Status": field.status,
                "Warnings": " ".join(field.warnings),
            }
            for name, field in record.data.fields.items()
        ]
    )
    if record.notes:
        st.text(record.notes)
    st.table(
        [
            {
                "Item": category.description,
                **{
                    field.replace("_", " "): _shown(getattr(item, field).value)
                    for field in ITEM_FIELDS
                    if field != "description"
                },
                "Category": names.get(category.category, category.category),
                "Assignment": category.status,
                "Explanation": category.explanation,
            }
            for category, item in zip(record.categories, record.data.items, strict=True)
        ]
    )
    summary = summarize_categories(record.data, record.categories)
    st.table(
        [
            {
                "Category": names.get(total.category, total.category),
                "Items": total.item_count,
                "Known total": str(total.known_total),
                "Missing": total.missing_count,
                "Inferred": total.inferred_count,
                "Conflicting": total.conflicting_count,
            }
            for total in summary.totals
        ]
    )
    for warning in summary.warnings:
        st.warning(warning)
    if summary.unallocated is not None:
        st.caption(f"Unallocated difference · {summary.unallocated}")
    with st.expander("Arithmetic validation and original OCR evidence"):
        for check in record.data.checks:
            st.write(f"{check.name} · {check.status} · {check.detail}")
        st.code(record.data.raw_ocr_text, language=None, wrap_lines=True)
    _edit(repo, record)
    with st.expander("Delete stored receipt"):
        confirmed = st.checkbox(
            f"Confirm deletion of receipt #{record.id} ({record.data.fields['merchant'].value or 'Unknown merchant'})",
            key=f"history_delete_confirm_{record.id}_{record.revision}",
        )
        if st.button(
            "Delete receipt",
            disabled=not confirmed,
            key=f"history_delete_{record.id}_{record.revision}",
        ):
            repo.delete(record.id, record.revision, confirmed=confirmed)
            st.session_state["history_notice"] = f"Receipt #{record.id} deleted."
            st.rerun()


def _export_controls(repo, rows):
    with st.expander("Export current page and database backup"):
        st.caption(
            "Exports include the receipts on this filtered page. A database backup contains all saved receipts."
        )
        identity = tuple((row["id"], row["updated_at"]) for row in rows)
        if st.button("Prepare page exports", disabled=not rows):
            records = [repo.get(row["id"]) for row in rows]
            st.session_state["history_exports"] = (
                identity,
                (
                    csv_export(records),
                    csv_export(records, kind="Items"),
                    xlsx_export(records),
                    json_export(records),
                ),
            )
        if (exports := st.session_state.get("history_exports")) and exports[
            0
        ] == identity:
            for data, filename, mime in zip(
                exports[1],
                (
                    "receipts.csv",
                    "receipt-items.csv",
                    "receiptiq-expenses.xlsx",
                    "receiptiq-expenses.json",
                ),
                (
                    "text/csv",
                    "text/csv",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    "application/json",
                ),
                strict=True,
            ):
                st.download_button(
                    f"Download {filename}", data, filename, mime, on_click="ignore"
                )
        if st.button("Prepare database backup"):
            st.session_state["history_backup"] = (
                backup_filename(),
                backup_bytes(repo.path),
            )
        if snapshot := st.session_state.get("history_backup"):
            st.download_button(
                "Download database backup",
                snapshot[1],
                snapshot[0],
                "application/octet-stream",
                on_click="ignore",
            )
        st.caption(
            "To restore a validated backup, stop ReceiptIQ and use the documented offline restore command."
        )


def render_history():
    st.header("Expense History")
    if notice := st.session_state.pop("history_notice", None):
        st.session_state.pop("history_exports", None)
        st.success(notice)
    try:
        repo = Repository()
        names = labels()
        search = st.text_input(
            "Search receipts",
            placeholder="Merchant, receipt number or item",
            max_chars=250,
        )
        with st.expander("History filters and sorting"):
            cols = st.columns(3)
            category = cols[0].selectbox(
                "Category filter",
                [None, *names],
                format_func=lambda key: names.get(key, "All"),
            )
            currency = (
                cols[1].text_input("Currency filter", max_chars=3).strip().upper()
            )
            payment = cols[2].text_input("Payment method filter", max_chars=100)
            start = cols[0].text_input(
                "Transaction date from", placeholder="YYYY-MM-DD"
            )
            end = cols[1].text_input("Transaction date to", placeholder="YYYY-MM-DD")
            status = cols[2].selectbox(
                "Review status filter", ["All", "Confirmed", "Unconfirmed"]
            )
            low = cols[0].text_input("Minimum amount", max_chars=32)
            high = cols[1].text_input("Maximum amount", max_chars=32)
            sort = cols[2].selectbox(
                "Sort receipts by", ["Created", "Date", "Merchant", "Amount"]
            )
            descending = st.checkbox("Descending order", value=True)
        filters = Filters(
            search,
            category,
            date.fromisoformat(start) if start else None,
            date.fromisoformat(end) if end else None,
            parse_money(low) if low else None,
            parse_money(high) if high else None,
            currency or None,
            payment,
            None if status == "All" else status == "Confirmed",
            sort.lower(),
            descending,
        )
        if st.session_state.get("history_filters") != filters:
            st.session_state["history_filters"] = filters
            st.session_state["history_page"] = 0
        page = st.session_state.get("history_page", 0)
        rows, count = repo.list(filters, limit=PAGE_SIZE, offset=page * PAGE_SIZE)
        if not rows and page:
            st.session_state["history_page"] = max(0, (count - 1) // PAGE_SIZE)
            st.rerun()
        if rows:
            st.dataframe(rows, hide_index=True)
            left, middle, right = st.columns(3)
            if left.button("Previous page", disabled=page == 0):
                st.session_state["history_page"] = page - 1
                st.rerun()
            middle.caption(f"Page {page + 1} · {count} matching receipts")
            if right.button("Next page", disabled=(page + 1) * PAGE_SIZE >= count):
                st.session_state["history_page"] = page + 1
                st.rerun()
            options = {row["id"]: row for row in rows}
            selected = st.selectbox(
                "Open saved receipt",
                options,
                index=None,
                key="history_selected",
                format_func=lambda value: (
                    f"#{value} · {options[value]['merchant'] or 'Unknown merchant'}"
                ),
            )
            if selected is not None:
                _details(repo, repo.get(selected))
        else:
            st.info(
                "No receipts match. Save a confirmed receipt in Scan Receipt or adjust the filters."
            )
        _export_controls(repo, rows)
    except (ValueError, OSError, sqlite3.Error) as exc:
        _error(exc)
