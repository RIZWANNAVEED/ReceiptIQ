"""Render the editable SVGs and report PNGs from a local diagram inventory."""

from html import escape
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1] / "docs" / "diagrams"

FLOWS = {
    "system": (
        "System architecture",
        [
            ("Browser and Streamlit", "app.py  •  local loopback"),
            ("Acquisition and geometry", "Image validation  •  EXIF  •  RGB"),
            ("OpenCV and Tesseract", "Pixels, candidate OCR, word boxes"),
            ("Structured review", "Fields  •  items  •  category suggestions"),
            ("SQLite ledger", "Explicit confirmation before save"),
            ("Expense views", "History  •  analytics  •  budgets"),
        ],
    ),
    "vision": (
        "Computer vision processing",
        [
            ("Validate and orient", "Original bytes retained  •  RGB working image"),
            ("Prepare detection", "Resize  •  grayscale  •  Gaussian  •  Canny"),
            ("Evaluate contours", "Hull  •  approximation  •  candidate score"),
            ("Choose geometry", "Manual corners or original fallback available"),
            ("Warp and deskew", "Homography  •  optional Hough lines"),
            ("Prepare OCR candidates", "RGB, grayscale or selected enhancement"),
        ],
    ),
    "ocr": (
        "OCR and structured extraction",
        [
            ("Candidate generation", "Original  •  corrected  •  enhanced"),
            ("Tesseract process", "English  •  OEM 1  •  bounded timeout"),
            ("OCR evidence", "Word boxes  •  text  •  confidence"),
            ("Parser", "Geometry  •  identifiers  •  exact decimals"),
            ("Review", "Correct fields and verify reconciliation"),
            ("Confirmed draft", "Export JSON or choose to save"),
        ],
    ),
    "categories": (
        "Expense categorization",
        [
            ("Normalized item", "Literal terms and original OCR evidence"),
            ("Match applicable rules", "Specific phrases, priority, exclusions"),
            ("Resolve context", "Merchant evidence  •  optional fuzzy mode"),
            ("Category suggestion", "Keep ambiguity or Other visible"),
            ("Review or override", "Retain manual provenance"),
            ("Category summaries", "Known item amounts by currency"),
        ],
    ),
    "workflow": (
        "User application workflow",
        [
            ("Add a receipt", "Upload  •  sample  •  camera widget"),
            ("Choose scan mode", "Advanced  •  Quick  •  Batch"),
            ("Inspect and edit", "OCR, fields, line items and categories"),
            ("Confirm and save", "Check duplicate warning and preserve evidence"),
            ("Manage expenses", "Search  •  filter  •  edit  •  confirmed delete"),
            ("Generate reports", "Analytics, budgets and bounded files"),
        ],
    ),
    "evaluation": (
        "Scientific evaluation workflow",
        [
            ("Verify frozen data", "Hash checks and receipt-family grouping"),
            ("Respect partitions", "Development  •  CORD  •  synthetic  •  paired"),
            ("Run approved arms", "Fixed configuration and local CPU"),
            ("Score eligible labels", "CER/WER  •  IoU  •  exact fields  •  F1"),
            ("Analyze errors", "Fallback  •  uncertainty  •  measured timing"),
            ("Publish aggregates", "Original, repeated and fresh results separate"),
        ],
    ),
    "modules": (
        "Module architecture",
        [
            ("app.py / *_view.py", "UI, controls and procedure state"),
            (
                "acquisition.py / detection.py",
                "Validation, RGB input and boundary hypotheses",
            ),
            ("preprocessing.py / geometry.py", "Image stages, warp and deskew"),
            (
                "recognition.py / ocr_candidates.py",
                "Tesseract execution and candidate scoring",
            ),
            (
                "receipt_parser.py / categorization.py",
                "Structured evidence and suggested categories",
            ),
            (
                "storage.py / analytics.py / budgets.py",
                "Confirmed persistence and aggregates",
            ),
        ],
    ),
    "use-cases": (
        "Local user use cases",
        [
            ("Receipt owner", "Acquire, correct geometry and run OCR"),
            ("Receipt reviewer", "Edit, assign categories and confirm a save"),
            ("Ledger operator", "Search, edit, delete and back up records"),
            ("Expense analyst", "Filter summaries, export and manage budgets"),
            ("Student or instructor", "Inspect CV stages and OCR evidence"),
            ("Classroom presenter", "Explore an isolated fictional ledger"),
        ],
    ),
}
ER = [
    ("receipts", "PK id  •  image_sha256  •  currency  •  revision"),
    ("receipt_items", "PK id  •  FK receipt_id  •  unique position per receipt"),
    ("monthly_budgets", "Composite PK month, currency, category  •  no FK"),
]


