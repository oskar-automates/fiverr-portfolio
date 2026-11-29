"""file-organizer: rename messy files to YYYY-MM-DD_type_name.ext and sort them into folders by type.

What it does:
  1. looks at every file directly inside the folder set in config.json (subfolders are left alone),
  2. finds a date in the file name (2026-03-05, 20260305, 05.03.2026 ...), otherwise uses the
     file's last modified date,
  3. builds a clean name (lower case, no spaces, no "copy" / "final" / "(2)") and picks a
     subfolder by file type (Images, Documents, Spreadsheets ...),
  4. by default only shows the plan (dry run) and saves it to output/rename_plan.csv,
  5. with --apply moves the files and writes every move to output/rename_log.csv,
  6. with --undo moves the files from the last --apply back to where they were.

It never deletes or overwrites a file. If a name is taken, it adds _2, _3 ...

Run:  python main.py                  (dry run: shows the plan, changes nothing)
      python main.py --apply          (rename and move the files)
      python main.py --undo           (put the files from the last --apply back)
      python main.py --folder "C:\\Users\\me\\Downloads"   (organize another folder)
      python main.py --config my_config.json
"""

from __future__ import annotations

import argparse
import csv
import fnmatch
import json
import os
import re
import sys
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN_NAME = "rename_plan.csv"
LOG_NAME = "rename_log.csv"
LOG_COLUMNS = ["run", "action", "old_path", "new_path", "date_from", "note"]
PLAN_COLUMNS = ["current_name", "new_location", "date", "date_from", "note"]
SHOWN_IN_TERMINAL = 60  # longer plans are listed in full in rename_plan.csv

LABEL_RE = re.compile(r"^[a-z0-9]+$")
BAD_FOLDER_CHARS = re.compile(r'[<>:"/\\|?*]')
# a date inside a file name; the year must be between 1990 and 2100
DATE_PATTERNS = [
    ("ymd", re.compile(r"(?<!\d)((?:19|20)\d{2})[-_. ]?(0[1-9]|1[0-2]|[1-9](?=\D))[-_. ]?([0-2]\d|3[01]|[1-9](?!\d))(?!\d)")),
    ("dmy", re.compile(r"(?<!\d)(\d{1,2})[-_.](\d{1,2})[-_.]((?:19|20)\d{2})(?!\d)")),
]
# a time right after the date: "at 10.15.32", "_143012", " 14-30-12"
TIME_AFTER_DATE = re.compile(r"^(?:[ _T-]*at[ _-]*\d{1,2}[.:_-]\d{2}(?:[.:_-]\d{2})?|[ _T-]\d{2}[.:-]?\d{2}[.:-]?\d{2})(?!\d)",
                             re.IGNORECASE)
COPY_NUMBER = re.compile(r"\s*\(\d+\)")  # "photo (2)" -> "photo"
TRANSLIT = str.maketrans({"ł": "l", "Ł": "L", "ß": "ss", "ø": "o", "Ø": "O", "æ": "ae", "Æ": "AE",
                          "đ": "d", "Đ": "D", "œ": "oe", "Œ": "OE", "þ": "th"})


class OrganizerError(Exception):
    """A problem the user can fix (missing folder, bad config...). Shown without a traceback."""


@dataclass
class PlannedMove:
    source: Path
    target: Path
    category: str
    day: date
    date_from: str  # "name" or "modified"
    note: str = ""


# ---------------------------------------------------------------- config

