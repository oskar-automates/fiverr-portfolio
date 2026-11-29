import json
from datetime import date, datetime
from email import message_from_bytes, policy
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import load_workbook

import main
from main import ReportError, parse_discount, parse_number, pct_change, week_label, week_start
from make_sample_data import generate

HERE = Path(__file__).resolve().parents[1]
SMTP_VARS = ["SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_SECURITY"]
HEADER = "Order ID,Order Date,Region,Product,Category,Units,Unit Price,Discount,Status\n"


def write_config(tmp_path: Path, csv_path: Path, **extra) -> Path:
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    cfg["input"]["path"] = str(csv_path)
    cfg["output_dir"] = str(tmp_path / "output")
    cfg.update(extra)
    path = tmp_path / "config.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    return path


def write_csv(tmp_path: Path, rows: list[str], header: str = HEADER) -> Path:
    path = tmp_path / "sales.csv"
    path.write_text(header + "".join(r + "\n" for r in rows), encoding="utf-8")
    return path


@pytest.fixture(autouse=True)
def no_smtp_env(monkeypatch):
    """Tests never see real SMTP settings from the machine running them."""
    for var in SMTP_VARS:  # setenv first so monkeypatch also removes values that .env loads later
        monkeypatch.setenv(var, "")
        monkeypatch.delenv(var)


# ---------------------------------------------------------------- full run on the sample data

def raw_sheet(wb) -> pd.DataFrame:
    rows = list(wb["Raw"].values)
    return pd.DataFrame(rows[1:], columns=rows[0])


