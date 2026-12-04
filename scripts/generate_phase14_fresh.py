"""Generate original Phase 14 validation receipts from independently authored specifications."""

import argparse
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from evaluation.dataset import (
    ROOT,
    annotation,
    fields,
    geometry,
    item_fields,
    json_bytes,
    ocr_reference,
)

TARGET = ROOT / "data" / "evaluation" / "phase14-fresh-v1"
MANIFEST = ROOT / "evaluation" / "manifests" / "phase14-fresh-v1.json"
CASES = (
    (
        "Mehran Study Corner",
        "plain",
        (
            ("History textbook", "education", "2", "425.50"),
            ("Colored index cards", "office_supplies", "3", "120.25"),
            ("Desk organizer", "office_supplies", "1", "355.00"),
        ),
    ),
    (
        "Horizon Junction",
        "uneven",
        (
            ("Metro pass", "transportation", "2", "185.75"),
            ("Platform sandwich", "food_dining", "1", "310.00"),
            ("Ginger smoothie", "food_dining", "2", "245.00"),
        ),
    ),
    (
        "Saffron Kitchen Market",
        "perspective",
        (
            ("Cooking oil", "groceries", "1", "528.00"),
            ("Lentils", "groceries", "2", "92.50"),
            ("Dish rack", "household", "1", "760.00"),
        ),
    ),
    (
        "Orchid Practical Supplies",
        "reduced",
        (
            ("Toilet brush", "household", "1", "260.50"),
            ("Laboratory medical gauze", "healthcare", "2", "105.75"),
            ("Pocket first aid kit", "healthcare", "1", "315.50"),
        ),
    ),
    (
        "Riverstone Day Trips",
        "noise",
        (
            ("Aviation flight ticket", "travel", "1", "8990.00"),
            ("Museum admission", "entertainment", "2", "250.50"),
            ("Rain jacket", "clothing_footwear", "1", "1125.00"),
        ),
    ),
    (
        "Moonbeam Work Supply",
        "shadow",
        (
            ("Wholesale case of cups", "inventory", "2", "308.75"),
            ("Password manager", "software_subscriptions", "1", "790.00"),
            ("Broadband service", "utilities", "1", "610.75"),
        ),
    ),
)


def render(index, shop, condition, rows):
    currency = "PKR"
    height, width = 525, 570
    sheet = Image.new("RGB", (width, height), (249, 249, 243))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=22)
    title = ImageFont.load_default(size=33)
    day = f"2026-10-{index + 11:02d}"
    number = f"QA{index + 1:02d}-786"
    lines = [
        shop,
        "FICTIONAL RECEIPT",
        f"Date: {day}",
        f"Invoice # {number}",
        f"Item Qty Unit Amount {currency}",
    ]
    items = []
    total = Decimal(0)
    for position, (desc, category, qty, price) in enumerate(rows, 1):
        amount = Decimal(qty) * Decimal(price)
        total += amount
        lines.append(f"{desc} {qty} @ {price} {amount:.2f}")
        items.append(
            {
                "id": f"item-{position}",
                "parent": None,
                "fields": item_fields(
                    {
                        "description": desc,
                        "category": category,
                        "quantity": qty,
                        "unit_price": price,
                        "line_total": f"{amount:.2f}",
                    }
                ),
            }
        )
    lines.extend((f"Grand Total {total:.2f}", "Paid By: Debit Card"))
    for offset, line in enumerate(lines):
        draw.text(
            (24, 26 + 44 * offset),
            line,
            font=title if offset == 0 else font,
            fill=(31, 32, 30),
        )
    corners = np.float32([[41, 34], [610, 34], [610, 558], [41, 558]])
    if condition == "perspective":
        corners += np.float32([[40, 10], [-15, 50], [11, -28], [-20, 5]])
    base = np.float32(
        [[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]]
    )
    matrix = cv2.getPerspectiveTransform(base, corners)
    image = cv2.warpPerspective(
        np.asarray(sheet), matrix, (665, 605), borderValue=(54, 64, 66)
    )
    if condition in ("uneven", "shadow"):
        scale = np.linspace(
            0.58 if condition == "uneven" else 0.72, 1.0, image.shape[1]
        )
        image = np.clip(image * scale[None, :, None], 0, 255).astype(np.uint8)
    if condition == "noise":
        random = np.random.default_rng(140512 + index)
        image = np.clip(image + random.normal(0, 5, image.shape), 0, 255).astype(
            np.uint8
        )
    if condition == "reduced":
        out = (365, 332)
        corners *= np.float32([out[0] / image.shape[1], out[1] / image.shape[0]])
        image = cv2.resize(image, out, interpolation=cv2.INTER_AREA)
    file = BytesIO()
    Image.fromarray(image).save(file, format="PNG")
    content = file.getvalue()
    truth = annotation(
        f"fresh-{index + 1:02d}",
        receipt=fields(
            {
                "merchant": shop,
                "transaction_date": day,
                "receipt_number": number,
                "currency": currency,
                "grand_total": f"{total:.2f}",
                "payment_method": "Debit Card",
            }
        ),
        items=items,
        ocr=ocr_reference("\n".join(lines)),
        shape=geometry(corners.astype(float).round(4).tolist()),
    )
    return content, truth


def generate(directory, *, freeze=False):
    directory.mkdir(exist_ok=True, parents=True)
    entries = []
    for index, (shop, condition, rows) in enumerate(CASES):
        content, truth = render(index, shop, condition, rows)
        filename = f"fresh-{index + 1:02d}.png"
        (directory / filename).write_bytes(content)
        entries.append(
            {
                "file": filename,
                "sha256": sha256(content).hexdigest(),
                "condition": condition,
                "truth": truth,
            }
        )
    spec = {
        "version": "phase14-fresh-v1",
        "source": "Original fictional receipts authored for ReceiptIQ Phase 14",
        "scope": "Six independent synthetic documents. No source from phase12-v1.",
        "seed": 140512,
        "entries": entries,
    }
    encoded = json_bytes(spec)
    if freeze and not MANIFEST.exists():
        MANIFEST.write_bytes(encoded)
    if MANIFEST.read_bytes() != encoded:
        raise ValueError(
            "Generated fresh validation manifest differs from its pre-evaluation version."
        )
    return spec


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--output", type=Path, default=TARGET)
    args = parser.parse_args()
    print(
        f"Verified {len(generate(args.output, freeze=args.freeze)['entries'])} fresh validation receipt fixtures."
    )


if __name__ == "__main__":
    main()