def load_config(path: str | Path, folder: str | None = None) -> dict:
    path = Path(path).resolve()
    if not path.exists():
        raise OrganizerError(f"Config file not found: {path}")
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise OrganizerError(f"{path.name} is not valid JSON (line {e.lineno}): {e.msg}") from None

    cfg["base_dir"] = path.parent
    if folder is not None:  # --folder on the command line wins over config.json (relative to where you are)
        cfg["folder"] = Path(folder).expanduser().resolve()
    if not cfg.get("folder"):
        raise OrganizerError(f"{path.name} has no 'folder'. Set it to the folder you want to organize.")
    cfg["folder"] = (path.parent / Path(cfg["folder"]).expanduser()).resolve()
    cfg["output_dir"] = (path.parent / cfg.get("output_dir", "output")).resolve()
    cfg["dayfirst"] = bool(cfg.get("dayfirst", False))
    cfg["remove_words"] = sorted((str(w).lower() for w in cfg.get("remove_words", [])), key=len, reverse=True)
    cfg["max_name_length"] = int(cfg.get("max_name_length", 60))
    cfg["ignore"] = [str(p).lower() for p in cfg.get("ignore", [])]
    cfg.setdefault("limits", {"max_files": 200})

    categories = cfg.get("categories")
    if not categories:
        raise OrganizerError(f"{path.name} has no 'categories'. Add at least one file type.")
    cfg.setdefault("other", {"folder": "Other", "label": "file"})
    by_ext, folders = {}, set()
    for i, cat in enumerate(categories + [cfg["other"]], start=1):
        name = "other" if cat is cfg["other"] else f"Category #{i}"
        if not cat.get("folder") or not cat.get("label"):
            raise OrganizerError(f"{name} in {path.name} needs 'folder' and 'label'.")
        if BAD_FOLDER_CHARS.search(cat["folder"]) or cat["folder"].strip(" .") != cat["folder"]:
            raise OrganizerError(f"{name}: folder name '{cat['folder']}' is not allowed. "
                                 'Do not use < > : " / \\ | ? * or a dot or space at the end.')
        if not LABEL_RE.match(cat["label"]):
            raise OrganizerError(f"{name}: label '{cat['label']}' must be lower case letters and digits only.")
        if cat["folder"].lower() in folders:
            raise OrganizerError(f"Folder '{cat['folder']}' is used by two categories in {path.name}.")
        folders.add(cat["folder"].lower())
        for ext in cat.get("extensions", []):
            ext = ext.lower() if ext.startswith(".") else f".{ext.lower()}"
            if ext in by_ext:
                raise OrganizerError(f"Extension '{ext}' is listed in two categories in {path.name}.")
            by_ext[ext] = cat
    cfg["by_extension"] = by_ext
    return cfg


def check_folder(cfg: dict) -> Path:
    folder: Path = cfg["folder"]
    if not folder.exists():
        hint = " Run python make_sample_data.py first to create the sample files." \
            if folder.name == "sample_files" else ""
        raise OrganizerError(f"Folder not found: {folder}.{hint}")
    if not folder.is_dir():
        raise OrganizerError(f"{folder} is a file, not a folder. Set 'folder' to the folder that holds the files.")
    if folder == Path(folder.anchor) or folder == Path.home().resolve():
        raise OrganizerError(f"{folder} is a whole drive or your home folder. Choose a smaller folder, "
                             "for example your Downloads folder.")
    if folder == cfg["base_dir"] or folder == HERE:
        raise OrganizerError("'folder' points to the folder with this script. "
                             "Choose the folder with the files you want to organize.")
    return folder


# ---------------------------------------------------------------- one file name

def find_date(stem: str, dayfirst: bool = False) -> tuple[date | None, tuple[int, int] | None]:
    """Return (date, (start, end) of the date and any time right after it) or (None, None)."""
    found = []
    for kind, pattern in DATE_PATTERNS:
        for m in pattern.finditer(stem):
            if kind == "ymd":
                options = [(int(m[1]), int(m[2]), int(m[3]))]
            else:  # 05.03.2026: day first or month first, try the configured order first
                a, b, year = int(m[1]), int(m[2]), int(m[3])
                options = [(year, b, a), (year, a, b)] if dayfirst else [(year, a, b), (year, b, a)]
            for y, mo, d in options:
                try:
                    day = date(y, mo, d)
                except ValueError:
                    continue
                if 1990 <= day.year <= 2100:
                    found.append((m.start(), m.end(), day))
                    break
    if not found:
        return None, None
    start, end, day = min(found, key=lambda f: f[0])  # the first date in the name wins
    time = TIME_AFTER_DATE.match(stem[end:])
    if time:
        end += time.end()
    return day, (start, end)


def to_ascii(text: str) -> str:
    """Café -> Cafe, Łódź -> Lodz. Letters that cannot be converted are dropped."""
    text = unicodedata.normalize("NFKD", text.translate(TRANSLIT))
    return text.encode("ascii", "ignore").decode("ascii")