@pytest.fixture(scope="module")
def sample_run(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("sample")
    csv_path = generate(tmp_path / "sample_data")
    cfg = main.load_config(write_config(tmp_path, csv_path))
    result = main.run(cfg)
    return result, load_workbook(result["excel"])


def test_sample_creates_four_sheets_and_eml(sample_run):
    result, wb = sample_run
    assert wb.sheetnames == ["Summary", "By region", "By product", "Raw"]
    assert result["eml"].exists()
    assert result["report"]["label"] == "Nov 23 - Nov 29, 2026"


def test_sample_summary_revenue_matches_raw(sample_run):
    _, wb = sample_run
    raw = raw_sheet(wb)
    this_week = raw[(raw["Included"] == "Yes") & (raw["Week starting"] == datetime(2026, 11, 23))]
    summary = wb["Summary"]
    assert summary["A5"].value == "Revenue"
    assert summary["B5"].value == pytest.approx(this_week["Revenue"].sum())
    assert len(raw) == 1000


def test_sample_excludes_cancelled_and_refunded(sample_run):
    result, wb = sample_run
    raw = raw_sheet(wb)
    excluded = raw[raw["Included"] == "No"]
    assert set(excluded["Status"]) == {"Cancelled", "Refunded"}
    assert len(excluded) == result["report"]["excluded_total"] > 0


def test_sample_region_totals_add_up(sample_run):
    _, wb = sample_run
    ws = wb["By region"]
    rows = list(ws.iter_rows(min_row=2, values_only=True))
    regions, total = rows[:-1], rows[-1]
    assert total[0] == "Total"
    assert {r[0] for r in regions} == {"North", "South", "East", "West"}  # 'north ' etc. were tidied
    assert total[-2] == pytest.approx(sum(r[-2] for r in regions))
    trend = [c.value for c in wb["Summary"]["B"][12:20]]  # rows 13-20: the 8-week table
    assert total[-2] == pytest.approx(sum(trend))
    assert trend[-1] == wb["Summary"]["B5"].value


def test_sample_formatting_and_charts(sample_run):
    _, wb = sample_run
    assert len(wb["Summary"]._charts) == 1
    assert len(wb["By region"]._charts) == 1
    assert '"$"#,##0.00' == wb["Summary"]["B5"].number_format
    assert len(wb["By region"].conditional_formatting) >= 2  # colour scale + red/green change
    assert len(wb["By product"].conditional_formatting) >= 2  # data bars + red/green change
    assert wb["Raw"].freeze_panes == "A2" and wb["Raw"].auto_filter.ref


def test_sample_eml_is_a_draft_with_attachment(sample_run):
    result, _ = sample_run
    msg = message_from_bytes(result["eml"].read_bytes(), policy=policy.default)
    assert msg["Subject"] == "Weekly sales report: Nov 23 - Nov 29, 2026"
    assert msg["To"] == "sales.manager@example.com"
    assert msg["X-Unsent"] == "1"
    attachments = list(msg.iter_attachments())
    assert [a.get_filename() for a in attachments] == ["weekly_report.xlsx"]
    assert attachments[0].get_content() == result["excel"].read_bytes()
    assert "Revenue: $32,708.60" in msg.get_body(("plain",)).get_content()


# ---------------------------------------------------------------- value rules

@pytest.mark.parametrize("raw, expected", [
    ("1,299.00", 1299.0), ("$49", 49.0), (" 3 ", 3.0), ("(12.50)", -12.5), (7, 7.0), ("", None), ("abc", None),
])
def test_parse_number(raw, expected):
    assert parse_number(raw) == expected


@pytest.mark.parametrize("raw, expected", [
    ("10%", 0.10), ("10", 0.10), ("0.1", 0.1), ("", 0.0), (None, 0.0), ("150%", None), ("ten", None),
])
def test_parse_discount(raw, expected):
    assert parse_discount(raw) == (pytest.approx(expected) if expected is not None else None)


def test_weeks_run_monday_to_sunday():
    assert week_start(date(2026, 11, 23)) == date(2026, 11, 23)  # Monday
    assert week_start(date(2026, 11, 29)) == date(2026, 11, 23)  # Sunday
    assert week_start(date(2026, 11, 30)) == date(2026, 11, 30)  # next Monday
    assert week_label(date(2026, 12, 28)) == "Dec 28, 2026 - Jan 3, 2027"


def test_pct_change():
    assert pct_change(110, 100) == pytest.approx(0.10)
    assert pct_change(50, 100) == pytest.approx(-0.5)
    assert pct_change(10, 0) is None


def test_revenue_uses_discount_and_skips_bad_rows(tmp_path):
    csv_path = write_csv(tmp_path, [
        "A1,2026-11-23 10:00,north,Desk,Furniture,2,\"$1,000.00\",10%,Completed",
        "A2,2026-11-24 11:00,South,Lamp,Furniture,abc,39.00,,Completed",
        "A3,2026-11-25 12:00,South,Lamp,Furniture,1,39.00,,Cancelled",
    ])
    cfg = main.load_config(write_config(tmp_path, csv_path))
    sales, warnings = main.read_sales(cfg)
    assert sales["revenue"].tolist() == [1800.0, 39.0]
    assert sales["region"].tolist() == ["North", "South"]
    assert sales["included"].tolist() == [True, False]
    assert len(warnings) == 1 and "row 3" in warnings[0] and "units 'abc'" in warnings[0]


def test_week_option_picks_an_older_week(tmp_path):
    csv_path = write_csv(tmp_path, [
        "A1,2026-11-16 10:00,North,Desk,Furniture,1,100,,Completed",
        "A2,2026-11-23 10:00,North,Desk,Furniture,1,300,,Completed",
    ])
    cfg = main.load_config(write_config(tmp_path, csv_path))
    cfg["report_week"] = main.parse_week("2026-11-19")
    sales, _ = main.read_sales(cfg)
    report = main.build_report(sales, cfg)
    assert report["week"] == date(2026, 11, 16)
    assert report["kpis"][0][1:4] == (100.0, 0.0, None)  # no previous week -> change is n/a


# ---------------------------------------------------------------- sending

class FakeSMTP:
    sent: list = []

    def __init__(self, host, port, timeout=None, **kwargs):
        self.host, self.port, self.calls = host, port, []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, context=None):
        self.calls.append("starttls")

    def login(self, user, password):
        self.calls.append(("login", user, password))

    def send_message(self, msg):
        FakeSMTP.sent.append((self, msg))


