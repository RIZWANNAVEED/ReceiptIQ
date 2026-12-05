"""Check corpus integrity, annotation eligibility and leakage without running algorithms."""

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, time
from hashlib import sha256
from itertools import combinations
from pathlib import Path

from evaluation.cord import RELATIVE, ROWS, SOURCE, iter_parquet, verify_archive
from evaluation.dataset import (
    FIELDS,
    ITEM_FIELDS,
    MONEY_FIELDS,
    ROOT,
    SCHEMA,
    STATUSES,
    DatasetError,
    Sample,
    coverage,
    decimal_valid,
    image_info,
    quad,
    resolve_path,
    sample_from_json,
)
from receiptiq.acquisition import DEFAULT_LIMITS
from receiptiq.category_rules import labels
from receiptiq.ocr_evaluation import normalize_text

MAX_ANNOTATION_BYTES = 4 * 1024 * 1024
CATEGORY_IDS = frozenset(labels())


@dataclass(slots=True)
class Findings:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    near_pairs: list[dict] = field(default_factory=list)
    statistics: dict = field(default_factory=dict)


def _valid_label(name, row):
    if not isinstance(row, dict) or set(row) != {"status", "value", "raw", "origin"}:
        return False
    status, value = row["status"], row["value"]
    if not isinstance(status, str) or status not in STATUSES:
        return False
    if row["origin"] is not None and not isinstance(row["origin"], str):
        return False
    if status != "annotated":
        return value is None
    if not isinstance(value, str) or not value.strip():
        return False
    if name in MONEY_FIELDS or name == "quantity":
        return decimal_valid(value)
    if name == "category":
        return value in CATEGORY_IDS
    if name == "currency":
        return (
            len(value) == 3 and value.isascii() and value.isalpha() and value.isupper()
        )
    if name in ("transaction_date", "transaction_time"):
        try:
            parsed = (
                date.fromisoformat(value)
                if name == "transaction_date"
                else time.fromisoformat(value)
            )
            return value == parsed.isoformat()
        except ValueError:
            return False
    return True


def _section_fields(section, keys):
    return (
        isinstance(section, dict)
        and set(section) == set(keys)
        and all(_valid_label(name, value) for name, value in section.items())
    )


def validate_reference(reference, sample: Sample) -> tuple[str, ...]:
    if not isinstance(reference, dict) or set(reference) != {
        "schema",
        "sample_id",
        "ocr",
        "receipt",
        "items",
        "items_status",
        "geometry",
        "notes",
    }:
        return ("Annotation structure is invalid.",)
    if reference["schema"] != SCHEMA or reference["sample_id"] != sample.sample_id:
        return ("Annotation identity does not match the sample.",)
    width, height = sample.image.width, sample.image.height
    errors = []
    section = reference["ocr"]
    if (
        not isinstance(section, dict)
        or set(section)
        != {"reference_text", "normalized_text", "reading_order", "regions"}
        or not _valid_label("reference_text", section["reference_text"])
        or not isinstance(section["regions"], list)
        or (
            section["reading_order"] is not None
            and not isinstance(section["reading_order"], str)
        )
    ):
        errors.append("OCR reference or region schema is invalid.")
    else:
        raw_text = section["reference_text"]["value"]
        if section["normalized_text"] != (
            normalize_text(raw_text) if raw_text is not None else None
        ):
            errors.append("OCR normalization differs from the shared policy.")
        if raw_text is not None and not section["reading_order"]:
            errors.append("OCR reference is missing its reading order.")
        ids = set()
        for region in section["regions"]:
            if (
                not isinstance(region, dict)
                or set(region) != {"id", "text", "quad", "source"}
                or not isinstance(region["id"], str)
                or not region["id"]
                or region["id"] in ids
                or not isinstance(region["text"], str)
                or not region["text"].strip()
                or not isinstance(region["source"], dict)
            ):
                errors.append("Invalid or duplicate OCR region.")
                break
            ids.add(region["id"])
            if region["quad"] is not None and not quad(
                region["quad"], width, height, inclusive_edges=True
            ):
                errors.append("Text polygon lies outside the image or is degenerate.")
                break
    if not _section_fields(reference["receipt"], FIELDS):
        errors.append("Invalid receipt field, status or normalized value.")
    elif reference["receipt"]["currency"]["value"] != sample.currency:
        errors.append("Manifest and annotation currency differ.")
    items = reference["items"]
    status = reference["items_status"]
    if (
        not isinstance(status, str)
        or status not in STATUSES
        or not isinstance(items, list)
        or (status == "annotated") != bool(items)
    ):
        errors.append("Invalid item collection or explicit item status.")
    else:
        ids = set()
        for item in items:
            if (
                not isinstance(item, dict)
                or set(item) != {"id", "parent", "fields"}
                or not isinstance(item["id"], str)
                or not item["id"]
                or item["id"] in ids
                or (
                    item["parent"] is not None
                    and (
                        not isinstance(item["parent"], str) or item["parent"] not in ids
                    )
                )
                or not _section_fields(item["fields"], ITEM_FIELDS)
            ):
                errors.append("Invalid item value, category, identifier or parent.")
                break
            ids.add(item["id"])
    shaped = reference["geometry"]
    if (
        not isinstance(shaped, dict)
        or set(shaped) != {"receipt_corners", "target", "source_roi"}
        or shaped["target"]
        not in ("document", "partial", "no_document", "ambiguous", "unlabeled")
    ):
        errors.append("Invalid geometry annotation.")
    else:
        corners = shaped["receipt_corners"]
        if (
            not isinstance(corners, dict)
            or set(corners) != {"status", "value", "raw", "origin"}
            or not isinstance(corners["status"], str)
            or corners["status"] not in STATUSES
        ):
            errors.append("Invalid boundary status.")
        elif corners["status"] == "annotated":
            if shaped["target"] != "document" or not quad(
                corners["value"], width, height
            ):
                errors.append("Invalid receipt corners or geometry target.")
        elif corners["value"] is not None or shaped["target"] == "document":
            errors.append("Receipt corners disagree with their status.")
        if shaped["source_roi"] is not None and not quad(
            shaped["source_roi"], width, height, inclusive_edges=True
        ):
            errors.append("Invalid publisher region of interest.")
    notes = reference["notes"]
    if not isinstance(notes, list) or any(not isinstance(note, str) for note in notes):
        errors.append("Annotation limitations must be text.")
    if not errors:
        types, tasks = coverage(reference)
        if types != tuple(sample.annotation_types) or tasks != tuple(sample.tasks):
            errors.append("Declared eligibility differs from the independent labels.")
    return tuple(errors)


