"""Validate human corrections while retaining the automatic extraction."""

import re
from dataclasses import replace
from datetime import date
from decimal import Decimal

from receiptiq.receipt_data import (
    FIELD_NAMES,
    ITEM_FIELDS,
    MONEY_FIELDS,
    ReceiptData,
    ReceiptField,
    ReceiptItem,
    reconcile,
)
from receiptiq.receipt_parser import QUANTITY, parse_money, parse_time


def review_value(name: str, text: str):
    text = text.strip()
    if not text:
        return None
    if name in MONEY_FIELDS:
        return parse_money(text)
    if name == "quantity":
        if not re.fullmatch(QUANTITY, text) or Decimal(text) <= 0:
            raise ValueError("Enter a positive quantity with up to three decimals.")
        return Decimal(text)
    if name == "transaction_date":
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            raise ValueError("Enter a date as YYYY-MM-DD.")
        return date.fromisoformat(text)
    if name == "transaction_time":
        return parse_time(text)
    if name == "currency":
        if not re.fullmatch(r"[A-Za-z]{3}", text):
            raise ValueError("Enter a three-letter currency code.")
        return text.upper()
    return text


def review_receipt(
    data: ReceiptData,
    fields: dict[str, str],
    rows: list[dict],
    *,
    confirmed: bool = False,
) -> ReceiptData:
    """Apply validated edits atomically, recording changed and removed values."""

    def update(name, text, previous):
        value = review_value(name, text)
        if value == previous.value:
            return previous
        return ReceiptField(
            value, "manual", "review edit", previous.evidence, previous=previous
        )

    reviewed_fields = {
        name: update(name, fields[name], data.fields[name]) for name in FIELD_NAMES
    }
    items, retained = [], set()
    for index, row in enumerate(rows, 1):
        if row.get("remove"):
            continue
        original = row.get("original")
        if isinstance(original, str) and original.isascii() and original.isdecimal():
            original = int(original)
        previous = (
            data.items[original]
            if type(original) is int and 0 <= original < len(data.items)
            else None
        )
        if previous:
            retained.add(original)
        if not any(row.get(name) for name in ITEM_FIELDS) and previous is None:
            continue
        try:
            values = {
                name: update(
                    name,
                    row.get(name) or "",
                    getattr(previous, name) if previous else ReceiptField(),
                )
                for name in ITEM_FIELDS
            }
            if values["description"].value is None:
                raise ValueError("An item description is required.")
        except ValueError as exc:
            raise ValueError(f"Item {index}. {exc}") from exc
        items.append(ReceiptItem(**values))
    updated = replace(
        data,
        fields=reviewed_fields,
        items=tuple(items),
        confirmed=confirmed,
        removed_items=tuple(
            item for i, item in enumerate(data.items) if i not in retained
        ),
    )
    return replace(updated, checks=reconcile(updated))