def test_send_uses_smtp_settings_from_env_file(tmp_path, monkeypatch, capsys):
    FakeSMTP.sent = []
    monkeypatch.setattr(main.smtplib, "SMTP", FakeSMTP)
    csv_path = generate(tmp_path / "sample_data")
    config = write_config(tmp_path, csv_path)
    (tmp_path / ".env").write_text("SMTP_HOST=smtp.example.com\nSMTP_USER=reports@example.com\n"
                                   "SMTP_PASSWORD=test-password\n", encoding="utf-8")
    assert main.main(["--config", str(config), "--send"]) == 0
    assert len(FakeSMTP.sent) == 1
    server, msg = FakeSMTP.sent[0]
    assert (server.host, server.port) == ("smtp.example.com", 587)
    assert server.calls == ["starttls", ("login", "reports@example.com", "test-password")]
    assert msg["X-Unsent"] is None  # a sent e-mail is not a draft
    assert "Sent the e-mail to sales.manager@example.com" in capsys.readouterr().out


def test_send_without_settings_gives_clear_error_and_sends_nothing(tmp_path, monkeypatch, capsys):
    FakeSMTP.sent = []
    monkeypatch.setattr(main.smtplib, "SMTP", FakeSMTP)
    csv_path = generate(tmp_path / "sample_data")
    assert main.main(["--config", str(write_config(tmp_path, csv_path)), "--send"]) == 1
    err = capsys.readouterr().err
    assert "SMTP_HOST, SMTP_USER, SMTP_PASSWORD not set" in err and "Traceback" not in err
    assert FakeSMTP.sent == []
    assert not (tmp_path / "output").exists()


def test_dry_run_is_the_default_and_never_connects(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("dry run must not connect to SMTP")

    monkeypatch.setattr(main.smtplib, "SMTP", fail)
    monkeypatch.setattr(main.smtplib, "SMTP_SSL", fail)
    csv_path = generate(tmp_path / "sample_data")
    assert main.main(["--config", str(write_config(tmp_path, csv_path))]) == 0
    assert (tmp_path / "output" / main.EML_NAME).exists()


# ---------------------------------------------------------------- errors the user can fix

def test_empty_file_gives_clear_error(tmp_path, capsys):
    csv_path = tmp_path / "sales.csv"
    csv_path.write_text("", encoding="utf-8")
    assert main.main(["--config", str(write_config(tmp_path, csv_path))]) == 1
    err = capsys.readouterr().err
    assert "sales.csv is empty" in err and "Traceback" not in err


def test_header_only_file_gives_clear_error(tmp_path, capsys):
    csv_path = write_csv(tmp_path, [])
    assert main.main(["--config", str(write_config(tmp_path, csv_path))]) == 1
    assert "no data rows" in capsys.readouterr().err


def test_missing_column_names_the_column(tmp_path, capsys):
    csv_path = write_csv(tmp_path, ["A1,2026-11-23 10:00,North,Desk,Furniture,1,100,,Completed"],
                         header=HEADER.replace("Unit Price", "Price"))
    assert main.main(["--config", str(write_config(tmp_path, csv_path))]) == 1
    err = capsys.readouterr().err
    assert "column 'Unit Price' (for unit_price) not found" in err and "Price" in err
    assert "Traceback" not in err


def test_week_outside_the_data(tmp_path, capsys):
    csv_path = write_csv(tmp_path, ["A1,2026-11-23 10:00,North,Desk,Furniture,1,100,,Completed"])
    assert main.main(["--config", str(write_config(tmp_path, csv_path)), "--week", "2026-01-05"]) == 1
    err = capsys.readouterr().err
    assert "No orders in the week Jan 5 - Jan 11, 2026" in err and "Nov 23 - Nov 29, 2026" in err


def test_bad_week_option(tmp_path, capsys):
    csv_path = write_csv(tmp_path, ["A1,2026-11-23 10:00,North,Desk,Furniture,1,100,,Completed"])
    assert main.main(["--config", str(write_config(tmp_path, csv_path)), "--week", "last friday"]) == 1
    assert "Week must be 'latest' or a date" in capsys.readouterr().err


def test_missing_input_file(tmp_path):
    with pytest.raises(ReportError, match="Input file not found"):
        main.run(main.load_config(write_config(tmp_path, tmp_path / "nope.csv")))
