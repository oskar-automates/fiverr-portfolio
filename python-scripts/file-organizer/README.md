# file-organizer

Downloads, shared drives and scan folders fill up with names like `IMG_1234.jpg`, `Invoice final (2).pdf` and `Contract - Copy.docx`, and nobody can find anything.
This script gives every file a **clear, sortable name** (`2026-03-05_image_screenshot.png`) and moves it into a **folder by type**. It shows the plan first, keeps a log of every move, and can **undo** the whole run.

All files in this demo are made up. `make_sample_data.py` creates 41 small sample files (pictures, PDFs, Word and Excel files) with fixed dates.

## Before / After

**Before:** `sample_files/`, 41 loose files plus 2 system files (`desktop.ini`, `.DS_Store`). The first 5 files by name:

| File name | Last modified |
|---|---|
| budget 2026 FINAL.xlsx | 2026-01-05 |
| Budget_2026_final_final.xlsx | 2026-01-06 |
| Café menu.pdf | 2026-04-03 |
| clients.xlsx | 2026-09-14 |
| Contract - Copy.docx | 2026-01-08 |

**After:** the same files after `python main.py --apply` (this is also what the dry run shows in [`output/rename_plan.csv`](output/rename_plan.csv))

| Old name | New location | Date taken from |
|---|---|---|
| budget 2026 FINAL.xlsx | Spreadsheets/2026-01-05_sheet_budget-2026.xlsx | last modified |
| Budget_2026_final_final.xlsx | Spreadsheets/2026-01-06_sheet_budget-2026.xlsx | last modified |
| Café menu.pdf | Documents/2026-04-03_doc_cafe-menu.pdf | last modified |
| clients.xlsx | Spreadsheets/2026-09-14_sheet_clients.xlsx | last modified |
| Contract - Copy.docx | Documents/2026-01-08_doc_contract_2.docx | last modified |

A few more from the same run:

| Old name | New location | Date taken from |
|---|---|---|
| Screenshot 2026-03-05 at 10.15.32.png | Images/2026-03-05_image_screenshot.png | file name |
| IMG_20260305_143012.jpg | Images/2026-03-05_image_img.jpg | file name |
| Invoice final (2).pdf | Documents/2026-03-31_doc_invoice.pdf | last modified |
| Receipt 25.06.2026.pdf | Documents/2026-06-25_doc_receipt.pdf | file name |
| Contract.docx | Documents/2026-01-08_doc_contract.docx | last modified |

`Contract.docx` keeps the clean name. Its copy becomes `..._contract_2.docx`, so **no file is ever overwritten**.
`desktop.ini` and `.DS_Store` are system files and stay where they are.

**The folder after the run:**

```text
sample_files/
├── Archives/       2 files
├── Documents/     17 files
├── Images/        15 files
├── Other/          1 file   (export.json: a type the config does not list)
├── Spreadsheets/   6 files
├── .DS_Store
└── desktop.ini
```

## Screenshots

Before: `sample_files/` with 41 loose files (`IMG_1234`, `Invoice final (2)`, `Contract - Copy` ...).

![sample_files before](screenshots/before-sample-files.png)

After `python main.py --apply`: 5 folders. System files (`desktop.ini`, `.DS_Store`) are left alone.

![sample_files after](screenshots/after-folders.png)

Inside `Spreadsheets/`: every file is named `YYYY-MM-DD_type_name`, so they sort by date.

![Spreadsheets folder after](screenshots/after-spreadsheets.png)

## What you get

- **Dry run (default):** `python main.py` only prints the plan and saves it to `output/rename_plan.csv`. Nothing is changed. Open the CSV in Excel to check every new name first.
- **`--apply`:** renames and moves the files. Every move is saved in `output/rename_log.csv` straight away (old path, new path, where the date came from).
- **`--undo`:** moves the files from the last `--apply` back to their old names and removes the folders that are now empty. Run it again to undo the run before that.

`output/rename_log.csv` looks like this:

| run | action | old_path | new_path | date_from | note |
|---|---|---|---|---|---|
| 2026-11-30 09:12:05 | moved | sample_files/Contract - Copy.docx | sample_files/Documents/2026-01-08_doc_contract_2.docx | modified | name already taken, added _2 |
| 2026-11-30 09:12:05 | moved | sample_files/IMG_20260305_143012.jpg | sample_files/Images/2026-03-05_image_img.jpg | name | |
| 2026-11-30 09:14:40 | undone | sample_files/IMG_20260305_143012.jpg | sample_files/Images/2026-03-05_image_img.jpg | name | |

### Naming rules

New name: **`YYYY-MM-DD_type_name.ext`**, for example `2026-03-05_doc_notes.txt`.

- **Date:** taken from the file name if it has one (`2026-03-05`, `2026_03_05`, `20260305`, `2026.03.05`, `05.03.2026`). Otherwise the file's *last modified* date is used.
  For `05.03.2026` set `dayfirst`: `false` = month first (US), `true` = day first (UK/EU). A date like `25.06.2026` can only be day first and is read that way.
