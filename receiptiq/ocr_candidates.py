"""Bounded, lazy OCR candidates and transparent heuristic comparison."""

from collections.abc import Iterator
from dataclasses import dataclass
from math import log1p
from time import perf_counter, perf_counter_ns

from receiptiq.preprocessing import PRESETS, Pixels, PreprocessingConfig, preprocess
from receiptiq.recognition import (
    OCRConfig,
    OCRError,
    OCRResult,
    recognize,
    validate_image,
)

ORIGINAL = "Original RGB"
CORRECTED = "Corrected RGB"
SELECTED = "Selected preprocessing"
GRAYSCALE = "Grayscale"
PRESET_NAMES = ("Standard printed receipt", "Uneven lighting", "Noisy receipt")


@dataclass(frozen=True, slots=True, eq=False)
class OCRCandidate:
    name: str
    image: Pixels


@dataclass(frozen=True, slots=True)
class CandidateScore:
    quality: float
    completeness: float
    coverage: float
    repetition_penalty: float
    score: float


@dataclass(slots=True)
class ComparisonResult:
    results: list[tuple[OCRResult, CandidateScore]]
    selected: OCRCandidate | None
    selected_result: OCRResult | None
    generation_ms: float
    total_ms: float
    warnings: list[str]


def candidate_names(
    *, corrected: bool = False, selected: bool = False
) -> tuple[str, ...]:
    return (
        (ORIGINAL,)
        + ((CORRECTED,) if corrected else ())
        + ((SELECTED,) if selected else ())
        + (GRAYSCALE, *PRESET_NAMES)
    )


def generate_candidates(
    original: Pixels,
    *,
    corrected: Pixels | None = None,
    selected: Pixels | None = None,
    names: tuple[str, ...] | None = None,
) -> Iterator[OCRCandidate]:
    """Generate requested intensity images lazily; Canny edge maps are excluded."""
    validate_image(original)
    base = original if corrected is None else corrected
    validate_image(base)
    available = candidate_names(
        corrected=corrected is not None, selected=selected is not None
    )
    requested = available if names is None else names
    if (
        not requested
        or len(requested) != len(set(requested))
        or any(name not in available for name in requested)
    ):
        raise OCRError("Choose distinct available OCR candidate sources.")
    for name in requested:
        if name == ORIGINAL:
            image = original
        elif name == CORRECTED:
            image = base
        elif name == SELECTED:
            validate_image(selected)
            image = selected
        else:
            config = PreprocessingConfig() if name == GRAYSCALE else PRESETS[name]
            image = preprocess(base, config).output.image
        yield OCRCandidate(name, image)


def score_candidate(result: OCRResult) -> CandidateScore:
    """Saturate count/coverage rewards so one word or excessive text cannot dominate."""
    if not result.success or not result.words:
        return CandidateScore(0, 0, 0, 0, 0)
    quality = (
        0.6 * (result.mean_confidence or 0) + 0.4 * (result.median_confidence or 0)
    ) / 100
    # Confidence-free words do not increase completeness or coverage rewards.
    reliable = [
        w for w in result.words if w.confidence is not None and w.confidence >= 30
    ]
    completeness = min(log1p(len(reliable)) / log1p(30), 1.0)
    area = result.image_size[0] * result.image_size[1]
    coverage = min(sum(w.width * w.height for w in reliable) / max(area * 0.12, 1), 1.0)
    tokens = [w.text.casefold() for w in result.words]
    repeated = 1 - len(set(tokens)) / len(tokens)
    penalty = 0.15 * max(0.0, (repeated - 0.5) / 0.5)
    score = max(
        0.0, quality * (0.35 + 0.65 * completeness) * (0.85 + 0.15 * coverage) - penalty
    )
    return CandidateScore(quality, completeness, coverage, penalty, score)


def compare_candidates(
    candidates: Iterator[OCRCandidate], config: OCRConfig = OCRConfig()
) -> ComparisonResult:
    """At most max_candidates OCR calls, sharing an overall process-time budget.

    Only the selected candidate's pixels are retained. Generation and Python
    bookkeeping can slightly exceed the wall-clock budget; no OCR starts after it.
    """
    start = perf_counter_ns()
    deadline = perf_counter() + config.overall_timeout
    results, warnings = [], []
    selected = selected_result = None
    best_score = -1.0
    generation_ms = 0.0
    iterator = iter(candidates)
    for _ in range(config.max_candidates):
        if perf_counter() >= deadline:
            warnings.append("Candidate comparison stopped at its overall time budget.")
            break
        generating = perf_counter_ns()
        try:
            candidate = next(iterator)
        except StopIteration:
            break
        finally:
            generation_ms += (perf_counter_ns() - generating) / 1e6
        if perf_counter() >= deadline:
            warnings.append(
                "Candidate generation exhausted the comparison time budget."
            )
            break
        result = recognize(
            candidate.image, config, source=candidate.name, deadline=deadline
        )
        score = score_candidate(result)
        results.append((result, score))
        # Strict greater-than preserves requested order for deterministic ties.
        if result.success and score.score > best_score:
            selected, selected_result, best_score = candidate, result, score.score
    if selected is None:
        warnings.append("No candidate produced usable recognized text.")
    return ComparisonResult(
        results,
        selected,
        selected_result,
        generation_ms,
        (perf_counter_ns() - start) / 1e6,
        warnings,
    )
