"""New, independent fictional Pakistan-style receipts and paired perturbations."""

import io
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from evaluation.dataset import (
    SEED,
    annotation,
    fields,
    geometry,
    item_fields,
    label,
    make_sample,
    ocr_reference,
    write_immutable,
)

HELD_OUT_COUNT = 24
ROBUSTNESS = (
    "gaussian-noise",
    "salt-pepper",
    "uneven-lighting",
    "low-contrast",
    "motion-blur",
    "gaussian-blur",
    "reduced-resolution",
    "rotation",
    "perspective",
    "shadow",
    "distractors",
    "partial",
)
MERCHANTS = (
    "Aabgi Provisions",
    "North Beacon Foods",
    "Mehrvane Books",
    "Pine Circuit Supply",
    "Sandalstone Express",
    "Safir Lane Pharmacy",
    "Kashmir Fern Market",
    "New Rill Services",
    "Violet Dune Cafe",
    "Orchard Axle Station",
    "Daska Thread Studio",
    "Three Fig Counter",
    "Salt Finch Traders",
    "Chinar Harbor Outlet",
    "Neem Arrow Stores",
    "Marigold Axis Depot",
    "Jade Rung Mart",
    "Tamra Footbridge Shop",
)
# Category truth is independently authored with the fictional product and use context.
PRODUCTS = (
    ("Dried mulberries", "groceries"),
    ("Sattu flour pouch", "groceries"),
    ("Saag with roti", "food_dining"),
    ("Tamarind cooler", "food_dining"),
    ("Rickshaw meter fare", "transportation"),
    ("Transit smartcard ride", "transportation"),
    ("Urdu primer workbook", "education"),
    ("Lab course workbook", "education"),
    ("Bangles stock for resale", "inventory"),
    ("Retail labels for resale", "inventory"),
    ("Metered water charge", "utilities"),
    ("Household gas bill", "utilities"),
    ("Gauze dressing pads", "healthcare"),
    ("Saline rinse bottle", "healthcare"),
    ("Filing tabs assorted", "office_supplies"),
    ("Thermal till rolls", "office_supplies"),
    ("Monthly editor license", "software_subscriptions"),
    ("Cloud photo plan", "software_subscriptions"),
    ("Cotton shalwar", "clothing_footwear"),
    ("Woven sandals", "clothing_footwear"),
    ("Enamel serving bowl", "household"),
    ("Curtain tiebacks", "household"),
    ("Matinee admission", "entertainment"),
    ("Arcade tokens", "entertainment"),
    ("Unscented face wash", "personal_care"),
    ("Bamboo hair comb", "personal_care"),
    ("Guesthouse night", "travel"),
    ("Checked flight bag", "travel"),
    ("Street permit fee", "other"),
    ("Birth record duplicate", "other"),
    ("Sable trainers", None),
)
MONTHS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)
PAYMENTS = ("Cash", "Debit Card", "Bank Transfer", "JazzCash", "Easypaisa")


@dataclass(frozen=True, slots=True)
class PrintedLine:
    text: str
    quad: list


