"""Create a messy, made-up folder of files for the file-organizer demo.

Every file is small and fictional: images are tiny coloured pictures, documents and
spreadsheets hold made-up text and numbers, and company names are invented. Each file gets a
fixed "last modified" date, so the result is the same on every computer.

The folder sample_files/ is recreated from scratch on every run. To protect your own files,
the script only deletes sample_files/ if it was made by this script (it contains the marker
file .sample_files). The organizer ignores hidden files like this marker.

Run:  python make_sample_data.py
"""

from __future__ import annotations

import base64
import os
import random
import shutil
import struct
import zipfile
import zlib
from datetime import date, datetime
from pathlib import Path

SEED = 42
HERE = Path(__file__).resolve().parent
OUT_DIR = HERE / "sample_files"
MARKER = ".sample_files"

# A 64x48 JPEG picture (blue sky, green field, sun), so photo files open in any viewer.
JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAoHBwgHBgoICAgLCgoLDhgQDg0NDh0VFhEYIx8lJCIfIiEmKzcvJik0KSEiMEEx"
    "NDk7Pj4+JS5ESUM8SDc9Pjv/2wBDAQoLCw4NDhwQEBw7KCIoOzs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7"
    "Ozs7Ozs7Ozs7Ozs7Ozv/wAARCAAwAEADASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAA"
    "AgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6"
    "Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXG"
    "x8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREA"
    "AgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5"
    "OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPE"
    "xcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwCvRRRXuHiBRRRQAUqqzsFVSzMcAAZJNJW9"
    "4Ujha4ndwplRRsz1AOckfp+fvXJjcT9VoSrWvb/hjahS9rUUL2uZtzpN9Zw+dPblUBwWDA4/I1Tr0VlV1KsoZWGCCMgivP7t"
    "Y0vJlhx5YkYJg5GM8c15uUZpPG80akbNdtjqxuEjh7OL0ZFRTd6+tG9fWvY9vS/mX3nnjqKbvX1o3r60e3pfzL7wHU+GaS3m"
    "WaFyjochhUW9fWjevrSdWjJWclb1QJ2d0a134gvby3aBvLjVvvGMEEj05PSsum719aN6+tY0FhaEeWlZL5F1Ks6jvN3IqKKK"
    "8EzCiiigAooooAKKKKAP/9k="
)

# (file name, kind, last modified date). The names are typical of a real Downloads or shared folder.
FILES = [
    # photos and screenshots
    ("IMG_1234.jpg", "jpg", date(2026, 2, 14)),
    ("IMG_1235.jpg", "jpg", date(2026, 2, 14)),
    ("IMG_1236.JPG", "jpg", date(2026, 2, 15)),
    ("IMG_20260305_143012.jpg", "jpg", date(2026, 3, 7)),
    ("IMG_20260305_143544.jpg", "jpg", date(2026, 3, 7)),
    ("Screenshot 2026-03-05 at 10.15.32.png", "png", date(2026, 3, 5)),
    ("Screenshot 2026-03-05 at 10.16.01.png", "png", date(2026, 3, 5)),
    ("WhatsApp Image 2026-04-12 at 18.22.01.jpeg", "jpg", date(2026, 4, 13)),
    ("DSC00421.JPG", "jpg", date(2026, 5, 1)),
    ("photo (1).png", "png", date(2026, 6, 10)),
    ("photo (2).png", "png", date(2026, 6, 10)),
    ("logo FINAL.png", "png", date(2026, 1, 20)),
    ("logo final (2).png", "png", date(2026, 1, 22)),
    ("Holiday 2025 beach.jpg", "jpg", date(2025, 8, 15)),
    ("Untitled.png", "png", date(2026, 9, 1)),
    # documents
    ("Invoice final (2).pdf", "pdf", date(2026, 3, 31)),
    ("invoice_2026-04-30.pdf", "pdf", date(2026, 5, 2)),
    ("Invoice 2026.05.31 Northwind.pdf", "pdf", date(2026, 6, 1)),
    ("Receipt 25.06.2026.pdf", "pdf", date(2026, 6, 26)),
    ("Scan_0001.pdf", "pdf", date(2026, 10, 10)),
    ("Scan_0002.pdf", "pdf", date(2026, 10, 10)),
    ("Café menu.pdf", "pdf", date(2026, 4, 3)),
    ("Contract.docx", "docx", date(2026, 1, 8)),
    ("Contract - Copy.docx", "docx", date(2026, 1, 8)),
    ("Copy of Meeting notes.docx", "docx", date(2026, 2, 2)),
    ("Resume template.docx", "docx", date(2026, 2, 20)),
    ("Report Q1 2026.docx", "docx", date(2026, 4, 5)),
    ("report_q1_2026_v2.docx", "docx", date(2026, 4, 9)),
    ("notes 2026-03-05.txt", "txt", date(2026, 3, 6)),
    ("TODO.txt", "txt", date(2026, 6, 1)),
    ("New Text Document.txt", "txt", date(2026, 7, 3)),
    ("meeting notes march.md", "md", date(2026, 3, 12)),
    # spreadsheets
    ("sales_export.csv", "csv", date(2026, 11, 23)),
    ("Sales Export (1).csv", "csv", date(2026, 11, 24)),
    ("budget 2026 FINAL.xlsx", "xlsx", date(2026, 1, 5)),
    ("Budget_2026_final_final.xlsx", "xlsx", date(2026, 1, 6)),
    ("inventory-20261001.xlsx", "xlsx", date(2026, 10, 2)),
    ("clients.xlsx", "xlsx", date(2026, 9, 14)),
    # archives and other files
    ("photos_backup.zip", "zip", date(2025, 12, 30)),
    ("project files 2026-10-15.zip", "zip", date(2026, 10, 16)),
    ("export.json", "json", date(2026, 7, 20)),
    # system files that the organizer must leave alone
    ("desktop.ini", "ini", date(2026, 1, 1)),
    (".DS_Store", "ds", date(2026, 1, 1)),
]

