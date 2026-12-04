"""NAVER CORD v2 official-test adapter. Source bytes stay in the pinned Parquet."""

import json
import re
from decimal import Decimal
from hashlib import file_digest, sha256
from pathlib import Path
from urllib.request import Request, urlopen

from evaluation.dataset import (
    SOURCES,
    DatasetError,
    annotation,
    fields,
    geometry,
    image_info,
    item_fields,
    label,
    make_sample,
    ocr_reference,
    quad,
    resolve_path,
)

SOURCE = "cord-v2"
FILENAME = "test-00000-of-00001-9c204eb3f4e11791.parquet"
RELATIVE = f"raw/cord-v2/{FILENAME}"
REVISION = SOURCES[SOURCE]
URL = f"https://huggingface.co/datasets/naver-clova-ix/cord-v2/resolve/{REVISION}/data/{FILENAME}"
SIZE = 234_202_795
HASH = "51c65f1788faff392abe2a0b55b023eb23e9be551c509138eaa3a832514224e7"
ROWS = 100
AMOUNT = re.compile(
    r"(?P<sign>[+-]?)(?:(?P<group>[1-9][0-9]{0,2}(?P<sep>[.,])[0-9]{3}(?:(?P=sep)[0-9]{3})*)|(?P<plain>[0-9]+))(?:(?P<point>[.,])(?P<fraction>[0-9]{1,2}))?"
)
QUANTITY = re.compile(r"(?i)(?:x\s*)?([0-9]+(?:[.,][0-9]{1,2})?)(?:\s*(?:x|pcs?))?")
# These mappings use publisher parse labels. Cash/card amount labels do not declare payment method.
RECEIPT_AMOUNTS = {
    "grand_total": ("total", "total_price"),
    "subtotal": ("sub_total", "subtotal_price"),
    "tax": ("sub_total", "tax_price"),
    "discount": ("sub_total", "discount_price"),
    "service_charge": ("sub_total", "service_price"),
}
MENU = {
    "description": "nm",
    "quantity": "cnt",
    "unit_price": "unitprice",
    "line_total": "price",
}


def verify_archive(path: Path):
    try:
        if path.stat().st_size != SIZE:
            raise DatasetError(
                "CORD test archive size differs from the pinned release."
            )
        with path.open("rb") as source:
            actual = file_digest(source, "sha256").hexdigest()
    except OSError as error:
        raise DatasetError(
            "The official CORD test archive is missing. Run prepare_datasets with --download-cord."
        ) from error
    if actual != HASH:
        raise DatasetError("CORD test archive SHA-256 differs from the pinned release.")


def download_cord(root: Path) -> Path:
    """Download the verified public split without credentials or a dataset SDK."""
    target = resolve_path(root, RELATIVE)
    if target.exists():
        verify_archive(target)
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".parquet.part")
    acquired = False
    try:
        with temp.open("xb") as output:
            acquired = True
            with urlopen(
                Request(URL, headers={"User-Agent": "ReceiptIQ-Dataset/1"}), timeout=45
            ) as response:
                total = 0
                while block := response.read(1024 * 1024):
                    total += len(block)
                    if total > SIZE:
                        raise DatasetError("CORD download exceeded the verified size.")
                    output.write(block)
        verify_archive(temp)
        # The dataset path is versioned and the caller may already have a verified copy.
        if target.exists():
            verify_archive(target)
        else:
            temp.rename(target)
        return target
    except OSError as error:
        raise DatasetError(
            "Could not download the pinned CORD file. Check free access and the local dataset path."
        ) from error
    finally:
        if acquired:
            temp.unlink(missing_ok=True)


def iter_parquet(path: Path, *, annotations=False):
    """Stream one source row at a time. The Arrow image struct contains original bytes."""
    from pyarrow.parquet import ParquetFile

    archive = ParquetFile(path)
    columns = ["image", "ground_truth"] if annotations else ["image"]
    for index, batch in enumerate(
        archive.iter_batches(batch_size=1, columns=columns, use_threads=False)
    ):
        record = batch.to_pylist()[0]
        data = record["image"]["bytes"]
        if not isinstance(data, bytes):
            raise DatasetError(f"CORD row {index + 1} lacks original image bytes.")
        yield index, data, record.get("ground_truth")


