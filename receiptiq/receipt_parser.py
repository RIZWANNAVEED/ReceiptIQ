"""Deterministic receipt extraction from OCR word geometry or plain text."""

import re
import unicodedata
from dataclasses import dataclass, replace
from datetime import date, datetime, time
from decimal import Decimal
from statistics import mean, median
from time import perf_counter_ns

from receiptiq.receipt_data import (
    FIELD_NAMES,
    Evidence,
    ReceiptData,
    ReceiptField,
    ReceiptItem,
    reconcile,
)
from receiptiq.recognition import OCRResult, OCRWord

NUMBER = r"(?:[0-9]{1,3}(?:, *[0-9]{3}){1,3}|[0-9]{1,12})(?: *\. *[0-9]{2})?"
CURRENCY = r"(?:\b(?:Pakistani Rupees|PKR|Rs\.?|USD|EUR|GBP|INR|AED)(?!\w)|[₨€£₹$])"
AMOUNT = rf"(?:\({NUMBER}\)|-?{NUMBER})"
TAIL = re.compile(
    rf"(?<![\w.,:/-])(?:{CURRENCY}\s*)?(?P<amount>{AMOUNT})(?:\s*{CURRENCY})?$", re.I
)
SUMMARY = re.compile(
    r"^(?P<label>sub\s*total|sales tax|tax|gst|vat|discount|service charge|grand total|net total|amount due|total payable|total amount|total)\b\s*[:=]?\s*(?P<rest>.*)$",
    re.I,
)
MONTH = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
DATE = re.compile(
    rf"\b(?:\d{{4}}([/-])\d{{1,2}}\1\d{{1,2}}|\d{{1,2}}([/-])\d{{1,2}}\2(?:\d{{4}}|\d{{2}})|\d{{1,2}} {MONTH} \d{{4}}|{MONTH} \d{{1,2}},? \d{{4}})\b",
    re.I,
)
TIME = re.compile(r"(?<![\w:])\d{1,2}:\d{2}(?::\d{2})?(?: *[AP]M\b)?(?![\w:])", re.I)
IDENTIFIER = re.compile(
    r"^(?:(?:receipt|invoice|bill|order)\s*(?:no\.?|#|number)|transaction\s+id)\s*[:#]?\s*([A-Z0-9][A-Z0-9/-]{0,39})$",
    re.I,
)
PAYMENT = re.compile(
    r"^(?:(?:paid by|payment(?: method)?|tender)\s*[:=-]?\s*)?(cash|credit card|debit card|card|bank transfer|mobile wallet|easypaisa|jazzcash|cheque)\b(?=\s*(?:$|[:=-]?\s*(?:[0-9]|PKR|Rs)))",
    re.I,
)
EXCLUDE = re.compile(
    r"^(?:(?:tax |cash |synthetic )?receipt\b|(?:tax )?invoice\b|date\b|time\b|sample\s*\d|development fixture|(?:phone|tel|contact|address|street|road|www|order|bill|transaction|paid|payment|tender|change|balance|cashier|customer|thank)\b)|\S+@\S+\.[A-Za-z]{2,}\b|\b(?:street|road|avenue)\b|https?://",
    re.I,
)
HEADER = re.compile(
    r"^(?:item|description|qty|quantity|price|amount)(?:\s+(?:item|description|qty|quantity|unit|price|amount|total|PKR|USD|EUR|GBP|INR|AED))*$",
    re.I,
)
QUANTITY = r"[0-9]{1,8}(?:\.[0-9]{1,3})?"
MULTIPLY = re.compile(
    rf"^(.+?)\s+({QUANTITY})\s*(?:x|@)\s*(?:{CURRENCY}\s*)?({AMOUNT})$", re.I
)
MARKED_QTY = re.compile(rf"^(.+?)\s+(?:x|qty[: ]*)\s*({QUANTITY})$", re.I)
GLUED_PRICE = re.compile(r"^(.+?)\s+([0-9]{7,12})$")


@dataclass(frozen=True)
class ParseConfig:
    date_order: str = "DMY"
    two_digit_year_base: int = 2000
    default_currency: str | None = "PKR"
    tolerance: Decimal = Decimal("0.01")
    low_confidence: float = 60

    def __post_init__(self):
        if self.date_order not in ("DMY", "MDY") or self.two_digit_year_base not in (
            1900,
            2000,
        ):
            raise ValueError(
                "Choose DMY or MDY and a two-digit year base of 1900 or 2000."
            )
        if not self.tolerance.is_finite() or self.tolerance < 0:
            raise ValueError("Tolerance must be a finite nonnegative Decimal.")


