# invoice-pdf-to-excel

Supplier invoices arrive as PDFs in a different layout from every supplier. Someone then types the invoice number, dates, lines and totals into a spreadsheet by hand.
This script reads **a whole folder of PDF invoices into one Excel file**, checks that the numbers add up and **marks every field a person should look at** instead of guessing.

All data in this folder is made up. The five suppliers do not exist, e-mails use `example.com` domains, and phone numbers use ranges reserved for fiction.

## Before / After

**Before:** 20 PDF files in `sample_data/invoices/` from 5 suppliers, in 3 different layouts, US and UK formats:

| File | Supplier | What is special about it |
|---|---|---|
| `Brightline_INV_BOS-1064.pdf` | Brightline Office Supply | US layout, `Invoice #`, dates `09/05/2026` (month first) |
| `invoice-KP-2026-0194.pdf` | Kestrel Print Ltd | UK layout, `Invoice No.`, `Net amount` / `VAT 20%` / `Amount due`, dates `31/10/2026` (day first) |
| `summitstack-ssh-2026-1052.pdf` | Summitstack Hosting LLC | `Issued October 29, 2026`, usage lines like `Bandwidth (GB) 2,300 × $0.08`, a discount line `-$25.00` |
| `HC_0198_harbourside.pdf` | Harbourside Coffee Ltd | 34 lines over **2 pages** |
| `HC_0204_harbourside.pdf` | Harbourside Coffee Ltd | no due date (`Payment: on delivery`) |
| `Brightline_INV_BOS-1077.pdf` | Brightline Office Supply | the printed total is $10 too high |
| `Pinecrest invoice 1044 (1).pdf` | Pinecrest IT Services | the same invoice received twice |
| `scan_20260930_348.pdf`, `scan_20261104_584.pdf` | | paper invoices put through a scanner (image only, no text) |

This is what one of them looks like (Kestrel Print, UK layout):

```text
Kestrel Print Ltd                                Invoice No. KP/2026/0194
Tax invoice                                      Date: 31/10/2026
                                                 Payment due: 30/11/2026
Item                              Qty      Price       Total
A5 flyers, 1,000 copies             3    £118.00     £354.00
Presentation folders, 100           8    £140.00   £1,120.00
Business cards, 500 pack            1     £45.00      £45.00
                                  Net amount         £1,519.00
                                  VAT 20%              £303.80
                                  Amount due         £1,822.80
```

**After:** `output/invoices.xlsx`, sheet `Invoices` (6 of 20 rows, some columns left out)

| File | Vendor | Invoice number | Invoice date | Due date | Currency | Total | Status | Check |
|---|---|---|---|---|---|---:|---|---|
| Brightline_INV_BOS-1064.pdf | Brightline Office Supply | BOS-1064 | 2026-09-05 | 2026-09-19 | USD | 536.21 | OK | |
| invoice-KP-2026-0194.pdf | Kestrel Print Ltd | KP/2026/0194 | 2026-10-31 | 2026-11-30 | GBP | 1,822.80 | OK | |
| HC_0198_harbourside.pdf | Harbourside Coffee Ltd | HC-0198 | 2026-10-13 | 2026-11-12 | GBP | 4,796.52 | OK | |
| Brightline_INV_BOS-1077.pdf | Brightline Office Supply | BOS-1077 | 2026-10-23 | 2026-11-06 | USD | 🟨 146.53 | **Check** | subtotal + tax = 136.53, total says 146.53 |
| Pinecrest invoice 1044 (1).pdf | Pinecrest IT Services | 🟨 PIT-1044 | 2026-09-08 | 2026-10-08 | USD | 525.01 | **Check** | duplicate of Pinecrest invoice 1044.pdf (same vendor and invoice number) |
| scan_20260930_348.pdf | | | | | | | **Check** | scanned PDF (no text layer): type it in by hand or use the OCR add-on |

🟨 = the cell is yellow in Excel, so you see at once what to look at.

**Totals for the sample data:** 20 PDF files (21 pages), 87 line items, **16 invoices OK, 4 to check** (1 total that does not add up, 1 duplicate, 2 scans).
See [`output/extraction_report.md`](output/extraction_report.md) for the report.

## Screenshots

Invoice `BOS-1077` next to the Excel result: the total on the invoice does not add up, so the cell is yellow and `Check` says why.

![Invoice PDF next to invoices.xlsx](screenshots/invoice-pdf-vs-excel.png)

Sheet `Invoices` for all 20 files: 16 OK, a wrong total, a duplicate and 2 scans to check.

![invoices.xlsx, sheet Invoices](screenshots/invoices-xlsx.png)

## What you get

`output/invoices.xlsx` with 3 sheets:

| Sheet | What is in it |
|---|---|
| `Invoices` | One row per PDF: vendor, invoice number, invoice and due date, currency, subtotal, tax, total, number of lines and pages, `Status` (OK / Check) and `Check` (why). Cells to look at are yellow. |
| `Line items` | Every line of every invoice: description, quantity, unit price, amount. A line where quantity × price does not equal the amount is marked. |
| `Totals by vendor` | Number of invoices and the sum of subtotal, tax and total per supplier and currency (duplicates left out). |

Also in `output/`:

- `invoices.csv` and `line_items.csv`: the same data for Google Sheets, QuickBooks, Xero or any other tool (UTF-8, opens correctly in Excel).
- `extraction_report.md`: totals, the list of invoices to check, and a **spot check list**: about 10% of the OK invoices picked at random, to compare with the PDF by eye.

### Rules and checks

- **Fields are found by their label**, set in `config.json` → `labels`. `Invoice #`, `Invoice No.` and `Invoice Number` are all the invoice number. The longest label wins, so `Due Date` is never read as the invoice `Date`.
- **Vendor:** a name from `known_vendors` found anywhere in the PDF. A supplier that is not in the list is still read (first line of the page) but marked for checking.
- **Dates** like `Sep 8, 2026`, `8 October 2026`, `2026-09-08` and `09/08/2026` all become `2026-09-08`. For numbers only, `date_order` decides per currency: USD = month first, GBP / EUR = day first.
- **Amounts:** `$1,234.50`, `£45.00`, `-$25.00` and `(25.00)` are understood. Percentages such as `(8.875%)` are never read as an amount.
- **Line items:** any line that ends with quantity, unit price and amount, on any page.
- **Checks:** quantity × unit price = amount on each line, lines add up to the subtotal, subtotal + tax = total, the due date is not before the invoice date, required fields are present, and the same vendor + invoice number does not appear twice.
- **Scanned PDFs** (no text layer) are listed for checking instead of being skipped silently.
- **A damaged or password-protected PDF** does not stop the batch. It gets its own row with the reason.

## How to run it

You need **Python 3.10 or newer** ([python.org/downloads](https://www.python.org/downloads/)). On Windows, tick "Add Python to PATH" during installation.

### Windows (PowerShell)

```powershell
cd path\to\invoice-pdf-to-excel
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python make_sample_data.py   # optional: recreates the sample invoices
python main.py
```

### Mac / Linux (Terminal)

```bash
cd path/to/invoice-pdf-to-excel
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python make_sample_data.py   # optional: recreates the sample invoices
python main.py
```

Expected output:

```text
Read 20 PDF files (21 pages) from invoices
Done: 16 invoices OK, 4 to check (1 numbers do not add up, 1 duplicate, 2 scanned).
Saved ...\output\invoices.xlsx
Saved ...\output\invoices.csv
Saved ...\output\line_items.csv
Saved ...\output\extraction_report.md
```

Next time you only need the `activate` line and `python main.py`.

## Use it on your own invoices

1. Put your PDFs in one folder and set `input_dir` in `config.json` to that folder.
2. Add your suppliers to `known_vendors`, exactly as their name appears on the invoice (letter case does not matter).
3. If your invoices use other words, add them to `labels`, for example `"invoice_number": ["Invoice #", "Bill No."]` or `"tax": ["VAT", "GST"]`.
4. Run `python main.py` again. To keep several setups, use `python main.py --config my_config.json`.

```json
"labels": {
  "invoice_number": ["Invoice #", "Invoice No.", "Invoice Number"],
  "invoice_date": ["Invoice Date", "Issued", "Date"],
  "due_date": ["Due Date", "Payment due", "Due"],
  "subtotal": ["Subtotal", "Net amount"],
  "tax": ["Sales Tax", "VAT", "Tax"],
  "total": ["Total due", "Amount due", "Total"]
}
```

If something is wrong, you get a one-line message such as `Error: No PDF files in C:\...\invoices. Put the invoices there or change 'input_dir'.` If the output file is open in Excel, close it first.

## Tests

```bash
pytest
```

The tests compare every field and every line of the 18 text invoices with the values the sample was made from, check that exactly the 4 planted problems are flagged, and cover amounts, dates, labels, a wrong line amount, a missing invoice number, an unknown supplier, a damaged PDF, an empty folder and a broken config.

## What this script does not do

- It does not change your PDFs. It only writes to `output/`.
- It does not read scanned PDFs (photos or scans without a text layer). It lists them so nothing is missed. Reading scans needs OCR, which is a separate add-on.
- It does not guess. A field it cannot find or a total that does not add up is marked for a person to check.
- It reads the invoice header and line items. Bank details, notes and terms are not extracted.
- It is sized for **up to 50 pages** per run (the Standard package). Above that it still runs, but it prints a warning.