def _entry_bytes(sample: Sample, root: Path, repo: Path):
    path = resolve_path(
        repo if sample.image.root == "repo" else root, sample.image.path
    )
    if path.stat().st_size > DEFAULT_LIMITS.max_file_bytes:
        raise DatasetError("Image exceeds the application byte limit.")
    return path.read_bytes()


def iter_media(samples, root: Path, repo: Path = ROOT):
    """Yield each original image without materializing the complete CORD shard."""
    archives = defaultdict(dict)
    for sample in samples:
        if sample.image.parquet_row is None:
            if sample.image.root == "repo" and not sample.image.path.startswith(
                "samples/"
            ):
                raise DatasetError(
                    "Repository images must be approved sample fixture paths."
                )
            if sample.image.root == "local" and not sample.image.path.startswith(
                f"generated/{sample.split}/"
            ):
                raise DatasetError(
                    "Local image locator must match its synthetic split."
                )
            yield sample, _entry_bytes(sample, root, repo)
            continue
        locator = (sample.image.root, sample.image.path)
        if (
            locator != ("local", RELATIVE)
            or sample.image.parquet_row in archives[locator]
        ):
            raise DatasetError("Duplicate or invalid CORD archive row.")
        archives[locator][sample.image.parquet_row] = sample
    for (_, relative), selected in archives.items():
        path = resolve_path(root, relative)
        verify_archive(path)
        for index, content, _ in iter_parquet(path):
            if index in selected:
                yield selected.pop(index), content
        if selected:
            raise DatasetError(
                "The manifest references an unavailable CORD archive row."
            )


def _fresh_group():
    return {
        "images": 0,
        "receipts_or_scenes": set(),
        "tasks": Counter(),
        "formats": Counter(),
        "languages": Counter(),
        "currencies": Counter(),
        "receipt_fields": Counter(),
        "receipt_status": Counter(),
        "item_fields": Counter(),
        "item_status": Counter(),
        "item_rows": 0,
        "text_regions": 0,
        "missing_text_quads": 0,
        "items_collection_status": Counter(),
        "ocr_status": Counter(),
        "corner_status": Counter(),
        "geometry_targets": Counter(),
        "category_labels": Counter(),
        "dimensions": [],
        "source_types": Counter(),
    }


