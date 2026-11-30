"""Generate 5 made-up bank statements (PDF) for the bank-statement-to-excel demo.

Two fictional banks with two different layouts:
- Fernhill Bank (UK, GBP): Money out / Money in / Balance columns, balance on every row,
  long descriptions wrap onto a second line, 2 pages per month (Sep, Oct, Nov 2026).
- Bluewater Credit Union (US, USD): one signed Amount column, balance only at the end of
  each day, a summary box at the top (Oct, Nov 2026).

Planted problems the script should find:
- Fernhill October: the same card payment was taken twice (possible double charge).
- Bluewater November: page 2 of 3 is missing from the PDF (as if a page was not scanned).

The banks, the account and all merchants are fictional.

Run:  python make_sample_data.py
"""

from __future__ import annotations

import calendar
import random
import shutil
import textwrap
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from reportlab.lib.pagesizes import A4, LETTER
from reportlab.pdfgen import canvas

SEED = 42
OUT_DIR = Path(__file__).resolve().parent / "sample_data" / "statements"
D = Decimal

HOLDER = ["Larkfield Design Studio Ltd", "12 Mill Street, Bristol BS1 4XX"]

UK_RECURRING = [  # (day, description, amount: + money in, - money out)
    (1, "STANDING ORDER MILL STREET PROPERTIES RENT", D("-1450.00")),
    (3, "DIRECT DEBIT CLOUDDESK SUBSCRIPTION", D("-36.00")),
    (5, "CARD PAYMENT TO PIXELFORGE SOFTWARE ANNUAL PLAN MONTHLY INSTALMENT", D("-52.80")),
    (15, "DIRECT DEBIT BRISTOL ENERGY CO-OP", D("-118.40")),
    (28, "BACS PAYROLL BATCH", D("-4860.00")),
    (30, "ACCOUNT FEE", D("-8.50")),
]
UK_CARD = [("CARD PAYMENT TO HARBOURSIDE COFFEE LTD", 18, 90), ("CARD PAYMENT TO KESTREL PRINT LTD", 40, 400),
           ("CARD PAYMENT TO CITYRAIL TICKETS", 12, 160), ("CARD PAYMENT TO MILLBROOK STATIONERS", 6, 55),
           ("CARD PAYMENT TO NORTHQUAY COURIERS SAME DAY DELIVERY", 9, 48),
           ("CARD PAYMENT TO TAXIFLOW", 8, 35)]
UK_CLIENTS = ["ORCHARD & VALE LTD", "BRAMBLE DIGITAL LTD", "COPPERLEAF HOTELS LTD", "WESTGATE DENTAL CARE"]

US_RECURRING = [
    (2, "ACH DEBIT SUMMITSTACK HOSTING", D("-406.43")),
    (6, "ACH DEBIT PINECREST IT SERVICES", D("-525.01")),
    (20, "WIRE FEE", D("-15.00")),
    (25, "MONTHLY SERVICE FEE", D("-12.00")),
]
US_CARD = [("POS PURCHASE BRIGHTLINE OFFICE SUPPLY NEW YORK NY", 20, 180), ("POS PURCHASE GREENLEAF CAFE SEATTLE WA", 6, 40),
           ("ONLINE PURCHASE SKYPORT AIRLINES", 180, 520), ("POS PURCHASE HARBORVIEW HOTEL", 140, 380),
           ("ONLINE PURCHASE PIXELFORGE SOFTWARE", 20, 60)]
US_CLIENTS = ["MAPLEWOOD STUDIOS INC", "BLUE HERON MEDIA LLC", "TRAILHEAD OUTFITTERS"]


@dataclass
class Row:
    day: date
    description: str
    amount: Decimal                # + in, - out
    balance: Decimal | None = None   # what the statement prints
    printed: bool = True           # False = on a page that is missing from the PDF


@dataclass
class Statement:
    file: str
    bank: str
    currency: str
    account: str
    start: date
    end: date
    opening: Decimal
    rows: list[Row] = field(default_factory=list)
    expected_checks: list[str] = field(default_factory=list)

    @property
    def closing(self) -> Decimal:
        return self.opening + sum((r.amount for r in self.rows), D("0"))

    def truth(self) -> dict:
        return {
            "file": self.file, "bank": self.bank, "currency": self.currency, "account": self.account,
            "start": self.start, "end": self.end, "opening": float(self.opening), "closing": float(self.closing),
            "rows": [(r.day, r.description, float(r.amount), None if r.balance is None else float(r.balance))
                     for r in self.rows if r.printed],
            "expected_checks": list(self.expected_checks),
        }


