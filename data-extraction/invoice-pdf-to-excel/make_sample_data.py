"""Generate 20 made-up supplier invoices (PDF) for the invoice-pdf-to-excel demo.

Five fictional suppliers, three different invoice layouts, US and UK formats:
- 16 normal invoices (one of them runs over 2 pages),
- 1 invoice whose printed total does not match its lines (a supplier mistake),
- 1 invoice that was received twice under a different file name,
- 2 scanned invoices (image only, no text layer).

Everything is fictional: e-mails use example.com domains, US phone numbers use the
555-01XX range and UK numbers use Ofcom's drama ranges (020 7946 0XXX, 0117 496 0XXX).

Run:  python make_sample_data.py
"""

from __future__ import annotations

import io
import random
import shutil
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from reportlab.lib.pagesizes import A4, LETTER
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

SEED = 42
OUT_DIR = Path(__file__).resolve().parent / "sample_data" / "invoices"
CENT = Decimal("0.01")

BILL_TO = ["Larkfield Design Studio", "12 Mill Street, Bristol BS1 4XX", "accounts@larkfield.example.com"]


@dataclass
class Vendor:
    name: str
    layout: str            # "classic", "uk" or "saas"
    currency: str          # USD or GBP
    prefix: str            # invoice number prefix
    tax_label: str
    tax_rate: Decimal
    date_style: str        # how dates are printed
    contact: list[str]
    products: list[tuple[str, Decimal]]
    printed_name: str | None = None   # name exactly as printed (e.g. upper case)


VENDORS = [
    Vendor("Brightline Office Supply", "classic", "USD", "BOS-", "Sales Tax (8.875%)", Decimal("0.08875"), "us_slash",
           ["410 Hudson Street, New York, NY 10014", "Phone (212) 555-0142 | billing@brightline.example.com"],
           [("Copy paper A4, box of 5 reams", Decimal("38.50")), ("Gel pens, pack of 12", Decimal("9.80")),
            ("Desk organiser, bamboo", Decimal("24.00")), ("Printer toner, black", Decimal("72.40")),
            ("Sticky notes, 24 pads", Decimal("14.25")), ("Whiteboard markers, set of 8", Decimal("11.60")),
            ("Archive boxes, pack of 10", Decimal("27.90")), ("Ergonomic footrest", Decimal("45.00"))]),
    Vendor("Pinecrest IT Services", "classic", "USD", "PIT-", "Sales Tax (8.25%)", Decimal("0.0825"), "us_text",
           ["2200 South Lamar Blvd, Austin, TX 78704", "Phone (512) 555-0178 | invoices@pinecrest.example.com"],
           [("Remote support, hourly", Decimal("85.00")), ("Laptop setup and imaging", Decimal("120.00")),
            ("Network switch, 8 port", Decimal("64.00")), ("Backup monitoring, monthly", Decimal("49.00")),
            ("On-site visit", Decimal("150.00")), ("Microsoft 365 migration, per user", Decimal("40.00"))]),
    Vendor("Kestrel Print Ltd", "uk", "GBP", "KP/2026/", "VAT 20%", Decimal("0.20"), "uk_slash",
           ["Unit 7, Riverside Works, London SE1 9XX", "Tel 020 7946 0381 | accounts@kestrelprint.example.com"],
           [("Business cards, 500 pack", Decimal("45.00")), ("A5 flyers, 1,000 copies", Decimal("118.00")),
            ("Roller banner 850 x 2000 mm", Decimal("89.00")), ("Letterheads, 250 sheets", Decimal("62.50")),
            ("Presentation folders, 100", Decimal("140.00")), ("Design proof, per hour", Decimal("35.00"))]),
    Vendor("Harbourside Coffee Ltd", "uk", "GBP", "HC-", "VAT 20%", Decimal("0.20"), "uk_text",
           ["3 Quay Road, Bristol BS1 5XX", "Tel 0117 496 0752 | orders@harbourside.example.com"],
           [("Espresso beans 1 kg, house blend", Decimal("18.40")), ("Decaf beans 1 kg", Decimal("19.90")),
            ("Oat milk 1 L, case of 6", Decimal("11.70")), ("Paper cups 8 oz, 1,000", Decimal("42.00")),
            ("Cup lids 8 oz, 1,000", Decimal("21.50")), ("Breakfast tea, 400 bags", Decimal("13.80")),
            ("Cane sugar sticks, 1,000", Decimal("16.25")), ("Barista cleaning tablets", Decimal("9.95")),
            ("Hot chocolate powder 1 kg", Decimal("12.60")), ("Wooden stirrers, 1,000", Decimal("6.40"))]),
    Vendor("Summitstack Hosting LLC", "saas", "USD", "SSH-2026-", "Tax (WA 10.25%)", Decimal("0.1025"), "us_long",
           ["1100 Western Ave, Seattle, WA 98101", "(206) 555-0119 | billing@summitstack.example.com"],
           [("Cloud server, 4 vCPU / 8 GB", Decimal("120.00")), ("Managed database, small", Decimal("65.00")),
            ("Managed backups", Decimal("35.00")), ("Object storage (GB)", Decimal("0.02")),
            ("Bandwidth (GB)", Decimal("0.08"))],
           printed_name="SUMMITSTACK HOSTING LLC"),
]


