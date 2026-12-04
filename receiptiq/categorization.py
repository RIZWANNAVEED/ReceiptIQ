"""Explainable item classification and Decimal summaries, independent of Streamlit."""

import json
from dataclasses import asdict, dataclass
from decimal import Decimal
from time import perf_counter_ns
from typing import Literal

from receiptiq.category_rules import (
    CategoryRule,
    defaults,
    labels,
    normalize,
    quality_rules,
)
from receiptiq.ocr_evaluation import edit_distance
from receiptiq.receipt_data import ReceiptData

type Mode = Literal["basic", "priority", "merchant", "fuzzy"]


@dataclass(frozen=True)
class Candidate:
    category: str
    rule_id: str
    pattern: str
    source: str
    strength: tuple[int, int, int]
    merchant_context: str = ""


@dataclass(frozen=True)
class CategoryMatch:
    description: str
    category: str
    status: str
    explanation: str
    matched: Candidate | None = None
    alternatives: tuple[Candidate, ...] = ()
    manual: bool = False
    automatic_category: str | None = None


@dataclass(frozen=True)
class CategoryTotal:
    category: str
    item_count: int = 0
    known_count: int = 0
    inferred_count: int = 0
    missing_count: int = 0
    conflicting_count: int = 0
    known_total: Decimal = Decimal("0")


@dataclass(frozen=True)
class CategorizationResult:
    items: tuple[CategoryMatch, ...]
    totals: tuple[CategoryTotal, ...]
    dominant: str | None
    mixed: bool
    uncategorized_count: int
    unallocated: Decimal | None
    warnings: tuple[str, ...]
    timings_ms: dict[str, float]


def contains(haystack: str, needle: str) -> bool:
    return f" {needle} " in f" {haystack} "


class Classifier:
    """Compile validated literal rules once per receipt or test batch."""

    def __init__(
        self,
        user_rules: tuple[CategoryRule, ...] = (),
        *,
        mode: Mode = "merchant",
        max_edits: int = 1,
        improved: bool = True,
    ):
        if mode not in ("basic", "priority", "merchant", "fuzzy") or max_edits not in (
            0,
            1,
        ):
            raise ValueError("Unsupported categorization policy.")
        self.mode, self.max_edits = mode, max_edits
        self.labels = labels()
        rules = defaults()[1]
        if improved:
            rules = (
                tuple(
                    rule
                    for rule in rules
                    if not (
                        rule.match == "merchant"
                        and rule.pattern in ("grocers", "supermarket")
                    )
                )
                + quality_rules()
            )
        self.rules = tuple(
            (
                rule,
                normalize(rule.pattern),
                normalize(rule.merchant),
                tuple(normalize(e) for e in rule.exclusions),
            )
            for rule in (*rules, *user_rules)
            if rule.enabled
        )

    def classify(self, description: str, merchant: str = "") -> CategoryMatch:
        return self.match(description, merchant, {})[0]

    def match(self, description, merchant, clock):
        def tick(name, start):
            now = perf_counter_ns()
            clock[name] = clock.get(name, 0) + (now - start) / 1e6
            return now

        start = perf_counter_ns()
        text, shop = normalize(description), normalize(merchant)
        start = tick("normalization", start)
        contextual = tuple(
            (rule, pattern, context, exclusions)
            for rule, pattern, context, exclusions in self.rules
            if (not context and rule.match != "merchant")
            or (
                self.mode in ("merchant", "fuzzy")
                and (not context or contains(shop, context))
                and (rule.match != "merchant" or contains(shop, pattern))
            )
        )
        start = tick("merchant_context", start)
        candidates = []
        for rule, pattern, context, exclusions in contextual:
            if any(contains(text, exclusion) for exclusion in exclusions):
                continue
            custom = rule.id.startswith("user.")
            source = "custom_item" if custom else "item_rule"
            matched_context = rule.merchant
            if rule.match == "merchant":
                source, tier = "merchant", 2 if custom else 1
                matched_context = rule.pattern
            elif text == pattern if rule.match == "exact" else contains(text, pattern):
                tier = (
                    5
                    if custom
                    else 4
                    if rule.priority >= 50 or rule.match == "exact"
                    else 3
                )
            elif (
                self.mode == "fuzzy"
                and self.max_edits
                and not custom
                and rule.match == "keyword"
                and 6 <= len(pattern) <= 24
                and any(
                    6 <= len(token) <= 24
                    and abs(len(pattern) - len(token)) <= 1
                    and edit_distance(pattern, token) == 1
                    for token in text.split()
                )
            ):
                source, tier = "approximate", 0
            else:
                continue
            if self.mode == "basic":
                strength = (0, 0, 0)
            else:
                strength = (tier, rule.priority, len(pattern.split()))
            candidates.append(
                Candidate(
                    rule.category,
                    rule.id,
                    rule.pattern,
                    source,
                    strength,
                    matched_context,
                )
            )
        start = tick("rule_matching", start)
        candidates.sort(
            key=lambda c: (tuple(-value for value in c.strength), c.rule_id)
        )
        if not candidates:
            result = CategoryMatch(
                description,
                "other",
                "no_match",
                "No rule matched the available item or merchant evidence.",
            )
        else:
            first = candidates[0]
            alternatives = tuple(
                {
                    c.category: c
                    for c in reversed(candidates)
                    if c.category != first.category
                }.values()
            )
            if any(c.strength == first.strength for c in alternatives):
                result = CategoryMatch(
                    description,
                    "other",
                    "ambiguous",
                    "Equally ranked rules support different categories. Choose a category after review.",
                    first,
                    alternatives,
                )
            else:
                status = {
                    "merchant": "merchant_fallback",
                    "approximate": "approximate",
                    "custom_item": "custom_rule",
                }.get(
                    first.source,
                    "strong_match" if first.strength[0] == 4 else "general_match",
                )
                if first.source == "merchant":
                    explanation = (
                        f"Merchant fallback matched '{first.pattern}' in '{merchant}'."
                    )
                elif first.source == "approximate":
                    explanation = f"A word is one edit away from '{first.pattern}'. Verify the approximate match."
                else:
                    explanation = f"Item rule matched '{first.pattern}'."
                    if first.merchant_context:
                        explanation += f" Required merchant context '{first.merchant_context}' also matched."
                result = CategoryMatch(
                    description,
                    first.category,
                    status,
                    explanation,
                    first,
                    alternatives,
                )
        tick("resolution", start)
        return result, clock


