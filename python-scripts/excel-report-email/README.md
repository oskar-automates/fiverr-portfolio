# excel-report-email

Every week someone exports sales from the shop or CRM, then spends an hour on pivot tables, formatting and a summary e-mail to the manager.
This script does the whole job in one command. It turns the raw export into a **formatted Excel report with charts** and an **e-mail with the key numbers and the report attached**.

All data in this folder is made up. E-mail addresses use the reserved `example.com` domain. **The demo never sends anything.** By default the e-mail is only saved as a `.eml` file.

## Before / After

**Before:** the first 5 rows of `sample_data/sales_export.csv` (1,000 order lines over 8 weeks, 4 regions, 12 products)

| Order ID | Order Date | Region | Product | Category | Units | Unit Price | Discount | Status |
|---|---|---|---|---|---:|---:|---|---|
| SO-10001 | 2026-10-05 07:15 | East | Extended Warranty | Services | 2 | 79.00 | | Completed |
| SO-10002 | 2026-10-05 07:29 | East | USB-C Hub | Accessories | 5 | 49.00 | | Completed |
| SO-10003 | 2026-10-05 08:46 | North | Wireless Mouse | Accessories | 3 | 29.00 | | Completed |
| SO-10004 | 2026-10-05 08:59 | North | Laptop Stand | Accessories | 4 | 59.00 | | Completed |
| SO-10005 | 2026-10-05 09:15 | `north` | Monitor Arm | Furniture | 4 | 89.00 | 5% | Completed |

No revenue column, discounts written as text, region names typed in different ways, and cancelled or refunded orders mixed in.

**After:** `output/weekly_report.xlsx`, sheet `Summary` (week of Nov 23 - Nov 29, 2026)

| Metric | This week | Previous week | Change |
|---|---:|---:|---:|
| Revenue | $32,708.60 | $32,040.35 | 🟩 +2.1% |
| Orders | 135 | 115 | 🟩 +17.4% |
| Units sold | 419 | 311 | 🟩 +34.7% |
| Average order value | $242.29 | $278.61 | 🟥 -13.0% |

Below it is an 8-week table and a bar chart of revenue per week. Cancelled / refunded orders left out this week: 7.

Sheet `By region`: revenue per week for each region, with the change against the previous week (last 3 of 8 week columns shown)

| Region | … | Nov 16 | Nov 23 | Total (8 weeks) | Change vs previous week |
|---|---|---:|---:|---:|---:|
| North | … | $9,561.55 | $11,156.50 | $67,921.15 | 🟩 +16.7% |
| South | … | $7,592.20 | $9,776.45 | $67,843.95 | 🟩 +28.8% |
| East | … | $8,765.05 | $7,828.75 | $59,279.15 | 🟥 -10.7% |
| West | … | $6,121.55 | $3,946.90 | $46,151.20 | 🟥 -35.5% |
| **Total** | … | **$32,040.35** | **$32,708.60** | **$241,195.45** | 🟩 **+2.1%** |

In Excel the change cells are green or red, the week cells are shaded from light to dark, and a bar chart compares this week with the previous one.
The e-mail (`output/weekly_report.eml`) has the same numbers, the top 3 products and the report attached. Double-click it to open it in Outlook or Mail.

## Screenshots

Sheet `Summary`: this week against last week, and revenue for the last 8 weeks.

![weekly_report.xlsx, sheet Summary](screenshots/summary-xlsx.png)

Sheet `By region`: 8 weeks per region with a colour scale, the change against last week, and a chart.

![weekly_report.xlsx, sheet By region](screenshots/by-region-xlsx.png)

## What you get

`output/weekly_report.xlsx` with 4 sheets:

| Sheet | What is in it |
|---|---|
| `Summary` | Revenue, orders, units and average order value for the report week vs the previous week (green = up, red = down). An 8-week table and a bar chart of revenue per week. |
| `By region` | Revenue per region for each of the 8 weeks, total, change vs previous week, colour shading and a bar chart "this week vs previous week". |
| `By product` | Products ranked by revenue this week: units, revenue (with data bars), share of revenue, previous week and change. |
| `Raw` | Every row from the export with the cleaned values, the calculated revenue, the week and whether the row is included. Filter and frozen header, so you can check any number. |

`output/weekly_report.eml`: the e-mail with the report attached.

- **Dry run (default):** the file is saved as a draft. Outlook opens it as a new message that you can check and send yourself. Nothing is sent.
- **`--send`:** the e-mail is sent through your SMTP server, and a copy is saved as `weekly_report.eml`.

### Calculation rules

