"""Build the ReceiptIQ DOCX and PDFs using python-docx, ReportLab and Pillow."""

import re
from html import escape
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import quoteattr

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor
from PIL import Image as Bitmap
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image as PDFImage
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
)

ROOT = Path(__file__).resolve().parents[1]
FINAL = ROOT / "docs" / "final"
NAVY = "#153a54"
TEXT = "#202734"
FIG = re.compile(r"^!\[([^]]+)\]\(([^)]+)\)$")
LINK = re.compile(r"\[([^]]+)\]\(([^)]+)\)|https?://[^\s<>()]+")
WIDTH = 164 * mm


def text_only(line):
    return line.replace("**", "").replace("`", "")


def markup(line):
    line = text_only(line)
    pointer = 0
    output = []
    for match in LINK.finditer(line):
        output.append(escape(line[pointer : match.start()]))
        url = match[2] or match[0]
        label = match[1] or match[0]
        if url.startswith(("http://", "https://")):
            output.append(
                f'<link href={quoteattr(url)} color="#173e63">{escape(label)}</link>'
            )
        else:
            output.append(escape(label))
        pointer = match.end()
    output.append(escape(line[pointer:]))
    return "".join(output)


def blocks(source, title_pages):
    source_pages = source.read_text(encoding="utf-8-sig").split("<!-- page -->")
    parsed = []
    figure = table = 0
    for index, page in enumerate(source_pages):
        result = []
        lines = [s.strip() for s in page.strip().splitlines()]
        pos = 0
        while pos < len(lines):
            line = lines[pos]
            pos += 1
            if not line:
                continue
            if line == "@contents":
                result.append(("contents", None))
            elif match := FIG.fullmatch(line):
                figure += 1
                result.append(
                    (
                        "figure",
                        (
                            (source.parent / match[2]).resolve(),
                            f"Figure {figure}. {match[1]}",
                        ),
                    )
                )
            elif line.startswith("|"):
                rows = []
                while True:
                    row = [
                        text_only(cell.strip()) for cell in line.strip("|").split("|")
                    ]
                    if not all(re.fullmatch(r":?-+:?", cell) for cell in row):
                        rows.append(row)
                    if pos >= len(lines) or not lines[pos].startswith("|"):
                        break
                    line = lines[pos]
                    pos += 1
                table += 1
                heading = next(
                    (value for kind, value in reversed(result) if kind in ("h1", "h2")),
                    "Summary",
                )
                result.append(
                    (
                        "table",
                        (rows, f"Table {table}. {heading.lstrip('0123456789. ')}"),
                    )
                )
            elif line.startswith("# "):
                result.append(
                    ("title" if title_pages and index == 0 else "h1", line[2:])
                )
            elif line.startswith("## "):
                result.append(("h2", line[3:]))
            elif line.startswith("- "):
                result.append(("bullet", line[2:]))
            else:
                result.append(("p", line))
        parsed.append(result)
    return parsed


def get_outline(pages):
    return [
        (i, page[0][1])
        for i, page in enumerate(pages, 1)
        if page[0][0] == "h1" and page[0][1] != "Contents"
    ]


def pdf_fonts():
    root = Path("C:/Windows/Fonts")
    for name, filename in (
        ("Academic", "times.ttf"),
        ("AcademicBold", "timesbd.ttf"),
        ("AcademicItalic", "timesi.ttf"),
    ):
        path = root / filename
        if not path.exists():
            raise FileNotFoundError(f"Requested report font is unavailable: {path}")
        pdfmetrics.registerFont(TTFont(name, str(path)))


def pixels(path, max_points):
    with Bitmap.open(path) as source:
        width, height = source.size
        use_jpeg = width > 1200 and "phase13" not in path.name
        if not use_jpeg:
            return str(path), width, height
        source.thumbnail((1440, 1440))
        buffer = BytesIO()
        source.convert("RGB").save(buffer, format="JPEG", quality=90, optimize=True)
        buffer.seek(0)
    return buffer, width, height


