"""excel-report-email: turn a raw sales export into a formatted weekly Excel report and an e-mail.

What it does:
  1. reads the sales export (CSV or Excel) listed in config.json and maps its columns,
  2. cleans the values (dates, prices like "$1,299.00", discounts like "10%", region names),
     leaves out cancelled / refunded orders and works out the revenue of every order line,
  3. writes output/weekly_report.xlsx with the sheets Summary, By region, By product and Raw
     (currency formats, red/green week-on-week changes, bar charts),
  4. builds an e-mail with the key numbers and the report attached:
       - by default it only saves output/weekly_report.eml (nothing is sent),
       - with --send it sends the e-mail through your SMTP server (settings in .env).

Run:  python main.py                       (report for the latest week in the data, no sending)
      python main.py --week 2026-11-16     (report for the week that contains this date)
      python main.py --send                (also send the e-mail, needs .env)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import smtplib
import ssl
import sys
from datetime import date, datetime, timedelta
from email import policy
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from html import escape
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
FIELDS = ["order_id", "order_date", "region", "product", "category", "units", "unit_price", "discount", "status"]
REQUIRED = ["order_date", "region", "product", "units", "unit_price"]
EXCEL_NAME = "weekly_report.xlsx"
EML_NAME = "weekly_report.eml"
XLSX_MIME = ("application", "vnd.openxmlformats-officedocument.spreadsheetml.sheet")
CURRENCY_SYMBOLS = {"USD": "$", "GBP": "£", "EUR": "€", "CAD": "$", "AUD": "$"}
SMTP_SECURITY = ("starttls", "ssl", "none")
HEADER_FILL, GREEN, RED = "2F5597", "C6EFCE", "FFC7CE"
MAX_LISTED_PROBLEMS = 5


class ReportError(Exception):
    """A problem the user can fix (missing file, wrong column name...). Shown without a traceback."""


# ---------------------------------------------------------------- config

def load_config(path: str | Path) -> dict:
    path = Path(path).resolve()
    if not path.exists():
        raise ReportError(f"Config file not found: {path}")
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ReportError(f"{path.name} is not valid JSON (line {e.lineno}): {e.msg}") from None

    inp = cfg.get("input")
    if not isinstance(inp, dict) or "path" not in inp or "columns" not in inp:
        raise ReportError(f"{path.name} needs an 'input' with 'path' and 'columns'.")
    unknown = set(inp["columns"]) - set(FIELDS)
    if unknown:
        raise ReportError(f"Unknown field(s) in 'columns': {sorted(unknown)}. Allowed: {', '.join(FIELDS)}.")
    missing = [f for f in REQUIRED if f not in inp["columns"]]
    if missing:
        raise ReportError(f"'columns' must map these fields: {', '.join(missing)}.")
    inp["path"] = (path.parent / inp["path"]).resolve()
    inp.setdefault("dayfirst", False)

    currency = str(cfg.get("currency", "USD")).upper()
    if currency not in CURRENCY_SYMBOLS:
        raise ReportError(f"'currency' must be one of: {', '.join(CURRENCY_SYMBOLS)} (got '{currency}').")
    cfg["currency"] = currency
    cfg["exclude_status"] = [str(s).strip().casefold() for s in cfg.get("exclude_status", [])]
    cfg["report_week"] = parse_week(cfg.get("report_week", "latest"))
    cfg["weeks_in_trend"] = max(2, int(cfg.get("weeks_in_trend", 8)))
    cfg["output_dir"] = (path.parent / cfg.get("output_dir", "output")).resolve()
    cfg["env_file"] = path.parent / ".env"

    email = cfg.setdefault("email", {})
    for key in ("to", "cc"):
        value = email.get(key, [])
        email[key] = [value] if isinstance(value, str) else list(value)
    if not email["to"]:
        raise ReportError(f"{path.name}: add at least one address to email.to.")
    email.setdefault("from", "")
    email.setdefault("subject", "Weekly sales report: {week}")
    return cfg


def parse_week(value) -> date | None:
    """'latest' -> None, otherwise the Monday of the week that contains the given date."""
    if value is None or str(value).strip().lower() in ("", "latest"):
        return None
    try:
        day = datetime.strptime(str(value).strip(), "%Y-%m-%d").date()
    except ValueError:
        raise ReportError(f"Week must be 'latest' or a date like 2026-11-23 (got '{value}').") from None
    return week_start(day)


# ---------------------------------------------------------------- cleaning one value

def week_start(day: date) -> date:
    """Monday of the week (weeks run Monday to Sunday)."""
    return day - timedelta(days=day.weekday())


def week_label(start: date) -> str:
    """'Nov 23 - Nov 29, 2026' (with both years if the week crosses New Year)."""
    end = start + timedelta(days=6)
    if start.year != end.year:
        return f"{start:%b} {start.day}, {start.year} - {end:%b} {end.day}, {end.year}"
    return f"{start:%b} {start.day} - {end:%b} {end.day}, {end.year}"


def short_date(day: date) -> str:
    return f"{day:%b} {day.day}"


def is_blank(value) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def as_text(value) -> str | None:
    if is_blank(value):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return re.sub(r"\s+", " ", str(value)).strip()


def parse_number(value) -> float | None:
    """'1,299.00', '$49', ' 3 ' -> float. Blank or not a number -> None."""
    if isinstance(value, (int, float)) and not is_blank(value):
        return float(value)
    text = as_text(value)
    if text is None:
        return None
    text = re.sub(r"[\s,$£€]", "", text)
    if text.startswith("(") and text.endswith(")"):  # accounting style (12.50) = -12.50
        text = "-" + text[1:-1]
    try:
        return float(text)
    except ValueError:
        return None


def parse_discount(value) -> float | None:
    """'10%', '10', '0.1' -> 0.10. Blank -> 0. Not a number or outside 0-100% -> None."""
    if is_blank(value):
        return 0.0
    text = as_text(value)
    percent = text.endswith("%")
    number = parse_number(text.rstrip("%"))
    if number is None:
        return None
    if percent or number > 1:
        number /= 100
    return number if 0 <= number <= 1 else None


def parse_datetime(value, dayfirst: bool = False) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())
    text = as_text(value)
    if text is None:
        return None
    parsed = pd.to_datetime(text, errors="coerce", dayfirst=dayfirst)
    return None if pd.isna(parsed) else parsed.to_pydatetime().replace(tzinfo=None)


def tidy_name(value) -> str | None:
    """Trim spaces; fix ALL CAPS / all lower words (north -> North), keep the rest as typed."""
    text = as_text(value)
    if text is None:
        return None
    return " ".join(w.title() if w.islower() or w.isupper() else w for w in text.split(" "))


def pct_change(current: float, previous: float) -> float | None:
    """Week-on-week change as a fraction (0.05 = +5 %). None when the previous week is 0."""
    if not previous:
        return None
    return (current - previous) / previous


# ---------------------------------------------------------------- reading

def _header_key(name) -> str:
    return re.sub(r"\s+", " ", str(name)).strip().lower()


def read_sales(cfg: dict) -> tuple[pd.DataFrame, list[str]]:
    """Read the export and return (clean order lines, warnings about rows that were skipped)."""
    inp = cfg["input"]
    path: Path = inp["path"]
    if not path.exists():
        raise ReportError(f"Input file not found: {path}")
    suffix = path.suffix.lower()
    try:
        if suffix == ".csv":
            try:
                df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
            except UnicodeDecodeError:
                df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="latin-1")
        elif suffix in (".xlsx", ".xlsm"):
            df = pd.read_excel(path, sheet_name=inp.get("sheet", 0), dtype=object)
        else:
            raise ReportError(f"{path.name}: unsupported file type '{suffix}'. Use .csv or .xlsx.")
    except pd.errors.EmptyDataError:
        raise ReportError(f"{path.name} is empty. Check that you exported the right file.") from None
    except (ValueError, KeyError) as e:
        raise ReportError(f"Cannot read {path.name}: {e}") from None

    if df.columns.empty or df.empty:
        raise ReportError(f"{path.name} is empty (no data rows). Check that you exported the right file.")

    lookup = {_header_key(c): c for c in df.columns}
    source = {}
    for field, column in inp["columns"].items():
        actual = lookup.get(_header_key(column))
        if actual is None:
            found = ", ".join(str(c) for c in df.columns)
            raise ReportError(
                f"{path.name}: column '{column}' (for {field}) not found. Columns in the file: {found}. "
                f"Fix the column name in config.json."
            )
        source[field] = actual

    records, problems, empty = [], [], 0
    for i, row in enumerate(df.to_dict("records")):
        excel_row = i + 2  # row number as seen in Excel (row 1 = header)
        raw = {f: row[c] for f, c in source.items()}
        if all(is_blank(v) for v in raw.values()):
            empty += 1
            continue
        rec = {
            "row": excel_row,
            "order_id": as_text(raw.get("order_id")) or f"row {excel_row}",
            "order_date": parse_datetime(raw.get("order_date"), inp["dayfirst"]),
            "region": tidy_name(raw.get("region")),
            "product": as_text(raw.get("product")),
            "category": tidy_name(raw.get("category")),
            "units": parse_number(raw.get("units")),
            "unit_price": parse_number(raw.get("unit_price")),
            "discount": parse_discount(raw.get("discount")),
            "status": as_text(raw.get("status")) or "",
        }
        bad = [f"{f.replace('_', ' ')} '{as_text(raw.get(f)) or ''}'"
               for f in ("order_date", "region", "product", "units", "unit_price", "discount") if rec[f] is None]
        if bad:
            problems.append(f"row {excel_row}: {', '.join(bad)}")
            continue
        records.append(rec)

    warnings = []
    if problems:
        listed = "; ".join(problems[:MAX_LISTED_PROBLEMS])
        more = f" (and {len(problems) - MAX_LISTED_PROBLEMS} more)" if len(problems) > MAX_LISTED_PROBLEMS else ""
        warnings.append(f"{len(problems)} row(s) skipped because a value is missing or not recognised: {listed}{more}.")
    if not records:
        raise ReportError(f"{path.name}: no usable rows. " + (warnings[0] if warnings else ""))

    sales = pd.DataFrame(records)
    sales["revenue"] = (sales["units"] * sales["unit_price"] * (1 - sales["discount"])).round(2)
    sales["week"] = [week_start(d.date()) for d in sales["order_date"]]
    sales["included"] = ~sales["status"].str.strip().str.casefold().isin(cfg["exclude_status"])
    sales.attrs.update(rows_read=len(df), empty_rows=empty)
    return sales, warnings


# ---------------------------------------------------------------- numbers for the report

def _week_kpis(rows: pd.DataFrame, count_orders_by_id: bool) -> dict:
    revenue = float(rows["revenue"].sum())
    orders = int(rows["order_id"].nunique()) if count_orders_by_id else len(rows)
    return {"revenue": round(revenue, 2), "orders": orders, "units": float(rows["units"].sum()),
            "avg_order": round(revenue / orders, 2) if orders else 0.0}


def build_report(sales: pd.DataFrame, cfg: dict) -> dict:
    included = sales[sales["included"]]
    if included.empty:
        raise ReportError("Every order is excluded by 'exclude_status' in config.json. Nothing to report.")
    first, last = min(included["week"]), max(included["week"])
    week = cfg["report_week"] or last
    if not (included["week"] == week).any():
        raise ReportError(f"No orders in the week {week_label(week)}. "
                          f"The data covers {week_label(first)} to {week_label(last)}.")
    prev = week - timedelta(weeks=1)
    by_id = "order_id" in cfg["input"]["columns"]

    this_rows, prev_rows = included[included["week"] == week], included[included["week"] == prev]
    this, before = _week_kpis(this_rows, by_id), _week_kpis(prev_rows, by_id)
    kpis = [(name, this[key], before[key], pct_change(this[key], before[key]), kind)
            for name, key, kind in [("Revenue", "revenue", "money"), ("Orders", "orders", "count"),
                                    ("Units sold", "units", "count"), ("Average order value", "avg_order", "money")]]

    weeks = [week - timedelta(weeks=n) for n in range(cfg["weeks_in_trend"] - 1, -1, -1)]
    weeks = [w for w in weeks if w >= first]
    trend = [(w, *(_week_kpis(included[included["week"] == w], by_id)[k] for k in ("revenue", "orders", "units")))
             for w in weeks]

    pivot = (included[included["week"].isin(weeks)]
             .pivot_table(index="region", columns="week", values="revenue", aggfunc="sum", fill_value=0.0)
             .reindex(columns=weeks, fill_value=0.0))
    pivot = pivot.loc[pivot[week].sort_values(ascending=False).index]
    regions = [(region, [round(float(v), 2) for v in values], pct_change(values[week], values.get(prev, 0.0)))
               for region, values in pivot.iterrows()]

    grouped = this_rows.groupby("product").agg(category=("category", "first"), units=("units", "sum"),
                                               revenue=("revenue", "sum"))
    prev_by_product = prev_rows.groupby("product")["revenue"].sum()
    grouped = grouped.sort_values("revenue", ascending=False)
    products = [{"product": name, "category": row["category"], "units": float(row["units"]),
                 "revenue": round(float(row["revenue"]), 2), "share": row["revenue"] / this["revenue"],
                 "prev_revenue": round(float(prev_by_product.get(name, 0.0)), 2),
                 "change": pct_change(row["revenue"], prev_by_product.get(name, 0.0))}
                for name, row in grouped.iterrows()]

    excluded_this_week = sales[(sales["week"] == week) & ~sales["included"]]
    return {"week": week, "prev": prev, "label": week_label(week), "kpis": kpis, "trend": trend,
            "weeks": weeks, "regions": regions, "products": products,
            "excluded_this_week": len(excluded_this_week), "excluded_total": int((~sales["included"]).sum())}


# ---------------------------------------------------------------- Excel

def _money_format(cfg: dict) -> str:
    return f'"{CURRENCY_SYMBOLS[cfg["currency"]]}"#,##0.00'


def _style_header(ws, row: int, first_col: int, last_col: int) -> None:
    from openpyxl.styles import Alignment, Font, PatternFill

    for col in range(first_col, last_col + 1):
        cell = ws.cell(row=row, column=col)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=HEADER_FILL)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _fit_columns(ws, min_width: int = 8, max_width: int = 45, skip_rows: int = 0) -> None:
    widths = {}
    for row in ws.iter_rows(min_row=skip_rows + 1):
        for cell in row:
            if cell.value is None:
                continue
            value = cell.value
            if isinstance(value, float):
                text = f"{value:,.2f}"
            elif isinstance(value, datetime):
                text = "2026-01-01 00:00"
            elif isinstance(value, date):
                text = "2026-01-01"
            else:
                text = str(value)
            widths[cell.column_letter] = max(widths.get(cell.column_letter, 0), len(text))
    for letter, width in widths.items():
        ws.column_dimensions[letter].width = max(min_width, min(width + 3, max_width))


def _change_colours(ws, cell_range: str) -> None:
    """Green fill for growth, red fill for a drop."""
    from openpyxl.formatting.rule import CellIsRule
    from openpyxl.styles import Font, PatternFill

    ws.conditional_formatting.add(cell_range, CellIsRule(
        operator="greaterThan", formula=["0"], fill=PatternFill("solid", bgColor=GREEN), font=Font(color="006100")))
    ws.conditional_formatting.add(cell_range, CellIsRule(
        operator="lessThan", formula=["0"], fill=PatternFill("solid", bgColor=RED), font=Font(color="9C0006")))


def _bar_chart(title: str, money_format: str, kind: str = "col"):
    from openpyxl.chart import BarChart

    chart = BarChart()
    chart.type = kind
    chart.title = title
    chart.title.overlay = False
    chart.varyColors = False  # one colour per series, not per bar
    chart.y_axis.numFmt = money_format.replace(".00", "")
    chart.x_axis.delete = False  # openpyxl 3.1 hides axes by default
    chart.y_axis.delete = False
    chart.gapWidth = 60
    chart.height, chart.width = 8, 16
    return chart


def _colour_series(chart, colours: list[str]) -> None:
    for series, colour in zip(chart.series, colours):
        series.graphicalProperties.solidFill = colour
        series.graphicalProperties.line.solidFill = colour


def write_summary(wb, report: dict, cfg: dict, source_name: str) -> None:
    from openpyxl.chart import Reference
    from openpyxl.styles import Font

    money, pct = _money_format(cfg), "+0.0%;-0.0%;0.0%"
    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = "Weekly sales report"
    ws["A1"].font = Font(bold=True, size=16, color=HEADER_FILL)
    ws["A2"] = f"Week: {report['label']}  |  Source: {source_name}  |  Currency: {cfg['currency']}"
    ws["A2"].font = Font(italic=True, color="595959")

    ws.append([])
    ws.append(["Metric", "This week", "Previous week", "Change"])
    _style_header(ws, 4, 1, 4)
    for name, this, before, change, kind in report["kpis"]:
        ws.append([name, this, before, change])
        row = ws.max_row
        for col in (2, 3):
            ws.cell(row=row, column=col).number_format = money if kind == "money" else "#,##0"
        ws.cell(row=row, column=4).number_format = pct
        ws.cell(row=row, column=1).font = Font(bold=True)
    _change_colours(ws, f"D5:D{ws.max_row}")
    ws.append([f"Cancelled / refunded orders left out this week: {report['excluded_this_week']}"])
    ws.cell(row=ws.max_row, column=1).font = Font(italic=True, color="595959")

    ws.append([])
    ws.append([f"Last {len(report['trend'])} weeks"])
    ws.cell(row=ws.max_row, column=1).font = Font(bold=True, size=12)
    ws.append(["Week starting", "Revenue", "Orders", "Units sold"])
    header_row = ws.max_row
    _style_header(ws, header_row, 1, 4)
    for start, revenue, orders, units in report["trend"]:
        ws.append([short_date(start), revenue, orders, units])  # text, so the chart shows one bar per week
        row = ws.max_row
        ws.cell(row=row, column=2).number_format = money
        ws.cell(row=row, column=3).number_format = ws.cell(row=row, column=4).number_format = "#,##0"
    last_row = ws.max_row

    chart = _bar_chart(f"Revenue per week ({cfg['currency']})", money)
    chart.add_data(Reference(ws, min_col=2, min_row=header_row, max_row=last_row), titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=1, min_row=header_row + 1, max_row=last_row))
    chart.legend = None
    _colour_series(chart, [HEADER_FILL])
    ws.add_chart(chart, "F4")
    _fit_columns(ws, skip_rows=2)
    ws.column_dimensions["A"].width = 24


def write_by_region(wb, report: dict, cfg: dict) -> None:
    from openpyxl.chart import Reference
    from openpyxl.formatting.rule import ColorScaleRule
    from openpyxl.styles import Font

    money = _money_format(cfg)
    ws = wb.create_sheet("By region")
    weeks = report["weeks"]
    ws.append(["Region"] + [short_date(w) for w in weeks] + [f"Total ({len(weeks)} weeks)", "Change vs previous week"])
    n = len(weeks)
    _style_header(ws, 1, 1, n + 3)
    for region, values, change in report["regions"]:
        ws.append([region] + values + [round(sum(values), 2), change])
    last = ws.max_row
    totals = [round(sum(r[1][i] for r in report["regions"]), 2) for i in range(n)]
    ws.append(["Total"] + totals + [round(sum(totals), 2), pct_change(totals[-1], totals[-2]) if n > 1 else None])
    total_row = ws.max_row
    for row in ws.iter_rows(min_row=2, max_row=total_row):
        for cell in row[1:n + 2]:
            cell.number_format = money
        row[n + 2].number_format = "+0.0%;-0.0%;0.0%"
    for cell in ws[total_row]:
        cell.font = Font(bold=True)

    from openpyxl.utils import get_column_letter
    first_week_col, last_week_col = get_column_letter(2), get_column_letter(n + 1)
    ws.conditional_formatting.add(f"{first_week_col}2:{last_week_col}{last}", ColorScaleRule(
        start_type="min", start_color="FFFFFF", end_type="max", end_color="9DC3E6"))
    change_col = get_column_letter(n + 3)
    _change_colours(ws, f"{change_col}2:{change_col}{total_row}")
    ws.freeze_panes = "B2"

    chart = _bar_chart("This week vs previous week", money, kind="bar")
    chart.add_data(Reference(ws, min_col=max(2, n), max_col=n + 1, min_row=1, max_row=last), titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=1, min_row=2, max_row=last))
    _colour_series(chart, ["A6A6A6", HEADER_FILL] if n > 1 else [HEADER_FILL])
    chart.legend.position = "b"
    chart.legend.overlay = False
    ws.add_chart(chart, f"A{total_row + 3}")
    _fit_columns(ws)


def write_by_product(wb, report: dict, cfg: dict) -> None:
    from openpyxl.formatting.rule import DataBarRule
    from openpyxl.styles import Font

    money = _money_format(cfg)
    ws = wb.create_sheet("By product")
    ws.append(["Rank", "Product", "Category", "Units sold", "Revenue", "Share of revenue",
               "Previous week", "Change vs previous week"])
    _style_header(ws, 1, 1, 8)
    for rank, p in enumerate(report["products"], start=1):
        ws.append([rank, p["product"], p["category"], p["units"], p["revenue"], p["share"],
                   p["prev_revenue"], p["change"]])
    last = ws.max_row
    ws.append(["", "Total", "", sum(p["units"] for p in report["products"]),
               round(sum(p["revenue"] for p in report["products"]), 2), 1.0,
               round(sum(p["prev_revenue"] for p in report["products"]), 2), None])
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
        row[3].number_format = "#,##0"
        row[4].number_format = row[6].number_format = money
        row[5].number_format = "0.0%"
        row[7].number_format = "+0.0%;-0.0%;0.0%"
    for cell in ws[ws.max_row]:
        cell.font = Font(bold=True)
    ws.conditional_formatting.add(f"E2:E{last}", DataBarRule(
        start_type="num", start_value=0, end_type="max", color="5B9BD5"))
    _change_colours(ws, f"H2:H{last}")
    ws.freeze_panes = "C2"
    _fit_columns(ws)


def write_raw(wb, sales: pd.DataFrame, cfg: dict) -> None:
    money = _money_format(cfg)
    ws = wb.create_sheet("Raw")
    ws.append(["Source row", "Order ID", "Order date", "Week starting", "Region", "Product", "Category", "Units",
               "Unit price", "Discount", "Revenue", "Status", "Included"])
    _style_header(ws, 1, 1, 13)
    for r in sales.itertuples(index=False):
        ws.append([r.row, r.order_id, r.order_date, r.week, r.region, r.product, r.category, r.units,
                   r.unit_price, r.discount, r.revenue, r.status, "Yes" if r.included else "No"])
    for row in ws.iter_rows(min_row=2):
        row[2].number_format = "YYYY-MM-DD HH:MM"
        row[3].number_format = "YYYY-MM-DD"
        row[7].number_format = "#,##0"
        row[8].number_format = row[10].number_format = money
        row[9].number_format = "0%"
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    _fit_columns(ws)


def write_excel(path: Path, sales: pd.DataFrame, report: dict, cfg: dict) -> None:
    from openpyxl import Workbook

    wb = Workbook()
    write_summary(wb, report, cfg, cfg["input"]["path"].name)
    write_by_region(wb, report, cfg)
    write_by_product(wb, report, cfg)
    write_raw(wb, sales, cfg)
    try:
        wb.save(path)
    except PermissionError:
        raise ReportError(f"Cannot write {path.name}. Is it open in Excel? Close it and run again.") from None


# ---------------------------------------------------------------- e-mail

def _fmt_value(value: float, kind: str, symbol: str) -> str:
    return f"{symbol}{value:,.2f}" if kind == "money" else f"{value:,.0f}"


def _fmt_change(change: float | None) -> str:
    return "n/a" if change is None else f"{change:+.1%}"


def build_email(report: dict, cfg: dict, attachment: Path, draft: bool) -> EmailMessage:
    symbol = CURRENCY_SYMBOLS[cfg["currency"]]
    email_cfg = cfg["email"]
    subject = email_cfg["subject"].format(week=report["label"], week_start=report["week"].isoformat())
    top = report["products"][:3]

    text = ["Hi,", "", f"Here is the sales report for {report['label']}.", ""]
    for name, this, _, change, kind in report["kpis"]:
        text.append(f"- {name}: {_fmt_value(this, kind, symbol)} ({_fmt_change(change)} vs previous week)")
    text += ["", "Top products this week:"]
    text += [f"{i}. {p['product']}: {symbol}{p['revenue']:,.2f}" for i, p in enumerate(top, start=1)]
    text += ["", "Revenue by region (change vs previous week):"]
    text += [f"- {region}: {symbol}{values[-1]:,.2f} ({_fmt_change(change)})" for region, values, change in report["regions"]]
    text += ["", f"The full report is attached ({attachment.name}).", "", "This e-mail was created automatically."]

    def change_cell(change):
        colour = "#006100" if change and change > 0 else "#9C0006" if change and change < 0 else "#595959"
        return f'<td style="padding:4px 10px;color:{colour};text-align:right">{_fmt_change(change)}</td>'

    td = '<td style="padding:4px 10px;text-align:right">'
    th = f'<th style="padding:4px 10px;background:#{HEADER_FILL};color:#fff;text-align:left">'
    kpi_rows = "".join(f"<tr><td style='padding:4px 10px'><b>{escape(n)}</b></td>{td}{_fmt_value(v, k, symbol)}</td>"
                       f"{change_cell(c)}</tr>" for n, v, _, c, k in report["kpis"])
    region_rows = "".join(f"<tr><td style='padding:4px 10px'>{escape(r)}</td>{td}{symbol}{vals[-1]:,.2f}</td>"
                          f"{change_cell(c)}</tr>" for r, vals, c in report["regions"])
    top_rows = "".join(f"<li>{escape(p['product'])}: {symbol}{p['revenue']:,.2f}</li>" for p in top)
    html = f"""<html><body style="font-family:Segoe UI,Arial,sans-serif;font-size:14px;color:#222">