def normalize(text: str) -> str:
    # Keep currency symbols such as ₨ intact under Unicode normalization.
    return " ".join(
        unicodedata.normalize("NFC", text)
        .translate(
            str.maketrans(
                {"−": "-", "–": "-", "×": "x", "：": ":", "．": ".", "，": ","}
            )
        )
        .split()
    )


def parse_money(text: str) -> Decimal:
    text = normalize(text)
    text = re.sub(rf"^{CURRENCY}\s*|\s*{CURRENCY}$", "", text, flags=re.I)
    if not re.fullmatch(AMOUNT, text):
        raise ValueError(
            "Enter a whole amount or an amount with two decimal places and valid comma grouping."
        )
    negative = text.startswith("(")
    value = Decimal(text.strip("()").replace(",", "").replace(" ", ""))
    return (-value if negative else value).quantize(Decimal("0.01"))


def parse_date(text: str, config: ParseConfig) -> tuple[date, tuple[str, ...]]:
    if re.fullmatch(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}", text):
        return date(*map(int, re.split(r"[-/]", text))), ()
    if re.fullmatch(r"\d{1,2}([/-])\d{1,2}\1(?:\d{2}|\d{4})", text):
        a, b, year = map(int, re.split(r"[-/]", text))
        notes = []
        if len(re.split(r"[-/]", text)[2]) == 2:
            year += config.two_digit_year_base
            notes.append(
                f"Two-digit year interpreted using base {config.two_digit_year_base}."
            )
        if a <= 12 and b <= 12 and a != b:
            notes.append(f"Ambiguous numeric date interpreted as {config.date_order}.")
        day, month = (a, b) if config.date_order == "DMY" else (b, a)
        if month > 12 and 1 <= day <= 12:
            day, month = month, day
            notes.append("Used the only valid day/month order.")
        return date(year, month, day), tuple(notes)
    for pattern in ("%d %b %Y", "%d %B %Y", "%b %d %Y", "%B %d %Y"):
        try:
            return datetime.strptime(text.replace(",", ""), pattern).date(), ()
        except ValueError:
            continue
    raise ValueError("Invalid receipt date.")


def parse_time(text: str) -> time:
    text = text.upper()
    if text.endswith(("AM", "PM")):
        value = text[:-2].strip() + " " + text[-2:]
        return datetime.strptime(
            value, "%I:%M:%S %p" if value.count(":") == 2 else "%I:%M %p"
        ).time()
    if not re.fullmatch(TIME, text):
        raise ValueError("Enter a valid time.")
    return time(*map(int, text.split(":")))


@dataclass
class Row:
    number: int
    raw: str
    text: str
    words: tuple[OCRWord, ...] = ()
    line_numbers: tuple[int, ...] = ()


def rows_from_source(source: str | OCRResult) -> list[Row]:
    """Keep Tesseract lines intact and join aligned fragments across columns."""
    raw = source if isinstance(source, str) else source.text
    if isinstance(source, str) or not source.words or not source.image_size[0]:
        return [
            Row(i, line, normalize(line))
            for i, line in enumerate(raw.splitlines(), 1)
            if line.strip()
        ]
    original_lines = {line.key: index for index, line in enumerate(source.lines, 1)}
    groups: dict[tuple[int, int, int, int], list[OCRWord]] = {}
    for word in source.words:
        groups.setdefault(word.line_key, []).append(word)

    def position(words):
        center = median(word.top + word.height / 2 for word in words)
        left = min(word.left for word in words)
        right = max(word.left + word.width for word in words)
        return (
            words[0].page_num,
            center,
            left,
            right,
            median(word.height for word in words),
        )

    fragments = sorted(
        ((position(words), words) for words in groups.values()),
        key=lambda part: part[0],
    )
    bands = []
    for bounds, words in fragments:
        page, center, left, right, height = bounds
        previous = bands[-1][0] if bands else None
        if (
            previous
            and page == previous[0]
            and center - previous[1] <= min(height, previous[4]) * 0.55
            and (left >= previous[3] or right <= previous[2])
        ):
            expanded = (
                page,
                previous[1],
                min(left, previous[2]),
                max(right, previous[3]),
                previous[4],
            )
            bands[-1][1].extend(words)
            bands[-1] = expanded, bands[-1][1]
        else:
            bands.append((bounds, words))
    rows = []
    for index, (_, band) in enumerate(bands, 1):
        ordered = tuple(sorted(band, key=lambda word: word.left))
        text = " ".join(word.text for word in ordered)
        lines = tuple(
            sorted(
                {
                    original_lines[w.line_key]
                    for w in ordered
                    if w.line_key in original_lines
                }
            )
        )
        rows.append(Row(index, text, normalize(text), ordered, lines))
    return rows


