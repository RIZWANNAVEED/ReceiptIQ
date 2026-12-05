"""Normalize selected Phase 2–11 bundled development references."""

from pathlib import Path

from evaluation.dataset import (
    ROOT,
    annotation,
    fields,
    geometry,
    item_fields,
    label,
    make_sample,
    ocr_reference,
    read_json,
)

EXTENSIONS = {".png", ".jpg", ".jpeg"}


def _receipt_items(sample, *, categories=False):
    for index, entry in enumerate(sample, 1):
        origin = f"existing-fictional-fixture-line-{index}"
        values = item_fields(entry, origin=origin)
        if not categories:
            for key in ("quantity", "unit_price"):
                if key in entry and entry[key] is None:
                    values[key] = label(None, "absent", origin=origin)
        yield {"id": f"item-{index}", "parent": None, "fields": values}


def _adapt(name: str, folder: str, sample_id: str, maps):
    authored, printed, cat, scenes = maps
    original = name
    if folder == "variations":
        original = printed["variations"][name]
    elif folder == "detection":
        original = printed["geometric_scenes"].get(name)
    record = authored.get(original, {})
    category = cat.get(name) if folder == "categories" else None
    reference = (category or record).get("text")
    receipt = (
        fields(
            {"merchant": category["merchant"], "currency": "PKR"},
            origin="Existing fictional category fixture",
        )
        if category
        else fields(
            record.get("fields", {}),
            absent=bool(record),
            origin="Existing fictional fixture",
        )
    )
    items = _receipt_items(
        (category or record).get("items", ()), categories=bool(category)
    )
    group = f"dev-{Path(original).stem}" if original else f"dev-{Path(name).stem}"
    shape = geometry()
    scenario = "existing"
    if folder == "detection":
        scenario = Path(name).stem
        target = {
            "no-receipt": "no_document",
            "partial": "partial",
            "ambiguous": "ambiguous",
            "fills-frame": "unlabeled",
        }.get(scenario, "document")
        shape = geometry(
            scenes[scenario]["corners"] if target == "document" else None,
            target=target,
            status="absent"
            if target == "no_document"
            else "unannotated"
            if target != "document"
            else None,
        )
        if scenario in ("partial", "ambiguous"):
            group = "dev-grocery"
    elif folder == "variations":
        scenario = Path(name).stem
    return (
        annotation(
            sample_id,
            ocr=ocr_reference(
                reference,
                reading_order="Existing renderer visual rows." if reference else None,
                status="absent" if scenario == "no-receipt" else None,
            ),
            receipt=receipt,
            items=items,
            shape=shape,
            notes=("Approved development fixture only.",),
        ),
        group,
        scenario,
    )


def prepare_development(root: Path, repo: Path = ROOT):
    samples = repo / "samples"
    maps = (
        read_json(samples / "receipts" / "structured-ground-truth.json"),
        read_json(samples / "receipts" / "ground-truth.json"),
        read_json(samples / "categories" / "ground-truth.json"),
        read_json(samples / "detection" / "ground-truth.json"),
    )
    result = []
    for folder in ("receipts", "variations", "detection", "categories"):
        for image in sorted((samples / folder).iterdir()):
            if image.suffix.lower() not in EXTENSIONS:
                continue
            sample_id = f"dev-{folder}-{image.stem}"
            reference, group, scenario = _adapt(image.name, folder, sample_id, maps)
            result.append(
                make_sample(
                    root=root,
                    sample_id=sample_id,
                    source="receiptiq-development",
                    original_id=f"{folder}-{image.stem}",
                    split="development",
                    group_id=group,
                    image=image.read_bytes(),
                    image_path=image.relative_to(repo).as_posix(),
                    reference=reference,
                    language="en" if scenario != "no-receipt" else None,
                    image_root="repo",
                    scenario=scenario,
                )
            )
    return result