def _document(index: int, domain: str):
    rng = np.random.Generator(
        np.random.PCG64(SEED + index + (1000 if domain == "robustness" else 0))
    )
    merchant = MERCHANTS[int(rng.integers(len(MERCHANTS)))]
    layout = index % 4
    amount_style = ("PKR", "Rs.", "Rs", "PKR")[layout]
    when = date(2025, 1, 1) + timedelta(days=int(rng.integers(860)))
    dates = (
        when.isoformat(),
        f"{when:%d/%m/%Y}",
        f"{when:%d-%m-%Y}",
        f"{when.day:02d} {MONTHS[when.month - 1]} {when.year}",
    )
    number = f"{'H' if domain == 'held-out' else 'R'}{index:03d}-{int(rng.integers(200, 999))}"
    source_items = []
    body = []

    def printed(amount: Decimal) -> str:
        return f"{amount:,.2f}" if layout != 3 else f"{amount:.2f}"

    count = int(rng.integers(4, 10))
    # The first line rotates through the authored products, independently of random prices.
    first = (index * 7 + (13 if domain == "robustness" else 0)) % len(PRODUCTS)
    picks = [
        first,
        *(
            int(n)
            for n in rng.choice(
                [j for j in range(len(PRODUCTS)) if j != first],
                count - 1,
                replace=False,
            )
        ),
    ]
    subtotal = Decimal(0)
    for position, pick in enumerate(picks, 1):
        description, category = PRODUCTS[pick]
        qty = int(rng.integers(1, 5))
        unit = Decimal(int(rng.integers(1800, 146_300))) / 100
        total = qty * unit
        subtotal += total
        source = f"fictional-line-{position}"
        values = item_fields(
            {
                "description": description,
                "quantity": str(qty),
                "unit_price": f"{unit:.2f}",
                "line_total": f"{total:.2f}",
                "category": category,
            },
            origin=source,
        )
        if category is None:
            values["category"] = label(
                None, "ambiguous", origin="Use context is unspecified."
            )
        source_items.append({"id": source, "parent": None, "fields": values})
        body.append(
            (
                description,
                f"{qty} {'@' if layout % 2 else 'x'} {printed(unit)}",
                printed(total),
            )
        )

    tax = (subtotal * Decimal("0.05")).quantize(Decimal(".01")) if index % 3 else None
    discount = Decimal("17.50") if index % 4 == 1 else None
    service = Decimal("24.00") if index % 7 == 2 else None
    total = subtotal + (tax or 0) - (discount or 0) + (service or 0)
    payment = PAYMENTS[index % len(PAYMENTS)] if index % 5 else None
    time = (
        f"{int(rng.integers(8, 21)):02d}:{int(rng.integers(60)):02d}:00"
        if index % 3 != 2
        else None
    )
    raw_number = number if index % 6 != 3 else None
    summary = (
        ("Sub Total" if layout % 2 else "Subtotal", subtotal),
        ("GST" if layout % 2 else "Tax", tax),
        ("Discount", discount),
        ("Service Charge", service),
        ("Amount Due" if layout == 1 else "Grand Total", total),
    )
    rows = [(merchant,), ("FICTIONAL RECEIPT",), (f"Date: {dates[layout]}",)]
    if time:
        rows.append((f"Time: {time[:5]}",))
    if raw_number:
        rows.append((f"{'Invoice #' if layout % 2 else 'Receipt No:'} {raw_number}",))
    rows.append(("Item", "Qty and rate", amount_style))
    rows.extend(body)
    rows.extend(
        (name, "", printed(value)) for name, value in summary if value is not None
    )
    if payment:
        rows.append((f"Paid by: {payment}",))
    rows.append(("Fictional evaluation document",))
    values = {
        "merchant": merchant,
        "transaction_date": when.isoformat(),
        "transaction_time": time,
        "receipt_number": raw_number,
        "currency": "PKR",
        "subtotal": f"{subtotal:.2f}",
        "tax": f"{tax:.2f}" if tax is not None else None,
        "discount": f"{discount:.2f}" if discount is not None else None,
        "service_charge": f"{service:.2f}" if service is not None else None,
        "grand_total": f"{total:.2f}",
        "payment_method": payment,
    }
    references = fields(
        values, absent=True, origin="Independent fictional receipt specification"
    )
    references["transaction_date"]["raw"] = dates[layout]
    references["currency"]["raw"] = amount_style
    return layout, rows, references, source_items