def categorize_receipt(
    data: ReceiptData, classifier: Classifier, overrides: dict[int, str] | None = None
) -> CategorizationResult:
    start = perf_counter_ns()
    overrides = overrides or {}
    if any(
        type(index) is not int
        or not 0 <= index < len(data.items)
        or category not in classifier.labels
        for index, category in overrides.items()
    ):
        raise ValueError("Invalid item or category override.")
    shop = str(data.fields["merchant"].value or "")
    results, timings = [], {}
    for index, item in enumerate(data.items):
        match, _ = classifier.match(str(item.description.value or ""), shop, timings)
        if index in overrides:
            match = CategoryMatch(
                match.description,
                overrides[index],
                "manual_override",
                f"Manually selected {classifier.labels[overrides[index]]}. Automatic result was {classifier.labels[match.category]}.",
                match.matched,
                match.alternatives,
                True,
                match.category,
            )
        results.append(match)
    return summarize_categories(data, tuple(results), timings=timings, started=start)


def summarize_categories(
    data: ReceiptData,
    results: tuple[CategoryMatch, ...],
    *,
    timings: dict[str, float] | None = None,
    started: int | None = None,
) -> CategorizationResult:
    """Aggregate current amounts with either fresh or previously saved assignments."""
    summary_start = perf_counter_ns()
    timings = dict(timings or {})
    start = summary_start if started is None else started
    grouped = {}
    conflicting_items = {
        c.name.split(":")[0] for c in data.checks if c.status == "inconsistent"
    }
    for index, (item, match) in enumerate(zip(data.items, results, strict=True), 1):
        current = grouped.setdefault(match.category, [0, 0, 0, 0, 0, Decimal(0)])
        current[0] += 1
        amount = item.line_total.value
        if not isinstance(amount, Decimal) or not amount.is_finite():
            current[3] += 1
        elif item.line_total.status == "inferred":
            current[2] += 1
        elif f"Item {index}" in conflicting_items:
            current[4] += 1
        else:
            current[1] += 1
            current[5] += amount
    totals = tuple(
        CategoryTotal(category, *grouped[category])
        for category in labels()
        if category in grouped
    )
    incomplete = any(
        total.inferred_count or total.missing_count or total.conflicting_count
        for total in totals
    )
    known_sum = sum((total.known_total for total in totals), Decimal(0))
    grand_total = data.fields["grand_total"].value
    unallocated = (
        grand_total - known_sum
        if isinstance(grand_total, Decimal) and grand_total.is_finite()
        else None
    )
    dominant = None
    ranked = sorted(totals, key=lambda total: total.known_total, reverse=True)
    if (
        not incomplete
        and ranked
        and ranked[0].category != "other"
        and ranked[0].known_total > 0
        and (len(ranked) == 1 or ranked[0].known_total > ranked[1].known_total)
    ):
        dominant = ranked[0].category
    warnings = []
    if incomplete:
        warnings.append(
            "Category amounts exclude missing, invalid, inferred or conflicting line totals."
        )
    if unallocated is not None and unallocated:
        warnings.append(
            "The difference from the receipt grand total remains unallocated."
        )
    if any(
        match.status in ("ambiguous", "approximate", "merchant_fallback")
        for match in results
    ):
        warnings.append(
            "Review ambiguous, approximate and merchant-context assignments."
        )
    if not results:
        warnings.append("No item rows are available for classification.")
    end = perf_counter_ns()
    timings.update(aggregation=(end - summary_start) / 1e6, total=(end - start) / 1e6)
    return CategorizationResult(
        tuple(results),
        totals,
        dominant,
        len(totals) > 1,
        sum(match.category == "other" for match in results),
        unallocated,
        tuple(warnings),
        timings,
    )


def categorized_json(data: ReceiptData, result: CategorizationResult) -> str:
    payload = json.loads(data.to_json())
    for item, match in zip(payload["items"], result.items, strict=True):
        item["categorization"] = asdict(match)
    summary = asdict(result)
    summary.pop("items")
    payload["category_summary"] = summary
    return json.dumps(
        payload,
        ensure_ascii=False,
        indent=2,
        default=lambda value: (
            format(value, "f") if isinstance(value, Decimal) else value
        ),
        allow_nan=False,
    )