def _numeric_source(raw, *, quantity=False):
    if isinstance(raw, list):
        return None, "ambiguous"
    if not isinstance(raw, str) or not raw.strip():
        return None, "unannotated"
    value = raw.strip()
    if quantity:
        match = QUANTITY.fullmatch(value)
        if match:
            return format(Decimal(match[1].replace(",", ".")), "f"), "annotated"
    else:
        # Only explicit, known currency marks are stripped. OCR-like letters are preserved as raw evidence.
        value = re.sub(r"^(?:(?:rp\.?|idr|@)\s*)", "", value, flags=re.I).strip()
        match = AMOUNT.fullmatch(value)
        if match and (match["point"] is None or match["point"] != match["sep"]):
            digits = match["plain"] or match["group"].replace(match["sep"], "")
            number = match["sign"] + digits
            if match["fraction"]:
                number += "." + match["fraction"]
            return format(Decimal(number), "f"), "annotated"
    return None, "ambiguous"


def money_label(raw, origin, *, quantity=False):
    value, status = _numeric_source(raw, quantity=quantity)
    return label(value, status, raw=raw, origin=origin)


def _xy(raw, width, height):
    if not isinstance(raw, dict):
        return None
    result = [[raw.get(f"x{i}"), raw.get(f"y{i}")] for i in range(1, 5)]
    return result if quad(result, width, height, inclusive_edges=True) else None


def _source_material(truth, width, height):
    lines, regions = [], []
    for line_index, line in enumerate(truth.get("valid_line", ())):
        indices = []
        for word_index, word in enumerate(line.get("words", ())):
            if not isinstance(word.get("text"), str) or not word["text"].strip():
                continue
            index = len(regions)
            indices.append(index)
            regions.append(
                {
                    "id": f"l{line_index + 1}-w{word_index + 1}",
                    "text": word["text"],
                    "quad": _xy(word.get("quad"), width, height),
                    "source": {
                        "category": line.get("category"),
                        "group_id": line.get("group_id"),
                        "sub_group_id": line.get("sub_group_id"),
                        "row_id": word.get("row_id"),
                        "is_key": word.get("is_key"),
                    },
                }
            )
        lines.append(indices)
    if regions and all(
        type(region["source"]["row_id"]) is int and region["source"]["row_id"] >= 0
        for region in regions
    ):
        by_row = {}
        for region in regions:
            by_row.setdefault(region["source"]["row_id"], []).append(region)
        text = "\n".join(
            " ".join(
                region["text"]
                for region in (
                    sorted(row, key=lambda word: min(x for x, _ in word["quad"]))
                    if all(word["quad"] is not None for word in row)
                    else row
                )
            )
            for _, row in sorted(by_row.items())
        )
        strategy = "Publisher row_id ascending; words left-to-right by x where all row quads exist."
    else:
        text = "\n".join(
            " ".join(regions[i]["text"] for i in line) for line in lines if line
        )
        strategy = (
            "Publisher valid_line order and word order; some row IDs are unavailable."
        )
    return ocr_reference(
        text or None,
        regions=regions,
        reading_order=strategy,
        status="annotated" if text else "unannotated",
    )


def _parse_fields(parse):
    result = fields({})
    for field_name, (section, source_name) in RECEIPT_AMOUNTS.items():
        container = parse.get(section) or {}
        if not isinstance(container, dict):
            result[field_name] = label(None, "ambiguous", origin=f"gt_parse.{section}")
        else:
            result[field_name] = money_label(
                container.get(source_name), f"gt_parse.{section}.{source_name}"
            )
    return result