<p>Hi,</p>
<p>Here is the sales report for <b>{escape(report['label'])}</b>.</p>
<table style="border-collapse:collapse">
<tr>{th}Metric</th>{th}This week</th>{th}vs previous week</th></tr>{kpi_rows}</table>
<p><b>Top products this week</b></p><ol>{top_rows}</ol>
<p><b>Revenue by region</b></p>
<table style="border-collapse:collapse">
<tr>{th}Region</th>{th}This week</th>{th}vs previous week</th></tr>{region_rows}</table>
<p>The full report is attached ({escape(attachment.name)}).</p>
<p style="color:#888;font-size:12px">This e-mail was created automatically.</p>
</body></html>"""

    msg = EmailMessage()
    msg["Subject"] = subject
    if email_cfg["from"]:
        msg["From"] = email_cfg["from"]
    msg["To"] = ", ".join(email_cfg["to"])
    if email_cfg["cc"]:
        msg["Cc"] = ", ".join(email_cfg["cc"])
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="weekly-report.local")
    if draft:
        msg["X-Unsent"] = "1"  # Outlook opens the .eml as a draft that you can check and send
    msg.set_content("\n".join(text))
    msg.add_alternative(html, subtype="html")
    msg.add_attachment(attachment.read_bytes(), maintype=XLSX_MIME[0], subtype=XLSX_MIME[1],
                       filename=attachment.name)
    return msg


def save_eml(msg: EmailMessage, path: Path) -> None:
    path.write_bytes(msg.as_bytes(policy=policy.SMTP))


def smtp_settings(env_file: Path) -> dict:
    """Read SMTP settings from .env (next to config.json) or from environment variables."""
    from dotenv import load_dotenv

    load_dotenv(env_file, override=False)
    missing = [k for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD") if not os.environ.get(k, "").strip()]
    if missing:
        raise ReportError(f"Cannot send: {', '.join(missing)} not set. Copy .env.example to .env "
                          f"(next to config.json) and fill it in. Nothing was sent.")
    security = os.environ.get("SMTP_SECURITY", "starttls").strip().lower()
    if security not in SMTP_SECURITY:
        raise ReportError(f"SMTP_SECURITY must be one of: {', '.join(SMTP_SECURITY)} (got '{security}').")
    port = os.environ.get("SMTP_PORT", "").strip() or ("465" if security == "ssl" else "587")
    if not port.isdigit():
        raise ReportError(f"SMTP_PORT must be a number (got '{port}').")
    return {"host": os.environ["SMTP_HOST"].strip(), "port": int(port), "user": os.environ["SMTP_USER"].strip(),
            "password": os.environ["SMTP_PASSWORD"], "security": security}


def send_email(msg: EmailMessage, settings: dict) -> None:
    if "From" not in msg:
        msg["From"] = settings["user"]
    context = ssl.create_default_context()
    try:
        if settings["security"] == "ssl":
            server = smtplib.SMTP_SSL(settings["host"], settings["port"], timeout=30, context=context)
        else:
            server = smtplib.SMTP(settings["host"], settings["port"], timeout=30)
        with server:
            if settings["security"] == "starttls":
                server.starttls(context=context)
            server.login(settings["user"], settings["password"])
            server.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        raise ReportError("SMTP login failed. Check SMTP_USER and SMTP_PASSWORD in .env "
                          "(Gmail and Outlook need an app password). Nothing was sent.") from None
    except (smtplib.SMTPException, OSError) as e:
        raise ReportError(f"Could not send the e-mail through {settings['host']}:{settings['port']}: {e}") from None


# ---------------------------------------------------------------- main flow

def run(cfg: dict, send: bool = False) -> dict:
    sales, warnings = read_sales(cfg)
    report = build_report(sales, cfg)
    settings = smtp_settings(cfg["env_file"]) if send else None  # check settings before writing anything

    out_dir: Path = cfg["output_dir"]
    out_dir.mkdir(parents=True, exist_ok=True)
    excel_path, eml_path = out_dir / EXCEL_NAME, out_dir / EML_NAME
    write_excel(excel_path, sales, report, cfg)
    msg = build_email(report, cfg, excel_path, draft=not send)
    if send:
        send_email(msg, settings)
    save_eml(msg, eml_path)
    return {"report": report, "warnings": warnings, "rows_read": sales.attrs["rows_read"],
            "empty_rows": sales.attrs["empty_rows"], "excel": excel_path, "eml": eml_path, "sent": send,
            "recipients": cfg["email"]["to"] + cfg["email"]["cc"]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build a weekly Excel sales report and an e-mail with it attached.")
    parser.add_argument("--config", default=str(HERE / "config.json"), help="path to config.json")
    parser.add_argument("--week", help="any date in the report week, e.g. 2026-11-23 (default: latest week)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="only save the e-mail as a .eml file (default)")
    mode.add_argument("--send", action="store_true", help="send the e-mail with the SMTP settings from .env")
    args = parser.parse_args(argv)
    try:
        cfg = load_config(args.config)
        if args.week:
            cfg["report_week"] = parse_week(args.week)
        result = run(cfg, send=args.send)
    except ReportError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    report = result["report"]
    revenue = report["kpis"][0]
    symbol = CURRENCY_SYMBOLS[cfg["currency"]]
    print(f"Read {result['rows_read']} rows from {cfg['input']['path'].name} "
          f"({report['excluded_total']} cancelled/refunded rows left out)")
    for warning in result["warnings"]:
        print(f"Warning: {warning}", file=sys.stderr)
    print(f"Report week: {report['label']}")
    print(f"Revenue: {symbol}{revenue[1]:,.2f} ({_fmt_change(revenue[3])} vs previous week), "
          f"orders: {report['kpis'][1][1]:,}")
    print(f"Saved {result['excel']}")
    if result["sent"]:
        print(f"Sent the e-mail to {', '.join(result['recipients'])} (copy saved as {result['eml']})")
    else:
        print(f"Saved {result['eml']} (dry run: nothing was sent, use --send to send it)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