def _paper(layout, rows):
    width = (560, 610, 525, 595)[layout]
    gap = (30, 33, 27, 32)[layout]
    colors = ((251, 247, 233), (248, 251, 245), (249, 245, 238), (239, 248, 251))
    image = Image.new("RGB", (width, 60 + gap * len(rows)), colors[layout])
    draw = ImageDraw.Draw(image)
    ink = (36, 39, 43)
    lines = []
    for index, row in enumerate(rows):
        y = 22 + index * gap
        use_cv = layout == 3
        for column, text in enumerate(row):
            if not text:
                continue
            x = (25, width * 56 // 100, width - 25)[column]
            center = index < 2 and layout in (1, 3)
            if use_cv:
                if not isinstance(image, np.ndarray):
                    image = np.array(image)
                face = cv2.FONT_HERSHEY_SIMPLEX
                scale = 0.72 if index == 0 else 0.44
                size, baseline = cv2.getTextSize(text, face, scale, 1)
                if center:
                    x = (width - size[0]) // 2
                elif column == 2:
                    x -= size[0]
                cv2.putText(
                    image, text, (x, y + size[1]), face, scale, ink, 1, cv2.LINE_AA
                )
                left, top, right, bottom = x, y, x + size[0], y + size[1] + baseline
            else:
                font = ImageFont.load_default(
                    size=24 if index == 0 else (16, 17, 14)[layout]
                )
                if center:
                    x = width // 2
                anchor = "mt" if center else "rt" if column == 2 else "lt"
                left, top, right, bottom = draw.textbbox(
                    (x, y), text, font=font, anchor=anchor
                )
                draw.text((x, y), text, fill=ink, font=font, anchor=anchor)
            if left < 0 or right >= width:
                raise ValueError("Synthetic text does not fit its receipt.")
            lines.append(
                PrintedLine(
                    text, [[left, top], [right, top], [right, bottom], [left, bottom]]
                )
            )
    return np.asarray(image), lines


def _photograph(paper, mode, rng):
    height, width = paper.shape[:2]
    frame = (width + 190, height + 175)
    base = np.array(
        [[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]], np.float32
    )
    corners = base + np.array([92, 80], np.float32)
    if mode == "rotation":
        theta = np.deg2rad(11)
        matrix = np.array(
            [[np.cos(theta), -np.sin(theta)], [np.sin(theta), np.cos(theta)]]
        )
        mid = corners.mean(axis=0)
        corners = ((corners - mid) @ matrix.T + mid).astype(np.float32)
    elif mode == "perspective":
        corners += np.array([[36, 4], [-52, 43], [38, 12], [-34, -25]], np.float32)
    elif mode == "partial":
        corners += np.array([-135, -94], np.float32)
    bg = np.full((frame[1], frame[0], 3), (76, 91, 101), dtype=np.uint8)
    if mode == "distractors":
        cv2.rectangle(bg, (8, 16), (86, frame[1] - 33), (186, 161, 124), -1)
        cv2.rectangle(
            bg, (frame[0] - 86, 98), (frame[0] - 12, 315), (160, 187, 176), -1
        )
    transform = cv2.getPerspectiveTransform(base, corners)
    warped = cv2.warpPerspective(paper, transform, frame)
    mask = cv2.warpPerspective(
        np.full((height, width), 255, np.uint8), transform, frame
    )
    bg[mask >= 128] = warped[mask >= 128]
    if mode == "gaussian-noise":
        bg = np.rint(np.clip(bg + rng.normal(0, 10, bg.shape), 0, 255)).astype(np.uint8)
    elif mode == "salt-pepper":
        probability = rng.random(bg.shape[:2])
        bg[probability < 0.014] = 0
        bg[probability > 0.986] = 255
    elif mode == "uneven-lighting":
        bg = np.rint(bg * np.linspace(0.53, 1, frame[0])[None, :, None]).astype(
            np.uint8
        )
    elif mode == "low-contrast":
        bg = np.rint(bg * 0.30 + 130).astype(np.uint8)
    elif mode == "motion-blur":
        bg = cv2.filter2D(bg, -1, np.ones((1, 7), dtype=np.float32) / 7)
    elif mode == "gaussian-blur":
        bg = cv2.GaussianBlur(bg, (7, 7), 1.6)
    elif mode == "shadow":
        band = np.exp(-(((np.arange(frame[0]) - frame[0] * 0.35) / 70) ** 2)) * 0.43
        bg = np.rint(bg * (1 - band)[None, :, None]).astype(np.uint8)
    elif mode == "reduced-resolution":
        new = (frame[0] // 2, frame[1] // 2)
        bg = cv2.resize(bg, new, interpolation=cv2.INTER_AREA)
        effective_x, effective_y = new[0] / frame[0], new[1] / frame[1]
        scale = np.array(
            [
                [effective_x, 0, (effective_x - 1) / 2],
                [0, effective_y, (effective_y - 1) / 2],
                [0, 0, 1],
            ]
        )
        transform = scale @ transform
        corners = cv2.perspectiveTransform(base[None], transform)[0]
    return bg, transform, corners.round(3).astype(float).tolist()


def build_image(index: int, split: str, mode: str, sample_id: str):
    layout, rows, receipt_fields, items = _document(index, split)
    paper, lines = _paper(layout, rows)
    seed = SEED + 10000 + index + (1000 if split == "robustness" else 0)
    bg, transform, corners = _photograph(paper, mode, np.random.default_rng(seed))
    if mode == "partial":
        reference = annotation(
            sample_id,
            ocr=ocr_reference(status="unannotated"),
            receipt={name: label(None, "unannotated") for name in receipt_fields},
            shape=geometry(target="partial", status="unannotated"),
            item_status="unannotated",
            notes=("Clipped frame. Use the clean pair for full content references.",),
        )
    else:
        regions = [
            {
                "id": f"segment-{i}",
                "text": line.text,
                "quad": np.round(
                    cv2.perspectiveTransform(
                        np.array([line.quad], np.float32), transform
                    )[0],
                    3,
                )
                .astype(float)
                .tolist(),
                "source": {"kind": "renderer-segment"},
            }
            for i, line in enumerate(lines, 1)
        ]
        text = "\n".join(" ".join(cell for cell in row if cell) for row in rows)
        reference = annotation(
            sample_id,
            ocr=ocr_reference(
                text,
                regions=regions,
                reading_order="Renderer visual rows, left-to-right cells.",
            ),
            receipt=receipt_fields,
            items=items,
            shape=geometry(corners),
        )
    output = io.BytesIO()
    Image.fromarray(bg).save(output, format="PNG", compress_level=5)
    return output.getvalue(), reference


def generate(root, *, heldout_count=HELD_OUT_COUNT, robustness=ROBUSTNESS):
    """Generate held-out originals and paired baselines with disjoint source families."""
    records = []
    specs = (
        *(
            ("held-out", index, "clean", f"pk-h{index:03}", f"pk-h{index:03}")
            for index in range(1, heldout_count + 1)
        ),
        *(
            ("robustness", index, mode, f"pk-r{index:03}-{mode}", f"pk-r{index:03}")
            for index, degradation in enumerate(robustness, 1)
            for mode in ("clean", degradation)
        ),
    )
    for split, index, mode, sample_id, group_id in specs:
        media, reference = build_image(index, split, mode, sample_id)
        image_path = f"generated/{split}/{sample_id}.png"
        write_immutable(root, image_path, media)
        records.append(
            make_sample(
                root=root,
                sample_id=sample_id,
                source="receiptiq-synthetic",
                original_id=sample_id,
                split=split,
                group_id=group_id,
                image=media,
                image_path=image_path,
                reference=reference,
                language="en",
                scenario=mode,
            )
        )
    return records