PRODUCTS = ["Desk Lamp", "Notebook A5", "Wireless Mouse", "USB-C Hub", "Monitor Arm", "Office Chair"]
COMPANIES = ["Northwind Supplies", "Blue Harbor Ltd", "Maple & Stone Co", "Brightline Studio"]


# ---------------------------------------------------------------- tiny real files

def png_bytes(width: int, height: int, color: tuple[int, int, int]) -> bytes:
    """A plain one-colour PNG made with the standard library only."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    row = b"\x00" + bytes(color) * width
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(row * height, 9))
            + chunk(b"IEND", b""))


def pdf_bytes(lines: list[str]) -> bytes:
    """A one-page PDF with a few lines of text."""
    def esc(text: str) -> str:
        return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    text = "BT /F1 14 Tf 72 760 Td 18 TL " + " ".join(f"({esc(t)}) Tj T*" for t in lines) + " ET"
    stream = text.encode("cp1252", "replace")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


FIXED_ZIP_TIME = (2026, 1, 1, 12, 0, 0)


def _zip_write(zf: zipfile.ZipFile, name: str, data: str | bytes) -> None:
    zf.writestr(zipfile.ZipInfo(name, FIXED_ZIP_TIME), data)


def write_docx(path: Path, paragraphs: list[str]) -> None:
    """The smallest Word document that Word, LibreOffice and Google Docs open."""
    from xml.sax.saxutils import escape

    body = "".join(f"<w:p><w:r><w:t>{escape(p)}</w:t></w:r></w:p>" for p in paragraphs)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        _zip_write(zf, "[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/word/document.xml" ContentType="application/'
                   'vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        _zip_write(zf, "_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                   'relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        _zip_write(zf, "word/document.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                   f"<w:body>{body}</w:body></w:document>")


def write_xlsx(path: Path, rng: random.Random, title: str) -> None:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws.append([title])
    ws.append(["Item", "Quantity", "Amount (USD)"])
    for product in rng.sample(PRODUCTS, 4):
        ws.append([product, rng.randint(1, 40), round(rng.uniform(20, 900), 2)])
    wb.properties.creator = "file-organizer demo"
    wb.properties.created = wb.properties.modified = datetime(2026, 1, 1, 12, 0)
    wb.save(path)


def write_file(path: Path, kind: str, rng: random.Random) -> None:
    stem = path.stem
    if kind == "jpg":
        path.write_bytes(JPEG)
    elif kind == "png":
        size = (64, 48) if "logo" not in stem.lower() else (48, 48)
        path.write_bytes(png_bytes(*size, tuple(rng.randint(40, 230) for _ in range(3))))
    elif kind == "pdf":
        company = rng.choice(COMPANIES)
        path.write_bytes(pdf_bytes([stem, f"{company} (made-up company)",
                                    f"Total: ${rng.randint(40, 2400)}.00", "Sample file for a demo."]))
    elif kind == "docx":
        write_docx(path, [stem, "This is a made-up document for the file-organizer demo.",
                          f"Prepared for {rng.choice(COMPANIES)}."])
    elif kind == "xlsx":
        write_xlsx(path, rng, stem)
    elif kind == "csv":
        rows = ["Order ID,Product,Units,Unit Price"]
        rows += [f"SO-{10000 + i},{rng.choice(PRODUCTS)},{rng.randint(1, 9)},{rng.randint(9, 199)}.00"
                 for i in range(1, 11)]
        path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    elif kind in ("txt", "md"):
        heading = "# " if kind == "md" else ""
        path.write_text(f"{heading}{stem}\n\n- call {rng.choice(COMPANIES)}\n- send the weekly report\n"
                        "- book the meeting room\n", encoding="utf-8")
    elif kind == "zip":
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
            _zip_write(zf, "readme.txt", "Made-up archive for the file-organizer demo.\n")
            _zip_write(zf, "photo.jpg", JPEG)
    elif kind == "json":
        path.write_text('{"source": "demo", "items": %d}\n' % rng.randint(10, 99), encoding="utf-8")
    elif kind == "ini":
        path.write_text("[.ShellClassInfo]\r\n", encoding="utf-8")
    else:  # .DS_Store: macOS folder settings, binary junk
        path.write_bytes(b"\x00\x00\x00\x01Bud1" + bytes(rng.randint(0, 255) for _ in range(32)))


def set_modified(path: Path, day: date) -> None:
    stamp = datetime(day.year, day.month, day.day, 12, 0).timestamp()  # noon, so time zones never shift the day
    os.utime(path, (stamp, stamp))


# ---------------------------------------------------------------- main

def generate(out_dir: Path = OUT_DIR, seed: int = SEED) -> Path:
    if out_dir.exists():
        if not (out_dir / MARKER).exists():
            raise SystemExit(f"{out_dir} was not created by this script, so it is not deleted. "
                             "Move or rename it and run again.")
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    (out_dir / MARKER).write_text("Created by make_sample_data.py. Safe to delete.\n", encoding="utf-8")

    rng = random.Random(seed)
    for name, kind, day in FILES:
        path = out_dir / name
        write_file(path, kind, rng)
        set_modified(path, day)
    return out_dir


if __name__ == "__main__":
    folder = generate()
    system = sum(kind in ("ini", "ds") for _, kind, _ in FILES)
    print(f"Created {len(FILES) - system} files and {system} system files in {folder.name}/ "
          "(made-up content, fixed modified dates)")
