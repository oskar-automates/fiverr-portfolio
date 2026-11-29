"""csv-clean-merge: merge messy customer lists (CSV/Excel) into one clean Excel file.

What it does:
  1. reads every input file listed in config.json and maps its columns to one layout,
  2. removes empty rows and cleans values (spaces, letter case, phones, dates, e-mails),
  3. removes duplicates by e-mail (keeps the most complete row and fills its gaps),
  4. writes output/clean_customers.xlsx (sheets: clean, duplicates_removed, needs_review)
     and output/change_report.md.

Run:  python main.py            (uses config.json next to this file)
      python main.py --config my_config.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
FIELDS = ["email", "first_name", "last_name", "phone", "signup_date", "city"]
FIELD_TITLES = {"email": "Email", "first_name": "First name", "last_name": "Last name",
                "phone": "Phone", "signup_date": "Signup date", "city": "City"}
EXCEL_NAME = "clean_customers.xlsx"
REPORT_NAME = "change_report.md"

# country -> (calling code, digits in the national number, trunk prefix used inside the country)
COUNTRIES = {"US": ("1", 10, ""), "UK": ("44", 10, "0")}
COUNTRY_ALIASES = {"GB": "UK", "USA": "US"}

EMAIL_RE = re.compile(r"^[a-z0-9._%+'-]+@[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}$")
DATE_FORMATS_START = ["%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S"]
DATE_FORMATS_DAY_FIRST = ["%d/%m/%Y", "%d.%m.%Y", "%d-%m-%Y"]
DATE_FORMATS_MONTH_FIRST = ["%m/%d/%Y", "%m.%d.%Y", "%m-%d-%Y"]
DATE_FORMATS_TEXT = ["%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%d %B %Y"]


class CleanMergeError(Exception):
    """A problem the user can fix (missing file, wrong column name...). Shown without a traceback."""


# ---------------------------------------------------------------- config

def load_config(path: str | Path) -> dict:
    path = Path(path).resolve()
    if not path.exists():
        raise CleanMergeError(f"Config file not found: {path}")
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise CleanMergeError(f"{path.name} is not valid JSON (line {e.lineno}): {e.msg}") from None

    inputs = cfg.get("inputs")
    if not inputs:
        raise CleanMergeError(f"{path.name} has no 'inputs'. Add at least one input file.")
    key = cfg.setdefault("dedupe_on", "email")
    if key not in FIELDS:
        raise CleanMergeError(f"'dedupe_on' must be one of: {', '.join(FIELDS)} (got '{key}').")

    for i, inp in enumerate(inputs, start=1):
        if "path" not in inp or "columns" not in inp:
            raise CleanMergeError(f"Input #{i} in {path.name} needs 'path' and 'columns'.")
        unknown = set(inp["columns"]) - set(FIELDS)
        if unknown:
            raise CleanMergeError(f"Input #{i}: unknown field(s) {sorted(unknown)}. Allowed: {', '.join(FIELDS)}.")
        if key not in inp["columns"]:
            raise CleanMergeError(f"Input #{i} must map the '{key}' column (used to find duplicates).")
        inp["path"] = (path.parent / inp["path"]).resolve()
        inp.setdefault("dayfirst", False)

    country = str(cfg.get("default_country", "US")).upper()
    country = COUNTRY_ALIASES.get(country, country)
    if country not in COUNTRIES:
        raise CleanMergeError(f"'default_country' must be one of: {', '.join(COUNTRIES)} (got '{country}').")
    cfg["default_country"] = country
    cfg["output_dir"] = (path.parent / cfg.get("output_dir", "output")).resolve()
    cfg.setdefault("limits", {"max_rows": 10000, "max_files": 2})
    return cfg


# ---------------------------------------------------------------- reading

def _header_key(name) -> str:
    return re.sub(r"\s+", " ", str(name)).strip().lower()


def read_input(inp: dict) -> pd.DataFrame:
    """Read one file and return it with the standard column names plus source_file / source_row."""
    path: Path = inp["path"]
    if not path.exists():
        raise CleanMergeError(f"Input file not found: {path}")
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
            raise CleanMergeError(f"{path.name}: unsupported file type '{suffix}'. Use .csv or .xlsx.")
    except pd.errors.EmptyDataError:
        raise CleanMergeError(f"{path.name} is empty. Check that you exported the right file.") from None
    except (ValueError, KeyError) as e:
        if isinstance(e, CleanMergeError):
            raise
        raise CleanMergeError(f"Cannot read {path.name}: {e}") from None

    if df.columns.empty or df.empty:
        raise CleanMergeError(f"{path.name} is empty (no data rows). Check that you exported the right file.")

    lookup = {_header_key(c): c for c in df.columns}
    out = pd.DataFrame(index=df.index)
    for field in FIELDS:
        source_col = inp["columns"].get(field)
        if source_col is None:
            out[field] = None
            continue
        actual = lookup.get(_header_key(source_col))
        if actual is None:
            found = ", ".join(str(c) for c in df.columns)
            raise CleanMergeError(
                f"{path.name}: column '{source_col}' (for {field}) not found. Columns in the file: {found}. "
                f"Fix the column name in config.json."
            )
        out[field] = df[actual].astype(object)
    out["source_file"] = path.name
    out["source_row"] = [i + 2 for i in range(len(out))]  # row number as seen in Excel (row 1 = header)
    return out


# ---------------------------------------------------------------- cleaning one value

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
    """Value as a trimmed string with single spaces, or None when blank."""
    if is_blank(value):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, datetime):
        return value.date().isoformat()
    return re.sub(r"\s+", " ", str(value)).strip()


def normalize_email(value) -> tuple[str | None, bool]:
    """Return (clean e-mail, is_valid). Blank -> (None, True)."""
    text = as_text(value)
    if text is None:
        return None, True
    email = text.replace(" ", "").lower()
    return (email, True) if EMAIL_RE.match(email) else (None, False)


def normalize_name(value) -> str | None:
    """Fix ALL CAPS / all lower words, keep words that already have mixed case (McDonald)."""
    text = as_text(value)
    if text is None:
        return None
    return " ".join(w.title() if w.islower() or w.isupper() else w for w in text.split(" "))


def _format_phone(cc: str, nsn: str) -> str:
    if cc == "1":
        return f"+1 {nsn[:3]} {nsn[3:6]} {nsn[6:]}"
    if cc == "44":
        if nsn.startswith("2"):
            return f"+44 {nsn[:2]} {nsn[2:6]} {nsn[6:]}"
        if nsn.startswith("7"):
            return f"+44 {nsn[:4]} {nsn[4:]}"
        return f"+44 {nsn[:3]} {nsn[3:6]} {nsn[6:]}"
    return f"+{cc} {nsn}"


def normalize_phone(value, default_country: str = "US") -> tuple[str | None, bool]:
    """Return (phone in +CC format, is_valid). Supports US and UK numbers. Blank -> (None, True)."""
    text = as_text(value)
    if text is None:
        return None, True
    digits = re.sub(r"\D", "", text)
    international = text.startswith("+") or digits.startswith("00")
    if digits.startswith("00"):
        digits = digits[2:]

    if international:
        for cc, length, trunk in COUNTRIES.values():
            if not digits.startswith(cc):
                continue
            rest = digits[len(cc):]
            if trunk and rest.startswith(trunk) and len(rest) == length + len(trunk):  # +44 (0)20 ...
                rest = rest[len(trunk):]
            if len(rest) == length:
                return _format_phone(cc, rest), True
        if 8 <= len(digits) <= 15:  # other countries: keep the digits, just add "+"
            return f"+{digits}", True
        return None, False

    # national number: try the default country first, then the others
    order = [default_country] + [c for c in COUNTRIES if c != default_country]
    for country in order:
        cc, length, trunk = COUNTRIES[country]
        if trunk and digits.startswith(trunk) and len(digits) == length + len(trunk):
            return _format_phone(cc, digits[len(trunk):]), True
        if not trunk and len(digits) == length and country == default_country:
            return _format_phone(cc, digits), True
        if not trunk and digits.startswith(cc) and len(digits) == length + len(cc):  # 1-212-555-0147
            return _format_phone(cc, digits[len(cc):]), True
    return None, False


def normalize_date(value, dayfirst: bool = False) -> tuple[date | None, bool]:
    """Return (date, is_valid). Accepts Excel dates and common text formats. Blank -> (None, True)."""
    if is_blank(value):
        return None, True
    if isinstance(value, datetime):
        return value.date(), True
    if isinstance(value, date):
        return value, True
    text = as_text(value)
    middle = DATE_FORMATS_DAY_FIRST if dayfirst else DATE_FORMATS_MONTH_FIRST
    for fmt in DATE_FORMATS_START + middle + DATE_FORMATS_TEXT:
        try:
            return datetime.strptime(text, fmt).date(), True
        except ValueError:
            continue
    return None, False


# ---------------------------------------------------------------- cleaning all rows

def clean_rows(frames: list[tuple[pd.DataFrame, dict]], default_country: str, stats: dict) -> list[dict]:
    """Normalize every row. Returns records with clean values, raw values and a list of problems."""
    records = []
    for df, inp in frames:
        for row in df.to_dict("records"):
            if all(is_blank(row[f]) for f in FIELDS):
                stats["empty_rows"] += 1
                continue
            rec = {"source": f"{row['source_file']} row {row['source_row']}", "raw": {}, "problems": {}}
            for field in FIELDS:
                raw = row[field]
                rec["raw"][field] = as_text(raw)
                if field == "email":
                    value, ok = normalize_email(raw)
                elif field == "phone":
                    value, ok = normalize_phone(raw, default_country)
                elif field == "signup_date":
                    value, ok = normalize_date(raw, inp["dayfirst"])
                else:
                    value, ok = normalize_name(raw), True
                if not ok:
                    rec["problems"][field] = f"{FIELD_TITLES[field].lower()} not recognised: '{rec['raw'][field]}'"
                rec[field] = value
                shown = value.isoformat() if isinstance(value, date) else value
                if ok and value is not None and shown != rec["raw"][field]:
                    stats["fixed"][field] += 1
            records.append(rec)
    return records


def _completeness(rec: dict) -> int:
    return sum(rec[f] is not None for f in FIELDS)


def dedupe(records: list[dict], key: str) -> tuple[list[dict], list[dict], list[dict], int]:
    """Split records into (kept, duplicates_removed, needs_review, gaps_filled)."""
    review, groups = [], {}
    for order, rec in enumerate(records):
        rec["order"] = order
        if key in rec["problems"]:
            review.append(rec)
        elif rec[key] is None:
            rec["problems"][key] = f"missing {FIELD_TITLES[key].lower()}"
            review.append(rec)
        else:
            groups.setdefault(rec[key], []).append(rec)

    kept, duplicates, gaps_filled = [], [], 0
    for group in groups.values():
        group.sort(key=lambda r: (-_completeness(r), r["signup_date"] or date.max, r["order"]))
        best, others = group[0], group[1:]
        for field in FIELDS:  # fill empty fields of the kept row from its duplicates
            if best[field] is None:
                donor = next((o for o in others if o[field] is not None), None)
                if donor is not None:
                    best[field] = donor[field]
                    best["problems"].pop(field, None)
                    gaps_filled += 1
        for other in others:
            other["kept_from"] = best["source"]
        duplicates.extend(others)
        (review if best["problems"] else kept).append(best)
    return kept, duplicates, review, gaps_filled


# ---------------------------------------------------------------- output

def _frame(records: list[dict], extra: list[str], review: bool = False) -> pd.DataFrame:
    rows = []
    for rec in records:
        row = {}
        if review:
            row["reason"] = "; ".join(rec["problems"].values())
        for field in FIELDS:
            value = rec[field]
            if review and value is None:
                value = rec["raw"][field]  # show the original value so a person can fix it
            row[FIELD_TITLES[field]] = value
        for col in extra:
            row[col] = rec.get(col)
        rows.append(row)
    columns = (["reason"] if review else []) + [FIELD_TITLES[f] for f in FIELDS] + extra
    return pd.DataFrame(rows, columns=columns)


def write_excel(path: Path, sheets: dict[str, pd.DataFrame]) -> None:
    from openpyxl.styles import Font, PatternFill

    try:
        with pd.ExcelWriter(path, engine="openpyxl", date_format="YYYY-MM-DD") as writer:
            for name, df in sheets.items():
                df.to_excel(writer, sheet_name=name, index=False)
                ws = writer.sheets[name]
                for cell in ws[1]:
                    cell.font = Font(bold=True, color="FFFFFF")
                    cell.fill = PatternFill("solid", fgColor="2F5597")
                ws.freeze_panes = "A2"
                ws.auto_filter.ref = ws.dimensions
                for i, col in enumerate(df.columns, start=1):
                    longest = max([len(str(col))] + [len(str(v)) for v in df[col] if v is not None])
                    ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = min(longest + 2, 60)
                for row in ws.iter_rows(min_row=2):
                    for cell in row:
                        if isinstance(cell.value, (date, datetime)):
                            cell.number_format = "YYYY-MM-DD"
    except PermissionError:
        raise CleanMergeError(f"Cannot write {path.name}. Is it open in Excel? Close it and run again.") from None


def write_report(path: Path, stats: dict, review: list[dict]) -> None:
    lines = ["# Change report", ""]
    lines += ["## Summary", "", "| Step | Rows |", "|---|---:|"]
    for name, count in stats["rows_in"].items():
        lines.append(f"| Rows read from `{name}` | {count} |")
    lines += [
        f"| Empty rows removed | {stats['empty_rows']} |",
        f"| Duplicates removed | {stats['duplicates']} |",
        f"| Rows sent to `needs_review` | {stats['review']} |",
        f"| **Clean rows written** | **{stats['clean']}** |",
        "",
        "## Values fixed",
        "",
        "| Column | Values fixed |",
        "|---|---:|",
    ]
    for field in FIELDS:
        lines.append(f"| {FIELD_TITLES[field]} | {stats['fixed'][field]} |")
    lines += [
        "",
        "Fixes include: extra spaces, letter case, phone numbers in one format (+1 / +44), "
        "dates in one format (YYYY-MM-DD).",
        f"Empty fields filled in from a duplicate row: {stats['gaps_filled']}.",
        "",
        "## Needs review",
        "",
    ]
    if review:
        lines += [f"- {r['source']}: {'; '.join(r['problems'].values())}" for r in review]
    else:
        lines.append("Nothing to review.")
    lines += ["", "## Warnings", ""]
    lines += [f"- {w}" for w in stats["warnings"]] or ["None."]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- main flow

def run(cfg: dict) -> dict:
    stats = {"rows_in": {}, "empty_rows": 0, "fixed": dict.fromkeys(FIELDS, 0),
             "duplicates": 0, "gaps_filled": 0, "review": 0, "clean": 0, "warnings": []}

    frames = []
    for i, inp in enumerate(cfg["inputs"], start=1):
        df = read_input(inp)
        name = inp["path"].name
        if name in stats["rows_in"]:  # two inputs with the same file name
            name = f"{name} (input #{i})"
        stats["rows_in"][name] = len(df)
        frames.append((df, inp))

    limits = cfg["limits"]
    total = sum(stats["rows_in"].values())
    if len(frames) > limits.get("max_files", 2):
        stats["warnings"].append(
            f"{len(frames)} input files exceeds the Basic package limit of {limits['max_files']} files.")
    if total > limits.get("max_rows", 10000):
        stats["warnings"].append(
            f"{total} rows exceeds the Basic package limit of {limits['max_rows']} rows.")

    records = clean_rows(frames, cfg["default_country"], stats)
    kept, duplicates, review, stats["gaps_filled"] = dedupe(records, cfg["dedupe_on"])
    kept.sort(key=lambda r: ((r["last_name"] or "~").lower(), (r["first_name"] or "~").lower()))
    review.sort(key=lambda r: r["order"])
    stats.update(duplicates=len(duplicates), review=len(review), clean=len(kept))

    out_dir: Path = cfg["output_dir"]
    out_dir.mkdir(parents=True, exist_ok=True)
    write_excel(out_dir / EXCEL_NAME, {
        "clean": _frame(kept, ["source"]),
        "duplicates_removed": _frame(duplicates, ["source", "kept_from"]),
        "needs_review": _frame(review, ["source"], review=True),
    })
    write_report(out_dir / REPORT_NAME, stats, review)
    stats["output_dir"] = out_dir
    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Merge and clean customer lists into one Excel file.")
    parser.add_argument("--config", default=str(HERE / "config.json"), help="path to config.json")
    args = parser.parse_args(argv)
    try:
        cfg = load_config(args.config)
        stats = run(cfg)
    except CleanMergeError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    for name, count in stats["rows_in"].items():
        print(f"Read {count} rows from {name}")
    for warning in stats["warnings"]:
        print(f"Warning: {warning}", file=sys.stderr)
    print(f"Done: {stats['clean']} clean rows, {stats['duplicates']} duplicates removed, "
          f"{stats['review']} rows need review, {stats['empty_rows']} empty rows removed.")
    print(f"Saved {stats['output_dir'] / EXCEL_NAME}")
    print(f"Saved {stats['output_dir'] / REPORT_NAME}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
