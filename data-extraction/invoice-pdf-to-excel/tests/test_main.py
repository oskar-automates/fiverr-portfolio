import csv
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import load_workbook
from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen import canvas

import main
from main import ExtractError, label_hits, parse_date, parse_money
from make_sample_data import generate

HERE = Path(__file__).resolve().parents[1]


def write_config(tmp_path: Path, **changes) -> Path:
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    cfg.update(input_dir=str(tmp_path / "pdfs"), output_dir=str(tmp_path / "output"), **changes)
    path = tmp_path / "config.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    return path


def text_pdf(path: Path, lines: list[str]) -> Path:
    """A simple one-page PDF with one text line per row (for small edge-case tests)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=LETTER, invariant=1)
    y = 740
    for line in lines:
        c.setFont("Helvetica", 10)
        c.drawString(50, y, line)
        y -= 16
    c.save()
    return path


SIMPLE = ["Fernway Garden Supplies", "INVOICE", "Invoice #: FG-501", "Invoice Date: 2026-11-02",
          "Description Qty Unit Price Amount", "Plant pots, large 4 $12.50 $50.00", "Compost 50 L 2 $9.00 $18.00",
          "Subtotal $68.00", "Total $68.00"]


def run_folder(tmp_path: Path, **changes) -> dict:
    return main.run(main.load_config(write_config(tmp_path, **changes)))


# ---------------------------------------------------------------- full run on the sample invoices

@pytest.fixture(scope="module")
def sample_run(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("sample")
    truth = generate(tmp_path / "pdfs")
    stats = run_folder(tmp_path)
    by_file = {inv.file: inv for inv in stats["invoices"]}
    return stats, truth, by_file, tmp_path / "output"


def test_sample_reads_all_files(sample_run):
    stats, truth, by_file, _ = sample_run
    assert stats["files"] == len(truth) == 20
    assert stats["pages"] == 21
    assert sum(1 for inv in by_file.values() if inv.status == "OK") == 16


def test_sample_flags_exactly_the_planted_problems(sample_run):
    _, truth, by_file, _ = sample_run
    for t in truth:
        messages = " | ".join(m for _, m in by_file[t["file"]].checks)
        if not t["expected_checks"]:
            assert messages == "", t["file"]
        for expected in t["expected_checks"]:
            word = {"total": "total says", "duplicate": "duplicate of", "scanned": "scanned PDF"}[expected]
            assert word in messages, t["file"]


def test_sample_values_match_the_invoices(sample_run):
    _, truth, by_file, _ = sample_run
    for t in truth:
        if t["scanned"]:
            continue
        inv = by_file[t["file"]]
        v = inv.values
        assert inv.vendor == t["vendor"]
        assert inv.currency == t["currency"]
        assert v["invoice_number"] == t["invoice_number"]
        assert v["invoice_date"] == t["invoice_date"]
        assert v.get("due_date") == t["due_date"]
        for name in ("subtotal", "tax", "total"):
            assert float(v[name]) == pytest.approx(t[name]), (t["file"], name)
        got = [(l["description"], float(l["qty"]), float(l["unit_price"]), float(l["amount"])) for l in inv.lines]
        assert got == t["lines"], t["file"]


def test_sample_two_page_invoice_and_discount_line(sample_run):
    _, _, by_file, _ = sample_run
    long_invoice = max(by_file.values(), key=lambda inv: len(inv.lines))
    assert long_invoice.pages == 2 and len(long_invoice.lines) == 34
    discounts = [l for inv in by_file.values() for l in inv.lines if l["amount"] < 0]
    assert len(discounts) == 1 and discounts[0]["amount"] == Decimal("-25.00")


def test_sample_copy_not_original_is_the_duplicate(sample_run):
    _, _, by_file, _ = sample_run
    copies = [inv for inv in by_file.values() if any("duplicate" in m for _, m in inv.checks)]
    assert [inv.file for inv in copies] == ["Pinecrest invoice 1044 (1).pdf"]


def test_sample_excel_has_sheets_and_marks_cells(sample_run):
    _, _, by_file, out_dir = sample_run
    wb = load_workbook(out_dir / main.EXCEL_NAME)
    assert wb.sheetnames == ["Invoices", "Line items", "Totals by vendor"]
    ws = wb["Invoices"]
    headers = [c.value for c in ws[1]]
    rows = {r[0].value: r for r in ws.iter_rows(min_row=2)}
    assert len(rows) == 20
    wrong = next(f for f, inv in by_file.items() if any("total says" in m for _, m in inv.checks))
    total_cell = rows[wrong][headers.index("Total")]
    assert total_cell.fill.fgColor.rgb.endswith("FFF2CC")
    assert rows[wrong][headers.index("Status")].value == "Check"
    assert wb["Line items"].max_row - 1 == sum(len(inv.lines) for inv in by_file.values())
    vendors = [r[0].value for r in wb["Totals by vendor"].iter_rows(min_row=2)]
    assert len(vendors) == 5


def test_sample_csv_and_report(sample_run):
    _, _, _, out_dir = sample_run
    raw = (out_dir / main.INVOICES_CSV).read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")  # BOM so Excel opens it as UTF-8
    with (out_dir / main.INVOICES_CSV).open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 20 and rows[0]["Invoice date"].count("-") == 2
    report = (out_dir / main.REPORT_NAME).read_text(encoding="utf-8")
    assert "Invoices to check" in report and "Spot check" in report


# ---------------------------------------------------------------- single values

@pytest.mark.parametrize("text, expected", [
    ("$1,234.50", Decimal("1234.50")), ("£45.00", Decimal("45.00")), ("-$25.00", Decimal("-25.00")),
    ("(25.00)", Decimal("-25.00")), ("€0.08", Decimal("0.08")),
])
def test_parse_money(text, expected):
    assert parse_money(text) == expected


def test_find_money_ignores_percentages_and_dates():
    assert main.find_money("Sales Tax (8.875%) $43.71") == [Decimal("43.71")]
    assert main.find_money("Date: 09/05/2026") == []


@pytest.mark.parametrize("text, order, expected", [
    ("09/05/2026", "month_first", date(2026, 9, 5)),
    ("09/05/2026", "day_first", date(2026, 5, 9)),
    ("Sep 8, 2026", "month_first", date(2026, 9, 8)),
    ("November 17, 2026", "day_first", date(2026, 11, 17)),
    ("8 October 2026", "month_first", date(2026, 10, 8)),
    ("3rd March 2026", "day_first", date(2026, 3, 3)),
    ("2026-11-02", "day_first", date(2026, 11, 2)),
    ("31/02/2026", "day_first", None),
    ("on delivery", "day_first", None),
])
def test_parse_date(text, order, expected):
    assert parse_date(text, order) == expected


def test_longest_label_wins():
    labels = {"invoice_date": ["Date"], "due_date": ["Due Date", "Due"], "total": ["Total due", "Total"]}
    hits = label_hits(["Due Date: 10/02/2026", "Invoice Date: 10/01/2026", "Total due (USD) $5.00"], labels)
    assert hits["invoice_date"] == [(1, "10/01/2026")]
    assert hits["due_date"] == [(0, "10/02/2026")]
    assert hits["total"] == [(2, "(USD) $5.00")]


# ---------------------------------------------------------------- edge cases

def test_no_tax_line_when_subtotal_equals_total(tmp_path):
    text_pdf(tmp_path / "pdfs" / "fernway.pdf", SIMPLE)
    inv = run_folder(tmp_path, known_vendors=["Fernway Garden Supplies"])["invoices"][0]
    assert inv.status == "OK" and inv.values["tax"] == Decimal("0.00")


def test_unknown_vendor_is_flagged(tmp_path):
    text_pdf(tmp_path / "pdfs" / "fernway.pdf", SIMPLE)
    inv = run_folder(tmp_path, known_vendors=[])["invoices"][0]
    assert inv.vendor == "Fernway Garden Supplies"
    assert inv.checks[0][0] == "vendor"


def test_wrong_line_amount_and_missing_number(tmp_path):
    lines = [line for line in SIMPLE if not line.startswith("Invoice #")]
    lines[4] = "Plant pots, large 4 $12.50 $60.00"
    lines[6] = "Subtotal $78.00"
    lines[7] = "Total $78.00"
    text_pdf(tmp_path / "pdfs" / "bad.pdf", lines)
    inv = run_folder(tmp_path, known_vendors=["Fernway Garden Supplies"])["invoices"][0]
    fields = [f for f, _ in inv.checks]
    assert "invoice_number" in fields and "lines" in fields
    assert inv.lines[0]["check"].startswith("4 x 12.50 = 50.00")


def test_damaged_pdf_does_not_stop_the_batch(tmp_path):
    text_pdf(tmp_path / "pdfs" / "good.pdf", SIMPLE)
    (tmp_path / "pdfs" / "broken.pdf").write_bytes(b"%PDF-1.4 this is not really a pdf")
    invoices = run_folder(tmp_path, known_vendors=["Fernway Garden Supplies"])["invoices"]
    by_file = {inv.file: inv for inv in invoices}
    assert by_file["good.pdf"].status == "OK"
    assert "cannot open the PDF" in by_file["broken.pdf"].checks[0][1]


def test_page_limit_warning(tmp_path):
    text_pdf(tmp_path / "pdfs" / "a.pdf", SIMPLE)
    text_pdf(tmp_path / "pdfs" / "b.pdf", SIMPLE)
    stats = run_folder(tmp_path, limits={"max_pages": 1})
    assert "exceeds the package limit" in stats["warnings"][0]


def test_empty_folder(tmp_path):
    (tmp_path / "pdfs").mkdir()
    with pytest.raises(ExtractError, match="No PDF files"):
        run_folder(tmp_path)


def test_missing_folder(tmp_path):
    with pytest.raises(ExtractError, match="Input folder not found"):
        run_folder(tmp_path)


def test_bad_config(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{ not json", encoding="utf-8")
    with pytest.raises(ExtractError, match="not valid JSON"):
        main.load_config(path)
    path.write_text(json.dumps({"labels": {"invoice_number": ["No"], "invoice_date": ["Date"],
                                           "total": ["Total"], "po_number": ["PO"]}}), encoding="utf-8")
    with pytest.raises(ExtractError, match="unknown field"):
        main.load_config(path)


def test_main_prints_one_line_error(tmp_path, capsys):
    assert main.main(["--config", str(tmp_path / "missing.json")]) == 1
    err = capsys.readouterr().err
    assert err.startswith("Error: Config file not found") and "Traceback" not in err
