"""Streamlit category assignments and explicitly saved local rule edits."""

from collections import Counter
from hashlib import sha256
from uuid import uuid4

import streamlit as st

from receiptiq.categorization import Classifier, categorize_receipt
from receiptiq.category_rules import (
    CategoryRule,
    defaults,
    labels,
    load_user_rules,
    save_user_rules,
    validate_rules,
)
from receiptiq.frontend import badge, empty, markdown_text, metrics

STATE = "receipt_categories"
VERSION = "receipt_category_version"
AUTO = "automatic"


def clear_categories():
    st.session_state.pop(STATE, None)


def _rules():
    try:
        return load_user_rules()
    except (OSError, ValueError) as exc:
        st.error(f"Local category rules could not be loaded. {exc}")
        return None


def render_settings():
    st.header("Category rule settings")
    st.caption(
        "Custom rules are saved on this computer. Rule patterns may be applied to future receipts."
    )
    rules = _rules()
    if rules is None:
        return
    if not rules:
        empty(
            "No custom category rules",
            "Use New rule to test and save a category rule for future receipts.",
        )
    names = labels()
    with st.expander("Default category taxonomy and rules"):
        st.table([vars(record) for record in defaults()[0]])
        st.dataframe([vars(rule) for rule in defaults()[1]], hide_index=True)
    existing = {rule.id: rule for rule in rules}
    selection = st.selectbox(
        "Custom rule",
        ["New rule", *existing],
        format_func=lambda key: (
            f"{existing[key].pattern} · {names[existing[key].category]}"
            if key in existing
            else key
        ),
    )
    selected = existing.get(selection)
    if selected is None:
        selected = CategoryRule(f"user.{uuid4().hex}", "other", "")
    revision = st.session_state.get("category_settings_revision", 0)
    match_types = ["keyword", "phrase", "exact", "merchant"]
    with st.form(f"category_settings_{selection}_{revision}"):
        pattern = st.text_input("Rule pattern", selected.pattern, max_chars=120)
        category = st.selectbox(
            "Target category",
            list(names),
            index=list(names).index(selected.category),
            format_func=names.get,
        )
        match = st.selectbox(
            "Match type", match_types, index=match_types.index(selected.match)
        )
        priority = st.number_input("Rule priority", 0, 100, selected.priority)
        merchant = st.text_input(
            "Required merchant phrase", selected.merchant, max_chars=120
        )
        exclusions = st.text_input(
            "Exclusions (comma-separated)",
            ", ".join(selected.exclusions),
            max_chars=1500,
        )
        enabled = st.checkbox("Rule enabled", selected.enabled)
        example = st.text_input("Test description", max_chars=500)
        shop = st.text_input("Test merchant", max_chars=500)
        preview = st.form_submit_button("Test rule")
        save = st.form_submit_button("Save rule", type="primary")
        remove = st.form_submit_button("Delete rule", disabled=selection == "New rule")
    if preview or save or remove:
        try:
            retained = tuple(rule for rule in rules if rule.id != selected.id)
            if remove:
                updated = retained
            else:
                draft = CategoryRule(
                    selected.id,
                    category,
                    pattern,
                    match,
                    priority,
                    merchant,
                    tuple(
                        term.strip() for term in exclusions.split(",") if term.strip()
                    ),
                    enabled,
                )
                updated = (
                    *retained,
                    *validate_rules([vars(draft)], names, custom=True),
                )
            if preview:
                result = Classifier(updated).classify(example, shop)
                st.markdown(
                    markdown_text(f"{names[result.category]} · {result.explanation}")
                )
            else:
                save_user_rules(updated, rules)
                st.session_state["category_settings_revision"] = revision + 1
                st.session_state["category_settings_message"] = "Local rules saved."
                st.rerun()
        except (ValueError, OSError) as exc:
            st.error(str(exc))
    reset = st.checkbox("Confirm removal of all local custom rules")
    if st.button("Reset rules to defaults", disabled=not reset or not rules):
        try:
            save_user_rules((), rules)
            st.session_state["category_settings_revision"] = revision + 1
            st.session_state["category_settings_message"] = "Default rules restored."
            st.rerun()
        except (ValueError, OSError) as exc:
            st.error(str(exc))
    if message := st.session_state.pop("category_settings_message", None):
        st.success(message)


def item_keys(data):
    # Matched evidence distinguishes original rows. Duplicate evidence-free rows
    # receive occurrence IDs within their group, including the group size.
    bases = [
        (str(item.description.value), item.description.evidence) for item in data.items
    ]
    totals = Counter(bases)
    seen = Counter()
    keys = []
    for base in bases:
        seen[base] += 1
        keys.append((*base, totals[base], seen[base]))
    return tuple(keys)