def observed(
    value, row: Row, rule: str, config: ParseConfig, warnings=(), *, words=None
):
    relevant = row.words if words is None else words
    scores = [w.confidence for w in relevant if w.confidence is not None]
    confidence = mean(scores) if scores else None
    if confidence is not None and (
        confidence < config.low_confidence or min(scores) < config.low_confidence
    ):
        warnings += ("Review low-confidence OCR evidence.",)
    evidence = Evidence(
        row.raw,
        row.line_numbers or (row.number,),
        tuple((*w.line_key, w.word_num) for w in relevant),
        tuple((w.left, w.top, w.width, w.height) for w in relevant),
        confidence,
    )
    return ReceiptField(value, "extracted", rule, evidence, warnings)


def choose(candidates, label):
    if not candidates:
        return ReceiptField()
    _, field = max(candidates, key=lambda c: c[0])
    if any(candidate.value != field.value for _, candidate in candidates):
        field = replace(
            field,
            warnings=(
                *field.warnings,
                f"Multiple {label} candidates. Verify the selected value.",
            ),
        )
    return field


def summary_field(label):
    label = label.casefold()
    if re.fullmatch(r"sub\s*total", label):
        return "subtotal"
    if label in ("tax", "vat", "gst", "sales tax"):
        return "tax"
    if label in ("discount", "service charge"):
        return label.replace(" ", "_")
    return "grand_total"


def get_currency(text):
    mapping = {
        "₨": "PKR",
        "rs": "PKR",
        "pakistani rupees": "PKR",
        "$": "USD",
        "€": "EUR",
        "£": "GBP",
        "₹": "INR",
    }
    token = text.lower().rstrip(".")
    return mapping.get(token, token.upper())


def rank(field, strength):
    confidence = field.evidence.ocr_mean_confidence if field.evidence else None
    return strength + (confidence or 0) / 100


def item_from_row(row, config, width):
    text = row.text
    match = TAIL.search(text)
    if not match:
        return None
    prefix = text[: match.start()].strip(" :-")
    if (
        not re.search(r"[^\W\d_]", prefix)
        or re.search(r"[%:/,.\-]$", prefix)
        or re.fullmatch(r"\d{7,}", match["amount"])
    ):
        return None
    amount = parse_money(match["amount"])
    quantity, price = ReceiptField(), ReceiptField()
    warnings = ()
    rule = "rightmost amount"
    description = prefix
    if explicit := MULTIPLY.fullmatch(prefix):
        description, count, unit = explicit.groups()
        quantity = observed(Decimal(count), row, "quantity before x/@", config)
        price = observed(parse_money(unit), row, "unit price after x/@", config)
    elif explicit := MARKED_QTY.fullmatch(prefix):
        description, count = explicit.groups()
        quantity = observed(Decimal(count), row, "explicit quantity marker", config)
    elif row.words and width:
        # Infer column roles only with a genuine gap and three numeric cells.
        parts = re.fullmatch(rf"(.+?) ({QUANTITY}) ({AMOUNT})", prefix)
        if parts and len(row.words) >= 4:
            first, qty, unit, final = row.words[-4:]
            gap = qty.left - first.left - first.width
            if (
                gap / width >= 0.025
                and qty.left / width >= 0.35
                and unit.left < final.left
            ):
                description, count, unit_amount = parts.groups()
                quantity = observed(
                    Decimal(count), row, "quantity column", config, words=(qty,)
                )
                price = observed(
                    parse_money(unit_amount),
                    row,
                    "unit-price column",
                    config,
                    words=(unit,),
                )
                warnings = ("Column roles are inferred from alignment. Verify.",)
                rule = "aligned price columns"
    if row.words and width and rule == "rightmost amount":
        last = row.words[-1]
        # A glued numeric cell cannot safely be split into quantity and price.
        # Preserve the printed last amount and retain the damaged text as evidence.
        if (
            len(row.words) >= 3
            and (glued := GLUED_PRICE.fullmatch(prefix))
            and row.words[-2].text == glued[2]
            and row.words[-2].left / width >= 0.35
            and "." in match["amount"]
        ):
            description = glued[1]
            warnings = (
                "A numeric cell may combine quantity and price. Verify the original image.",
            )
            rule = "rightmost amount after unreadable numeric cell"
        if last.left / width < 0.4 and "." not in match["amount"]:
            warnings = ("Integer amount has weak right-column alignment. Verify.",)
    return ReceiptItem(
        observed(description, row, rule, config, warnings),
        quantity,
        price,
        observed(amount, row, "rightmost line amount", config, warnings),
    )


