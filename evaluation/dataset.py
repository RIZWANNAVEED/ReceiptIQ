"""Versioned manifest, reference schema and safe local corpus I/O."""

import io
import json
import re
import warnings
from dataclasses import asdict, dataclass
from decimal import Decimal
from hashlib import sha256
from math import isfinite
from pathlib import Path, PurePosixPath

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from receiptiq.acquisition import DEFAULT_LIMITS
from receiptiq.ocr_evaluation import normalize_text

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "datasets"
VERSION = "phase12-v1"
SCHEMA = 1
FROZEN = ROOT / "evaluation" / "manifests" / f"{VERSION}.json"
STATISTICS = FROZEN.with_suffix(".stats.json")
SEED = 120426
SPLITS = frozenset({"development", "held-out", "robustness"})
SOURCES = {
    "receiptiq-development": "phases-2-11",
    "receiptiq-synthetic": VERSION,
    "cord-v2": "7f0115a4b758a71d6473b8d085751692da2fef98",
}
FIELDS = (
    "merchant",
    "transaction_date",
    "transaction_time",
    "receipt_number",
    "currency",
    "subtotal",
    "tax",
    "discount",
    "service_charge",
    "grand_total",
    "payment_method",
)
ITEM_FIELDS = ("description", "quantity", "unit_price", "line_total", "category")
MONEY_FIELDS = frozenset(
    (
        "subtotal",
        "tax",
        "discount",
        "service_charge",
        "grand_total",
        "unit_price",
        "line_total",
    )
)
STATUSES = frozenset(
    (
        "annotated",
        "absent",
        "unannotated",
        "illegible",
        "unsupported",
        "unknown",
        "ambiguous",
    )
)
TASK_FIELDS = {
    "merchant": "merchant",
    "date": "transaction_date",
    "total": "grand_total",
    "receipt_number": "receipt_number",
    "currency": "currency",
}
IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9._-]{0,89}")
SHA256 = re.compile(r"[0-9a-f]{64}")
DECIMAL = re.compile(r"[+-]?[0-9]+(?:\.[0-9]+)?")
WINDOWS_RESERVED = {
    "con",
    "prn",
    "aux",
    "nul",
    *(f"{prefix}{i}" for prefix in ("com", "lpt") for i in range(1, 10)),
}


class DatasetError(ValueError):
    """A corrupt, unsafe or inconsistent corpus record."""


@dataclass(frozen=True, slots=True)
class ImageRef:
    root: str
    path: str
    sha256: str
    width: int
    height: int
    format: str
    dhash: str
    parquet_row: int | None = None


@dataclass(frozen=True, slots=True)
class Sample:
    sample_id: str
    source_dataset: str
    source_version: str
    original_id: str
    split: str
    group_id: str
    source_split: str | None
    source_type: str
    image: ImageRef
    annotation_path: str
    annotation_sha256: str
    annotation_types: tuple[str, ...]
    tasks: tuple[str, ...]
    language: str | None
    currency: str | None
    scenario: str
    privacy: str
    limitations: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ImageInfo:
    width: int
    height: int
    format: str
    dhash: str


def resolve_path(root: Path, relative: str) -> Path:
    """Resolve portable relative paths, including on Windows, inside one allowed root."""
    if not isinstance(relative, str) or not relative or "\\" in relative:
        raise DatasetError("Expected a portable relative path.")
    path = PurePosixPath(relative)
    if path.is_absolute() or any(
        part in ("", ".", "..")
        or ":" in part
        or part[-1:] in (" ", ".")
        or part.split(".")[0].casefold() in WINDOWS_RESERVED
        or re.search(r'[\x00-\x1f<>|?*"]', part)
        for part in relative.split("/")
    ):
        raise DatasetError("Unsafe relative path.")
    base = root.resolve()
    result = (base / Path(*path.parts)).resolve()
    if not result.is_relative_to(base):
        raise DatasetError("Path escapes its dataset root.")
    return result


def image_info(data: bytes) -> ImageInfo:
    """Read upright dimensions and a lightweight, non-reversible near-match signature."""
    if not data or len(data) > DEFAULT_LIMITS.max_file_bytes:
        raise DatasetError("Image is empty or exceeds the acquisition byte limit.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as opened:
                width, height = opened.size
                image_format = opened.format
                if (
                    image_format not in ("JPEG", "PNG")
                    or width * height > DEFAULT_LIMITS.max_pixels
                    or min(width, height) < 100
                ):
                    raise DatasetError(
                        "Image dimensions or format exceed the acquisition scope."
                    )
                image = ImageOps.exif_transpose(opened)
                image.load()
                small = np.asarray(
                    image.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
                )
                bits = np.packbits(small[:, 1:] > small[:, :-1]).tobytes().hex()
                return ImageInfo(*image.size, image_format, bits)
    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as error:
        raise DatasetError("Image cannot be decoded safely.") from error


def quad(points, width: int, height: int, *, inclusive_edges=False) -> bool:
    """Four finite, distinct, in-frame convex polygon vertices in perimeter order."""
    if not isinstance(points, (list, tuple)) or len(points) != 4:
        return False
    x_max = width if inclusive_edges else width - 1
    y_max = height if inclusive_edges else height - 1
    for point in points:
        if (
            not isinstance(point, (list, tuple))
            or len(point) != 2
            or any(
                type(value) not in (float, int)
                or (type(value) is float and not isfinite(value))
                for value in point
            )
            or not (0 <= point[0] <= x_max and 0 <= point[1] <= y_max)
        ):
            return False
    if len({tuple(point) for point in points}) != 4:
        return False
    turns = []
    for index, (ax, ay) in enumerate(points):
        bx, by = points[(index + 1) % 4]
        cx, cy = points[(index + 2) % 4]
        turns.append((bx - ax) * (cy - by) - (by - ay) * (cx - bx))
    return min(turns) > 0 or max(turns) < 0


def json_bytes(value) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        + "\n"
    ).encode("utf-8")