def clean_name(text: str, remove_words: list[str], max_length: int = 60) -> str:
    """'Invoice final (2)' -> 'invoice'. Words are joined with '-'. Empty -> 'file'."""
    text = COPY_NUMBER.sub(" ", text)
    text = re.sub(r"[^a-z0-9]+", " ", to_ascii(text).lower())
    text = f" {text} "
    for word in remove_words:  # longest first, so "copy of" goes before "copy"
        phrase = " " + " ".join(re.sub(r"[^a-z0-9]+", " ", word).split()) + " "
        while phrase.strip() and phrase in text:
            text = text.replace(phrase, " ")
    words = text.split()
    name = ""
    for word in words:  # cut long names at a word boundary
        candidate = f"{name}-{word}" if name else word
        if len(candidate) > max_length:
            break
        name = candidate
    if not name and words:
        name = words[0][:max_length]
    return name or "file"


def modified_date(path: Path) -> date:
    return date.fromtimestamp(path.stat().st_mtime)


def is_ignored(path: Path, cfg: dict) -> bool:
    name = path.name
    if name.startswith(".") or path.is_symlink():
        return True
    return any(fnmatch.fnmatch(name.lower(), pattern) for pattern in cfg["ignore"])


def new_name_for(path: Path, cfg: dict) -> tuple[dict, str, date, str]:
    """Return (category, new file name without the _2 suffix, date, date_from) for one file."""
    ext = path.suffix.lower()
    category = cfg["by_extension"].get(ext, cfg["other"])
    stem = path.stem
    label = category["label"]

    done = re.match(rf"^(\d{{4}}-\d{{2}}-\d{{2}})_{label}_(.+)$", stem)  # already in our format
    if done:
        day, _ = find_date(done[1])
        if day:
            return category, f"{done[1]}_{label}_{done[2]}{ext}", day, "name"

    day, span = find_date(stem, cfg["dayfirst"])
    if day:
        rest, date_from = stem[:span[0]] + " " + stem[span[1]:], "name"
    else:
        day, rest, date_from = modified_date(path), stem, "modified"
    name = clean_name(rest, cfg["remove_words"], cfg["max_name_length"])
    return category, f"{day.isoformat()}_{label}_{name}{ext}", day, date_from


# ---------------------------------------------------------------- the plan

def list_files(folder: Path, cfg: dict) -> tuple[list[Path], int, int]:
    """Files directly in the folder. Returns (files, ignored count, subfolder count)."""
    protected = {cfg["output_dir"] / PLAN_NAME, cfg["output_dir"] / LOG_NAME}
    files, ignored, subfolders = [], 0, 0
    try:
        entries = sorted(folder.iterdir(), key=lambda p: p.name.lower())
    except PermissionError:
        raise OrganizerError(f"No permission to read {folder}.") from None
    for entry in entries:
        if entry.is_dir() and not entry.is_symlink():
            subfolders += 1
        elif is_ignored(entry, cfg) or entry.resolve() in protected:
            ignored += 1
        elif entry.is_file():
            files.append(entry)
    return files, ignored, subfolders


def make_plan(cfg: dict) -> dict:
    folder = check_folder(cfg)
    files, ignored, subfolders = list_files(folder, cfg)
    if not files and not subfolders:
        raise OrganizerError(f"{folder} has no files to organize. Check that 'folder' in config.json is right.")

    warnings = []
    limit = cfg["limits"].get("max_files", 200)
    if len(files) > limit:
        warnings.append(f"{len(files)} files exceeds the Basic package limit of {limit} files.")

    taken: dict[Path, set[str]] = {}  # target folder -> lower-case names already used there

    def names_in(target_dir: Path) -> set[str]:
        if target_dir not in taken:
            existing = {p.name.lower() for p in target_dir.iterdir()} if target_dir.is_dir() else set()
            taken[target_dir] = existing
        return taken[target_dir]

    # shorter original names first, so "Contract.docx" keeps the clean name and "Contract - Copy.docx" gets _2
    moves = []
    for path in sorted(files, key=lambda p: (len(p.stem), p.name.lower())):
        category, new_name, day, date_from = new_name_for(path, cfg)
        target_dir = folder / category["folder"]
        used = names_in(target_dir)
        stem, ext = new_name[: len(new_name) - len(Path(new_name).suffix)], Path(new_name).suffix
        candidate, n, note = new_name, 1, ""
        while candidate.lower() in used:
            n += 1
            candidate = f"{stem}_{n}{ext}"
        if n > 1:
            note = f"name already taken, added _{n}"
        used.add(candidate.lower())
        moves.append(PlannedMove(path, target_dir / candidate, category["folder"], day, date_from, note))

    moves.sort(key=lambda m: m.source.name.lower())
    return {"folder": folder, "moves": moves, "ignored": ignored, "warnings": warnings}


