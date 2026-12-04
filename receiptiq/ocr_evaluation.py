"""Reference-based OCR metrics for development evaluation, never app selection."""

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TextNormalization:
    unicode_nfc: bool = True
    collapse_whitespace: bool = True
    casefold: bool = False


def normalize_text(text: str, config: TextNormalization = TextNormalization()) -> str:
    """Keep digits, prices, currency and punctuation; only explicit rules change text."""
    if config.unicode_nfc:
        text = unicodedata.normalize("NFC", text)
    if config.collapse_whitespace:
        text = " ".join(text.split())
    return text.casefold() if config.casefold else text


def edit_distance(reference: Sequence, hypothesis: Sequence) -> int:
    """Levenshtein insert/delete/substitute distance with two dynamic-programming rows."""
    if len(reference) < len(hypothesis):
        reference, hypothesis = hypothesis, reference
    previous = list(range(len(hypothesis) + 1))
    for i, expected in enumerate(reference, start=1):
        current = [i]
        for j, observed in enumerate(hypothesis, start=1):
            current.append(
                min(
                    previous[j] + 1,
                    current[-1] + 1,
                    previous[j - 1] + (expected != observed),
                )
            )
        previous = current
    return previous[-1]


@dataclass(frozen=True, slots=True)
class ErrorRates:
    character_edits: int
    reference_characters: int
    word_edits: int
    reference_words: int
    cer: float | None
    wer: float | None


def error_rates(
    reference: str,
    hypothesis: str,
    normalization: TextNormalization | None = TextNormalization(),
) -> ErrorRates:
    """Empty/empty is zero; nonempty output with empty reference has undefined rate.

    None disables normalization for raw CER. WER always splits on whitespace.
    Rates are fractions and may exceed one because insertions count as errors.
    """
    if normalization is not None:
        reference, hypothesis = (
            normalize_text(reference, normalization),
            normalize_text(hypothesis, normalization),
        )
    ref_words, hyp_words = reference.split(), hypothesis.split()
    chars, words = (
        edit_distance(reference, hypothesis),
        edit_distance(ref_words, hyp_words),
    )
    cer = chars / len(reference) if reference else (0.0 if not hypothesis else None)
    wer = words / len(ref_words) if ref_words else (0.0 if not hyp_words else None)
    return ErrorRates(chars, len(reference), words, len(ref_words), cer, wer)