def read_json(path: Path):
    try:
        return json.loads(path.read_bytes())
    except (OSError, ValueError) as error:
        raise DatasetError(f"Unreadable JSON file {path.name}.") from error


def write_immutable(root: Path, relative: str, content: bytes):
    """Create versioned evidence or accept an exact rebuild without modifying it."""
    path = resolve_path(root, relative)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as output:
            output.write(content)
    except FileExistsError:
        if path.read_bytes() != content:
            raise DatasetError(
                f"Existing file differs from the reproducible output: {relative}. Create a new version or use a fresh output directory."
            )


def label(value=None, status: str | None = None, *, raw=None, origin=None) -> dict:
    return {
        "value": value,
        "status": status or ("annotated" if value is not None else "unsupported"),
        "raw": raw,
        "origin": origin,
    }


def fields(values: dict, *, absent=False, origin: str | None = None) -> dict:
    return {
        key: label(
            values.get(key),
            "absent" if absent and values.get(key) is None else None,
            origin=origin if key in values else None,
        )
        for key in FIELDS
    }


def item_fields(values: dict, *, absent=False, origin: str | None = None) -> dict:
    return {
        key: label(
            values.get(key),
            "absent" if absent and values.get(key) is None else None,
            origin=origin if key in values else None,
        )
        for key in ITEM_FIELDS
    }


def ocr_reference(text=None, *, regions=(), reading_order=None, status=None) -> dict:
    return {
        "reference_text": label(text, status),
        "normalized_text": normalize_text(text) if text is not None else None,
        "regions": list(regions),
        "reading_order": reading_order,
    }


def geometry(corners=None, *, target=None, status=None, source_roi=None) -> dict:
    return {
        "receipt_corners": label(corners, status),
        "target": target or ("document" if corners else "unlabeled"),
        "source_roi": source_roi,
    }


def annotation(
    sample_id,
    *,
    ocr=None,
    receipt=None,
    items=(),
    shape=None,
    notes=(),
    item_status=None,
) -> dict:
    item_rows = list(items)
    return {
        "schema": SCHEMA,
        "sample_id": sample_id,
        "ocr": ocr or ocr_reference(),
        "receipt": receipt or fields({}),
        "items": item_rows,
        "items_status": item_status or ("annotated" if item_rows else "unsupported"),
        "geometry": shape or geometry(),
        "notes": list(notes),
    }