def write_plan(path: Path, plan: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(PLAN_COLUMNS)
            for m in plan["moves"]:
                writer.writerow([m.source.name, m.target.relative_to(plan["folder"]).as_posix(),
                                 m.day.isoformat(), m.date_from, m.note])
    except PermissionError:
        raise OrganizerError(f"Cannot write {path.name}. Is it open in Excel? Close it and run again.") from None


# ---------------------------------------------------------------- log

def _for_log(path: Path, base: Path) -> str:
    """Paths inside the project folder are saved relative to it, so the log still works if the folder moves."""
    try:
        return path.relative_to(base).as_posix()
    except ValueError:
        return str(path)


def _from_log(text: str, base: Path) -> Path:
    path = Path(text)
    return path if path.is_absolute() else base / path


def read_log(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if rows and set(LOG_COLUMNS) - set(rows[0]):
        raise OrganizerError(f"{path.name} is not a log from this script (columns: {', '.join(rows[0])}).")
    return rows


class LogWriter:
    """Appends one row per move and saves it straight away, so even a run that stops halfway can be undone."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        new = not path.exists() or path.stat().st_size == 0
        try:
            self.file = path.open("a", newline="", encoding="utf-8-sig" if new else "utf-8")
        except PermissionError:
            raise OrganizerError(f"Cannot write {path.name}. Is it open in Excel? Close it and run again.") from None
        self.writer = csv.writer(self.file)
        if new:
            self.writer.writerow(LOG_COLUMNS)

    def write(self, *row) -> None:
        self.writer.writerow(row)
        self.file.flush()

    def close(self) -> None:
        self.file.close()


def new_run_id(rows: list[dict]) -> str:
    run = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    used = {r["run"] for r in rows}
    n, candidate = 1, run
    while candidate in used:
        n += 1
        candidate = f"{run} #{n}"
    return candidate


# ---------------------------------------------------------------- apply and undo

def apply_plan(plan: dict, cfg: dict) -> dict:
    log_path = cfg["output_dir"] / LOG_NAME
    run = new_run_id(read_log(log_path))
    base = cfg["base_dir"]
    moved, warnings = 0, list(plan["warnings"])
    log = LogWriter(log_path)
    try:
        for m in plan["moves"]:
            if not m.source.exists():
                warnings.append(f"{m.source.name} is gone (moved or deleted?). Skipped.")
                continue
            if m.target.exists():  # someone created this file after the plan was made
                warnings.append(f"{m.target.name} already exists in {m.category}. "
                                f"{m.source.name} was not moved, nothing was overwritten.")
                continue
            try:
                m.target.parent.mkdir(exist_ok=True)
                os.rename(m.source, m.target)
            except OSError as e:
                warnings.append(f"Could not move {m.source.name}: {e.strerror or e}. Is it open in another program?")
                continue
            log.write(run, "moved", _for_log(m.source, base), _for_log(m.target, base), m.date_from, m.note)
            moved += 1
    finally:
        log.close()
    return {"run": run, "moved": moved, "warnings": warnings, "log": log_path}


def undo_last_run(cfg: dict) -> dict:
    log_path = cfg["output_dir"] / LOG_NAME
    rows = read_log(log_path)
    finished = {r["run"] for r in rows if r["action"] in ("undone", "undo_skipped")}
    runs = [r["run"] for r in rows if r["action"] == "moved" and r["run"] not in finished]
    if not runs:
        where = f"in {log_path}" if rows else f"({log_path} does not exist yet)"
        raise OrganizerError(f"Nothing to undo {where}. Run python main.py --apply first.")
    run = runs[-1]
    moves = [r for r in rows if r["run"] == run and r["action"] == "moved"]

    base = cfg["base_dir"]
    restored, warnings, folders = 0, [], set()
    log = LogWriter(log_path)
    try:
        for row in reversed(moves):
            old, new = _from_log(row["old_path"], base), _from_log(row["new_path"], base)
            folders.add(new.parent)
            if not new.exists():
                note = f"{new.name} not found, it was moved or deleted after the run"
            elif old.exists():
                note = f"{old.name} already exists again, nothing was overwritten"
            else:
                try:
                    old.parent.mkdir(parents=True, exist_ok=True)
                    os.rename(new, old)
                except OSError as e:
                    note = f"could not move {new.name} back: {e.strerror or e}"
                else:
                    log.write(run, "undone", row["old_path"], row["new_path"], row["date_from"], "")
                    restored += 1
                    continue
            warnings.append(note[0].upper() + note[1:] + ". Skipped.")
            log.write(run, "undo_skipped", row["old_path"], row["new_path"], row["date_from"], note)
    finally:
        log.close()

    removed = 0
    for folder in sorted(folders, key=lambda p: len(p.parts), reverse=True):
        try:
            if folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()  # only empty folders, never a folder with files in it
                removed += 1
        except OSError:
            pass
    return {"run": run, "restored": restored, "warnings": warnings, "folders_removed": removed, "log": log_path}


# ---------------------------------------------------------------- terminal output

def _short(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 3] + "..."


def print_plan(plan: dict) -> None:
    moves = plan["moves"]
    width = min(max((len(m.source.name) for m in moves), default=10), 42)
    for m in moves[:SHOWN_IN_TERMINAL]:
        target = m.target.relative_to(plan["folder"]).as_posix()
        extra = f"   ({m.note})" if m.note else ""
        print(f"  {_short(m.source.name, width):<{width}}  ->  {target}{extra}")
    if len(moves) > SHOWN_IN_TERMINAL:
        print(f"  ... and {len(moves) - SHOWN_IN_TERMINAL} more, see {PLAN_NAME}")


def category_summary(moves: list[PlannedMove], cfg: dict) -> str:
    order = [c["folder"] for c in cfg["categories"]] + [cfg["other"]["folder"]]
    counts = {name: sum(m.category == name for m in moves) for name in order}
    return ", ".join(f"{name} {count}" for name, count in counts.items() if count)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rename files to YYYY-MM-DD_type_name and sort them into folders.")
    parser.add_argument("--config", default=str(HERE / "config.json"), help="path to config.json")
    parser.add_argument("--folder", help="folder to organize (overrides 'folder' in config.json)")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--apply", action="store_true", help="rename and move the files (default: dry run)")
    action.add_argument("--undo", action="store_true", help="move the files from the last --apply back")
    args = parser.parse_args(argv)

    try:
        cfg = load_config(args.config, args.folder)
        if args.undo:
            result = undo_last_run(cfg)
            for warning in result["warnings"]:
                print(f"Warning: {warning}", file=sys.stderr)
            print(f"Undo of run {result['run']}: {result['restored']} files moved back to their old names, "
                  f"{result['folders_removed']} empty folders removed.")
            print(f"Log: {result['log']}")
            return 0

        plan = make_plan(cfg)
        moves = plan["moves"]
        skipped = f" ({plan['ignored']} hidden or system files left alone)" if plan["ignored"] else ""
        print(f"Found {len(moves)} files to organize in {plan['folder']}{skipped}")
        if not moves:
            print("Nothing to do: there are no loose files in this folder.")
            return 0
        if not args.apply:
            print_plan(plan)
            for warning in plan["warnings"]:
                print(f"Warning: {warning}", file=sys.stderr)
            write_plan(cfg["output_dir"] / PLAN_NAME, plan)
            print(f"By type: {category_summary(moves, cfg)}")
            print(f"Saved {cfg['output_dir'] / PLAN_NAME}")
            print("Dry run: nothing was changed. To rename and move the files, run: python main.py --apply")
            return 0

        result = apply_plan(plan, cfg)
        for warning in result["warnings"]:
            print(f"Warning: {warning}", file=sys.stderr)
        print(f"Moved {result['moved']} of {len(moves)} files. By type: {category_summary(moves, cfg)}")
        print(f"Log: {result['log']}")
        print("To put everything back, run: python main.py --undo")
        return 0
    except OrganizerError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
