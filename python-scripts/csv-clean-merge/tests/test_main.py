import json
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import pytest

import main
from main import CleanMergeError, normalize_date, normalize_email, normalize_name, normalize_phone
from make_sample_data import generate

HERE = Path(__file__).resolve().parents[1]
SHOP_COLUMNS = {"email": "Email", "first_name": "First Name", "last_name": "Last Name",
                "phone": "Phone", "signup_date": "Signup Date", "city": "City"}


def write_config(tmp_path: Path, inputs: list[dict], **extra) -> Path:
    cfg = {"inputs": inputs, "default_country": "US", "output_dir": str(tmp_path / "output"), **extra}
    path = tmp_path / "config.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    return path


# ---------------------------------------------------------------- full run on the sample data

@pytest.fixture(scope="module")
def sample_run(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("sample")
    generate(tmp_path / "sample_data")
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    for inp in cfg["inputs"]:
        inp["path"] = str(tmp_path / inp["path"])
    cfg["output_dir"] = str(tmp_path / "output")
    path = tmp_path / "config.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    stats = main.run(main.load_config(path))
    sheets = pd.read_excel(tmp_path / "output" / main.EXCEL_NAME, sheet_name=None)
    return stats, sheets, tmp_path / "output"


def test_sample_creates_three_sheets_and_report(sample_run):
    stats, sheets, out_dir = sample_run
    assert list(sheets) == ["clean", "duplicates_removed", "needs_review"]
    report = (out_dir / main.REPORT_NAME).read_text(encoding="utf-8")
    assert "Duplicates removed" in report and "Needs review" in report


def test_sample_rows_add_up(sample_run):
    stats, sheets, _ = sample_run
    rows_in = sum(stats["rows_in"].values())
    assert rows_in == 500
    assert rows_in == stats["clean"] + stats["duplicates"] + stats["review"] + stats["empty_rows"]
    assert len(sheets["clean"]) == stats["clean"]
    assert len(sheets["duplicates_removed"]) == stats["duplicates"]
    assert len(sheets["needs_review"]) == stats["review"]


def test_sample_clean_sheet_is_clean(sample_run):
    _, sheets, _ = sample_run
    clean = sheets["clean"]
    assert not clean["Email"].duplicated().any()
    assert clean["Email"].str.fullmatch(main.EMAIL_RE.pattern).all()
    assert clean["Phone"].dropna().str.match(r"^\+(1|44) ").all()
    assert (clean["Email"] == clean["Email"].str.lower()).all()


def test_sample_every_removed_duplicate_has_a_kept_row(sample_run):
    _, sheets, _ = sample_run
    dups = sheets["duplicates_removed"]
    kept_emails = pd.concat([sheets["clean"]["Email"], sheets["needs_review"]["Email"]])
    assert len(dups) > 0
    assert dups["Email"].isin(kept_emails).all()


def test_sample_broken_rows_go_to_review(sample_run):
    _, sheets, _ = sample_run
    reasons = " | ".join(sheets["needs_review"]["reason"])
    assert "missing email" in reasons
    assert "email not recognised" in reasons
    assert "phone not recognised" in reasons
    assert "signup date not recognised" in reasons


# ---------------------------------------------------------------- single values

@pytest.mark.parametrize("raw, expected", [
    ("(212) 555-0147", "+1 212 555 0147"),
    ("212.555.0147", "+1 212 555 0147"),
    ("2125550147", "+1 212 555 0147"),
    ("1-212-555-0147", "+1 212 555 0147"),
    ("  +1 212 555 0147 ", "+1 212 555 0147"),
    ("+44 20 7946 0958", "+44 20 7946 0958"),
    ("020 7946 0958", "+44 20 7946 0958"),
    ("+44 (0)20 7946 0958", "+44 20 7946 0958"),
    ("0044 161 496 0123", "+44 161 496 0123"),
    ("07700 900123", "+44 7700 900123"),
])
def test_normalize_phone(raw, expected):
    assert normalize_phone(raw, "US") == (expected, True)


@pytest.mark.parametrize("raw", ["12345", "555-12", "phone me"])
def test_normalize_phone_invalid(raw):
    assert normalize_phone(raw, "US") == (None, False)


def test_normalize_phone_blank_is_not_an_error():
    assert normalize_phone("   ", "US") == (None, True)
    assert normalize_phone(None, "US") == (None, True)


@pytest.mark.parametrize("raw, dayfirst, expected", [
    ("2026-03-05", False, date(2026, 3, 5)),
    ("03/05/2026", False, date(2026, 3, 5)),
    ("03/05/2026", True, date(2026, 5, 3)),
    ("5.3.2026", True, date(2026, 3, 5)),
    ("Mar 5, 2026", False, date(2026, 3, 5)),
    ("5 Mar 2026", True, date(2026, 3, 5)),
    (datetime(2026, 3, 5), True, date(2026, 3, 5)),
])
def test_normalize_date(raw, dayfirst, expected):
    assert normalize_date(raw, dayfirst) == (expected, True)


def test_normalize_date_invalid():
    assert normalize_date("13/45/2026") == (None, False)


def test_normalize_email():
    assert normalize_email("  John.SMITH@Example.COM ") == ("john.smith@example.com", True)
    assert normalize_email("john at example.com") == (None, False)
    assert normalize_email("john@example") == (None, False)
    assert normalize_email("") == (None, True)


def test_normalize_name_keeps_mixed_case():
    assert normalize_name("  JOHN   o'brien ") == "John O'Brien"
    assert normalize_name("McDonald") == "McDonald"


# ---------------------------------------------------------------- duplicates

def test_duplicates_keep_most_complete_row_and_fill_gaps(tmp_path):
    csv = tmp_path / "list.csv"
    csv.write_text(
        "Email,First Name,Last Name,Phone,Signup Date,City\n"
        "ann@example.com,Ann,Lee,,2026-01-10,\n"
        "ANN@example.com ,ann,lee,212 555 0101,2026-01-05,\n"
        "ann@example.com,Ann,Lee,,,Boston\n",
        encoding="utf-8",
    )
    cfg = main.load_config(write_config(tmp_path, [{"path": str(csv), "columns": SHOP_COLUMNS}]))
    stats = main.run(cfg)
    clean = pd.read_excel(tmp_path / "output" / main.EXCEL_NAME, sheet_name="clean")
    assert stats["clean"] == 1 and stats["duplicates"] == 2
    row = clean.iloc[0]
    assert row["Phone"] == "+1 212 555 0101"
    assert row["City"] == "Boston"  # filled from a duplicate
    assert row["source"] == "list.csv row 3"


# ---------------------------------------------------------------- errors a user can make

def test_empty_file_gives_clear_error(tmp_path, capsys):
    empty = tmp_path / "empty.csv"
    empty.write_text("", encoding="utf-8")
    config = write_config(tmp_path, [{"path": str(empty), "columns": SHOP_COLUMNS}])
    with pytest.raises(CleanMergeError, match="empty"):
        main.run(main.load_config(config))

    assert main.main(["--config", str(config)]) == 1
    err = capsys.readouterr().err
    assert "empty.csv is empty" in err
    assert "Traceback" not in err


def test_missing_column_names_the_column(tmp_path, capsys):
    csv = tmp_path / "list.csv"
    csv.write_text("Mail,First Name,Last Name,Phone,Signup Date,City\na@example.com,A,B,,,\n", encoding="utf-8")
    config = write_config(tmp_path, [{"path": str(csv), "columns": SHOP_COLUMNS}])
    with pytest.raises(CleanMergeError, match="column 'Email'"):
        main.run(main.load_config(config))
    assert main.main(["--config", str(config)]) == 1
    assert "Traceback" not in capsys.readouterr().err


def test_missing_input_file(tmp_path):
    config = write_config(tmp_path, [{"path": str(tmp_path / "nope.csv"), "columns": SHOP_COLUMNS}])
    with pytest.raises(CleanMergeError, match="not found"):
        main.run(main.load_config(config))


def test_basic_package_limits_warn(tmp_path):
    csv = tmp_path / "list.csv"
    csv.write_text("Email,First Name,Last Name,Phone,Signup Date,City\n"
                   "a@example.com,A,B,,,\nb@example.com,C,D,,,\n", encoding="utf-8")
    inputs = [{"path": str(csv), "columns": SHOP_COLUMNS}] * 3
    cfg = main.load_config(write_config(tmp_path, inputs, limits={"max_rows": 5, "max_files": 2}))
    stats = main.run(cfg)
    assert any("Basic package limit of 2 files" in w for w in stats["warnings"])
    assert any("Basic package limit of 5 rows" in w for w in stats["warnings"])