@dataclass
class Invoice:
    file: str
    vendor: Vendor
    number: str
    issued: date
    due: date | None
    lines: list[tuple[str, Decimal, Decimal, Decimal]] = field(default_factory=list)
    subtotal: Decimal = Decimal("0")
    tax: Decimal = Decimal("0")
    total: Decimal = Decimal("0")
    scanned: bool = False
    expected_checks: list[str] = field(default_factory=list)

    def truth(self) -> dict:
        """The values a person would type in by hand (used by the tests)."""
        return {
            "file": self.file, "vendor": self.vendor.name, "invoice_number": self.number,
            "invoice_date": self.issued, "due_date": self.due, "currency": self.vendor.currency,
            "subtotal": float(self.subtotal), "tax": float(self.tax), "total": float(self.total),
            "lines": [(d, float(q), float(u), float(a)) for d, q, u, a in self.lines],
            "scanned": self.scanned, "expected_checks": list(self.expected_checks),
        }


# ---------------------------------------------------------------- formatting

def money(value: Decimal, currency: str) -> str:
    symbol = "$" if currency == "USD" else "£"
    sign = "-" if value < 0 else ""
    return f"{sign}{symbol}{abs(value):,.2f}"


def qty_text(q: Decimal) -> str:
    return f"{int(q):,}" if q == q.to_integral_value() else f"{q:,}"


def date_text(d: date, style: str) -> str:
    if style == "us_slash":
        return d.strftime("%m/%d/%Y")
    if style == "us_text":
        return d.strftime("%b ") + f"{d.day}, {d.year}"
    if style == "us_long":
        return d.strftime("%B ") + f"{d.day}, {d.year}"
    if style == "uk_slash":
        return d.strftime("%d/%m/%Y")
    return f"{d.day} " + d.strftime("%B %Y")  # uk_text


# ---------------------------------------------------------------- building the data

