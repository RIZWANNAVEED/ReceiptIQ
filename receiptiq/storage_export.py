"""Bounded local CSV, JSON and text-cell XLSX exports."""

import csv
import io
import json
import re
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

from receiptiq.categorization import categorized_json, summarize_categories
from receiptiq.storage import StoredReceipt

RECEIPTS = (
    "id",
    "merchant",
    "transaction_date",
    "transaction_time",
    "receipt_number",
    "currency",
    "payment_method",
    "subtotal",
    "tax",
    "discount",
    "service_charge",
    "grand_total",
    "dominant",
    "notes",
    "created_at",
    "updated_at",
)
ITEMS = (
    "receipt_id",
    "position",
    "description",
    "quantity",
    "unit_price",
    "line_total",
    "category",
    "status",
    "manual",
    "explanation",
)


def payloads(records: list[StoredReceipt]) -> list[dict]:
    exports = []
    for stored in records:
        data = stored.data
        payload = json.loads(
            categorized_json(data, summarize_categories(data, stored.categories))
        )
        payload["storage"] = {
            "id": stored.id,
            "notes": stored.notes,
            "image_sha256": stored.image_sha256,
            "created_at": stored.created_at,
            "updated_at": stored.updated_at,
        }
        exports.append(payload)
    return exports


def json_export(records: list[StoredReceipt]) -> bytes:
    return json.dumps(payloads(records), ensure_ascii=False, indent=2).encode("utf-8")


def sheets(records):
    receipt_rows, item_rows = [RECEIPTS], [ITEMS]
    for payload in payloads(records):
        fields = {name: field["value"] for name, field in payload["fields"].items()}
        meta = {
            **payload["storage"],
            **fields,
            "dominant": payload["category_summary"]["dominant"],
        }
        receipt_rows.append(tuple(meta[name] for name in RECEIPTS))
        for index, item in enumerate(payload["items"], 1):
            values = {
                name: item[name]["value"]
                for name in ("description", "quantity", "unit_price", "line_total")
            }
            values.update(item["categorization"], receipt_id=meta["id"], position=index)
            item_rows.append(tuple(values[name] for name in ITEMS))
    return {"Receipts": receipt_rows, "Items": item_rows}


def safe_csv_cell(value):
    text = "" if value is None else str(value)
    if text.startswith(("\t", "\r", "\n")) or text.lstrip().startswith(
        ("=", "+", "-", "@", "＝", "＋", "－", "＠")
    ):
        # Signed decimal amounts are harmless literals.
        if not re.fullmatch(r"-[0-9]+(?:\.[0-9]+)?", text):
            return "'" + text
    return text


def csv_export(records: list[StoredReceipt], *, kind: str = "Receipts") -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, quoting=csv.QUOTE_ALL)
    for row in sheets(records)[kind]:
        writer.writerow([safe_csv_cell(value) for value in row])
    return stream.getvalue().encode("utf-8-sig")


# All cells are typed as inline strings, including decimals so spreadsheet
# numeric coercion cannot lose precision. Formula cells are never generated.
SS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
OFFICE_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT_TYPES = "http://schemas.openxmlformats.org/package/2006/content-types"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def xlsx_export(records: list[StoredReceipt]) -> bytes:
    content = ET.Element("Types", xmlns=CONTENT_TYPES)
    ET.SubElement(
        content,
        "Default",
        Extension="rels",
        ContentType="application/vnd.openxmlformats-package.relationships+xml",
    )
    ET.SubElement(content, "Default", Extension="xml", ContentType="application/xml")
    ET.SubElement(
        content,
        "Override",
        PartName="/xl/workbook.xml",
        ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
    )
    root_rel = ET.Element("Relationships", xmlns=PACKAGE_REL)
    ET.SubElement(
        root_rel,
        "Relationship",
        Id="rId1",
        Type=f"{OFFICE_REL}/officeDocument",
        Target="xl/workbook.xml",
    )
    book = ET.Element("workbook", xmlns=SS)
    book_sheets = ET.SubElement(book, "sheets")
    book_rel = ET.Element("Relationships", xmlns=PACKAGE_REL)
    output = io.BytesIO()
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for index, (name, rows) in enumerate(sheets(records).items(), 1):
            target = f"worksheets/sheet{index}.xml"
            rel_id = f"rId{index}"
            ET.SubElement(
                book_sheets,
                "sheet",
                {"name": name, "sheetId": str(index), f"{{{OFFICE_REL}}}id": rel_id},
            )
            ET.SubElement(
                book_rel,
                "Relationship",
                Id=rel_id,
                Type=f"{OFFICE_REL}/worksheet",
                Target=target,
            )
            ET.SubElement(
                content,
                "Override",
                PartName=f"/xl/{target}",
                ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml",
            )
            page = ET.Element("worksheet", xmlns=SS)
            body = ET.SubElement(page, "sheetData")
            for row_number, values in enumerate(rows, 1):
                row = ET.SubElement(body, "row", r=str(row_number))
                for column, value in enumerate(values):
                    cell = ET.SubElement(
                        row, "c", r=f"{chr(65 + column)}{row_number}", t="inlineStr"
                    )
                    tag = ET.SubElement(
                        ET.SubElement(cell, "is"), "t", {XML_SPACE: "preserve"}
                    )
                    tag.text = re.sub(
                        r"[\x00-\x08\x0b\x0c\x0e-\x1f]",
                        "",
                        str(value) if value is not None else "",
                    )[:32767]
            archive.writestr(
                f"xl/{target}",
                ET.tostring(page, encoding="utf-8", xml_declaration=True),
            )
        for path, element in (
            ("[Content_Types].xml", content),
            ("_rels/.rels", root_rel),
            ("xl/workbook.xml", book),
            ("xl/_rels/workbook.xml.rels", book_rel),
        ):
            archive.writestr(
                path, ET.tostring(element, encoding="utf-8", xml_declaration=True)
            )
    return output.getvalue()
