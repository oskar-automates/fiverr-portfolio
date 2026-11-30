"""invoice-pdf-to-excel: read a folder of supplier invoices (PDF) into one checked Excel file.

What it does:
  1. reads every PDF in the input folder (text PDFs, several layouts, one or more pages),
  2. finds the vendor, invoice number, dates, currency, line items, subtotal, tax and total,
  3. checks the numbers (lines x price, lines vs subtotal, subtotal + tax vs total), finds
     duplicates and scanned PDFs, and marks every field it is not sure about,
  4. writes output/invoices.xlsx (Invoices, Line items, Totals by vendor), two CSV files
     and output/extraction_report.md.

Run:  python main.py            (uses config.json next to this file)
      python main.py --config my_config.json
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIELDS = ["invoice_number", "invoice_date", "due_date", "subtotal", "tax", "total"]
REQUIRED = ["vendor", "invoice_number", "invoice_date", "total"]
EXCEL_NAME = "invoices.xlsx"
INVOICES_CSV = "invoices.csv"
LINES_CSV = "line_items.csv"
REPORT_NAME = "extraction_report.md"

SYMBOLS = {"$": "USD", "£": "GBP", "€": "EUR"}
MONEY = r"\(?-?[$£€]?-?\d{1,3}(?:,\d{3})*(?:\.\d{2})\)?(?![\d%])"
MONEY_RE = re.compile(rf"(?<![\w.,]){MONEY}")
ITEM_RE = re.compile(rf"^(?P<desc>.+?)\s+(?P<qty>-?\d[\d,]*(?:\.\d+)?)\s+(?P<unit>{MONEY})\s+(?P<amount>{MONEY})\s*$")
CODE_RE = re.compile(r"\b(USD|GBP|EUR)\b")
MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec|january|february|march|april|june|july|august|" \
         "september|october|november|december"
DATE_PATTERNS = [
    (re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b"), "iso"),
    (re.compile(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})\b"), "numeric"),
    (re.compile(rf"\b({MONTHS})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b", re.I), "month_day"),
    (re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({MONTHS})\.?,?\s+(\d{{4}})\b", re.I), "day_month"),
]
TITLES = {"file": "File", "vendor": "Vendor", "invoice_number": "Invoice number", "invoice_date": "Invoice date",
          "due_date": "Due date", "currency": "Currency", "subtotal": "Subtotal", "tax": "Tax", "total": "Total",
          "lines": "Line items", "pages": "Pages", "status": "Status", "check": "Check"}


class ExtractError(Exception):
    """A problem the user can fix (missing folder, broken config...). Shown without a traceback."""


@dataclass
class Invoice:
    file: str
    pages: int = 0
    vendor: str | None = None
    currency: str | None = None
    values: dict = field(default_factory=dict)
    lines: list[dict] = field(default_factory=list)
    checks: list[tuple[str, str]] = field(default_factory=list)  # (field, message)
    scanned: bool = False

    def flag(self, field_name: str, message: str) -> None:
        self.checks.append((field_name, message))

    @property
    def status(self) -> str:
        return "Check" if self.checks else "OK"


# ---------------------------------------------------------------- config

def load_config(path: str | Path) -> dict:
    path = Path(path).resolve()
    if not path.exists():
        raise ExtractError(f"Config file not found: {path}")
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ExtractError(f"{path.name} is not valid JSON (line {e.lineno}): {e.msg}") from None

    labels = cfg.get("labels") or {}
    unknown = set(labels) - set(FIELDS)
    if unknown:
        raise ExtractError(f"'labels' has unknown field(s) {sorted(unknown)}. Allowed: {', '.join(FIELDS)}.")
    missing = [f for f in ("invoice_number", "invoice_date", "total") if not labels.get(f)]
    if missing:
        raise ExtractError(f"'labels' needs at least one label for: {', '.join(missing)}.")
    for name, values in labels.items():
        if not isinstance(values, list) or not all(isinstance(v, str) and v.strip() for v in values):
            raise ExtractError(f"'labels' → '{name}' must be a list of words, e.g. [\"Invoice No.\"].")

    for key, order in (cfg.get("date_order") or {}).items():
        if order not in ("month_first", "day_first"):
            raise ExtractError(f"'date_order' → '{key}' must be 'month_first' or 'day_first' (got '{order}').")
    cfg.setdefault("date_order", {})
    cfg["default_currency"] = str(cfg.get("default_currency", "USD")).upper()
    cfg.setdefault("known_vendors", [])
    cfg["tolerance"] = Decimal(str(cfg.get("tolerance", 0.01)))
    cfg.setdefault("limits", {"max_pages": 50})
    cfg["input_dir"] = (path.parent / cfg.get("input_dir", "sample_data/invoices")).resolve()
    cfg["output_dir"] = (path.parent / cfg.get("output_dir", "output")).resolve()
    return cfg


# ---------------------------------------------------------------- parsing single values

def parse_money(text: str) -> Decimal | None:
    """'$1,234.50' -> 1234.50, '-£25.00' or '(25.00)' -> -25.00. None if it is not an amount."""
    text = text.strip()
    negative = text.startswith("(") and text.endswith(")") or "-" in text
    digits = re.sub(r"[^\d.]", "", text)
    try:
        value = Decimal(digits)
    except InvalidOperation:
        return None
    return -value if negative else value


def find_money(text: str) -> list[Decimal]:
    return [v for v in (parse_money(m.group()) for m in MONEY_RE.finditer(text)) if v is not None]


def currency_of(text: str) -> str | None:
    for symbol, code in SYMBOLS.items():
        if symbol in text:
            return code
    return None


def parse_date(text: str, order: str = "month_first") -> date | None:
    """First date found in the text. Numeric dates like 03/04/2026 follow `order`."""
    found = []
    for pattern, kind in DATE_PATTERNS:
        for m in pattern.finditer(text):
            found.append((m.start(), kind, m.groups()))
    for _, kind, g in sorted(found):
        try:
            if kind == "iso":
                return date(int(g[0]), int(g[1]), int(g[2]))
            if kind == "numeric":
                a, b, year = int(g[0]), int(g[1]), int(g[2])
                month, day = (a, b) if order == "month_first" else (b, a)
                return date(year, month, day)
            if kind == "month_day":
                return datetime.strptime(f"{g[0][:3]} {g[1]} {g[2]}", "%b %d %Y").date()
            return datetime.strptime(f"{g[1][:3]} {g[0]} {g[2]}", "%b %d %Y").date()
        except ValueError:
            continue
    return None


# ---------------------------------------------------------------- reading one PDF

def read_pdf(path: Path) -> tuple[list[str], int]:
    """Return (text lines of all pages, page count). Empty list = no text layer (scanned)."""
    import pdfplumber

    try:
        with pdfplumber.open(path) as pdf:
            pages = len(pdf.pages)
            text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    except Exception as e:  # damaged or password-protected files must not stop the whole batch
        raise ValueError(f"cannot open the PDF ({type(e).__name__}). The file may be damaged or "
                         f"password-protected.") from None
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    return [line for line in lines if line], pages


def label_hits(lines: list[str], labels: dict[str, list[str]]) -> dict[str, list[tuple[int, str]]]:
    """For each field, every (line number, text after the label). The longest label wins on overlaps,
    so 'Due Date' is not read as 'Date' and 'Total due' is not read as 'Due'."""
    pairs = sorted(((f, lab) for f, labs in labels.items() for lab in labs), key=lambda p: -len(p[1]))
    hits: dict[str, list[tuple[int, str]]] = {f: [] for f in labels}
    for i, line in enumerate(lines):
        taken: list[tuple[int, int]] = []
        found = []
        for field_name, label in pairs:
            pattern = rf"(?<![A-Za-z]){re.escape(label)}(?![A-Za-z])"
            for m in re.finditer(pattern, line, re.I):
                if any(m.start() < end and start < m.end() for start, end in taken):
                    continue
                taken.append((m.start(), m.end()))
                found.append((m.start(), field_name, line[m.end():].lstrip(" :#.-\t")))
        for _, field_name, value in sorted(found):
            hits[field_name].append((i, value))
    return hits


def extract_invoice(path: Path, cfg: dict) -> Invoice:
    inv = Invoice(file=path.name)
    try:
        lines, inv.pages = read_pdf(path)
    except ValueError as e:
        inv.flag("file", str(e))
        return inv
    if sum(len(line) for line in lines) < 20:
        inv.scanned = True
        inv.flag("file", "scanned PDF (no text layer): type it in by hand or use the OCR add-on")
        return inv

    # vendor: a known supplier name anywhere in the text, otherwise the first line
    text = "\n".join(lines)
    for name in cfg["known_vendors"]:
        if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.I):
            inv.vendor = name
            break
    else:
        inv.vendor = lines[0]
        inv.flag("vendor", f"vendor not in 'known_vendors', first line used: '{lines[0]}'")

    # line items: description, quantity, unit price, amount
    item_rows = set()
    for i, line in enumerate(lines):
        m = ITEM_RE.match(line)
        if not m:
            continue
        item_rows.add(i)
        inv.lines.append({"line": len(inv.lines) + 1, "description": m["desc"],
                          "qty": Decimal(m["qty"].replace(",", "")),
                          "unit_price": parse_money(m["unit"]), "amount": parse_money(m["amount"]), "check": ""})

    # currency: an ISO code in the text, otherwise the money symbol, otherwise the default
    codes = set(CODE_RE.findall(text))
    inv.currency = codes.pop() if len(codes) == 1 else currency_of(text)
    if inv.currency is None:
        inv.currency = cfg["default_currency"]
        inv.flag("currency", f"currency not found, '{inv.currency}' assumed")
    order = cfg["date_order"].get(inv.currency, "month_first")

    meta_lines = [line if i not in item_rows else "" for i, line in enumerate(lines)]
    hits = label_hits(meta_lines, cfg["labels"])
    for name in ("invoice_number", "invoice_date", "due_date"):
        for _, value in hits.get(name, []):
            if name == "invoice_number":
                token = value.split(" ")[0].strip(".,;") if value else ""
                if re.search(r"\d", token):
                    inv.values[name] = token
                    break
            else:
                parsed = parse_date(value, order)
                if parsed:
                    inv.values[name] = parsed
                    break
                if re.search(r"\d", value):
                    inv.flag(name, f"{TITLES[name].lower()} not recognised: '{value}'")
                    break
    for name in ("subtotal", "tax", "total"):  # totals are at the end: use the last line with an amount
        for _, value in reversed(hits.get(name, [])):
            amounts = find_money(value)
            if amounts:
                inv.values[name] = amounts[-1]
                break

    check_numbers(inv, cfg["tolerance"])
    return inv


# ---------------------------------------------------------------- checks

def check_numbers(inv: Invoice, tol: Decimal) -> None:
    v = inv.values
    for name in REQUIRED:
        if name != "vendor" and v.get(name) is None and not any(f == name for f, _ in inv.checks):
            inv.flag(name, f"{TITLES[name].lower()} not found")

    for line in inv.lines:
        expected = (line["qty"] * line["unit_price"]).quantize(Decimal("0.01"))
        if abs(expected - line["amount"]) > tol:
            line["check"] = f"{line['qty']} x {line['unit_price']} = {expected}, line says {line['amount']}"
            inv.flag("lines", f"line {line['line']}: {line['check']}")
    if not inv.lines:
        inv.flag("lines", "no line items found")

    lines_sum = sum((line["amount"] for line in inv.lines), Decimal("0"))
    subtotal, tax, total = v.get("subtotal"), v.get("tax"), v.get("total")
    if subtotal is None and inv.lines and total is not None and tax is not None:
        inv.flag("subtotal", "subtotal not found")
    if subtotal is not None and inv.lines and abs(lines_sum - subtotal) > tol:
        inv.flag("subtotal", f"line items add up to {lines_sum}, subtotal says {subtotal}")
    if subtotal is not None and total is not None:
        if tax is None and abs(subtotal - total) <= tol:
            v["tax"] = tax = Decimal("0.00")  # no tax line and nothing missing
        if tax is None:
            inv.flag("tax", "tax not found and subtotal is not equal to total")
        elif abs(subtotal + tax - total) > tol:
            inv.flag("total", f"subtotal + tax = {subtotal + tax}, total says {total}")
    due, issued = v.get("due_date"), v.get("invoice_date")
    if due and issued and due < issued:
        inv.flag("due_date", "due date is before the invoice date")


def mark_duplicates(invoices: list[Invoice]) -> None:
    seen: dict[tuple[str, str], str] = {}
    for inv in invoices:
        number = inv.values.get("invoice_number")
        if not number or not inv.vendor:
            continue
        key = (inv.vendor.lower(), number.lower())
        if key in seen:
            inv.flag("invoice_number", f"duplicate of {seen[key]} (same vendor and invoice number)")
        else:
            seen[key] = inv.file


# ---------------------------------------------------------------- output

def invoice_row(inv: Invoice) -> dict:
    v = inv.values
    return {"file": inv.file, "vendor": inv.vendor, "invoice_number": v.get("invoice_number"),
            "invoice_date": v.get("invoice_date"), "due_date": v.get("due_date"),
            "currency": inv.currency, "subtotal": v.get("subtotal"), "tax": v.get("tax"), "total": v.get("total"),
            "lines": len(inv.lines), "pages": inv.pages, "status": inv.status,
            "check": "; ".join(message for _, message in inv.checks)}


def line_rows(invoices: list[Invoice]) -> list[dict]:
    rows = []
    for inv in invoices:
        for line in inv.lines:
            rows.append({"File": inv.file, "Vendor": inv.vendor, "Invoice number": inv.values.get("invoice_number"),
                         "Line": line["line"], "Description": line["description"], "Qty": line["qty"],
                         "Unit price": line["unit_price"], "Amount": line["amount"], "Check": line["check"]})
    return rows


def vendor_totals(invoices: list[Invoice]) -> list[dict]:
    totals: dict[tuple[str, str], dict] = {}
    for inv in invoices:
        if inv.values.get("total") is None or any("duplicate" in m for _, m in inv.checks):
            continue
        key = (inv.vendor, inv.currency)
        row = totals.setdefault(key, {"Vendor": inv.vendor, "Currency": inv.currency, "Invoices": 0,
                                      "Subtotal": Decimal("0"), "Tax": Decimal("0"), "Total": Decimal("0")})
        row["Invoices"] += 1
        for name in ("subtotal", "tax", "total"):
            row[name.title()] += inv.values.get(name) or Decimal("0")
    return sorted(totals.values(), key=lambda r: (r["Currency"], r["Vendor"]))


def _excel_value(value):
    return float(value) if isinstance(value, Decimal) else value


def write_excel(path: Path, invoices: list[Invoice]) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    header_font, header_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="2F5597")
    check_fill = PatternFill("solid", fgColor="FFF2CC")
    ok_font, check_font = Font(color="2E7D32", bold=True), Font(color="C55A11", bold=True)
    money_cols = {"Subtotal", "Tax", "Total", "Unit price", "Amount"}

    def sheet(ws, headers: list[str], rows: list[list], widths: dict[str, int] | None = None) -> None:
        ws.append(headers)
        for cell in ws[1]:
            cell.font, cell.fill = header_font, header_fill
        for row in rows:
            ws.append([_excel_value(v) for v in row])
        for col, name in enumerate(headers, start=1):
            letter = get_column_letter(col)
            longest = max([len(name)] + [len(str(r[col - 1])) for r in rows if r[col - 1] is not None])
            ws.column_dimensions[letter].width = min((widths or {}).get(name, longest + 2), 70)
            for cell in ws[letter][1:]:
                if name in money_cols:
                    cell.number_format = "#,##0.00"
                elif isinstance(cell.value, (date, datetime)):
                    cell.number_format = "YYYY-MM-DD"
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions

    wb = Workbook()
    ws = wb.active
    ws.title = "Invoices"
    keys = list(TITLES)
    sheet(ws, [TITLES[k] for k in keys], [[invoice_row(inv)[k] for k in keys] for inv in invoices],
          {"Check": 70})
    for r, inv in enumerate(invoices, start=2):
        status = ws.cell(row=r, column=keys.index("status") + 1)
        status.font = check_font if inv.checks else ok_font
        ws.cell(row=r, column=keys.index("check") + 1).alignment = Alignment(wrap_text=True, vertical="top")
        for field_name, _ in inv.checks:  # mark the cells a person should look at
            column = keys.index(field_name) + 1 if field_name in keys else 1
            ws.cell(row=r, column=column).fill = check_fill

    rows = line_rows(invoices)
    headers = ["File", "Vendor", "Invoice number", "Line", "Description", "Qty", "Unit price", "Amount", "Check"]
    ws2 = wb.create_sheet("Line items")
    sheet(ws2, headers, [[row[h] for h in headers] for row in rows])
    for r, row in enumerate(rows, start=2):
        if row["Check"]:
            ws2.cell(row=r, column=headers.index("Amount") + 1).fill = check_fill

    totals = vendor_totals(invoices)
    headers = ["Vendor", "Currency", "Invoices", "Subtotal", "Tax", "Total"]
    sheet(wb.create_sheet("Totals by vendor"), headers, [[row[h] for h in headers] for row in totals])
    try:
        wb.save(path)
    except PermissionError:
        raise ExtractError(f"Cannot write {path.name}. Is it open in Excel? Close it and run again.") from None


def write_csv(path: Path, headers: list[str], rows: list[list]) -> None:
    try:
        with path.open("w", newline="", encoding="utf-8-sig") as f:  # utf-8-sig: Excel shows £ and € correctly
            writer = csv.writer(f)
            writer.writerow(headers)
            for row in rows:
                writer.writerow(["" if v is None else v.isoformat() if isinstance(v, date) else v for v in row])
    except PermissionError:
        raise ExtractError(f"Cannot write {path.name}. Is it open in Excel? Close it and run again.") from None


def write_report(path: Path, invoices: list[Invoice], stats: dict) -> None:
    ok = [inv for inv in invoices if not inv.checks]
    lines = ["# Extraction report", "", "## Summary", "", "| | Count |", "|---|---:|",
             f"| PDF files read | {stats['files']} |", f"| Pages | {stats['pages']} |",
             f"| Line items | {sum(len(inv.lines) for inv in invoices)} |",
             f"| Invoices OK | {len(ok)} |", f"| **Invoices to check** | **{len(invoices) - len(ok)}** |", "",
             "## Invoices to check", ""]
    flagged = [inv for inv in invoices if inv.checks]
    lines += [f"- `{inv.file}`: {'; '.join(m for _, m in inv.checks)}" for inv in flagged] or ["Nothing to check."]
    lines += ["", "In `invoices.xlsx` these rows have Status = Check, and the cells to look at are yellow.", "",
              "## Spot check", "",
              "Even when every number adds up, compare about 10% of the OK invoices with the PDF by eye:", ""]
    sample = random.Random(42).sample(ok, max(1, round(len(ok) / 10))) if ok else []
    lines += [f"- [ ] `{inv.file}`" for inv in sorted(sample, key=lambda i: i.file)] or ["- (no OK invoices)"]
    lines += ["", "## Warnings", ""]
    lines += [f"- {w}" for w in stats["warnings"]] or ["None."]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- main flow

def _file_order(path: Path) -> tuple[str, bool, str]:
    """Sort by name, but put 'invoice.pdf' before its copy 'invoice (1).pdf', so the copy is the duplicate."""
    base = re.sub(r"\s*\(\d+\)$", "", path.stem)
    return base.lower(), base != path.stem, path.name.lower()


def run(cfg: dict) -> dict:
    folder: Path = cfg["input_dir"]
    if not folder.is_dir():
        raise ExtractError(f"Input folder not found: {folder}. Set 'input_dir' in config.json.")
    files = sorted((p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"), key=_file_order)
    if not files:
        raise ExtractError(f"No PDF files in {folder}. Put the invoices there or change 'input_dir'.")

    invoices = [extract_invoice(path, cfg) for path in files]
    mark_duplicates(invoices)
    stats = {"files": len(files), "pages": sum(inv.pages for inv in invoices), "warnings": []}
    max_pages = cfg["limits"].get("max_pages")
    if max_pages and stats["pages"] > max_pages:
        stats["warnings"].append(f"{stats['pages']} pages exceeds the package limit of {max_pages} pages.")

    out_dir: Path = cfg["output_dir"]
    out_dir.mkdir(parents=True, exist_ok=True)
    write_excel(out_dir / EXCEL_NAME, invoices)
    keys = list(TITLES)
    write_csv(out_dir / INVOICES_CSV, [TITLES[k] for k in keys], [[invoice_row(i)[k] for k in keys] for i in invoices])
    rows = line_rows(invoices)
    headers = ["File", "Vendor", "Invoice number", "Line", "Description", "Qty", "Unit price", "Amount", "Check"]
    write_csv(out_dir / LINES_CSV, headers, [[row[h] for h in headers] for row in rows])
    write_report(out_dir / REPORT_NAME, invoices, stats)
    stats.update(invoices=invoices, output_dir=out_dir, folder=folder)
    return stats


def summary(invoices: list[Invoice]) -> str:
    reasons: dict[str, int] = {}
    for inv in invoices:
        if not inv.checks:
            continue
        field_name, message = inv.checks[0]
        key = ("scanned" if inv.scanned else "duplicate" if "duplicate" in message
               else "numbers do not add up" if field_name in ("total", "subtotal", "lines") else "missing or unclear field")
        reasons[key] = reasons.get(key, 0) + 1
    ok = sum(1 for inv in invoices if not inv.checks)
    detail = ", ".join(f"{n} {k}" for k, n in reasons.items())
    return f"{ok} invoices OK, {len(invoices) - ok} to check" + (f" ({detail})" if detail else "")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read PDF invoices into one checked Excel file.")
    parser.add_argument("--config", default=str(HERE / "config.json"), help="path to config.json")
    args = parser.parse_args(argv)
    try:
        cfg = load_config(args.config)
        stats = run(cfg)
    except ExtractError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    print(f"Read {stats['files']} PDF files ({stats['pages']} pages) from {stats['folder'].name}")
    for warning in stats["warnings"]:
        print(f"Warning: {warning}", file=sys.stderr)
    print(f"Done: {summary(stats['invoices'])}.")
    for name in (EXCEL_NAME, INVOICES_CSV, LINES_CSV, REPORT_NAME):
        print(f"Saved {stats['output_dir'] / name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