def make_invoices(rng: random.Random) -> list[Invoice]:
    invoices: list[Invoice] = []
    counters = {v.name: rng.randint(1040, 1060) if v.layout != "uk" else rng.randint(180, 190) for v in VENDORS}
    file_styles = {
        "Brightline Office Supply": lambda n: f"Brightline_INV_{n}.pdf",
        "Pinecrest IT Services": lambda n: f"Pinecrest invoice {n.split('-')[1]}.pdf",
        "Kestrel Print Ltd": lambda n: f"invoice-{n.replace('/', '-')}.pdf",
        "Harbourside Coffee Ltd": lambda n: f"HC_{n.split('-')[1]}_harbourside.pdf",
        "Summitstack Hosting LLC": lambda n: f"summitstack-{n.lower()}.pdf",
    }
    for vendor in VENDORS:
        for k in range(4):
            counters[vendor.name] += rng.randint(1, 9)
            number = f"{vendor.prefix}{counters[vendor.name]:04d}"
            issued = date(2026, 9, 1) + timedelta(days=21 * k + rng.randint(0, 18))
            due = issued + timedelta(days=rng.choice([14, 30]))
            inv = Invoice(file_styles[vendor.name](number), vendor, number, issued, due)

            if vendor.layout == "saas":
                server = rng.randint(1, 3)
                storage = Decimal(rng.randint(200, 900))
                bandwidth = Decimal(rng.randint(8, 30) * 100)
                items = [(vendor.products[0][0], Decimal(server), vendor.products[0][1]),
                         (vendor.products[1][0], Decimal(1), vendor.products[1][1]),
                         (vendor.products[2][0], Decimal(1), vendor.products[2][1]),
                         (vendor.products[3][0], storage, vendor.products[3][1]),
                         (vendor.products[4][0], bandwidth, vendor.products[4][1])]
                if k == 2:
                    items.append(("Loyalty discount", Decimal(1), Decimal("-25.00")))
            else:
                count = 34 if (vendor.name == "Harbourside Coffee Ltd" and k == 2) else rng.randint(2, 6)
                items = []
                for i in range(count):
                    desc, price = vendor.products[i % len(vendor.products)] if count > len(vendor.products) \
                        else rng.choice(vendor.products)
                    if count > len(vendor.products) and i >= len(vendor.products):
                        desc = f"{desc} (delivery {i // len(vendor.products) + 1})"
                    if any(desc == d for d, _, _ in items):
                        continue
                    items.append((desc, Decimal(rng.randint(1, 12)), price))

            for desc, q, unit in items:
                inv.lines.append((desc, q, unit, (q * unit).quantize(CENT, ROUND_HALF_UP)))
            inv.subtotal = sum((a for *_, a in inv.lines), Decimal("0"))
            inv.tax = (inv.subtotal * vendor.tax_rate).quantize(CENT, ROUND_HALF_UP)
            inv.total = inv.subtotal + inv.tax
            invoices.append(inv)

    by_vendor = {v.name: [i for i in invoices if i.vendor is v] for v in VENDORS}
    # a supplier typo: the printed total is $10 too high
    wrong = by_vendor["Brightline Office Supply"][2]
    wrong.total += Decimal("10.00")
    wrong.expected_checks.append("total")
    # two scanned invoices (paper invoices put through an office scanner)
    for inv in (by_vendor["Brightline Office Supply"][3], by_vendor["Kestrel Print Ltd"][1]):
        inv.scanned = True
        inv.file = f"scan_{inv.issued:%Y%m%d}_{rng.randint(100, 999)}.pdf"
        inv.expected_checks.append("scanned")
    # one Harbourside invoice has no due date ("payment on delivery")
    by_vendor["Harbourside Coffee Ltd"][3].due = None
    # the same Pinecrest invoice arrived twice (forwarded e-mail)
    original = by_vendor["Pinecrest IT Services"][0]
    copy = Invoice(original.file.replace(".pdf", " (1).pdf"), original.vendor, original.number, original.issued,
                   original.due, list(original.lines), original.subtotal, original.tax, original.total,
                   expected_checks=["duplicate"])
    invoices.insert(invoices.index(original) + 1, copy)
    invoices.remove(by_vendor["Summitstack Hosting LLC"][3])  # keep the set at 20 files
    return invoices


# ---------------------------------------------------------------- drawing

class Pdf:
    def __init__(self, path_or_buffer, pagesize) -> None:
        self.c = canvas.Canvas(path_or_buffer, pagesize=pagesize, invariant=1)
        self.w, self.h = pagesize

    def text(self, x: float, y: float, s: str, size: float = 9.5, bold: bool = False, right: bool = False) -> None:
        self.c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        (self.c.drawRightString if right else self.c.drawString)(x, y, s)

    def rule(self, y: float) -> None:
        self.c.setLineWidth(0.6)
        self.c.line(50, y, self.w - 50, y)


def draw_header(pdf: Pdf, inv: Invoice) -> float:
    v, h, cur = inv.vendor, pdf.h, inv.vendor.currency
    name = v.printed_name or v.name
    pdf.text(50, h - 60, name, 17, bold=True)
    pdf.text(50, h - 78, v.contact[0], 9)
    pdf.text(50, h - 91, v.contact[1], 9)
    due = date_text(inv.due, v.date_style) if inv.due else None

    if v.layout == "classic":
        pdf.text(50, h - 128, "INVOICE", 20, bold=True)
        number_label = "Invoice #:" if v.date_style == "us_slash" else "Invoice Number:"
        left = ["Bill To:", *BILL_TO]
        right = [f"{number_label} {inv.number}", f"Invoice Date: {date_text(inv.issued, v.date_style)}",
                 f"Due Date: {due}" if due else "", f"Currency: {cur}"]
    elif v.layout == "uk":
        pdf.text(50, h - 128, "Tax invoice", 18, bold=True)
        left = ["Invoice to:", f"{BILL_TO[0]} Ltd", *BILL_TO[1:]]
        right = [f"Invoice No. {inv.number}", f"Date: {date_text(inv.issued, v.date_style)}",
                 f"Payment due: {due}" if due else "Payment: on delivery", "Terms: net 30 days"]
    else:
        pdf.text(50, h - 128, "Invoice", 20, bold=True)
        left = ["Customer", *BILL_TO]
        right = [f"Invoice Number {inv.number}", f"Issued {date_text(inv.issued, v.date_style)}",
                 f"Due {due}", "Billing period: monthly"]
    y = h - 160
    for i in range(max(len(left), len(right))):
        if i < len(left):
            pdf.text(50, y, left[i], 9.5, bold=(i == 0))
        if i < len(right) and right[i]:
            pdf.text(340, y, right[i], 9.5)
        y -= 15
    return y - 15