def render(name, title, nodes):
    width, height = 1140, 430 if name != "er" else 475
    image = Image.new("RGB", (width, height), "#ffffff")
    draw = ImageDraw.Draw(image)
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="6" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8" fill="#315981"/></marker></defs>',
    ]

    def label(at, value, size, color, *, center=False):
        x, y = at
        draw.text(
            at,
            value,
            fill=color,
            font=ImageFont.load_default(size),
            anchor="ma" if center else "la",
        )
        anchor = "middle" if center else "start"
        svg.append(
            f'<text x="{x}" y="{y + size * 0.80}" font-family="Segoe UI, sans-serif" font-size="{size}" text-anchor="{anchor}" fill="{color}">{escape(value)}</text>'
        )

    def box(x, y, w, h, heading, detail):
        draw.rounded_rectangle(
            (x, y, x + w, y + h), radius=12, fill="#edf5fa", outline="#9ab8cf", width=2
        )
        svg.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="#edf5fa" stroke="#9ab8cf" stroke-width="2"/>'
        )
        size = 24
        while draw.textlength(heading, font=ImageFont.load_default(size)) > w - 24:
            size -= 1
        label((x + w / 2, y + 18), heading, size, "#11324f", center=True)
        label((x + w / 2, y + 55), detail, 15, "#2c536b", center=True)

    def arrow(start, end):
        x, y = end
        draw.line((*start, x, y), fill="#315981", width=3)
        if start[1] == y:
            off = -8 if x > start[0] else 8
            points = [(x, y), (x + off, y - 5), (x + off, y + 5)]
        else:
            points = [(x, y), (x - 5, y - 8), (x + 5, y - 8)]
        draw.polygon(points, fill="#315981")
        svg.append(
            f'<line x1="{start[0]}" y1="{start[1]}" x2="{x}" y2="{y}" stroke="#315981" stroke-width="3" marker-end="url(#arrow)"/>'
        )

    label((26, 24), title, 38, "#11324f")
    if name == "er":
        for index, node in enumerate(nodes):
            box(28, 86 + index * 125, 720, 87, *node)
        arrow((390, 173), (390, 207))
        label((765, 143), "One receipt → many items", 21, "#2c536b")
        label((765, 181), "ON DELETE CASCADE", 18, "#2c536b")
        label((765, 354), "Independent budget scope", 21, "#2c536b")
    else:
        coords = ((22, 99), (402, 99), (782, 99), (782, 267), (402, 267), (22, 267))
        for (x, y), node in zip(coords, nodes, strict=True):
            box(x, y, 336, 98, *node)
        if name != "use-cases":
            for start, end in [
                ((360, 147), (396, 147)),
                ((740, 147), (776, 147)),
                ((950, 201), (950, 260)),
                ((777, 316), (744, 316)),
                ((397, 316), (364, 316)),
            ]:
                arrow(start, end)
    svg.append("</svg>")
    (ROOT / f"{name}.svg").write_text("\n".join(svg) + "\n", encoding="utf-8")
    image.save(ROOT / f"{name}.png", optimize=True)


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    for name, (title, nodes) in FLOWS.items():
        render(name, title, nodes)
    render("er", "ReceiptIQ SQLite schema v3", ER)


if __name__ == "__main__":
    main()