- **Time** right after the date (`at 10.15.32`, `_143012`) is removed from the name.
- **Type and folder:** from the extension. `.jpg` → `Images` + `image`, `.pdf` → `Documents` + `doc`, `.xlsx` → `Spreadsheets` + `sheet` and so on. Unknown types go to `Other` + `file`.
- **Name:** lower case, words joined with `-`, accents removed (`Café` → `cafe`). `(1)`, `(2)` and the words `copy of`, `copy` and `final` are removed. Long names are cut at 60 characters, at a whole word.
- **Same name twice:** the second file gets `_2`, the third `_3`. A file that is already in the target folder is never replaced.
- **Left alone:** subfolders and everything in them, hidden files (starting with `.`), `desktop.ini`, `Thumbs.db` and Office lock files (`~$...`).
- A file that already has a name in this format (`2026-03-05_image_beach.jpg`) keeps its name and is only moved into its folder.

## How to run it

You need **Python 3.10 or newer** ([python.org/downloads](https://www.python.org/downloads/)). On Windows, tick "Add Python to PATH" during installation.

### Windows (PowerShell)

```powershell
cd path\to\file-organizer
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python make_sample_data.py   # creates the sample_files folder (run it again to start over)
python main.py               # dry run: shows the plan, changes nothing
python main.py --apply       # renames and moves the files
python main.py --undo        # puts everything back
```

### Mac / Linux (Terminal)

```bash
cd path/to/file-organizer
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python make_sample_data.py   # creates the sample_files folder (run it again to start over)
python main.py               # dry run: shows the plan, changes nothing
python main.py --apply       # renames and moves the files
python main.py --undo        # puts everything back
```

Expected output of the dry run (shortened):

```text
Found 41 files to organize in ...\sample_files (3 hidden or system files left alone)
  budget 2026 FINAL.xlsx                      ->  Spreadsheets/2026-01-05_sheet_budget-2026.xlsx
  Budget_2026_final_final.xlsx                ->  Spreadsheets/2026-01-06_sheet_budget-2026.xlsx
  ...
  Contract - Copy.docx                        ->  Documents/2026-01-08_doc_contract_2.docx   (name already taken, added _2)
  ...
By type: Images 15, Documents 17, Spreadsheets 6, Archives 2, Other 1
Saved ...\output\rename_plan.csv
Dry run: nothing was changed. To rename and move the files, run: python main.py --apply
```

After `--apply` and `--undo`:

```text
Moved 41 of 41 files. By type: Images 15, Documents 17, Spreadsheets 6, Archives 2, Other 1
Log: ...\output\rename_log.csv
To put everything back, run: python main.py --undo

Undo of run 2026-11-30 09:12:05: 41 files moved back to their old names, 5 empty folders removed.
```

`openpyxl` in `requirements.txt` is only used to make the sample Excel files. `main.py` itself needs nothing but Python.

## Use it on your own folder

1. **Start with a copy** of the folder, or a small test folder, until you are happy with the result.
2. Run a dry run on it. Put the path in quotes if it has spaces:

```powershell
python main.py --folder "C:\Users\you\Downloads"
```

3. Open `output/rename_plan.csv` and check the new names. Change `config.json` if needed (see below) and run the dry run again.
4. Run `python main.py --folder "C:\Users\you\Downloads" --apply`. If you do not like the result, run `python main.py --undo`.

To always organize the same folder, set it in `config.json` instead of using `--folder`:

```json
{
  "folder": "C:/Users/you/Downloads",
  "dayfirst": false,
  "remove_words": ["copy of", "copy", "final"],
  "categories": [
    {"folder": "Images", "label": "image", "extensions": [".jpg", ".jpeg", ".png"]},
    {"folder": "Invoices", "label": "invoice", "extensions": [".pdf"]}
  ],
  "other": {"folder": "Other", "label": "file"}
}
```

- `folder`: use `/` or `\\` in the path. A relative path is relative to `config.json`.
- `categories`: rename the folders, change the labels (lower case letters and digits) or move an extension to another category.
- `remove_words`: words and phrases removed from names. Only whole words are removed, so `copy` does not touch `copyright`.
- `ignore`: more file names to leave alone, `*` works as a wildcard.
- Keep `output/rename_log.csv`: `--undo` needs it.

If something is wrong, you get a one-line message such as `Error: Folder not found: C:\Users\you\Downloadz.` or `Error: Nothing to undo ... Run python main.py --apply first.` Fix it and run again.

## Tests

```bash
pytest
```

The tests cover the sample folder (plan, names, dry run changes nothing), apply followed by undo (every file back with the same name, content and date), undo of several runs, the "never overwrite" rules, ignored files, the 200-file warning, date and name rules, and clear errors for a missing or empty folder, a bad config and undo without a log.

## What this script does not do

- It never deletes a file and never overwrites one. The only things it removes are folders that `--undo` left empty.
- It does not look inside files. Type comes from the extension, and the date from the name or the last modified date (not from photo EXIF data or PDF content).
- It does not touch subfolders. Run it on each folder you want to organize.
- It does not find duplicate files by content. Two copies of the same file both stay, one with `_2`.
- It does not run on its own. Use Task Scheduler (Windows) or cron (Mac / Linux) to run it every week.
- It is sized for folders of up to **200 files** (the Basic package). Above that it still runs, but it prints a warning.