def _collect(stats, sample, reference):
    stats["images"] += 1
    stats["receipts_or_scenes"].add(sample.group_id)
    stats["tasks"].update(sample.tasks)
    stats["formats"][sample.image.format] += 1
    stats["source_types"][sample.source_type] += 1
    stats["languages"][sample.language or "unknown"] += 1
    stats["currencies"][sample.currency or "unknown"] += 1
    stats["dimensions"].append((sample.image.width, sample.image.height))
    stats["ocr_status"][reference["ocr"]["reference_text"]["status"]] += 1
    stats["corner_status"][reference["geometry"]["receipt_corners"]["status"]] += 1
    stats["geometry_targets"][reference["geometry"]["target"]] += 1
    stats["items_collection_status"][reference["items_status"]] += 1
    stats["text_regions"] += len(reference["ocr"]["regions"])
    stats["missing_text_quads"] += sum(
        region["quad"] is None for region in reference["ocr"]["regions"]
    )
    for name, value in reference["receipt"].items():
        stats["receipt_status"][value["status"]] += 1
        if value["status"] == "annotated":
            stats["receipt_fields"][name] += 1
    for item in reference["items"]:
        stats["item_rows"] += 1
        for name, value in item["fields"].items():
            stats["item_status"][value["status"]] += 1
            if value["status"] == "annotated":
                stats["item_fields"][name] += 1
                if name == "category":
                    stats["category_labels"][value["value"]] += 1


def _summary(stats):
    dimensions = stats.pop("dimensions")
    groups = stats.pop("receipts_or_scenes")
    stats["independent_groups"] = len(groups)
    if dimensions:
        widths, heights = zip(*dimensions, strict=True)
        stats["resolution"] = {
            "width_range": [min(widths), max(widths)],
            "height_range": [min(heights), max(heights)],
            "pixels": dict(
                Counter(
                    "<0.5 MP"
                    if w * h < 500_000
                    else "0.5 to <2 MP"
                    if w * h < 2_000_000
                    else "2 MP or more"
                    for w, h in dimensions
                )
            ),
        }
    return stats


def _near(samples, fictional_identities):
    for a, b in combinations(samples, 2):
        ratio_a, ratio_b = (
            a.image.width / a.image.height,
            b.image.width / b.image.height,
        )
        if max(ratio_a, ratio_b) > min(ratio_a, ratio_b) * 1.10:
            continue
        distance = (int(a.image.dhash, 16) ^ int(b.image.dhash, 16)).bit_count()
        if distance <= 4:
            same_family = a.group_id == b.group_id
            identity_a = fictional_identities.get(a.group_id)
            identity_b = fictional_identities.get(b.group_id)
            resolution = (
                "known-variant-family"
                if same_family
                else "distinct-fictional-content"
                if (
                    a.source_type == b.source_type == "synthetic"
                    and identity_a is not None
                    and identity_b is not None
                    and identity_a != identity_b
                )
                else "unresolved"
            )
            yield {
                "a": a.sample_id,
                "b": b.sample_id,
                "distance": distance,
                "cross_split": a.split != b.split,
                "same_family": same_family,
                "resolution": resolution,
            }


def _content_identity(reference):
    """Compare authored content without the generated receipt number or image treatment."""
    fields = reference["receipt"]
    merchant = fields["merchant"]["value"]
    transaction_date = fields["transaction_date"]["value"]
    items = [
        tuple(
            item["fields"][key]["value"]
            for key in ("description", "quantity", "unit_price", "line_total")
        )
        for item in reference["items"]
    ]
    if merchant and transaction_date and items and all(row[0] for row in items):
        return sha256(
            json.dumps([merchant, transaction_date, items], ensure_ascii=False).encode(
                "utf-8"
            )
        ).hexdigest()
    return None


def _index_entries(raw, findings):
    samples, valid, seen_hash, group_splits, original_keys, splits = (
        [],
        set(),
        {},
        {},
        set(),
        set(),
    )
    duplicate_images = 0
    for raw_row in raw["samples"]:
        try:
            sample = sample_from_json(raw_row)
        except DatasetError as error:
            findings.errors.append(str(error))
            continue
        if sample.sample_id in valid:
            findings.errors.append(f"{sample.sample_id}: duplicate sample ID.")
            continue
        valid.add(sample.sample_id)
        source_key = (sample.source_dataset, sample.original_id)
        if source_key in original_keys:
            findings.errors.append(
                f"{sample.sample_id}: duplicate original source identity."
            )
        original_keys.add(source_key)
        if (
            sample.group_id in group_splits
            and group_splits[sample.group_id] != sample.split
        ):
            findings.errors.append(
                f"{sample.sample_id}: one receipt family crosses partitions."
            )
        group_splits[sample.group_id] = sample.split
        splits.add(sample.split)
        if sample.image.sha256 in seen_hash:
            findings.errors.append(
                f"{sample.sample_id}: duplicate of {seen_hash[sample.image.sha256]}."
            )
            duplicate_images += 1
        seen_hash[sample.image.sha256] = sample.sample_id
        samples.append(sample)
    if splits != {"development", "held-out", "robustness"}:
        findings.errors.append("The manifest must contain all three partitions.")
    external_rows = {
        sample.image.parquet_row
        for sample in samples
        if sample.source_dataset == SOURCE
    }
    if SOURCE in {sample.source_dataset for sample in samples} and any(
        row >= ROWS for row in external_rows
    ):
        findings.errors.append("A CORD row is outside the official test split.")
    return samples, duplicate_images