def _source_items(menu, prefix="gt_parse.menu", parent=None):
    if menu is None:
        return
    for index, row in enumerate(menu if isinstance(menu, list) else [menu]):
        if not isinstance(row, dict):
            raise DatasetError("Unsupported CORD menu annotation shape.")
        source_id = f"{prefix}[{index}]"
        values = item_fields({})
        for field_name, key in MENU.items():
            path = f"{source_id}.{key}"
            raw = row.get(key)
            if field_name == "description":
                value = raw if isinstance(raw, str) and raw.strip() else None
                status = (
                    "annotated"
                    if value is not None
                    else "ambiguous"
                    if isinstance(raw, list)
                    else "unannotated"
                )
                values[field_name] = label(value, status, raw=raw, origin=path)
            else:
                values[field_name] = money_label(
                    raw, path, quantity=field_name == "quantity"
                )
        yield {"id": source_id, "parent": parent, "fields": values}
        yield from _source_items(row.get("sub"), f"{source_id}.sub", source_id)


def adapt_cord(truth: dict, sample_id: str, width: int, height: int) -> dict:
    if not isinstance(truth, dict) or not isinstance(truth.get("gt_parse"), dict):
        raise DatasetError("CORD requires publisher ground-truth parse data.")
    meta = truth.get("meta")
    if (
        not isinstance(meta, dict)
        or meta.get("version") != "2.0.0"
        or meta.get("split") != "test"
    ):
        raise DatasetError(
            "CORD source annotations must identify a v2.0.0 test record."
        )
    if meta.get("image_size") != {"width": width, "height": height}:
        raise DatasetError(
            "CORD source annotation image size disagrees with decoded image."
        )
    ocr = _source_material(truth, width, height)
    notes = [
        "Publisher valid-line transcription; broader reading order and untranscribed content can differ.",
        "Publisher ROI is kept as source context and is excluded from physical-corner scoring.",
    ]
    if any(region["quad"] is None for region in ocr["regions"]):
        notes.append(
            "Invalid source text quads are omitted while their original transcription is retained."
        )
    parsed = truth["gt_parse"]
    return annotation(
        sample_id,
        ocr=ocr,
        receipt=_parse_fields(parsed),
        items=_source_items(parsed.get("menu")),
        shape=geometry(source_roi=_xy(truth.get("roi"), width, height)),
        notes=notes,
    )


def prepare_cord(root: Path):
    path = resolve_path(root, RELATIVE)
    verify_archive(path)
    from pyarrow.parquet import ParquetFile

    if ParquetFile(path).metadata.num_rows != ROWS:
        raise DatasetError("Unexpected row count in the official CORD test split.")
    seen_ids, seen_hashes, samples, excluded = set(), set(), [], []
    for index, data, raw in iter_parquet(path, annotations=True):
        truth = json.loads(raw)
        image_id = truth["meta"]["image_id"]
        if type(image_id) is not int or image_id < 0 or image_id in seen_ids:
            raise DatasetError(
                "CORD source image IDs must be unique nonnegative integers."
            )
        seen_ids.add(image_id)
        original = f"{image_id:06}"
        sample_id = f"cord-test-{original}"
        digest = sha256(data).hexdigest()
        if digest in seen_hashes:
            excluded.append(
                {"sample_id": sample_id, "source": SOURCE, "reason": "duplicate-image"}
            )
            continue
        seen_hashes.add(digest)
        try:
            info = image_info(data)
        except DatasetError:
            excluded.append(
                {
                    "sample_id": sample_id,
                    "source": SOURCE,
                    "reason": "acquisition-limit-or-corrupt-image",
                }
            )
            continue
        reference = adapt_cord(truth, sample_id, info.width, info.height)
        samples.append(
            make_sample(
                root=root,
                sample_id=sample_id,
                source=SOURCE,
                original_id=original,
                split="held-out",
                group_id=sample_id,
                image=data,
                image_path=RELATIVE,
                reference=reference,
                source_split="test",
                parquet_row=index,
                language="id",
                limitations=("Indonesian corpus; OCR language may be mixed.",),
            )
        )
    return samples, excluded