def money_amount(rng: random.Random, low: int, high: int) -> Decimal:
    return D(rng.randint(low * 100, high * 100)) / 100


def month_rows(rng: random.Random, year: int, month: int, recurring, card, clients, card_count, client_count) -> list[Row]:
    last = calendar.monthrange(year, month)[1]
    rows = [Row(date(year, month, min(day, last)), desc, amount) for day, desc, amount in recurring]
    for _ in range(card_count):
        desc, low, high = rng.choice(card)
        rows.append(Row(date(year, month, rng.randint(1, last)), desc, -money_amount(rng, low, high)))
    for _ in range(client_count):
        client = rng.choice(clients)
        rows.append(Row(date(year, month, rng.randint(1, last)),
                        f"PAYMENT FROM {client} REF INV {rng.randint(2200, 2399)}",
                        money_amount(rng, 900, 3800)))
    rows.sort(key=lambda r: (r.day, -r.amount))  # money in first on the same day, as many banks print it
    return rows


def set_balances(st: Statement, end_of_day_only: bool) -> None:
    balance = st.opening
    for i, row in enumerate(st.rows):
        balance += row.amount
        last_of_day = i + 1 == len(st.rows) or st.rows[i + 1].day != row.day
        row.balance = balance if (last_of_day or not end_of_day_only) else None


def make_statements(rng: random.Random) -> list[Statement]:
    statements = []
    opening = D("8412.50")
    for month in (9, 10, 11):
        last = calendar.monthrange(2026, month)[1]
        st = Statement(f"Fernhill_statement_2026-{month:02d}.pdf", "Fernhill Bank", "GBP", "4821",
                       date(2026, month, 1), date(2026, month, last), opening)
        st.rows = month_rows(rng, 2026, month, UK_RECURRING, UK_CARD, UK_CLIENTS, card_count=24, client_count=5)
        if month == 10:  # the same card payment taken twice
            first = next(r for r in st.rows if r.description.endswith("KESTREL PRINT LTD"))
            st.rows.insert(st.rows.index(first) + 1, Row(first.day, first.description, first.amount))
            st.expected_checks.append("duplicate")
        set_balances(st, end_of_day_only=False)
        statements.append(st)
        opening = st.closing

    opening = D("5210.44")
    for month in (10, 11):
        last = calendar.monthrange(2026, month)[1]
        st = Statement(f"bluewater_checking_{calendar.month_abbr[month].lower()}2026.pdf", "Bluewater Credit Union",
                       "USD", "7730", date(2026, month, 1), date(2026, month, last), opening)
        st.rows = month_rows(rng, 2026, month, US_RECURRING, US_CARD, US_CLIENTS,
                             card_count=36 if month == 11 else 20, client_count=6 if month == 11 else 4)
        set_balances(st, end_of_day_only=True)
        statements.append(st)
        opening = st.closing
    return statements


# ---------------------------------------------------------------- drawing

def fmt(value: Decimal, signed: bool = False) -> str:
    text = f"{abs(value):,.2f}"
    return f"-{text}" if signed and value < 0 else text


def text(c, x, y, s, size=9, bold=False, right=False):
    c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    (c.drawRightString if right else c.drawString)(x, y, s)


def rule(c, x0, x1, y):
    c.setLineWidth(0.5)
    c.line(x0, y, x1, y)


