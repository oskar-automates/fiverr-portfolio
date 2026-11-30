"""bank-statement-to-excel: turn PDF bank statements into one reconciled Excel file.

What it does:
  1. reads every PDF statement in the input folder and recognises the bank (set up in config.json),
  2. reads the transaction table by column position, so "Money out" and "Money in" never get mixed up,
     and joins descriptions that wrap onto a second line,
  3. reconciles: opening balance + every transaction must give each printed balance and the closing
     balance; also finds missing pages and possible double charges,
  4. adds a category to every transaction (keyword rules in config.json),
  5. writes output/transactions.xlsx (Transactions, Statements, By category), output/transactions.csv
     and output/reconciliation_report.md.

Run:  python main.py            (uses config.json next to this file)
      python main.py --config my_config.json
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXCEL_NAME = "transactions.xlsx"
CSV_NAME = "transactions.csv"
REPORT_NAME = "reconciliation_report.md"

AMOUNT_RE = re.compile(r"^\(?-?[$£€]?-?\d{1,3}(?:,\d{3})*\.\d{2}\)?$")
MONEY_IN_TEXT_RE = re.compile(r"(?<![\w.,])\(?-?[$£€]?-?\d{1,3}(?:,\d{3})*\.\d{2}\)?(?![\d%])")
PAGE_RE = re.compile(r"\bPage (\d+) of (\d+)\b", re.I)
MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec|january|february|march|april|june|july|august|" \
         "september|october|november|december"
FULL_DATE_RES = [
    (re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b"), "iso"),
    (re.compile(r"\b(\d{1,2})[/.](\d{1,2})[/.](\d{4})\b"), "numeric"),
    (re.compile(rf"\b(\d{{1,2}})\s+({MONTHS})\.?\s+(\d{{4}})\b", re.I), "day_month"),
    (re.compile(rf"\b({MONTHS})\.?\s+(\d{{1,2}}),?\s+(\d{{4}})\b", re.I), "month_day"),
]
SIDE_COLUMNS = ("money_out", "money_in")
LINE_GAP = 16  # a wrapped description line is at most this many points below the row above it


class StatementError(Exception):
    """A problem the user can fix (missing folder, broken config...). Shown without a traceback."""


@dataclass
class Transaction:
    file: str
    page: int
    day: date | None
    description: str
    amount: Decimal | None = None          # + money in, - money out
    balance: Decimal | None = None         # as printed on the statement
    running: Decimal | None = None         # calculated by this script
    category: str = ""
    checks: list[str] = field(default_factory=list)
    top: float = 0.0


@dataclass
class Statement:
    file: str
    bank: str | None = None
    currency: str | None = None
    account: str | None = None
    period: tuple[date, date] | None = None
    pages: int = 0
    opening: Decimal | None = None
    closing: Decimal | None = None
    transactions: list[Transaction] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)

    @property
    def calculated_closing(self) -> Decimal | None:
        if self.opening is None:
            return None
        return self.opening + sum((t.amount for t in self.transactions if t.amount is not None), Decimal("0"))

    @property
    def status(self) -> str:
        return "Check" if self.checks or any(t.checks for t in self.transactions) else "OK"


# ---------------------------------------------------------------- config

def load_config(path: str | Path) -> dict:
    path = Path(path).resolve()
    if not path.exists():
        raise StatementError(f"Config file not found: {path}")
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise StatementError(f"{path.name} is not valid JSON (line {e.lineno}): {e.msg}") from None

    banks = cfg.get("banks")
    if not banks:
        raise StatementError(f"{path.name} has no 'banks'. Add at least one bank layout.")
    for i, bank in enumerate(banks, start=1):
        missing = [k for k in ("name", "detect", "date_format", "columns") if not bank.get(k)]
        if missing:
            raise StatementError(f"Bank #{i} in {path.name} needs: {', '.join(missing)}.")
        cols = bank["columns"]
        has_side = all(k in cols for k in SIDE_COLUMNS)
        if not {"date", "description"} <= set(cols) or not (has_side or "amount" in cols):
            raise StatementError(f"Bank '{bank['name']}': 'columns' needs date, description and either "
                                 f"amount or money_out + money_in.")
        bank.setdefault("currency", "USD")
        bank.setdefault("day_first", False)
        bank.setdefault("opening_labels", ["Opening balance"])
        bank.setdefault("closing_labels", ["Closing balance"])
    cfg.setdefault("categories", {})
    cfg["tolerance"] = Decimal(str(cfg.get("tolerance", 0.01)))
    cfg.setdefault("limits", {"max_pages": 50})
    cfg["input_dir"] = (path.parent / cfg.get("input_dir", "sample_data/statements")).resolve()
    cfg["output_dir"] = (path.parent / cfg.get("output_dir", "output")).resolve()
    return cfg


# ---------------------------------------------------------------- small parsers

def parse_amount(text: str) -> Decimal | None:
    """'1,234.56' -> 1234.56, '-45.20' or '(45.20)' -> -45.20."""
    text = text.strip()
    negative = (text.startswith("(") and text.endswith(")")) or "-" in text
    try:
        value = Decimal(re.sub(r"[^\d.]", "", text))
    except InvalidOperation:
        return None
    return -value if negative else value


def last_amount(text: str) -> Decimal | None:
    found = MONEY_IN_TEXT_RE.findall(text)
    return parse_amount(found[-1]) if found else None


def full_dates(text: str, day_first: bool) -> list[date]:
    """All dates with a year in the text, in order."""
    found = []
    for pattern, kind in FULL_DATE_RES:
        for m in pattern.finditer(text):
            g = m.groups()
            try:
                if kind == "iso":
                    d = date(int(g[0]), int(g[1]), int(g[2]))
                elif kind == "numeric":
                    a, b = int(g[0]), int(g[1])
                    d = date(int(g[2]), *((b, a) if day_first else (a, b)))
                elif kind == "day_month":
                    d = datetime.strptime(f"{g[0]} {g[1][:3]} {g[2]}", "%d %b %Y").date()
                else:
                    d = datetime.strptime(f"{g[1]} {g[0][:3]} {g[2]}", "%d %b %Y").date()
            except ValueError:
                continue
            found.append((m.start(), d))
    return [d for _, d in sorted(found)]


def row_date(text: str, fmt: str, period: tuple[date, date] | None) -> date | None:
    """A table date without a year ('03 Oct', '10/03'). The year comes from the statement period."""
    try:
        parsed = datetime.strptime(f"{text} 2000", f"{fmt} %Y").date()  # 2000 is a leap year, so 29 Feb is fine
    except ValueError:
        return None
    if period is None:
        return None
    start, end = period
    for year in range(start.year, end.year + 1):
        try:
            candidate = parsed.replace(year=year)
        except ValueError:
            continue
        if start <= candidate <= end:
            return candidate
    try:
        return parsed.replace(year=end.year)
    except ValueError:
        return None


# ---------------------------------------------------------------- reading the PDF

def page_lines(page) -> list[dict]:
    """Words grouped into lines: [{'top': y, 'words': [...], 'text': '...'}], top to bottom."""
    words = sorted(page.extract_words(x_tolerance=1.5, y_tolerance=2), key=lambda w: (round(w["top"]), w["x0"]))
    lines: list[dict] = []
    for w in words:
        if lines and abs(w["top"] - lines[-1]["top"]) <= 2.5:
            lines[-1]["words"].append(w)
        else:
            lines.append({"top": w["top"], "words": [w]})
    for line in lines:
        line["words"].sort(key=lambda w: w["x0"])
        line["text"] = " ".join(w["text"] for w in line["words"])
    return lines


def find_header(line: dict, columns: dict[str, str]) -> dict[str, tuple[float, float]] | None:
    """If the line is the table header, return {column: (x0, x1)} of each header label."""
    words = line["words"]
    found = {}
    for key, label in columns.items():
        parts = label.lower().split()
        for i in range(len(words) - len(parts) + 1):
            if [w["text"].lower() for w in words[i:i + len(parts)]] == parts:
                found[key] = (words[i]["x0"], words[i + len(parts) - 1]["x1"])
                break
        else:
            return None
    return found


def read_table(lines: list[dict], header: dict, bank: dict, period, file: str, page_no: int) -> list[Transaction]:
    numeric = {k: v for k, v in header.items() if k not in ("date", "description")}
    desc_x0 = header["description"][0]
    labels = [lab.lower() for lab in bank["opening_labels"] + bank["closing_labels"]]
    rows: list[Transaction] = []
    last_day, last_top = None, None
    for line in lines:
        date_words, desc_words, amounts = [], [], {}
        for w in line["words"]:
            if AMOUNT_RE.match(w["text"]):
                key = min(numeric, key=lambda k: abs(numeric[k][1] - w["x1"]))
                if abs(numeric[key][1] - w["x1"]) <= 30:  # right-aligned under its header
                    amounts[key] = parse_amount(w["text"])
                    continue
            (date_words if w["x1"] < desc_x0 - 2 else desc_words).append(w["text"])
        description = " ".join(desc_words)
        day = row_date(" ".join(date_words), bank["date_format"], period) if date_words else None

        if day is None and not amounts:  # a wrapped description line, or text under the table
            close = last_top is not None and line["top"] - last_top <= LINE_GAP
            if rows and description and not date_words and close:
                rows[-1].description += " " + description
                last_top = line["top"]
            continue
        if description.lower() in labels:
            last_top = None
            continue
        if day is None and date_words:
            continue  # not a table row (e.g. a footer that starts at the left margin)
        if day is None:
            day = last_day  # some banks print the date only on the first row of the day
        t = Transaction(file, page_no, day, description, top=line["top"])
        if "amount" in amounts:
            t.amount = amounts["amount"]
        elif any(k in amounts for k in SIDE_COLUMNS):
            t.amount = (amounts.get("money_in") or Decimal("0")) - abs(amounts.get("money_out") or Decimal("0"))
        else:
            t.checks.append("amount not found on this row")
        t.balance = amounts.get("balance")
        rows.append(t)
        last_day, last_top = day, line["top"]
    return rows


def read_statement(path: Path, cfg: dict) -> Statement:
    import pdfplumber

    st = Statement(file=path.name)
    try:
        with pdfplumber.open(path) as pdf:
            st.pages = len(pdf.pages)
            pages = [page_lines(page) for page in pdf.pages]
    except Exception as e:  # a damaged or password-protected file must not stop the batch
        st.checks.append(f"cannot open the PDF ({type(e).__name__}). The file may be damaged or password-protected.")
        return st

    all_lines = [line for page in pages for line in page]
    text = "\n".join(line["text"] for line in all_lines)
    if len(text.strip()) < 20:
        st.checks.append("scanned PDF (no text layer): needs the OCR add-on")
        return st
    bank = next((b for b in cfg["banks"] if b["detect"].lower() in text.lower()), None)
    if bank is None:
        st.checks.append("bank not recognised: add its layout to 'banks' in config.json")
        return st
    st.bank, st.currency = bank["name"], bank["currency"]

    for line in all_lines:
        low = line["text"].lower()
        if st.period is None and bank.get("period_label", "").lower() in low and bank.get("period_label"):
            dates = full_dates(line["text"], bank["day_first"])
            if len(dates) >= 2:
                st.period = (dates[0], dates[1])
        if st.account is None and bank.get("account_label") and bank["account_label"].lower() in low:
            m = re.search(re.escape(bank["account_label"]) + r"\s*:?\s*(\S+)", line["text"], re.I)
            st.account = m.group(1) if m else None
        if st.opening is None and any(lab.lower() in low for lab in bank["opening_labels"]):
            st.opening = last_amount(line["text"])
        if any(lab.lower() in low for lab in bank["closing_labels"]):
            st.closing = last_amount(line["text"]) or st.closing
    if st.period is None:
        st.checks.append(f"statement period not found (looked for '{bank.get('period_label')}')")
    if st.opening is None:
        st.checks.append("opening balance not found")

    for index, lines in enumerate(pages, start=1):
        printed = PAGE_RE.search(" ".join(line["text"] for line in lines))
        page_no = int(printed.group(1)) if printed else index  # the page number printed on the page
        for i, line in enumerate(lines):
            header = find_header(line, bank["columns"])
            if header:
                st.transactions += read_table(lines[i + 1:], header, bank, st.period, st.file, page_no)
                break

    numbers = [tuple(map(int, m.groups())) for m in PAGE_RE.finditer(text)]
    if numbers:
        total = max(of for _, of in numbers)
        missing = sorted(set(range(1, total + 1)) - {n for n, _ in numbers})
        if missing:
            st.checks.append(f"page {', '.join(map(str, missing))} of {total} is missing from the PDF")
    return st


# ---------------------------------------------------------------- checks

def reconcile(st: Statement, tol: Decimal) -> None:
    """Opening balance + transactions must match every printed balance and the closing balance."""
    if not st.transactions:
        if st.bank:
            st.checks.append("no transactions found")
        return
    seen: dict[tuple, int] = {}
    for n, t in enumerate(st.transactions, start=1):
        key = (t.day, t.description, t.amount)
        if key in seen:
            t.checks.append(f"possible duplicate: same date, description and amount as row {seen[key]}")
        else:
            seen[key] = n
    if st.opening is None:
        return
    balance = st.opening
    for t in st.transactions:
        if t.amount is not None:
            balance += t.amount
        t.running = balance
        if t.balance is not None and abs(t.balance - balance) > tol:
            t.checks.append(f"balance should be {balance:,.2f}, statement says {t.balance:,.2f}: "
                            f"a row or page above may be missing")
            balance = t.running = t.balance  # continue from the printed balance, so one gap is reported once
    if st.closing is not None and abs(balance - st.closing) > tol:
        st.checks.append(f"transactions end at {balance:,.2f}, closing balance says {st.closing:,.2f}")
    elif st.closing is None:
        st.checks.append("closing balance not found")


def categorise(t: Transaction, categories: dict[str, list[str]]) -> str:
    text = t.description.upper()
    for name, keywords in categories.items():
        if any(k.upper() in text for k in keywords):
            return name
    return "Uncategorised"


# ---------------------------------------------------------------- output

TX_HEADERS = ["File", "Bank", "Account", "Date", "Description", "Money out", "Money in", "Balance (statement)",
              "Running balance", "Category", "Check"]
ST_HEADERS = ["File", "Bank", "Account", "Currency", "Period from", "Period to", "Pages", "Transactions",
              "Opening balance", "Money in", "Money out", "Closing (statement)", "Closing (calculated)", "Status",
              "Check"]


def tx_row(st: Statement, t: Transaction) -> list:
    out = -t.amount if t.amount is not None and t.amount < 0 else None
    inn = t.amount if t.amount is not None and t.amount > 0 else None
    return [st.file, st.bank, st.account, t.day, t.description, out, inn, t.balance, t.running, t.category,
            "; ".join(t.checks)]


def st_row(st: Statement) -> list:
    money_in = sum((t.amount for t in st.transactions if t.amount and t.amount > 0), Decimal("0"))
    money_out = sum((-t.amount for t in st.transactions if t.amount and t.amount < 0), Decimal("0"))
    row_checks = sum(1 for t in st.transactions if t.checks)
    notes = list(st.checks) + ([f"{row_checks} transaction(s) to check"] if row_checks else [])
    period = st.period or (None, None)
    return [st.file, st.bank, st.account, st.currency, period[0], period[1], st.pages, len(st.transactions),
            st.opening, money_in, money_out, st.closing, st.calculated_closing, st.status, "; ".join(notes)]


def category_rows(statements: list[Statement]) -> list[list]:
    totals: dict[tuple, list] = {}
    for st in statements:
        for t in st.transactions:
            if t.amount is None:
                continue
            row = totals.setdefault((st.currency, t.category), [st.currency, t.category, 0, Decimal("0"),
                                                                 Decimal("0")])
            row[2] += 1
            row[3 if t.amount < 0 else 4] += abs(t.amount)
    return [row + [row[4] - row[3]] for _, row in sorted(totals.items())]


def write_excel(path: Path, statements: list[Statement]) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    header_font, header_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="2F5597")
    check_fill = PatternFill("solid", fgColor="FFF2CC")
    money = {"Money out", "Money in", "Balance (statement)", "Running balance", "Opening balance",
             "Closing (statement)", "Closing (calculated)", "Net"}

    def sheet(ws, headers, rows, max_width=60):
        ws.append(headers)
        for cell in ws[1]:
            cell.font, cell.fill = header_font, header_fill
        for row in rows:
            ws.append([float(v) if isinstance(v, Decimal) else v for v in row])
        for col, name in enumerate(headers, start=1):
            letter = get_column_letter(col)
            longest = max([len(name)] + [len(f"{r[col - 1]:,.2f}" if isinstance(r[col - 1], Decimal)
                                             else str(r[col - 1])) for r in rows if r[col - 1] is not None])
            ws.column_dimensions[letter].width = min(longest + 2, max_width)
            for cell in ws[letter][1:]:
                if name in money:
                    cell.number_format = "#,##0.00"
                elif isinstance(cell.value, (date, datetime)):
                    cell.number_format = "YYYY-MM-DD"
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions

    wb = Workbook()
    ws = wb.active
    ws.title = "Transactions"
    pairs = [(st, t) for st in statements for t in st.transactions]
    sheet(ws, TX_HEADERS, [tx_row(st, t) for st, t in pairs])
    for r, (_, t) in enumerate(pairs, start=2):
        if t.checks:
            ws.cell(row=r, column=TX_HEADERS.index("Check") + 1).fill = check_fill
            column = "Balance (statement)" if "balance" in t.checks[0] else "Description"
            ws.cell(row=r, column=TX_HEADERS.index(column) + 1).fill = check_fill

    ws2 = wb.create_sheet("Statements")
    sheet(ws2, ST_HEADERS, [st_row(st) for st in statements], max_width=80)
    for r, st in enumerate(statements, start=2):
        status = ws2.cell(row=r, column=ST_HEADERS.index("Status") + 1)
        status.font = Font(bold=True, color="C55A11" if st.status == "Check" else "2E7D32")
        ws2.cell(row=r, column=ST_HEADERS.index("Check") + 1).alignment = Alignment(wrap_text=True, vertical="top")
        if any("closing" in c for c in st.checks):
            for name in ("Closing (statement)", "Closing (calculated)"):
                ws2.cell(row=r, column=ST_HEADERS.index(name) + 1).fill = check_fill

    sheet(wb.create_sheet("By category"), ["Currency", "Category", "Transactions", "Money out", "Money in", "Net"],
          category_rows(statements))
    try:
        wb.save(path)
    except PermissionError:
        raise StatementError(f"Cannot write {path.name}. Is it open in Excel? Close it and run again.") from None


def write_csv(path: Path, statements: list[Statement]) -> None:
    try:
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(TX_HEADERS)
            for st in statements:
                for t in st.transactions:
                    writer.writerow(["" if v is None else v.isoformat() if isinstance(v, date) else v
                                     for v in tx_row(st, t)])
    except PermissionError:
        raise StatementError(f"Cannot write {path.name}. Is it open in Excel? Close it and run again.") from None


def write_report(path: Path, statements: list[Statement], warnings: list[str]) -> None:
    lines = ["# Reconciliation report", "", "| Statement | Period | Transactions | Opening | Closing | Result |",
             "|---|---|---:|---:|---:|---|"]
    for st in statements:
        period = f"{st.period[0]} to {st.period[1]}" if st.period else "?"
        opening = f"{st.opening:,.2f}" if st.opening is not None else "?"
        closing = f"{st.closing:,.2f}" if st.closing is not None else "?"
        result = "reconciles" if st.status == "OK" else "**check**"
        lines.append(f"| `{st.file}` | {period} | {len(st.transactions)} | {opening} | {closing} | {result} |")
    lines += ["", "## To check", ""]
    items = []
    for st in statements:
        items += [f"- `{st.file}`: {c}" for c in st.checks]
        items += [f"- `{st.file}` page {t.page}, {t.day}, {t.description}: {'; '.join(t.checks)}"
                  for t in st.transactions if t.checks]
    lines += items or ["Nothing to check. Every statement reconciles."]
    lines += ["", "## Warnings", ""] + ([f"- {w}" for w in warnings] or ["None."])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- main flow

def run(cfg: dict) -> dict:
    folder: Path = cfg["input_dir"]
    if not folder.is_dir():
        raise StatementError(f"Input folder not found: {folder}. Set 'input_dir' in config.json.")
    files = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".pdf")
    if not files:
        raise StatementError(f"No PDF files in {folder}. Put the statements there or change 'input_dir'.")

    statements = [read_statement(path, cfg) for path in files]
    statements.sort(key=lambda s: (s.bank or "~", s.period[0] if s.period else date.max, s.file))
    for st in statements:
        reconcile(st, cfg["tolerance"])
        for t in st.transactions:
            t.category = categorise(t, cfg["categories"])

    warnings = []
    pages = sum(st.pages for st in statements)
    max_pages = cfg["limits"].get("max_pages")
    if max_pages and pages > max_pages:
        warnings.append(f"{pages} pages exceeds the package limit of {max_pages} pages.")

    out_dir: Path = cfg["output_dir"]
    out_dir.mkdir(parents=True, exist_ok=True)
    write_excel(out_dir / EXCEL_NAME, statements)
    write_csv(out_dir / CSV_NAME, statements)
    write_report(out_dir / REPORT_NAME, statements, warnings)
    return {"statements": statements, "pages": pages, "warnings": warnings, "output_dir": out_dir, "folder": folder}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Turn PDF bank statements into one reconciled Excel file.")
    parser.add_argument("--config", default=str(HERE / "config.json"), help="path to config.json")
    args = parser.parse_args(argv)
    try:
        cfg = load_config(args.config)
        result = run(cfg)
    except StatementError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    statements = result["statements"]
    print(f"Read {len(statements)} statements ({result['pages']} pages) from {result['folder'].name}")
    for warning in result["warnings"]:
        print(f"Warning: {warning}", file=sys.stderr)
    ok = sum(1 for st in statements if st.status == "OK")
    count = sum(len(st.transactions) for st in statements)
    print(f"Done: {count} transactions, {ok} statements reconcile, {len(statements) - ok} to check.")
    for st in statements:
        if st.status == "Check":
            print(f"  Check {st.file}: {st_row(st)[-1]}")
    for name in (EXCEL_NAME, CSV_NAME, REPORT_NAME):
        print(f"Saved {result['output_dir'] / name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
