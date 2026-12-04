"""Build small, deterministic synthetic PKR receipts with Pillow."""

from dataclasses import dataclass
from pathlib import Path

from PIL import ExifTags, Image, ImageDraw, ImageFont

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "samples" / "receipts"


@dataclass(frozen=True)
class Receipt:
    filename: str
    merchant: str
    size: tuple[int, int]
    date: str
    items: tuple[tuple[str, int], ...]
    paper: str
    centered: bool = False
    orientation_demo: bool = False


RECEIPTS = (
    Receipt(
        "grocery.png",
        "Fern Basket Grocers",
        (520, 690),
        "2026-10-03",
        (("Basmati rice 2 kg", 780), ("Milk 1 L", 295), ("Apples 1 kg", 380)),
        "#faf7ed",
    ),
    Receipt(
        "restaurant.jpg",
        "Cardamom Courtyard",
        (560, 650),
        "2026-10-11",
        (("Chicken handi", 1450), ("Naan x 3", 225), ("Karak chai x 2", 320)),
        "#fff9f0",
        centered=True,
    ),
    Receipt(
        "transportation.jpeg",
        "Indigo Route Transit",
        (460, 610),
        "2026-10-16",
        (("City express fare", 420), ("Luggage fee", 80)),
        "#f0f8fc",
        orientation_demo=True,
    ),
    Receipt(
        "education-stationery.png",
        "Campus Quill Stationers",
        (580, 740),
        "2026-10-22",
        (
            ("A4 notebook x 2", 560),
            ("Graph paper pack", 310),
            ("Blue pens x 3", 180),
            ("Clear folder", 120),
        ),
        "#f7f9f2",
        centered=True,
    ),
    Receipt(
        "business-inventory.png",
        "Cedar Shelf Supply",
        (660, 570),
        "2026-10-28",
        (
            ("Mailing boxes x 25", 3750),
            ("Label rolls x 4", 2480),
            ("Packing tape x 6", 1920),
        ),
        "#f5f5f5",
    ),
)


def _render(receipt: Receipt, index: int) -> Image.Image:
    image = Image.new("RGB", receipt.size, receipt.paper)
    draw = ImageDraw.Draw(image)
    width, height = receipt.size
    left, right = 32, width - 32
    ink = "#223344"
    title = ImageFont.load_default(size=30)
    body = ImageFont.load_default(size=20)
    small = ImageFont.load_default(size=16)
    draw.rectangle((0, 0, width, 12), fill=ink)
    heading_x = width // 2 if receipt.centered else left
    anchor = "mt" if receipt.centered else "lt"
    draw.text((heading_x, 42), receipt.merchant, font=title, fill=ink, anchor=anchor)
    draw.text((heading_x, 88), "SYNTHETIC RECEIPT", font=small, fill=ink, anchor=anchor)
    draw.text((left, 133), f"Sample {index:02d}    {receipt.date}", font=body, fill=ink)
    draw.line((left, 173, right, 173), fill=ink, width=2)
    draw.text((left, 190), "ITEM", font=small, fill=ink)
    draw.text((right, 190), "PKR", font=small, fill=ink, anchor="ra")
    y = 232
    for item, price in receipt.items:
        draw.text((left, y), item, font=body, fill=ink)
        draw.text((right, y), f"{price:,}.00", font=body, fill=ink, anchor="ra")
        y += 42
    draw.line((left, y + 5, right, y + 5), fill=ink, width=2)
    total = sum(price for _, price in receipt.items)
    draw.text((left, y + 24), "TOTAL", font=title, fill=ink)
    draw.text((right, y + 24), f"{total:,}.00", font=title, fill=ink, anchor="ra")
    draw.text((left, height - 52), "Development fixture", font=small, fill=ink)
    return image


def generate_samples(directory: Path = SAMPLE_DIR) -> tuple[Path, ...]:
    """Write the five fictional receipts and return their file paths."""
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for index, receipt in enumerate(RECEIPTS, start=1):
        image = _render(receipt, index)
        path = directory / receipt.filename
        if receipt.orientation_demo:
            exif = Image.Exif()
            exif[ExifTags.Base.Orientation] = 6
            image.transpose(Image.Transpose.ROTATE_90).save(path, quality=90, exif=exif)
        elif path.suffix == ".jpg":
            image.save(path, quality=90)
        else:
            image.save(path)
        paths.append(path)
    return tuple(paths)


if __name__ == "__main__":
    for sample in generate_samples():
        print(sample)