TABLE_HEADERS = {"classic": ("Description", "Qty", "Unit Price", "Amount"),
                 "uk": ("Item", "Qty", "Price", "Total"),
                 "saas": ("Service", "Quantity", "Rate", "Amount")}


def draw_table_header(pdf: Pdf, layout: str, y: float) -> float:
    a, b, c_, d = TABLE_HEADERS[layout]
    pdf.rule(y + 12)
    pdf.text(50, y, a, 9.5, bold=True)
    pdf.text(360, y, b, 9.5, bold=True, right=True)
    pdf.text(450, y, c_, 9.5, bold=True, right=True)
    pdf.text(pdf.w - 50, y, d, 9.5, bold=True, right=True)
    pdf.rule(y - 5)
    return y - 20


def draw_invoice(inv: Invoice, target) -> None:
    v, cur = inv.vendor, inv.vendor.currency
    pdf = Pdf(target, A4 if cur == "GBP" else LETTER)
    pages = 2 if len(inv.lines) > 25 else 1
    page = 1
    y = draw_table_header(pdf, v.layout, draw_header(pdf, inv))
    for desc, q, unit, amount in inv.lines:
        if y < 130:
            pdf.text(pdf.w - 50, 40, f"Page {page} of {pages}", 8, right=True)
            pdf.c.showPage()
            page += 1
            pdf.text(50, pdf.h - 60, f"{v.printed_name or v.name}  |  Invoice {inv.number} (continued)", 11, bold=True)
            y = draw_table_header(pdf, v.layout, pdf.h - 100)
        pdf.text(50, y, desc)
        pdf.text(360, y, qty_text(q), right=True)
        pdf.text(450, y, money(unit, cur), right=True)
        pdf.text(pdf.w - 50, y, money(amount, cur), right=True)
        y -= 16

    pdf.rule(y + 8)
    y -= 10
    labels = {"classic": ("Subtotal", v.tax_label, "Total"),
              "uk": ("Net amount", v.tax_label, "Amount due"),
              "saas": ("Subtotal", v.tax_label, f"Total due ({cur})")}[v.layout]
    for label, value in zip(labels, (inv.subtotal, inv.tax, inv.total)):
        bold = value is inv.total
        pdf.text(340, y, label, 10 if bold else 9.5, bold=bold)
        pdf.text(pdf.w - 50, y, money(value, cur), 10 if bold else 9.5, bold=bold, right=True)
        y -= 16
    pdf.text(50, 70, "Payment by bank transfer. Please quote the invoice number. Thank you for your business.", 8)
    if pages > 1:
        pdf.text(pdf.w - 50, 40, f"Page {page} of {pages}", 8, right=True)
    pdf.c.showPage()
    pdf.c.save()


def draw_scanned(inv: Invoice, path: Path, rng: random.Random) -> None:
    """Draw the invoice, turn it into a slightly rotated grey image and save that image as a PDF."""
    import pypdfium2 as pdfium
    from PIL import Image, ImageFilter

    buffer = io.BytesIO()
    draw_invoice(inv, buffer)
    doc = pdfium.PdfDocument(buffer.getvalue())
    image = doc[0].render(scale=1.4).to_pil().convert("L")
    doc.close()
    angle = rng.choice([-1, 1]) * rng.uniform(0.4, 0.9)
    image = image.rotate(angle, expand=False, fillcolor=255, resample=Image.BICUBIC)
    image = image.point(lambda p: 235 if p > 235 else p).filter(ImageFilter.GaussianBlur(0.6))
    png = io.BytesIO()
    image.save(png, format="PNG", optimize=True)
    png.seek(0)

    size = A4 if inv.vendor.currency == "GBP" else LETTER
    c = canvas.Canvas(str(path), pagesize=size, invariant=1)
    c.drawImage(ImageReader(png), 0, 0, width=size[0], height=size[1])
    c.showPage()
    c.save()


def generate(out_dir: Path = OUT_DIR, seed: int = SEED) -> list[dict]:
    """Write the sample invoices and return the true values of each one."""
    rng = random.Random(seed)
    invoices = make_invoices(rng)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    for inv in invoices:
        path = out_dir / inv.file
        if inv.scanned:
            draw_scanned(inv, path, rng)
        else:
            draw_invoice(inv, str(path))
    return [inv.truth() for inv in invoices]


if __name__ == "__main__":
    truth = generate()
    print(f"Created {len(truth)} invoices in {OUT_DIR}")
