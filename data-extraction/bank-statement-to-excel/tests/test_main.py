import csv
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import load_workbook
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

import main
from main import StatementError, Transaction, parse_amount, row_date
from make_sample_data import generate

HERE = Path(__file__).resolve().parents[1]


def write_config(tmp_path: Path, **changes) -> Path:
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    cfg.update(input_dir=str(tmp_path / "pdfs"), output_dir=str(tmp_path / "output"), **changes)
    path = tmp_path / "config.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    return path


def run_folder(tmp_path: Path, **changes) -> dict:
    return main.run(main.load_config(write_config(tmp_path, **changes)))


def fernhill_pdf(path: Path, rows: list[tuple[str, str, str, str, str]], opening="1,000.00", closing="1,000.00",
                 period="Statement period: 1 December 2026 to 31 January 2027") -> Path:
    """A one-page statement in the Fernhill layout. rows: (date, description, out, in, balance)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=A4, invariant=1)
    w, h = A4

    def put(x, y, s, right=False):
        c.setFont("Helvetica", 9)
        (c.drawRightString if right else c.drawString)(x, y, s)

    put(50, h - 60, "Fernhill Bank")
    put(330, h - 100, "Account number ending 1111")
    put(330, h - 114, period)
    y = h - 190
    for x, label, right in ((50, "Date", False), (100, "Description", False), (400, "Money out", True),
                            (472, "Money in", True), (w - 50, "Balance", True)):
        put(x, y, label, right)
    y -= 20
    for day, desc, out, inn, bal in [("01 Dec", "Balance brought forward", "", "", opening), *rows,
                                     ("31 Jan", "Balance carried forward", "", "", closing)]:
        put(50, y, day)
        put(100, y, desc)
        put(400, y, out, True)
        put(472, y, inn, True)
        put(w - 50, y, bal, True)
        y -= 16
    c.save()
    return path


# ---------------------------------------------------------------- full run on the sample statements

@pytest.fixture(scope="module")
def sample_run(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("sample")
    truth = generate(tmp_path / "pdfs")
    result = run_folder(tmp_path)
    by_file = {st.file: st for st in result["statements"]}
    return result, truth, by_file, tmp_path / "output"


def test_sample_reads_every_transaction_exactly(sample_run):
    _, truth, by_file, _ = sample_run
    assert len(truth) == 5
    for t in truth:
        st = by_file[t["file"]]
        got = [(x.day, x.description, float(x.amount), None if x.balance is None else float(x.balance))
               for x in st.transactions]
        assert got == t["rows"], t["file"]
        assert (st.bank, st.currency, st.account) == (t["bank"], t["currency"], t["account"])
        assert st.period == (t["start"], t["end"])
        assert float(st.opening) == t["opening"] and float(st.closing) == t["closing"]


def test_sample_wrapped_descriptions_are_joined(sample_run):
    _, _, by_file, _ = sample_run
    descriptions = [t.description for st in by_file.values() for t in st.transactions]
    assert "CARD PAYMENT TO PIXELFORGE SOFTWARE ANNUAL PLAN MONTHLY INSTALMENT" in descriptions
    assert not any(d in ("RENT", "SAME DAY DELIVERY") for d in descriptions)


def test_sample_money_in_and_out_are_not_mixed_up(sample_run):
    _, _, by_file, _ = sample_run
    for st in by_file.values():
        for t in st.transactions:
            if t.description.startswith("PAYMENT FROM"):
                assert t.amount > 0
            else:
                assert t.amount < 0


def test_sample_flags_only_the_planted_problems(sample_run):
    _, truth, by_file, _ = sample_run
    for t in truth:
        st = by_file[t["file"]]
        notes = " | ".join(st.checks + [c for x in st.transactions for c in x.checks])
        if not t["expected_checks"]:
            assert st.status == "OK" and notes == "", t["file"]
        for expected in t["expected_checks"]:
            word = {"duplicate": "possible duplicate", "missing_page": "page 2 of 3 is missing",
                    "balance": "balance should be"}[expected]
            assert word in notes, t["file"]


def test_sample_missing_page_is_reported_once(sample_run):
    _, _, by_file, _ = sample_run
    st = by_file["bluewater_checking_nov2026.pdf"]
    flagged = [t for t in st.transactions if t.checks]
    assert len(flagged) == 1 and flagged[0].page == 3
    assert st.calculated_closing != st.closing  # rows are missing, so the totals cannot match


def test_sample_running_balance_matches_every_printed_balance(sample_run):
    _, _, by_file, _ = sample_run
    st = by_file["Fernhill_statement_2026-09.pdf"]
    assert all(t.running == t.balance for t in st.transactions)
    assert st.calculated_closing == st.closing


def test_sample_excel_csv_and_report(sample_run):
    result, _, by_file, out_dir = sample_run
    wb = load_workbook(out_dir / main.EXCEL_NAME)
    assert wb.sheetnames == ["Transactions", "Statements", "By category"]
    total = sum(len(st.transactions) for st in by_file.values())
    assert wb["Transactions"].max_row - 1 == total
    statuses = [r[main.ST_HEADERS.index("Status")].value for r in wb["Statements"].iter_rows(min_row=2)]
    assert sorted(statuses) == ["Check", "Check", "OK", "OK", "OK"]
    categories = {r[1].value for r in wb["By category"].iter_rows(min_row=2)}
    assert "Uncategorised" not in categories and "Income" in categories
    with (out_dir / main.CSV_NAME).open(encoding="utf-8-sig") as f:
        assert len(list(csv.DictReader(f))) == total
    report = (out_dir / main.REPORT_NAME).read_text(encoding="utf-8")
    assert report.count("reconciles") == 3


# ---------------------------------------------------------------- small parts

@pytest.mark.parametrize("text, expected", [
    ("1,234.56", Decimal("1234.56")), ("-45.20", Decimal("-45.20")), ("(45.20)", Decimal("-45.20")),
    ("$12.00", Decimal("12.00")),
])
def test_parse_amount(text, expected):
    assert parse_amount(text) == expected


def test_row_date_takes_the_year_from_the_period():
    period = (date(2026, 12, 1), date(2027, 1, 31))
    assert row_date("15 Dec", "%d %b", period) == date(2026, 12, 15)
    assert row_date("03 Jan", "%d %b", period) == date(2027, 1, 3)
    assert row_date("01/03", "%m/%d", (date(2026, 1, 1), date(2026, 1, 31))) == date(2026, 1, 3)
    assert row_date("Page", "%d %b", period) is None


def test_categorise():
    cats = {"Travel": ["TAXI"], "Income": ["PAYMENT FROM"]}
    assert main.categorise(Transaction("f", 1, None, "CARD PAYMENT TO TAXIFLOW"), cats) == "Travel"
    assert main.categorise(Transaction("f", 1, None, "SOMETHING ELSE"), cats) == "Uncategorised"


# ---------------------------------------------------------------- edge cases

def test_year_end_statement_and_reconciliation(tmp_path):
    fernhill_pdf(tmp_path / "pdfs" / "dec.pdf", [("20 Dec", "CARD PAYMENT TO TAXIFLOW", "100.00", "", "900.00"),
                                                 ("05 Jan", "PAYMENT FROM BRAMBLE DIGITAL", "", "250.00", "1,150.00")],
                 closing="1,150.00")
    st = run_folder(tmp_path)["statements"][0]
    assert st.status == "OK"
    assert [t.day for t in st.transactions] == [date(2026, 12, 20), date(2027, 1, 5)]
    assert [t.category for t in st.transactions] == ["Travel", "Income"]


def test_wrong_printed_balance_is_flagged(tmp_path):
    fernhill_pdf(tmp_path / "pdfs" / "bad.pdf", [("20 Dec", "CARD PAYMENT TO TAXIFLOW", "100.00", "", "800.00")],
                 closing="800.00")
    st = run_folder(tmp_path)["statements"][0]
    assert "balance should be 900.00, statement says 800.00" in st.transactions[0].checks[0]


def test_closing_balance_mismatch(tmp_path):
    fernhill_pdf(tmp_path / "pdfs" / "bad.pdf", [("20 Dec", "CARD PAYMENT TO TAXIFLOW", "100.00", "", "900.00")],
                 closing="950.00")
    st = run_folder(tmp_path)["statements"][0]
    assert any("closing balance says 950.00" in c for c in st.checks)


def test_unknown_bank_scan_and_damaged_file(tmp_path):
    fernhill_pdf(tmp_path / "pdfs" / "a_ok.pdf", [("20 Dec", "CARD PAYMENT TO TAXIFLOW", "100.00", "", "900.00")],
                 closing="900.00")
    other = tmp_path / "pdfs" / "other_bank.pdf"
    c = canvas.Canvas(str(other), invariant=1)
    c.drawString(50, 750, "Some Other Bank plc - statement of account for November 2026")
    c.save()
    blank = canvas.Canvas(str(tmp_path / "pdfs" / "scan.pdf"), invariant=1)
    blank.showPage()
    blank.save()
    (tmp_path / "pdfs" / "broken.pdf").write_bytes(b"%PDF-1.4 not a real pdf")
    by_file = {st.file: st for st in run_folder(tmp_path)["statements"]}
    assert by_file["a_ok.pdf"].status == "OK"
    assert "bank not recognised" in by_file["other_bank.pdf"].checks[0]
    assert "scanned PDF" in by_file["scan.pdf"].checks[0]
    assert "cannot open the PDF" in by_file["broken.pdf"].checks[0]


def test_empty_and_missing_folder(tmp_path):
    with pytest.raises(StatementError, match="Input folder not found"):
        run_folder(tmp_path)
    (tmp_path / "pdfs").mkdir()
    with pytest.raises(StatementError, match="No PDF files"):
        run_folder(tmp_path)


def test_bad_config(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"banks": [{"name": "X", "detect": "X", "date_format": "%d %b",
                                           "columns": {"date": "Date", "description": "Details"}}]}),
                    encoding="utf-8")
    with pytest.raises(StatementError, match="either amount or money_out"):
        main.load_config(path)
    path.write_text("{ broken", encoding="utf-8")
    with pytest.raises(StatementError, match="not valid JSON"):
        main.load_config(path)


def test_main_prints_one_line_error(tmp_path, capsys):
    assert main.main(["--config", str(tmp_path / "missing.json")]) == 1
    err = capsys.readouterr().err
    assert err.startswith("Error: Config file not found") and "Traceback" not in err
