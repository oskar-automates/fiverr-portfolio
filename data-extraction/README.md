# Data extraction

Scripts that turn PDFs and public websites into clean Excel and CSV files, and check the result instead of just copying it.
Each demo runs on made-up sample data, shows the result before and after, and has its own README with step-by-step instructions for Windows and Mac.

## Demos

| Demo | What it does | Before → After | Package |
|---|---|---|---|
| [invoice-pdf-to-excel](invoice-pdf-to-excel/) | Reads a folder of supplier invoices into one Excel file, checks that lines, tax and totals add up, and marks duplicates and scans to look at. | 20 PDF invoices from 5 suppliers (3 layouts) → `invoices.xlsx` (3 sheets) + `extraction_report.md`: 16 OK, 4 to check | Standard |
| [bank-statement-to-excel](bank-statement-to-excel/) | Turns PDF bank statements into one transaction list with categories and reconciles every balance, so a missing row or page is found. | 5 statements from 2 banks (10 pages) → `transactions.xlsx` with 158 transactions + `reconciliation_report.md`: 3 reconcile, 2 to check | Standard |
| [product-catalog-scraper](product-catalog-scraper/) | Collects a public product catalogue (price, stock, UPC, description, image) into Excel, plus a Shopify import file. Reads robots.txt and waits between requests. | A shop website (books.toscrape.com: 1,000 products) → `products.xlsx` + `shopify_products.csv` + `scrape_report.md` with completeness per column | Standard |

## What every demo has

- `main.py`: the script, set up through `config.json` (labels, bank layouts or CSS selectors), so it can be adapted to new files or sites without changing code.
- `make_sample_data.py`: creates the made-up sample data (fixed seed, same result every time).
- `tests/`: `pytest` tests that compare every extracted value with the values the sample data was made from, plus common problems (scanned PDF, missing page, blocked site, broken config).
- A check of the result: totals that must add up, balances that must reconcile, or how complete each column is. Anything doubtful is marked yellow and listed in a report.
- `requirements.txt` and a README with how to run it, what you get and what the script does not do.
- Clear one-line error messages instead of a Python traceback.

## Run any demo

You need **Python 3.10 or newer**. Then, inside the demo folder:

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (on Mac / Linux: source .venv/bin/activate)
pip install -r requirements.txt
python main.py                  # product-catalog-scraper: python main.py --offline without internet
pytest
```

## Rules

- No real client data is stored here. Invoices, statements and the sample shop are invented; e-mails use `example.com` and phone numbers use ranges reserved for fiction.
- Scraping is for public data only: the scraper respects robots.txt, pauses between requests, does not log in and never gets around blocks or CAPTCHAs. It does not collect personal data.
- Scanned PDFs (no text layer) are listed, not guessed. Reading them needs OCR, which is a separate add-on.
