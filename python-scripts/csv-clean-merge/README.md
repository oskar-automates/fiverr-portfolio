# csv-clean-merge

Customer lists exported from different tools never match. Headers differ, the same person appears twice, and phones, dates and names come in every format.
This script merges two lists (CSV and Excel) into **one clean Excel file with no duplicates**, plus a short report of everything it changed.

All data in this folder is made up. Phone numbers use ranges reserved for fiction, and e-mails use `example.com` domains.

## Before / After

**Before:** the first 5 rows of `sample_data/customers_shop.csv` (the second input, `customers_newsletter.xlsx`, has different headers: `E-mail`, `name`, `surname`, `tel.`, `Date joined`, `town`)

| Email | First Name | Last Name | Phone | Signup Date | City |
|---|---|---|---|---|---|
| mark.lewis@mail.example.com | mark | Lewis | *(empty)* | 2025-01-27 | seattle |
| `michael.edwards@mail.example.com   ` | Michael | edwards | 01134960033 | 1/28/2026 | Leeds |
| Chloe.Davis@example.net | chloe | Davis | +1 415 555 0134 | 07/09/2026 | San Francisco |
| oliver.brown@example.org | `OLIVER   ` | brown | `  +1 212 555 0131` | 08/30/2024 | new york |
| Andrew.Thomas@example.com | Andrew | Thomas | `0044 113 496 0861   ` | 02/11/2025 | Leeds |

**After:** the same customers in `output/clean_customers.xlsx`, sheet `clean`

| Email | First name | Last name | Phone | Signup date | City | source |
|---|---|---|---|---|---|---|
| mark.lewis@mail.example.com | Mark | Lewis | +1 206 555 0116 | 2025-01-27 | Seattle | customers_shop.csv row 100 |
| michael.edwards@mail.example.com | Michael | Edwards | +44 113 496 0033 | 2026-01-28 | Leeds | customers_shop.csv row 3 |
| chloe.davis@example.net | Chloe | Davis | +1 415 555 0134 | 2026-07-09 | San Francisco | customers_shop.csv row 4 |
| oliver.brown@example.org | Oliver | Brown | +1 212 555 0131 | 2024-08-30 | New York | customers_shop.csv row 5 |
| andrew.thomas@example.com | Andrew | Thomas | +44 113 496 0861 | 2025-02-11 | Leeds | customers_shop.csv row 6 |

Mark Lewis appeared twice in the shop list. The script kept the more complete row (the one with a phone number) and moved the other to the `duplicates_removed` sheet.
Chloe Davis was in both files, so the newsletter copy went to `duplicates_removed`.

**Totals for the sample data:** 500 rows in, 10 empty rows removed, 72 duplicates removed, 8 rows sent for review, **410 clean rows out**.
See [`output/change_report.md`](output/change_report.md) for the full report.

## Screenshots

Before: `customers_shop.csv` opened in Excel. Mixed upper and lower case, spaces in front of names, phone numbers and dates in many formats, an empty row.

![customers_shop.csv before cleaning](screenshots/before-customers-shop-csv.png)

After: `clean_customers.xlsx`, sheet `clean`. One format for names, phones and dates, sorted, and every row says where it came from.

![clean_customers.xlsx, sheet clean](screenshots/clean-xlsx.png)

Sheet `duplicates_removed`: every duplicate that was dropped and the row it was merged into (`kept_from`).

![clean_customers.xlsx, sheet duplicates_removed](screenshots/duplicates-removed-xlsx.png)

Sheet `needs_review`: rows the script did not guess, with the reason.

![clean_customers.xlsx, sheet needs_review](screenshots/needs-review-xlsx.png)

## What you get

`output/clean_customers.xlsx` with 3 sheets:

| Sheet | What is in it |
|---|---|
| `clean` | One row per customer, cleaned and sorted by last name. `source` shows where each row came from. |
| `duplicates_removed` | Every row that was removed as a duplicate, plus `kept_from` (the row that was kept instead). |
| `needs_review` | Rows the script could not fix safely (missing or broken e-mail, phone or date it does not recognise). `reason` says why, and the original value is kept so you can correct it. |

`output/change_report.md`: rows in and out, values fixed per column, the review list and warnings.

### Cleaning rules

- **E-mail:** spaces removed, lower case. An e-mail that is not valid (`john at example.com`, `john@example`) goes to `needs_review`.
- **Names and city:** extra spaces removed, `JOHN` / `john` → `John`. Names with mixed case, like `McDonald`, are left as they are.
- **Phone:** US and UK numbers in any format → `+1 212 555 0147` / `+44 20 7946 0958`. A number without a country code is treated as `default_country` (US). A number starting with 0 is treated as UK.
- **Dates:** Excel dates and text such as `03/05/2026`, `5.3.2026` or `Mar 5, 2026` → `2026-03-05`. Set `dayfirst` per file: `false` = US (month first), `true` = UK/EU (day first).
- **Duplicates:** same e-mail = same customer. The script keeps the most complete row, then the one with the earliest signup date. Empty fields in the kept row are filled in from its duplicates.
- **Empty rows** are removed.

## How to run it

You need **Python 3.10 or newer** ([python.org/downloads](https://www.python.org/downloads/)). On Windows, tick "Add Python to PATH" during installation.

### Windows (PowerShell)

```powershell
cd path\to\csv-clean-merge
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python make_sample_data.py   # optional: recreates the sample files
python main.py
```

### Mac / Linux (Terminal)

```bash
cd path/to/csv-clean-merge
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python make_sample_data.py   # optional: recreates the sample files
python main.py
```

Expected output:

```text
Read 300 rows from customers_shop.csv
Read 200 rows from customers_newsletter.xlsx
Done: 410 clean rows, 72 duplicates removed, 8 rows need review, 10 empty rows removed.
Saved ...\output\clean_customers.xlsx
Saved ...\output\change_report.md
```

Next time you only need the `activate` line and `python main.py`.

## Use it on your own files

1. Copy your files into `sample_data/` (or any folder).
2. Open `config.json` and, for each file, set `path` and the column names exactly as they appear in your file's header row. Letter case and extra spaces do not matter.

```json
{
  "path": "sample_data/customers_shop.csv",
  "dayfirst": false,
  "columns": {
    "email": "Email",
    "first_name": "First Name",
    "last_name": "Last Name",
    "phone": "Phone",
    "signup_date": "Signup Date",
    "city": "City"
  }
}
```

- Only `email` is required. Leave out any column your file does not have.
- For an Excel file, add `"sheet": "Sheet1"` if the data is not on the first sheet.
- Other columns in your file (for example `Orders`) are ignored.

3. Run `python main.py` again. To keep several setups, use `python main.py --config my_config.json`.

If something is wrong, you get a one-line message such as `Error: customers.csv: column 'Email' (for email) not found. Columns in the file: Mail, Name, ...`. Fix the config file and run again. If the output file is open in Excel, close it first.

## Tests

```bash
pytest
```

The tests cover the sample data, phone, date and e-mail rules, duplicate handling, an empty input file and a missing column.

## What this script does not do

- It does not change your original files. It only writes to `output/`.
- It does not check that an e-mail or phone number really exists. It only checks the format.
- It does not guess duplicates by name. Two rows with different e-mails are treated as two customers.
- Phone formatting is built for US and UK numbers. Other international numbers (starting with `+`) are kept as digits.
- It is sized for lists of up to **10,000 rows and 2 files** (the Basic package). Above that it still runs, but it prints a warning.
