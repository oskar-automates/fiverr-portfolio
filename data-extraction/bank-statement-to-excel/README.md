# bank-statement-to-excel

Bookkeepers and small businesses still copy bank statements from PDF into Excel line by line, then check that the balance at the end matches.
This script turns **a folder of PDF bank statements into one Excel file**, adds a category to every transaction and **reconciles every statement**: the opening balance plus each transaction must give every balance printed on the statement. If a row or a page is missing, you see exactly where.

All data in this folder is made up. Fernhill Bank and Bluewater Credit Union do not exist, and every merchant, client and amount is invented.

## Before / After

**Before:** 5 PDF statements in `sample_data/statements/` from 2 banks with different layouts:

| Bank | Statements | Layout |
|---|---|---|
| Fernhill Bank (UK, GBP) | Sep, Oct, Nov 2026, 2 pages each | Separate `Money out` and `Money in` columns, balance on every row, long descriptions wrap onto a second line, dates like `03 Oct` |
| Bluewater Credit Union (US, USD) | Oct, Nov 2026 | One signed `Amount` column, balance only at the end of each day, a summary box at the top, dates like `10/03` |

A few rows of the Fernhill October statement:

```text
Date    Description                                 Money out   Money in     Balance
01 Oct  Balance brought forward                                             9,121.40
01 Oct  PAYMENT FROM WESTGATE DENTAL CARE REF                    2,280.91  11,402.31
        INV 2384
01 Oct  STANDING ORDER MILL STREET PROPERTIES        1,450.00               9,952.31
        RENT
03 Oct  CARD PAYMENT TO NORTHQUAY COURIERS              24.76               9,927.55
        SAME DAY DELIVERY
```

In plain text you cannot tell whether `24.76` is money out or money in. The script reads the position of each number on the page, so it always lands in the right column.

**After:** `output/transactions.xlsx`, sheet `Transactions` (the same rows)

| Date | Description | Money out | Money in | Balance (statement) | Running balance | Category |
|---|---|---:|---:|---:|---:|---|
| 2026-10-01 | PAYMENT FROM WESTGATE DENTAL CARE REF INV 2384 | | 2,280.91 | 11,402.31 | 11,402.31 | Income |
| 2026-10-01 | STANDING ORDER MILL STREET PROPERTIES RENT | 1,450.00 | | 9,952.31 | 9,952.31 | Rent and utilities |
| 2026-10-03 | CARD PAYMENT TO NORTHQUAY COURIERS SAME DAY DELIVERY | 24.76 | | 9,927.55 | 9,927.55 | Office and print |

Sheet `Statements`:

| File | Period | Transactions | Opening | Closing (statement) | Closing (calculated) | Status |
|---|---|---:|---:|---:|---:|---|
| bluewater_checking_oct2026.pdf | 2026-10-01 to 2026-10-31 | 28 | 5,210.44 | 12,749.41 | 12,749.41 | OK |
| bluewater_checking_nov2026.pdf | 2026-11-01 to 2026-11-30 | 24 | 12,749.41 | 🟨 21,120.77 | 🟨 11,316.83 | **Check**: page 2 of 3 is missing from the PDF |
| Fernhill_statement_2026-09.pdf | 2026-09-01 to 2026-09-30 | 35 | 8,412.50 | 9,121.40 | 9,121.40 | OK |
| Fernhill_statement_2026-10.pdf | 2026-10-01 to 2026-10-31 | 36 | 9,121.40 | 11,121.90 | 11,121.90 | **Check**: 1 transaction to check |
| Fernhill_statement_2026-11.pdf | 2026-11-01 to 2026-11-30 | 35 | 11,121.90 | 15,033.85 | 15,033.85 | OK |

What the two checks found:

- **Bluewater November:** page 2 of 3 was not in the PDF (as if it had not been scanned). The script says which page is missing and marks the first row after the gap: `balance should be 11,667.72, statement says 21,471.66`.
- **Fernhill October:** `CARD PAYMENT TO KESTREL PRINT LTD 288.67` was taken twice on 15 Oct. The balance is right, so the bank really took it twice. It is marked as a **possible double charge** to ask the bank about.

**Totals for the sample data:** 5 statements (10 pages), **158 transactions**, 3 statements reconcile, 2 to check.
See [`output/reconciliation_report.md`](output/reconciliation_report.md).

## Screenshots

Sheet `Statements`: one row per PDF, 3 reconcile and 2 to check.

![transactions.xlsx, sheet Statements](screenshots/statements-xlsx.png)

Sheet `Transactions`: row 52 is where the missing page shows up (yellow balance and the reason in `Check`).

![transactions.xlsx, sheet Transactions](screenshots/transactions-xlsx.png)

Sheet `By category`:

![transactions.xlsx, sheet By category](screenshots/by-category-xlsx.png)

## What you get

`output/transactions.xlsx` with 3 sheets:

| Sheet | What is in it |
|---|---|
| `Transactions` | Every transaction: date, full description (wrapped lines joined), money out, money in, the balance printed on the statement, the running balance calculated by the script, category and `Check`. Rows to look at are yellow. |
| `Statements` | One row per PDF: bank, account (last 4 digits only), period, pages, number of transactions, opening balance, money in, money out, closing balance from the statement and as calculated, `Status` (OK / Check) and why. |
| `By category` | Money out, money in and net per category and currency, ready for a monthly overview. |

Also in `output/`:

- `transactions.csv`: the same transactions for Google Sheets, QuickBooks, Xero or any other tool (UTF-8, opens correctly in Excel).
- `reconciliation_report.md`: one line per statement and the list of everything to check.

### Rules and checks

- **Bank layouts** are set up in `config.json` → `banks`: a word that identifies the bank, the column headings, the date format and the labels of the opening and closing balance. The two sample banks show both common layouts (separate in/out columns, or one signed amount column).
- **Columns by position:** each number is matched to the column heading above it, so an empty `Money in` cell never shifts a number into the wrong column.
- **Wrapped descriptions** (a second line with no date and no amount) are joined to the transaction above.
- **Dates** without a year (`03 Oct`, `10/03`) get the year from the statement period, also for statements that run from December into January.
- **Reconciliation:** opening balance + every transaction must equal each printed balance and the closing balance. If one does not, the first row after the gap is marked and the script continues from the printed balance, so one gap is reported once.
- **Missing pages:** `Page 1 of 3` / `Page 3 of 3` without `Page 2` is reported.
- **Possible double charges:** the same date, description and amount twice on one statement.
- **Categories:** keyword rules in `config.json` → `categories`, for example `"Travel": ["TAXI", "AIRLINES", "HOTEL"]`. Anything without a match is `Uncategorised`, so nothing is hidden.
- **A scanned, damaged or unknown-bank PDF** does not stop the batch. It gets its own row with the reason.

## How to run it

You need **Python 3.10 or newer** ([python.org/downloads](https://www.python.org/downloads/)). On Windows, tick "Add Python to PATH" during installation.

### Windows (PowerShell)

```powershell
cd path\to\bank-statement-to-excel
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python make_sample_data.py   # optional: recreates the sample statements
python main.py
```

### Mac / Linux (Terminal)

```bash
cd path/to/bank-statement-to-excel
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python make_sample_data.py   # optional: recreates the sample statements
python main.py
```

Expected output:

```text
Read 5 statements (10 pages) from statements
Done: 158 transactions, 3 statements reconcile, 2 to check.
  Check bluewater_checking_nov2026.pdf: page 2 of 3 is missing from the PDF; 1 transaction(s) to check
  Check Fernhill_statement_2026-10.pdf: 1 transaction(s) to check
Saved ...\output\transactions.xlsx
Saved ...\output\transactions.csv
Saved ...\output\reconciliation_report.md
```

Next time you only need the `activate` line and `python main.py`.

## Use it on your own statements

1. Put the PDF statements in one folder and set `input_dir` in `config.json` to that folder.
2. Add your bank to `banks`. Copy one of the two examples and change it to match your statement:

```json
{
  "name": "Fernhill Bank",
  "detect": "Fernhill Bank",
  "currency": "GBP",
  "date_format": "%d %b",
  "day_first": true,
  "columns": {
    "date": "Date",
    "description": "Description",
    "money_out": "Money out",
    "money_in": "Money in",
    "balance": "Balance"
  },
  "opening_labels": ["Balance brought forward"],
  "closing_labels": ["Balance carried forward"],
  "period_label": "Statement period",
  "account_label": "Account number ending"
}
```

- `detect`: words that appear on every statement of that bank, usually its name.
- `columns`: the column headings exactly as printed. Use `money_out` + `money_in`, or one `amount` column with minus for money out.
- `date_format`: how the date looks in the table: `%d %b` = `03 Oct`, `%m/%d` = `10/03`, `%d/%m` = `03/10`.
- `day_first`: how to read dates like `01/10/2026` in the statement period (`true` = UK/EU, `false` = US).
3. Change the keyword lists in `categories` to your own suppliers and clients.
4. Run `python main.py` again.

If something is wrong, you get a one-line message such as `Error: Input folder not found: C:\...\statements. Set 'input_dir' in config.json.` If the output file is open in Excel, close it first.

## Tests

```bash
pytest
```

The tests compare every transaction (date, description, amount, printed balance) of all 5 sample statements with the values they were made from, check that only the 2 planted problems are flagged, and cover wrapped descriptions, money in vs out, a statement from December to January, a wrong printed balance, a wrong closing balance, an unknown bank, a scanned and a damaged PDF, an empty folder and a broken config.

## What this script does not do

- It does not change your PDFs. It only writes to `output/`.
- It does not read scanned statements (no text layer). It lists them so nothing is missed. Reading scans needs OCR, which is a separate add-on.
- It does not connect to a bank or download statements. It works with the PDFs you already have.
- It does not do your bookkeeping or tax. The categories are simple keyword rules for an overview; your accountant decides how each item is booked.
- Only the last 4 digits of the account number are kept. Keep the statements and the output on your own computer.
- It is sized for **up to 50 pages** per run (the Standard package). Above that it still runs, but it prints a warning.