def draw_fernhill(st: Statement, path: Path) -> None:
    c = canvas.Canvas(str(path), pagesize=A4, invariant=1)
    w, h = A4
    period = f"Statement period: {st.start.day} {st.start:%B %Y} to {st.end.day} {st.end:%B %Y}"
    # each row: (date text, description lines, out, in, balance)
    table = [(f"{st.start:%d %b}", ["Balance brought forward"], "", "", fmt(st.opening))]
    for r in st.rows:
        table.append((f"{r.day:%d %b}", textwrap.wrap(r.description, 38),
                      fmt(r.amount) if r.amount < 0 else "", fmt(r.amount) if r.amount > 0 else "", fmt(r.balance)))
    table.append((f"{st.end:%d %b}", ["Balance carried forward"], "", "", fmt(st.closing)))

    pages, page, current = [], [], 0
    for row in table:  # split rows into pages by height
        height = 13 * len(row[1]) + 3
        if current + height > (470 if not pages else 640):
            pages.append(page)
            page, current = [], 0
        page.append(row)
        current += height
    pages.append(page)

    for n, rows in enumerate(pages, start=1):
        if n == 1:
            text(c, 50, h - 60, "Fernhill Bank", 18, bold=True)
            text(c, w - 50, h - 60, "Business Current Account", 11, right=True)
            text(c, 50, h - 100, HOLDER[0], 10, bold=True)
            text(c, 50, h - 114, HOLDER[1])
            text(c, 330, h - 100, f"Account number ending {st.account}")
            text(c, 330, h - 114, period)
            issued = st.end + timedelta(days=1)
            text(c, 330, h - 128, f"Statement date: {issued.day} {issued:%B %Y}")
            y = h - 190
        else:
            text(c, 50, h - 60, f"Fernhill Bank | Account ending {st.account} | {period}", 9, bold=True)
            y = h - 100
        rule(c, 50, w - 50, y + 12)
        for x, label, right in ((50, "Date", False), (100, "Description", False), (400, "Money out", True),
                                (472, "Money in", True), (w - 50, "Balance", True)):
            text(c, x, y, label, 9, bold=True, right=right)
        rule(c, 50, w - 50, y - 5)
        y -= 20
        for day, desc_lines, out, inn, bal in rows:
            text(c, 50, y, day)
            text(c, 400, y, out, right=True)
            text(c, 472, y, inn, right=True)
            text(c, w - 50, y, bal, right=True)
            for i, part in enumerate(desc_lines):
                text(c, 100, y - 13 * i, part)
            y -= 13 * len(desc_lines) + 3
        text(c, 50, 50, "Fernhill Bank is a fictional bank made for a software demo. All figures are invented.", 7)
        text(c, w - 50, 50, f"Page {n} of {len(pages)}", 8, right=True)
        c.showPage()
    c.save()


def draw_bluewater(st: Statement, path: Path, skip_page: int | None = None) -> None:
    c = canvas.Canvas(str(path), pagesize=LETTER, invariant=1)
    w, h = LETTER
    per_page = 22
    chunks = [st.rows[i:i + per_page] for i in range(0, len(st.rows), per_page)]
    money_in = sum((r.amount for r in st.rows if r.amount > 0), D("0"))
    money_out = sum((-r.amount for r in st.rows if r.amount < 0), D("0"))
    for n, rows in enumerate(chunks, start=1):
        if n == skip_page:
            for r in rows:
                r.printed = False
            continue
        text(c, 50, h - 55, "Bluewater Credit Union", 17, bold=True)
        text(c, w - 50, h - 55, "Business Checking Statement", 11, right=True)
        text(c, 50, h - 80, f"Account ending in {st.account}")
        text(c, w - 50, h - 80, f"Statement Period {st.start:%m/%d/%Y} - {st.end:%m/%d/%Y}", right=True)
        y = h - 110
        if n == 1:
            text(c, 50, y, HOLDER[0], 10, bold=True)
            text(c, 50, y - 14, HOLDER[1])
            summary = [("Beginning Balance", st.opening), ("Deposits and Credits", money_in),
                       ("Withdrawals and Debits", money_out), ("Ending Balance", st.closing)]
            for i, (label, value) in enumerate(summary):
                text(c, 330, y - 14 * i, label, 9, bold=(i in (0, 3)))
                text(c, w - 50, y - 14 * i, f"${value:,.2f}", 9, bold=(i in (0, 3)), right=True)
            y -= 90
        rule(c, 50, w - 50, y + 12)
        for x, label, right in ((50, "Date", False), (95, "Description", False), (470, "Amount", True),
                                (w - 50, "Balance", True)):
            text(c, x, y, label, 9, bold=True, right=right)
        rule(c, 50, w - 50, y - 5)
        y -= 20
        for r in rows:
            text(c, 50, y, f"{r.day:%m/%d}")
            text(c, 95, y, r.description)
            text(c, 470, y, fmt(r.amount, signed=True), right=True)
            if r.balance is not None:
                text(c, w - 50, y, fmt(r.balance), right=True)
            y -= 17
        text(c, 50, 45, "Bluewater Credit Union is fictional and made for a software demo.", 7)
        text(c, w - 50, 45, f"Page {n} of {len(chunks)}", 8, right=True)
        c.showPage()
    c.save()


def generate(out_dir: Path = OUT_DIR, seed: int = SEED) -> list[dict]:
    """Write the sample statements and return what each one contains (used by the tests)."""
    rng = random.Random(seed)
    statements = make_statements(rng)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    for st in statements:
        if st.bank == "Fernhill Bank":
            draw_fernhill(st, out_dir / st.file)
        else:
            missing = 2 if st.start.month == 11 else None
            if missing:
                st.expected_checks += ["missing_page", "balance"]
            draw_bluewater(st, out_dir / st.file, skip_page=missing)
    return [st.truth() for st in statements]


if __name__ == "__main__":
    truth = generate()
    print(f"Created {len(truth)} statements in {OUT_DIR}")