def parse_receipt(
    source: str | OCRResult, config: ParseConfig = ParseConfig()
) -> ReceiptData:
    start = perf_counter_ns()
    rows = rows_from_source(source)
    raw = source if isinstance(source, str) else source.text
    width = 0 if isinstance(source, str) else source.image_size[0]
    normalization = perf_counter_ns()
    candidates = {name: [] for name in FIELD_NAMES}
    used = set()
    notes = {}
    summaries = []

    def add(name, value, row, rule, strength, warnings=()):
        field = observed(value, row, rule, config, warnings)
        candidates[name].append((rank(field, strength), field))
        used.add(row.number)

    for i, row in enumerate(rows):
        text = row.text
        for match in re.finditer(CURRENCY, text, re.I):
            token = match[0]
            warnings = (
                ("Dollar symbol is ambiguous. Check the currency.",)
                if token == "$"
                else ()
            )
            if token == "$":
                notes["currency"] = warnings[0]
            else:
                add("currency", get_currency(token), row, "explicit currency", 5)
        if summary := SUMMARY.fullmatch(text):
            summaries.append((row, summary))
            used.add(row.number)
            continue
        if payment := PAYMENT.match(text):
            method = {"jazzcash": "JazzCash", "easypaisa": "Easypaisa"}.get(
                payment[1].lower(), payment[1].title()
            )
            add("payment_method", method, row, "explicit payment", 7)
            continue
        if identifier := IDENTIFIER.fullmatch(text):
            token = identifier[1]
            if not DATE.fullmatch(token) and not re.fullmatch(
                r"(?:03|\+92)\d{9,10}", token
            ):
                add(
                    "receipt_number",
                    token,
                    row,
                    "explicit receipt identifier",
                    8 if text.lower().startswith(("receipt", "invoice")) else 6,
                )
                continue
        temporal = False
        if not re.match(
            r"^(?:phone|tel|card|order|transaction id|invoice no|receipt no)\b",
            text,
            re.I,
        ):
            for match in DATE.finditer(text):
                temporal = True
                try:
                    value, warnings = parse_date(match[0], config)
                    add(
                        "transaction_date",
                        value,
                        row,
                        "date pattern",
                        8
                        if re.match(r"date\b", text, re.I)
                        else 4 - i / max(1, len(rows)),
                        warnings,
                    )
                except ValueError:
                    notes["transaction_date"] = "Found an invalid date in the OCR text."
            if temporal or re.match(r"^time\b", text, re.I) or TIME.fullmatch(text):
                for match in TIME.finditer(text):
                    try:
                        add(
                            "transaction_time",
                            parse_time(match[0]),
                            row,
                            "time near date or time label",
                            6,
                        )
                    except ValueError:
                        notes["transaction_time"] = (
                            "Found an invalid time in the OCR text."
                        )
        if temporal:
            used.add(row.number)
        if (
            i < min(5, len(rows))
            and not temporal
            and not EXCLUDE.search(text)
            and not HEADER.fullmatch(text)
            and not TAIL.search(text)
            and not list(re.finditer(CURRENCY, text, re.I))
            and 3 <= len(text) <= 75
            and sum(c.isalpha() for c in text) >= 3
        ):
            height = mean(w.height for w in row.words) if row.words else 0
            typical = (
                mean(w.height for w in source.words)
                if width and not isinstance(source, str) and source.words
                else 1
            )
            field = observed(
                text,
                row,
                "upper receipt heading",
                config,
                ("Verify the merchant heading.",),
            )
            candidates["merchant"].append(
                (rank(field, 7 - i * 1.7 + min(height / typical, 2)), field)
            )
    generated = perf_counter_ns()
    initial = {
        name: choose(options, name.replace("_", " "))
        for name, options in candidates.items()
    }
    merchant = initial["merchant"]
    # Exclude heading candidates from item detection through the item grammar, not by consuming all headings.
    if merchant.evidence:
        used.update(row.number for row in rows if row.raw == merchant.evidence.raw_text)
    items = []
    cutoff = min((row.number for row, _ in summaries), default=len(rows) + 1)
    for row in rows:
        if (
            row.number >= cutoff
            or EXCLUDE.search(row.text)
            or HEADER.fullmatch(row.text)
        ):
            continue
        # Currency may have marked an otherwise legitimate item row as used.
        if (
            any(DATE.finditer(row.text))
            or IDENTIFIER.fullmatch(row.text)
            or PAYMENT.match(row.text)
        ):
            continue
        if item := item_from_row(row, config, width):
            items.append(item)
            used.add(row.number)
    item_end = perf_counter_ns()
    for row, summary in summaries:
        label, rest = summary["label"], summary["rest"]
        name = summary_field(label)
        match = TAIL.search(rest)
        if not match and not rest:
            following = next((r for r in rows if r.number == row.number + 1), None)
            if following and TAIL.fullmatch(following.text):
                match = TAIL.fullmatch(following.text)
                used.add(following.number)
                row = Row(
                    row.number,
                    row.raw + "\n" + following.raw,
                    row.text + " " + following.text,
                    row.words + following.words,
                    (row.line_numbers or (row.number,))
                    + (following.line_numbers or (following.number,)),
                )
        if not match:
            notes[name] = "Summary label found without a valid monetary amount."
            continue
        before = rest[: match.start()].strip() if rest else ""
        if before and not re.fullmatch(r"\(?\d+(?:\.\d+)?\s*%\)?\s*[:=-]?", before):
            notes[name] = "Summary has unexplained text or multiple amounts. Review."
            continue
        if re.fullmatch(r"\d{7,}", match["amount"]):
            notes[name] = "Long unseparated integer needs manual verification."
            continue
        strength = 8 if label.lower() != "total" else 5
        alignment = (row.words[-1].left / width) if width and row.words else 0
        add(
            name,
            parse_money(match["amount"]),
            row,
            f"summary label: {label}",
            strength + row.number / max(len(rows), 1) + alignment * 0.3,
        )
    # A printed subtotal and observed adjustments can break ties. Never create a total.
    provisional = {
        key: choose(candidates[key], key)
        for key in ("subtotal", "tax", "discount", "service_charge")
    }
    if (subtotal := provisional["subtotal"].value) is not None:
        expected = (
            subtotal
            + (provisional["tax"].value or 0)
            + (provisional["service_charge"].value or 0)
            - abs(provisional["discount"].value or 0)
        )
        candidates["grand_total"] = [
            (
                score + (0.5 if abs(field.value - expected) <= config.tolerance else 0),
                field,
            )
            for score, field in candidates["grand_total"]
        ]
    fields = {
        name: choose(options, name.replace("_", " "))
        for name, options in candidates.items()
    }
    if (
        not fields["currency"].value
        and config.default_currency
        and "currency" not in notes
    ):
        fields["currency"] = ReceiptField(
            config.default_currency,
            "inferred",
            "application default",
            warnings=(
                "Currency was not printed or recognized. Verify the application default.",
            ),
        )
    for name, warning in notes.items():
        fields[name] = replace(fields[name], warnings=(*fields[name].warnings, warning))
    summary_end = perf_counter_ns()
    data = ReceiptData(
        fields,
        tuple(items),
        raw,
        tuple(row.text for row in rows),
        tuple(row.raw for row in rows if row.number not in used),
        source="Text" if isinstance(source, str) else source.source,
        tolerance=config.tolerance,
    )
    checks = reconcile(data)
    end = perf_counter_ns()
    return replace(
        data,
        checks=checks,
        timings_ms={
            "normalization": (normalization - start) / 1e6,
            "candidate_generation": (generated - normalization) / 1e6,
            "items": (item_end - generated) / 1e6,
            "summary": (summary_end - item_end) / 1e6,
            "validation": (end - summary_end) / 1e6,
            "total": (end - start) / 1e6,
        },
    )
