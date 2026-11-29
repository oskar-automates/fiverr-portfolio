# Python scripts

Small Python automations for the files people still fix by hand every week: messy Excel and CSV lists, weekly reports and folders full of badly named files.
Each demo runs on made-up sample data, shows the result before and after, and has its own README with step-by-step instructions for Windows and Mac.

## Demos

| Demo | What it does | Before → After | Package |
|---|---|---|---|
| [csv-clean-merge](csv-clean-merge/) | Merges customer lists from different tools into one clean Excel file with no duplicates, plus a report of every change. | 2 messy lists (CSV + Excel, 500 rows) → 1 clean Excel (410 rows) + `change_report.md` | Basic |
| [excel-report-email](excel-report-email/) | Turns a raw sales export into a formatted Excel report with charts and an e-mail with the key numbers and the report attached. | Raw `sales_export.csv` (1,000 rows) → `weekly_report.xlsx` (4 sheets, charts) + `weekly_report.eml` | Standard |
| [file-organizer](file-organizer/) | Renames files to `YYYY-MM-DD_type_name.ext` and sorts them into folders by type. Dry run first, a log of every move, and undo. | 41 loose files (`IMG_1234.jpg`, `Invoice final (2).pdf` ...) → 5 tidy folders + `rename_log.csv` | Basic |

## What every demo has

- `main.py`: the script, set up through `config.json`, so it can be adapted to your files without changing code.
- `make_sample_data.py`: creates the made-up sample data (fixed seed, same result every time).
- `tests/`: `pytest` tests on the sample data and on common mistakes (empty file or folder, missing column).
- `requirements.txt` and a README with how to run it, what you get and what the script does not do.
- Clear one-line error messages instead of a Python traceback.

## Run any demo

You need **Python 3.10 or newer**. Then, inside the demo folder:

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (on Mac / Linux: source .venv/bin/activate)
pip install -r requirements.txt
python make_sample_data.py
python main.py
pytest
```

No real client data is stored here. Passwords and keys never go in the code: scripts that need them read a local `.env` file, and the repository only has `.env.example`.