def validate(raw: dict, root: Path, repo: Path = ROOT) -> Findings:
    findings = Findings()
    samples, duplicate_images = _index_entries(raw, findings)
    stats, text_splits = defaultdict(_fresh_group), {}
    fictional_identities = {}
    identity_splits = {}
    for sample in samples:
        try:
            path = resolve_path(root, sample.annotation_path)
            if path.stat().st_size > MAX_ANNOTATION_BYTES:
                raise DatasetError("Annotation exceeds the local size limit.")
            encoded = path.read_bytes()
            if sha256(encoded).hexdigest() != sample.annotation_sha256:
                raise DatasetError("Annotation SHA-256 mismatch.")
            reference = json.loads(encoded)
            reasons = validate_reference(reference, sample)
            if reasons:
                findings.errors.extend(
                    f"{sample.sample_id}: {reason}" for reason in reasons
                )
                continue
            if text := reference["ocr"]["normalized_text"]:
                fingerprint = sha256(text.encode("utf-8")).hexdigest()
                if (
                    fingerprint in text_splits
                    and text_splits[fingerprint] != sample.split
                ):
                    findings.errors.append(
                        f"{sample.sample_id}: exact reference text crosses partitions."
                    )
                text_splits[fingerprint] = sample.split
            if sample.source_type == "synthetic" and (
                identity := _content_identity(reference)
            ):
                family_id = sample.group_id
                if (
                    family_id in fictional_identities
                    and fictional_identities[family_id] != identity
                ):
                    findings.errors.append(
                        f"{sample.sample_id}: inconsistent authored content within a receipt family."
                    )
                fictional_identities[family_id] = identity
                if (
                    identity in identity_splits
                    and identity_splits[identity] != sample.split
                ):
                    findings.errors.append(
                        f"{sample.sample_id}: independently authored receipt content crosses partitions."
                    )
                identity_splits[identity] = sample.split
            group = f"{sample.source_dataset}/{sample.split}"
            _collect(stats[group], sample, reference)
            _collect(stats["all"], sample, reference)
        except (DatasetError, ValueError, OSError) as error:
            if isinstance(error, DatasetError):
                findings.errors.append(f"{sample.sample_id}: {error}")
            else:
                findings.errors.append(
                    f"{sample.sample_id}: missing or malformed annotation."
                )
    decoded = 0
    try:
        for sample, data in iter_media(samples, root, repo):
            try:
                info = image_info(data)
                expected = sample.image
                if sha256(data).hexdigest() != expected.sha256:
                    raise DatasetError("Image SHA-256 mismatch.")
                if (info.width, info.height, info.format, info.dhash) != (
                    expected.width,
                    expected.height,
                    expected.format,
                    expected.dhash,
                ):
                    raise DatasetError(
                        "Image dimensions, format or near-match fingerprint differ."
                    )
                decoded += 1
            except DatasetError as error:
                findings.errors.append(f"{sample.sample_id}: {error}")
    except (DatasetError, ValueError, OSError) as error:
        findings.errors.append(f"Media scan stopped: {error}.")
    findings.near_pairs = list(_near(samples, fictional_identities))
    cross_split = sum(pair["cross_split"] for pair in findings.near_pairs)
    unresolved_cross_split = sum(
        pair["cross_split"] and pair["resolution"] == "unresolved"
        for pair in findings.near_pairs
    )
    if unresolved_cross_split:
        findings.errors.append(
            f"{unresolved_cross_split} cross-partition perceptual candidates require review."
        )
    unresolved_in_split = sum(
        not pair["cross_split"] and pair["resolution"] == "unresolved"
        for pair in findings.near_pairs
    )
    if unresolved_in_split:
        findings.warnings.append(
            f"{unresolved_in_split} same-partition perceptual candidates have incomplete identity evidence."
        )
    findings.statistics = {
        "groups": {key: _summary(value) for key, value in sorted(stats.items())},
        "decoded_images": decoded,
        "exact_duplicate_images": duplicate_images,
        "excluded": raw["excluded"],
        "perceptual_candidate_pairs": findings.near_pairs,
        "cross_split_perceptual_candidates": cross_split,
        "unresolved_cross_split_candidates": unresolved_cross_split,
        "unresolved_within_split_candidates": unresolved_in_split,
        "out_of_family_perceptual_candidates": sum(
            not entry["same_family"] for entry in findings.near_pairs
        ),
    }
    return findings