def render_categories(data):
    st.subheader("Expense categories", anchor="scan-categories")
    names = labels()
    local = _rules()
    if STATE not in st.session_state:
        st.session_state[STATE] = {
            "rules": local or (),
            "overrides": {},
            "fuzzy": False,
        }
        st.session_state[VERSION] = st.session_state.get(VERSION, 0) + 1
    state = st.session_state[STATE]
    fuzzy = st.checkbox("Allow approximate item matches", state["fuzzy"])
    if st.button("Reapply category rules"):
        if local is not None:
            state["rules"] = local
        state.pop("cache", None)
    if st.button("Reset manual category overrides"):
        state["overrides"] = {}
        st.session_state[VERSION] += 1
    state["fuzzy"] = fuzzy
    keys = item_keys(data)
    overrides = state["overrides"]
    for key in set(overrides) - set(keys):
        del overrides[key]
    version = st.session_state[VERSION]
    for index, (key, item) in enumerate(zip(keys, data.items, strict=True), 1):
        # Use the same control for a surviving row even if other rows are removed.
        suffix = sha256(repr(key).encode()).hexdigest()
        choices = [AUTO, *names]
        current = overrides.get(key, AUTO)
        selected = st.selectbox(
            f"Category for item {index} ({item.description.value})",
            choices,
            index=choices.index(current),
            format_func=lambda choice: "Automatic" if choice == AUTO else names[choice],
            key=f"category_{version}_{suffix}",
        )
        if selected == AUTO:
            overrides.pop(key, None)
        else:
            overrides[key] = selected
    indexed = {i: overrides[key] for i, key in enumerate(keys) if key in overrides}
    identity = (data, state["rules"], fuzzy, indexed)
    cache = state.get("cache")
    if cache is None or cache[0] != identity:
        with st.spinner("Classifying reviewed items…"):
            result = categorize_receipt(
                data,
                Classifier(state["rules"], mode="fuzzy" if fuzzy else "merchant"),
                indexed,
            )
        state["cache"] = identity, result
    else:
        result = cache[1]

    if not result.items:
        empty(
            "No items to categorize",
            "Add item rows in the receipt review if you want category totals.",
        )
    else:
        assigned = [names[total.category] for total in result.totals]
        st.html(
            '<div class="ri-category-chips">'
            + " ".join(map(badge, assigned))
            + "</div>"
        )
    metrics(
        [
            (
                "Dominant category",
                names.get(result.dominant, "Undetermined"),
                "Based on known item totals",
            ),
            (
                "Mixed categories",
                "Yes" if result.mixed else "No",
                f"{len(result.totals)} assigned categories",
            ),
            (
                "Uncategorized items",
                str(result.uncategorized_count),
                "Assigned to Other",
            ),
        ]
    )
    if result.items:
        st.table(
            [
                {
                    "Item": markdown_text(match.description),
                    "Category": names[match.category],
                    "Status": match.status.replace("_", " "),
                    "Explanation": markdown_text(match.explanation),
                    "Alternatives": ", ".join(
                        names[c.category] for c in match.alternatives
                    ),
                }
                for match in result.items
            ]
        )
    if result.totals:
        st.table(
            [
                {
                    "Category": names[total.category],
                    "Items": total.item_count,
                    "Known amounts": total.known_count,
                    "Known total": format(total.known_total, "f"),
                    "Inferred": total.inferred_count,
                    "Missing or invalid": total.missing_count,
                    "Conflicting": total.conflicting_count,
                }
                for total in result.totals
            ]
        )
    currency = data.fields["currency"].value or "currency unknown"
    if result.unallocated is not None:
        st.caption(f"Unallocated difference · {currency} {result.unallocated}")
    for warning in result.warnings:
        st.warning(warning)

    corrected = [
        match
        for match in result.items
        if match.manual and match.category != match.automatic_category
    ]
    if corrected:
        with st.expander("Suggest a custom rule from a correction"):
            index = st.selectbox(
                "Corrected item",
                range(len(corrected)),
                format_func=lambda i: corrected[i].description,
            )
            suggestion = corrected[index]
            st.caption(
                f"Save an exact rule for '{suggestion.description}' → {names[suggestion.category]} on this computer."
            )
            if st.button("Save suggested rule"):
                try:
                    if local is None:
                        raise ValueError("Resolve the local rule-file error first.")
                    new = CategoryRule(
                        f"user.{uuid4().hex}",
                        suggestion.category,
                        suggestion.description,
                        "exact",
                        60,
                    )
                    validate_rules([vars(new)], names, custom=True)
                    if any(
                        rule.match == "exact"
                        and rule.pattern.casefold() == new.pattern.casefold()
                        and rule.category == new.category
                        and rule.enabled
                        and not rule.merchant
                        and not rule.exclusions
                        for rule in local
                    ):
                        raise ValueError("An equivalent exact rule is already enabled.")
                    save_user_rules((*local, new), local)
                    st.success(
                        "Suggestion saved. Reapply category rules to use it on this receipt."
                    )
                except (OSError, ValueError) as exc:
                    st.error(str(exc))
    return result