def coverage(reference: dict) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Derive measurable tasks from independent labels only."""
    tasks, annotations = {"latency"}, set()
    if reference["ocr"]["reference_text"]["status"] == "annotated":
        tasks.update(("cer", "wer"))
        annotations.add("ocr_text")
    if any(region["quad"] is not None for region in reference["ocr"]["regions"]):
        annotations.add("ocr_regions")
    for key, name in TASK_FIELDS.items():
        if reference["receipt"][name]["status"] == "annotated":
            tasks.add(key)
            annotations.add("receipt_fields")
    field_tasks = {
        "description": "line_items",
        "quantity": "quantity",
        "unit_price": "unit_price",
        "line_total": "line_total",
        "category": "category",
    }
    for item in reference["items"]:
        for field, task in field_tasks.items():
            if item["fields"][field]["status"] == "annotated":
                tasks.add(task)
                annotations.add("categories" if task == "category" else "line_items")
    if reference["geometry"]["target"] in (
        "document",
        "partial",
        "no_document",
        "ambiguous",
    ):
        tasks.add("boundary")
        annotations.add("boundary_target")
    if reference["geometry"]["receipt_corners"]["status"] == "annotated":
        tasks.update(("corner_error", "polygon_iou"))
        annotations.add("receipt_corners")
    return tuple(sorted(annotations)), tuple(sorted(tasks))


def make_sample(
    *,
    root: Path,
    sample_id: str,
    source: str,
    original_id: str,
    split: str,
    group_id: str,
    image: bytes,
    image_path: str,
    reference: dict,
    source_split=None,
    parquet_row=None,
    image_root="local",
    language=None,
    scenario="unmodified",
    limitations=(),
) -> Sample:
    info = image_info(image)
    encoded = json_bytes(reference)
    annotation_path = f"annotations/{source}/{sample_id}.json"
    write_immutable(root, annotation_path, encoded)
    annotation_types, tasks = coverage(reference)
    return Sample(
        sample_id,
        source,
        SOURCES[source],
        original_id,
        split,
        group_id,
        source_split,
        "real" if source == "cord-v2" else "synthetic",
        ImageRef(
            image_root,
            image_path,
            sha256(image).hexdigest(),
            info.width,
            info.height,
            info.format,
            info.dhash,
            parquet_row,
        ),
        annotation_path,
        sha256(encoded).hexdigest(),
        annotation_types,
        tasks,
        language,
        reference["receipt"]["currency"]["value"],
        scenario,
        "local-source-only" if source == "cord-v2" else "fictional-data",
        tuple(limitations),
    )


def manifest(samples, *, excluded=()) -> dict:
    return {
        "schema": SCHEMA,
        "version": VERSION,
        "seed": SEED,
        "sources": SOURCES,
        "samples": [
            asdict(sample) for sample in sorted(samples, key=lambda row: row.sample_id)
        ],
        "excluded": list(excluded),
    }


def load_manifest(path: Path) -> dict:
    value = read_json(path)
    if (
        not isinstance(value, dict)
        or set(value) != {"schema", "version", "seed", "sources", "samples", "excluded"}
        or value["schema"] != SCHEMA
        or value["version"] != VERSION
        or value["sources"] != SOURCES
        or value["seed"] != SEED
        or not isinstance(value["samples"], list)
        or not isinstance(value["excluded"], list)
    ):
        raise DatasetError("Unsupported dataset version or invalid manifest structure.")
    return value


def sample_from_json(raw: dict) -> Sample:
    try:
        entry = Sample(**{**raw, "image": ImageRef(**raw["image"])})
    except (TypeError, KeyError) as error:
        raise DatasetError("Missing or invalid sample manifest fields.") from error
    for text in (entry.sample_id, entry.group_id, entry.original_id, entry.scenario):
        if not isinstance(text, str) or not IDENTIFIER.fullmatch(text):
            raise DatasetError(
                "Invalid sample, group, original or scenario identifier."
            )
    if (
        not isinstance(entry.source_dataset, str)
        or entry.source_dataset not in SOURCES
        or SOURCES[entry.source_dataset] != entry.source_version
    ):
        raise DatasetError("Invalid or inconsistent sample source.")
    external = entry.source_dataset == "cord-v2"
    if (
        entry.source_type != ("real" if external else "synthetic")
        or entry.privacy != ("local-source-only" if external else "fictional-data")
        or not isinstance(entry.split, str)
        or entry.split not in SPLITS
        or (entry.source_dataset == "receiptiq-development")
        != (entry.split == "development")
        or (external and (entry.source_split != "test" or entry.split != "held-out"))
        or (not external and entry.source_split is not None)
    ):
        raise DatasetError("Invalid source type, privacy or split assignment.")
    if (
        not isinstance(entry.image.sha256, str)
        or not SHA256.fullmatch(entry.image.sha256)
        or not isinstance(entry.annotation_sha256, str)
        or not SHA256.fullmatch(entry.annotation_sha256)
        or not isinstance(entry.image.dhash, str)
        or not re.fullmatch(r"[0-9a-f]{16}", entry.image.dhash)
        or type(entry.image.width) is not int
        or type(entry.image.height) is not int
        or min(entry.image.width, entry.image.height) < 100
        or entry.image.width * entry.image.height > DEFAULT_LIMITS.max_pixels
        or entry.image.format not in ("JPEG", "PNG")
    ):
        raise DatasetError("Invalid image or annotation metadata.")
    if (
        entry.image.root != ("repo" if entry.split == "development" else "local")
        or (
            external
            and (
                type(entry.image.parquet_row) is not int or entry.image.parquet_row < 0
            )
        )
        or (not external and entry.image.parquet_row is not None)
        or not isinstance(entry.image.path, str)
        or entry.annotation_path
        != f"annotations/{entry.source_dataset}/{entry.sample_id}.json"
    ):
        raise DatasetError("Invalid media or annotation locator.")
    for values in (entry.annotation_types, entry.tasks, entry.limitations):
        if not isinstance(values, (tuple, list)) or not all(
            isinstance(item, str) for item in values
        ):
            raise DatasetError("Invalid annotation or eligibility metadata.")
    if entry.language is not None and (
        not isinstance(entry.language, str)
        or not re.fullmatch(r"[a-z]{2,3}", entry.language)
    ):
        raise DatasetError("Invalid language code.")
    if entry.currency is not None and (
        not isinstance(entry.currency, str)
        or not re.fullmatch(r"[A-Z]{3}", entry.currency)
    ):
        raise DatasetError("Invalid currency code.")
    return entry


def decimal_valid(value):
    return (
        isinstance(value, str)
        and len(value) <= 60
        and DECIMAL.fullmatch(value) is not None
        and Decimal(value).is_finite()
    )
