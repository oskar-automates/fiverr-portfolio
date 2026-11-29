import json
import os
import re
from datetime import date, datetime
from pathlib import Path

import pytest

import main
from main import OrganizerError, clean_name, find_date
from make_sample_data import FILES, generate

HERE = Path(__file__).resolve().parents[1]
NEW_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}_[a-z0-9]+_[a-z0-9-]+(_\d+)?(\.[a-z0-9]+)?$")


def make_config(tmp_path: Path, folder: str = "files", **changes) -> dict:
    """The demo config.json, pointed at a folder inside tmp_path."""
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    cfg.update(folder=folder, output_dir="output", **changes)
    path = tmp_path / "config.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    return main.load_config(path)


def touch(path: Path, day: date = date(2026, 1, 15), content: str = "x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    stamp = datetime(day.year, day.month, day.day, 12).timestamp()
    os.utime(path, (stamp, stamp))
    return path


def snapshot(folder: Path) -> dict:
    """Every file under the folder: relative path -> (content, modified time)."""
    return {p.relative_to(folder).as_posix(): (p.read_bytes(), p.stat().st_mtime)
            for p in folder.rglob("*") if p.is_file()}


@pytest.fixture
def sample(tmp_path):
    generate(tmp_path / "sample_files")
    return make_config(tmp_path, folder="sample_files")


# ---------------------------------------------------------------- sample data, dry run

def test_sample_dry_run_changes_nothing_and_saves_plan(sample):
    before = snapshot(sample["folder"])
    assert main.main(["--config", str(sample["base_dir"] / "config.json")]) == 0
    assert snapshot(sample["folder"]) == before
    plan_csv = (sample["output_dir"] / main.PLAN_NAME).read_text(encoding="utf-8-sig")
    assert plan_csv.splitlines()[0] == ",".join(main.PLAN_COLUMNS)
    assert len(plan_csv.splitlines()) == 1 + 41
    assert not (sample["output_dir"] / main.LOG_NAME).exists()


def test_sample_plan_names_follow_the_rule(sample):
    plan = main.make_plan(sample)
    assert len(plan["moves"]) == len(FILES) - 2  # desktop.ini and .DS_Store are left alone
    assert plan["ignored"] == 3  # + the hidden .sample_files marker
    targets = [m.target for m in plan["moves"]]
    assert len({t.as_posix().lower() for t in targets}) == len(targets)  # no two files get the same name
    for m in plan["moves"]:
        assert NEW_NAME.match(m.target.name), m.target.name
        assert m.target.parent.parent == sample["folder"]
        assert m.target.name.startswith(m.day.isoformat())


def test_sample_expected_examples(sample):
    plan = {m.source.name: m for m in main.make_plan(sample)["moves"]}

    def where(name):
        return plan[name].target.relative_to(sample["folder"]).as_posix()

    assert where("IMG_1234.jpg") == "Images/2026-02-14_image_img-1234.jpg"  # date from modified
    assert plan["IMG_1234.jpg"].date_from == "modified"
    assert where("Screenshot 2026-03-05 at 10.15.32.png") == "Images/2026-03-05_image_screenshot.png"
    assert where("Screenshot 2026-03-05 at 10.16.01.png") == "Images/2026-03-05_image_screenshot_2.png"
    assert where("Invoice final (2).pdf") == "Documents/2026-03-31_doc_invoice.pdf"
    assert where("Receipt 25.06.2026.pdf") == "Documents/2026-06-25_doc_receipt.pdf"
    assert where("Contract.docx") == "Documents/2026-01-08_doc_contract.docx"
    assert where("Contract - Copy.docx") == "Documents/2026-01-08_doc_contract_2.docx"
    assert where("Café menu.pdf") == "Documents/2026-04-03_doc_cafe-menu.pdf"
    assert where("budget 2026 FINAL.xlsx") == "Spreadsheets/2026-01-05_sheet_budget-2026.xlsx"
    assert where("IMG_1236.JPG") == "Images/2026-02-15_image_img-1236.jpg"  # extension in lower case
    assert where("export.json") == "Other/2026-07-20_file_export.json"


# ---------------------------------------------------------------- apply and undo

def test_apply_then_undo_restores_everything(sample):
    folder = sample["folder"]
    before = snapshot(folder)

    result = main.apply_plan(main.make_plan(sample), sample)
    assert result["moved"] == 41 and not result["warnings"]
    after = snapshot(folder)
    assert sorted(v[0] for v in after.values()) == sorted(v[0] for v in before.values())  # no file lost
    assert {p.name for p in folder.iterdir() if p.is_dir()} == {"Images", "Documents", "Spreadsheets",
                                                                 "Archives", "Other"}
    assert main.make_plan(sample)["moves"] == []  # a second run finds nothing to do

    undo = main.undo_last_run(sample)
    assert undo["restored"] == 41 and undo["folders_removed"] == 5 and not undo["warnings"]
    assert snapshot(folder) == before  # same names, same content, same modified dates

    with pytest.raises(OrganizerError, match="Nothing to undo"):
        main.undo_last_run(sample)


def test_log_has_one_row_per_move_and_relative_paths(sample):
    main.apply_plan(main.make_plan(sample), sample)
    rows = main.read_log(sample["output_dir"] / main.LOG_NAME)
    assert len(rows) == 41
    assert {r["action"] for r in rows} == {"moved"}
    assert all(r["old_path"].startswith("sample_files/") for r in rows)
    assert len({r["run"] for r in rows}) == 1


def test_undo_only_the_last_run(tmp_path):
    cfg = make_config(tmp_path)
    touch(cfg["folder"] / "a.txt")
    main.apply_plan(main.make_plan(cfg), cfg)
    touch(cfg["folder"] / "b.txt")
    main.apply_plan(main.make_plan(cfg), cfg)

    main.undo_last_run(cfg)
    assert (cfg["folder"] / "b.txt").exists()
    assert (cfg["folder"] / "Documents" / "2026-01-15_doc_a.txt").exists()
    main.undo_last_run(cfg)
    assert (cfg["folder"] / "a.txt").exists()
    assert not (cfg["folder"] / "Documents").exists()


def test_undo_never_overwrites(tmp_path):
    cfg = make_config(tmp_path)
    touch(cfg["folder"] / "notes.txt", content="original")
    main.apply_plan(main.make_plan(cfg), cfg)
    touch(cfg["folder"] / "notes.txt", content="a new file with the old name")

    result = main.undo_last_run(cfg)
    assert result["restored"] == 0
    assert "already exists" in result["warnings"][0]
    assert (cfg["folder"] / "notes.txt").read_text(encoding="utf-8") == "a new file with the old name"
    assert (cfg["folder"] / "Documents" / "2026-01-15_doc_notes.txt").read_text(encoding="utf-8") == "original"


# ---------------------------------------------------------------- never overwrite, never delete

def test_existing_file_in_target_folder_gets_a_number(tmp_path):
    cfg = make_config(tmp_path)
    touch(cfg["folder"] / "Documents" / "2026-01-15_doc_report.txt", content="already there")
    touch(cfg["folder"] / "report.txt", content="new")
    plan = main.make_plan(cfg)
    assert plan["moves"][0].target.name == "2026-01-15_doc_report_2.txt"
    main.apply_plan(plan, cfg)
    assert (cfg["folder"] / "Documents" / "2026-01-15_doc_report.txt").read_text(encoding="utf-8") == "already there"
    assert (cfg["folder"] / "Documents" / "2026-01-15_doc_report_2.txt").read_text(encoding="utf-8") == "new"


def test_file_created_after_the_plan_is_not_overwritten(tmp_path):
    cfg = make_config(tmp_path)
    touch(cfg["folder"] / "report.txt", content="new")
    plan = main.make_plan(cfg)
    touch(plan["moves"][0].target, content="appeared later")
    result = main.apply_plan(plan, cfg)
    assert result["moved"] == 0 and "nothing was overwritten" in result["warnings"][0]
    assert plan["moves"][0].target.read_text(encoding="utf-8") == "appeared later"
    assert (cfg["folder"] / "report.txt").exists()


def test_subfolders_hidden_and_system_files_are_left_alone(tmp_path):
    cfg = make_config(tmp_path)
    touch(cfg["folder"] / "old" / "IMG_1.jpg")
    for name in (".hidden.txt", "desktop.ini", "Thumbs.db", "~$budget.xlsx"):
        touch(cfg["folder"] / name)
    touch(cfg["folder"] / "keep me.txt")
    plan = main.make_plan(cfg)
    assert [m.source.name for m in plan["moves"]] == ["keep me.txt"]
    assert plan["ignored"] == 4


def test_already_organized_name_is_kept(tmp_path):
    cfg = make_config(tmp_path)
    touch(cfg["folder"] / "2026-03-05_image_beach.jpg", day=date(2026, 9, 9))
    move = main.make_plan(cfg)["moves"][0]
    assert move.target.relative_to(cfg["folder"]).as_posix() == "Images/2026-03-05_image_beach.jpg"


def test_limit_warning_above_200_files(tmp_path):
    cfg = make_config(tmp_path)
    for i in range(201):
        touch(cfg["folder"] / f"file {i}.txt")
    plan = main.make_plan(cfg)
    assert len(plan["moves"]) == 201
    assert any("Basic package limit of 200" in w for w in plan["warnings"])


# ---------------------------------------------------------------- dates and names

@pytest.mark.parametrize("stem, expected", [
    ("notes 2026-03-05", date(2026, 3, 5)),
    ("IMG_20260305_143012", date(2026, 3, 5)),
    ("Screenshot 2026-03-05 at 10.15.32", date(2026, 3, 5)),
    ("Invoice 2026.05.31 Northwind", date(2026, 5, 31)),
    ("scan_2026_4_7", date(2026, 4, 7)),
    ("Receipt 25.06.2026", date(2026, 6, 25)),     # day first, because 25 cannot be a month
    ("Receipt 05.06.2026", date(2026, 5, 6)),      # dayfirst=false: month first
    ("IMG_1234", None),
    ("Report Q1 2026", None),
    ("invoice 2026-13-45", None),                  # not a real date
    ("Scan_00012345", None),
])
def test_find_date(stem, expected):
    assert find_date(stem)[0] == expected


def test_find_date_dayfirst():
    assert find_date("Receipt 05.06.2026", dayfirst=True)[0] == date(2026, 6, 5)


def test_find_date_removes_the_time_too():
    day, (start, end) = find_date("Screenshot 2026-03-05 at 10.15.32 copy")
    assert "Screenshot 2026-03-05 at 10.15.32 copy"[end:] == " copy"


@pytest.mark.parametrize("text, expected", [
    ("Invoice final (2)", "invoice"),
    ("Contract - Copy", "contract"),
    ("Copy of Meeting notes", "meeting-notes"),
    ("Budget_2026_final_final", "budget-2026"),
    ("Café menu", "cafe-menu"),
    ("Łódź office plan", "lodz-office-plan"),
    ("  spaces   and___underscores ", "spaces-and-underscores"),
    ("(1)", "file"),
    ("Final", "file"),
    ("copyright notice", "copyright-notice"),  # only whole words are removed
])
def test_clean_name(text, expected):
    assert clean_name(text, ["copy of", "copy", "final"]) == expected


def test_clean_name_cuts_long_names_at_a_word():
    name = clean_name("quarterly sales report for the north region with all the details", [], max_length=30)
    assert len(name) <= 30 and not name.endswith("-")
    assert name == "quarterly-sales-report-for-the"


# ---------------------------------------------------------------- errors: one clear line, no traceback

def test_missing_folder_gives_a_clear_message(tmp_path, capsys):
    make_config(tmp_path, folder="sample_files")
    assert main.main(["--config", str(tmp_path / "config.json")]) == 1
    err = capsys.readouterr().err
    assert err.startswith("Error: Folder not found") and "make_sample_data.py" in err
    assert "Traceback" not in err


def test_empty_folder_gives_a_clear_message(tmp_path, capsys):
    make_config(tmp_path)
    (tmp_path / "files").mkdir()
    assert main.main(["--config", str(tmp_path / "config.json")]) == 1
    assert "has no files to organize" in capsys.readouterr().err


def test_undo_without_log_gives_a_clear_message(tmp_path, capsys):
    make_config(tmp_path)
    assert main.main(["--config", str(tmp_path / "config.json"), "--undo"]) == 1
    assert "Nothing to undo" in capsys.readouterr().err


def test_bad_json_config(tmp_path, capsys):
    (tmp_path / "config.json").write_text('{"folder": "files",}', encoding="utf-8")
    assert main.main(["--config", str(tmp_path / "config.json")]) == 1
    assert "is not valid JSON" in capsys.readouterr().err


def test_folder_must_not_be_the_script_folder(tmp_path):
    cfg = make_config(tmp_path, folder=".")
    with pytest.raises(OrganizerError, match="folder with this script"):
        main.make_plan(cfg)


@pytest.mark.parametrize("change, message", [
    ({"categories": []}, "no 'categories'"),
    ({"other": {"folder": "Other", "label": "Misc Files"}}, "lower case letters"),
    ({"other": {"folder": "Im:ages", "label": "file"}}, "is not allowed"),
    ({"other": {"folder": "images", "label": "file"}}, "used by two categories"),
])
def test_bad_categories(tmp_path, change, message):
    with pytest.raises(OrganizerError, match=message):
        make_config(tmp_path, **change)


def test_apply_from_the_command_line(sample, capsys):
    config = str(sample["base_dir"] / "config.json")
    assert main.main(["--config", config, "--apply"]) == 0
    assert "Moved 41 of 41 files" in capsys.readouterr().out
    assert main.main(["--config", config, "--undo"]) == 0
    assert "41 files moved back" in capsys.readouterr().out