def report_pdf(source, target, *, report=False):
    pdf_fonts()
    pages = blocks(source, report)
    outline = get_outline(pages)
    normal = ParagraphStyle(
        "Body",
        fontName="Academic",
        fontSize=11.5,
        leading=15,
        spaceAfter=9,
        textColor=colors.HexColor(TEXT),
    )
    heading = ParagraphStyle(
        "Heading",
        parent=normal,
        fontName="AcademicBold",
        fontSize=20,
        leading=24,
        spaceAfter=14,
        textColor=colors.HexColor(NAVY),
        keepWithNext=True,
    )
    sub = ParagraphStyle(
        "Section",
        parent=heading,
        fontSize=13.5,
        leading=17,
        spaceBefore=7,
        spaceAfter=4,
    )
    caption = ParagraphStyle(
        "Caption",
        parent=normal,
        fontName="AcademicItalic",
        fontSize=9.5,
        leading=12,
        alignment=TA_CENTER,
        spaceBefore=4,
    )
    title = ParagraphStyle(
        "Title", parent=heading, fontSize=30, leading=35, alignment=TA_CENTER
    )
    title_body = ParagraphStyle(
        "Title body", parent=normal, fontSize=14, leading=21, alignment=TA_CENTER
    )
    cell = ParagraphStyle("Cell", parent=normal, fontSize=9.6, leading=12, spaceAfter=0)
    cell_head = ParagraphStyle("Cell header", parent=cell, fontName="AcademicBold")
    outline_style = ParagraphStyle(
        "Contents", parent=normal, fontSize=11.5, leading=14, spaceAfter=4
    )

    story = []
    for index, page in enumerate(pages, 1):
        if index > 1:
            story.append(PageBreak())
        cover = report and index == 1
        if cover:
            story.append(Spacer(1, 72 * mm))
        image_count = sum(kind == "figure" for kind, _ in page)
        text_size = sum(
            len(content) for kind, content in page if kind in ("p", "bullet")
        )
        for kind, value in page:
            if kind in ("h1", "h2", "title"):
                anchor = (
                    f'<a name="p{index}"/>'
                    if kind == "h1" and page[0][1] == value
                    else ""
                )
                story.append(
                    Paragraph(
                        anchor + markup(value),
                        {"title": title, "h1": heading, "h2": sub}[kind],
                    )
                )
            elif kind in ("p", "bullet"):
                story.append(
                    Paragraph(
                        ("• " if kind == "bullet" else "") + markup(value),
                        title_body if cover else normal,
                    )
                )
            elif kind == "contents":
                for jump, item in outline:
                    story.append(
                        Paragraph(
                            f'<link href="#p{jump}" color="#153a54">{escape(item)}</link>   {jump}',
                            outline_style,
                        )
                    )
            elif kind == "figure":
                path, description = value
                cap = (
                    82
                    if not report
                    else 85
                    if image_count > 1
                    else 110
                    if text_size > 1100
                    else 127
                ) * mm
                asset, w, h = pixels(path, cap)
                scale = min(WIDTH / w, cap / h)
                story.append(
                    KeepTogether(
                        [
                            PDFImage(asset, width=w * scale, height=h * scale),
                            Paragraph(markup(description), caption),
                        ]
                    )
                )
            elif kind == "table":
                rows, title_text = value
                columns = len(rows[0])
                widths = (
                    [WIDTH / columns] * columns
                    if columns > 2
                    else [WIDTH * 0.28, WIDTH * 0.72]
                )
                table = Table(
                    [
                        [
                            Paragraph(markup(v), cell_head if i == 0 else cell)
                            for v in row
                        ]
                        for i, row in enumerate(rows)
                    ],
                    colWidths=widths,
                    repeatRows=1,
                )
                table.setStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8f1f6")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#b5c7d2")),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ]
                )
                story.extend(
                    [
                        KeepTogether([Paragraph(markup(title_text), caption), table]),
                        Spacer(1, 4 * mm),
                    ]
                )

    def footer(canvas, doc):
        canvas.setFont("Academic", 9)
        canvas.setFillColor(colors.HexColor(NAVY))
        canvas.drawCentredString(A4[0] / 2, 13 * mm, str(doc.page))
        canvas.setTitle(
            "ReceiptIQ Technical Report" if report else "ReceiptIQ User Manual"
        )
        canvas.setAuthor("Rizwan Naveed")

    doc = SimpleDocTemplate(
        str(target),
        pagesize=A4,
        leftMargin=23 * mm,
        rightMargin=23 * mm,
        topMargin=21 * mm,
        bottomMargin=20 * mm,
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    if report and doc.page != len(pages):
        raise ValueError(
            f"Report overflow: {doc.page} rendered pages for {len(pages)} planned pages."
        )


def add_bookmark(paragraph, index):
    start, end = OxmlElement("w:bookmarkStart"), OxmlElement("w:bookmarkEnd")
    start.set(qn("w:id"), str(index))
    start.set(qn("w:name"), f"r{index}")
    end.set(qn("w:id"), str(index))
    paragraph._p.insert(1, start)
    paragraph._p.append(end)


def add_contents_link(paragraph, number, title):
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("w:anchor"), f"r{number}")
    run, text = OxmlElement("w:r"), OxmlElement("w:t")
    text.text = title
    run.append(text)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def report_docx(source, target):
    doc = Document()
    doc.core_properties.title = "ReceiptIQ Technical Report"
    doc.core_properties.author = "Rizwan Naveed"
    section = doc.sections[0]
    section.page_width, section.page_height = Mm(210), Mm(297)
    section.top_margin, section.bottom_margin = Mm(21), Mm(20)
    section.left_margin = section.right_margin = Mm(23)
    for name in ("Normal", "Title", "Heading 1", "Heading 2", "Caption", "List Bullet"):
        style = doc.styles[name]
        style.font.name = "Times New Roman"
        style.font.color.rgb = RGBColor.from_string(
            "153A54" if "Heading" in name or name == "Title" else "202734"
        )
        style.font.size = Pt(
            {"Title": 30, "Heading 1": 20, "Heading 2": 13.5, "Caption": 9.5}.get(
                name, 11.5
            )
        )
        style.paragraph_format.space_after = Pt(6)
        style.paragraph_format.line_spacing = 1.08
    footer = section.footer.paragraphs[0]
    footer.alignment = 1
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    footer._p.append(field)
    pages = blocks(source, True)
    for i, page in enumerate(pages, 1):
        if i > 1:
            doc.add_page_break()
        image_count = sum(kind == "figure" for kind, _ in page)
        text_size = sum(
            len(content) for kind, content in page if kind in ("p", "bullet")
        )
        for kind, value in page:
            if kind == "title":
                p = doc.add_paragraph(value, "Title")
                p.paragraph_format.space_before = Pt(170)
                p.alignment = 1
            elif kind in ("h1", "h2"):
                p = doc.add_heading(value, 1 if kind == "h1" else 2)
                if kind == "h1" and page[0][1] == value:
                    add_bookmark(p, i)
            elif kind in ("p", "bullet"):
                p = doc.add_paragraph(
                    text_only(value), "List Bullet" if kind == "bullet" else "Normal"
                )
                if i == 1:
                    p.alignment = 1
            elif kind == "contents":
                for index, name in get_outline(pages):
                    p = doc.add_paragraph()
                    p.paragraph_format.space_after = Pt(2)
                    add_contents_link(p, index, name)
            elif kind == "table":
                rows, description = value
                doc.add_paragraph(description, "Caption")
                table = doc.add_table(rows=0, cols=len(rows[0]))
                table.style = "Light Shading Accent 1"
                for index, row in enumerate(rows):
                    inserted = table.add_row()
                    if index == 0:
                        inserted._tr.get_or_add_trPr().append(
                            OxmlElement("w:tblHeader")
                        )
                    for cell, content in zip(inserted.cells, row, strict=True):
                        cell.text = content
                        for run in cell.paragraphs[0].runs:
                            run.font.size = Pt(9.5)
            elif kind == "figure":
                path, description = value
                cap = (85 if image_count > 1 else 110 if text_size > 1100 else 127) * mm
                asset, w, h = pixels(path, cap)
                picture = doc.add_paragraph()
                picture.alignment = 1
                picture.paragraph_format.keep_with_next = True
                picture.add_run().add_picture(asset, width=Pt(min(WIDTH, w * cap / h)))
                p = doc.add_paragraph(description, "Caption")
                p.alignment = 1
    doc.save(target)


def main():
    source = FINAL / "report-source.md"
    report_pdf(source, FINAL / "ReceiptIQ_Technical_Report.pdf", report=True)
    report_docx(source, FINAL / "ReceiptIQ_Technical_Report.docx")
    report_pdf(ROOT / "docs" / "USER_GUIDE.md", FINAL / "ReceiptIQ_User_Manual.pdf")


if __name__ == "__main__":
    main()