- **Revenue** = units × unit price × (1 − discount). Prices like `$1,299.00` and discounts like `10%`, `10` or `0.1` are all understood.
- **Weeks** run Monday to Sunday. By default the report is for the latest week in the data. Use `--week` for another one.
- **Excluded orders:** rows whose status is in `exclude_status` (default `Cancelled`, `Refunded`). They stay in the `Raw` sheet with `Included = No`.
- **Region and category names:** extra spaces removed, `north` / `NORTH` → `North`.
- **Orders** are counted by unique Order ID, so an order with several product lines counts once.
- **Rows the script cannot read** (for example `abc` as units) are skipped. You get a warning with the row number.

## How to run it

You need **Python 3.10 or newer** ([python.org/downloads](https://www.python.org/downloads/)). On Windows, tick "Add Python to PATH" during installation.

### Windows (PowerShell)

```powershell
cd path\to\excel-report-email
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python make_sample_data.py   # optional: recreates the sample file
python main.py
```

### Mac / Linux (Terminal)

```bash
cd path/to/excel-report-email
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python make_sample_data.py   # optional: recreates the sample file
python main.py
```

Expected output:

```text
Read 1000 rows from sales_export.csv (53 cancelled/refunded rows left out)
Report week: Nov 23 - Nov 29, 2026
Revenue: $32,708.60 (+2.1% vs previous week), orders: 135
Saved ...\output\weekly_report.xlsx
Saved ...\output\weekly_report.eml (dry run: nothing was sent, use --send to send it)
```

Next time you only need the `activate` line and `python main.py`.

Other options:

```bash
python main.py --week 2026-11-16          # report for the week that contains this date
python main.py --send                     # send the e-mail (see below)
python main.py --config my_config.json    # use another setup
```

## Sending the e-mail

1. Copy `.env.example` to `.env` (in the same folder as `config.json`) and fill it in:

```ini
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_SECURITY=starttls
SMTP_USER=you@yourcompany.com
SMTP_PASSWORD=your-app-password
```

2. Set the recipients in `config.json` → `email` (`from`, `to`, `cc`, `subject`). `{week}` in the subject becomes the week, e.g. `Nov 23 - Nov 29, 2026`.
3. Run `python main.py` first and open the `.eml` to check it. Then run `python main.py --send`.

- **Gmail and Outlook / Microsoft 365** need an *app password* (made in your account's security settings), not your normal password.
- Many providers only accept a `from` address that matches `SMTP_USER`.
- `.env` holds your password. Keep it on your computer and never share or upload it (this repository ignores it).
- If something is missing you get a message like `Error: Cannot send: SMTP_HOST, SMTP_USER, SMTP_PASSWORD not set ... Nothing was sent.`

## Use it on your own export

1. Put your file in `sample_data/` (or any folder). CSV and Excel (`.xlsx`) both work.
2. Open `config.json` and set `path` and the column names exactly as they appear in your file's header row. Letter case and extra spaces do not matter.

```json
"input": {
  "path": "sample_data/sales_export.csv",
  "dayfirst": false,
  "columns": {
    "order_id": "Order ID",
    "order_date": "Order Date",
    "region": "Region",
    "product": "Product",
    "category": "Category",
    "units": "Units",
    "unit_price": "Unit Price",
    "discount": "Discount",
    "status": "Status"
  }
}
```

- Required: `order_date`, `region`, `product`, `units`, `unit_price`. Leave out any other column your file does not have.
- `dayfirst`: `false` = US dates (month first), `true` = UK/EU dates (day first).
- For an Excel file, add `"sheet": "Sheet1"` if the data is not on the first sheet.
- `currency`: `USD`, `GBP`, `EUR`, `CAD` or `AUD` (sets the symbol in Excel and the e-mail).
- `weeks_in_trend`: how many weeks to show in the tables and charts (default 8).

3. Run `python main.py` again.

If something is wrong, you get a one-line message such as `Error: sales.csv: column 'Unit Price' (for unit_price) not found. Columns in the file: Order ID, Order Date, Region, ..., Price, ...`. Fix `config.json` and run again. If the report is open in Excel, close it first.

### Run it every week automatically

- **Windows:** Task Scheduler → Create Basic Task → Weekly → Start a program: `path\to\excel-report-email\.venv\Scripts\python.exe`, arguments `main.py --send`, start in `path\to\excel-report-email`.
- **Mac / Linux:** `crontab -e` and add `0 8 * * 1 cd /path/to/excel-report-email && .venv/bin/python main.py --send` (every Monday at 8:00).

## Tests

```bash
pytest
```

The tests cover the sample data (sheets, totals, formats, charts, e-mail and attachment), revenue, discount and week rules, sending through a fake SMTP server, missing SMTP settings, an empty file, a missing column and a week with no data. They never send a real e-mail.

## What this script does not do

- It does not change your export. It only writes to `output/`.
- It does not send anything unless you run it with `--send`.
- It does not run on its own. Use Task Scheduler or cron (see above) to run it every week.
- It does not connect to your shop or CRM. It works with the file you export.
- It uses one currency per report and does not convert between currencies.
