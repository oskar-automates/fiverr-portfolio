# invoice-pdf-to-sheets

Supplier invoices arrive as PDFs, each supplier with its own layout. Someone types the vendor, invoice number, dates and totals into a spreadsheet by hand, and a wrong total or an invoice received twice is easy to miss.
This n8n workflow **reads each PDF invoice with AI**, copies every field and line into Google Sheets and then **checks the numbers with fixed rules**: lines, subtotal, tax, total, dates and duplicates. Anything doubtful gets `Status = Check` and the reason.

It is the n8n version of the Python demo [data-extraction/invoice-pdf-to-excel](../../data-extraction/invoice-pdf-to-excel/), and it uses the same made-up invoices. The five suppliers do not exist.

## Before / After

**Before:** 8 PDF invoices from 5 suppliers, in 3 layouts, US and UK formats (from [`sample_data/invoices/`](../../data-extraction/invoice-pdf-to-excel/sample_data/invoices/)):

| File | What is special about it |
|---|---|
| `Brightline_INV_BOS-1064.pdf` | US layout, dates `09/05/2026` (month first) |
| `invoice-KP-2026-0194.pdf` | UK layout, `Net amount` / `VAT 20%` / `Amount due`, dates `31/10/2026` (day first) |
| `summitstack-ssh-2026-1052.pdf` | usage lines like `Bandwidth (GB) 2,300 × $0.08`, a discount line `-$25.00` |
| `HC_0198_harbourside.pdf` | 34 lines over **2 pages** |
| `Brightline_INV_BOS-1077.pdf` | the printed total is $10 too high |
| `Pinecrest invoice 1044.pdf` | a normal invoice |
| `Pinecrest invoice 1044 (1).pdf` | the same invoice received twice |
| `scan_20261104_584.pdf` | a paper invoice put through a scanner (image only, no text) |

**After:** sheet `Invoices`, one row per PDF (some columns left out). Real output of a test run on 30.11.2026 (gpt-5-mini, about 1 minute for all 8):

| File | Vendor | Invoice number | Invoice date | Currency | Total | Lines | Status | Check |
|---|---|---|---|---|---:|---:|---|---|
| Brightline_INV_BOS-1064.pdf | Brightline Office Supply | BOS-1064 | 2026-09-05 | USD | 536.21 | 4 | OK | |
| invoice-KP-2026-0194.pdf | Kestrel Print Ltd | KP/2026/0194 | 2026-10-31 | GBP | 1,822.80 | 3 | OK | |
| summitstack-ssh-2026-1052.pdf | SUMMITSTACK HOSTING LLC | SSH-2026-1052 | 2026-10-29 | USD | 569.66 | 6 | OK | |
| HC_0198_harbourside.pdf | Harbourside Coffee Ltd | HC-0198 | 2026-10-13 | GBP | 4,796.52 | 34 | OK | |
| Brightline_INV_BOS-1077.pdf | Brightline Office Supply | BOS-1077 | 2026-10-23 | USD | 146.53 | 2 | **Check** | subtotal + tax = 136.53, total says 146.53 |
| Pinecrest invoice 1044.pdf | Pinecrest IT Services | PIT-1044 | 2026-09-08 | USD | 525.01 | 2 | OK | |
| Pinecrest invoice 1044 (1).pdf | Pinecrest IT Services | PIT-1044 | 2026-09-08 | USD | 525.01 | 2 | **Check** | duplicate of Pinecrest invoice 1044.pdf |
| scan_20261104_584.pdf | | | | | | | **Check** | scanned PDF (no text layer): type it in by hand or add the OCR step |

**Result: 5 invoices OK, 3 to check**, exactly the 3 planted problems. All 53 line items were read, including the 34 lines over 2 pages and the discount line, and every OK invoice adds up to the cent.

## Screenshots

The workflow in n8n: PDF upload or demo files → text → AI → rule checks → Google Sheets.

_Coming soon: `screenshots/workflow.png` (Workflow in n8n)._

Sheet `Invoices` after the demo run: 5 OK, a wrong total, a duplicate and a scan to check.

_Coming soon: `screenshots/invoices-sheet.png` (Invoices sheet)._

## How it works

| Step | Node | What it does |
|---|---|---|
| 1 | `Upload Invoice PDF` | n8n form with a PDF upload field. Can be replaced by a Gmail attachment, Google Drive folder or email trigger. |
| 1 (demo) | `Run Demo With Sample Invoices` → `Sample Invoice Files` → `Download Sample PDF` | Click to download the 8 made-up invoices above from this repository. |
| 2 | `Read PDF Text` | Takes the text layer of the PDF (all pages). A damaged PDF does not stop the batch. |
| 3 | `Has Text Layer?` → `Mark Scanned PDF for Review` | A PDF with no text is a scan: it skips the AI and goes to the sheet as `Check`, so nothing is missed. |
| 4 | `AI Invoice Reader` | AI agent with a fixed answer format: vendor, invoice number, invoice and due date, currency, subtotal, tax, total, every line item, notes. |
| 5 | `Check Totals and Duplicates` | Plain code, not AI: checks the numbers and sets `Status` and `Check`. |
| 6 | `Save to Invoices Sheet` | One row per invoice in the tab `Invoices`. |

### Rules and checks

- **The AI copies, the code checks.** The AI is told to copy every value as printed and never correct or recalculate a number. Whether an invoice is OK is decided by code, so the result is the same every time.
- **Dates** become `YYYY-MM-DD`. For dates with numbers only, USD invoices are read month first and GBP / EUR invoices day first.
- **Checks:** quantity × unit price = amount on each line, lines add up to the subtotal, subtotal + tax = total (to the cent), the due date is not before the invoice date, vendor, number, date and total are present, and the same vendor + invoice number does not appear twice in a run.
- **Anything the AI is unsure about** goes into its `notes` and is shown in `Check`.
- **Scanned PDFs** are listed for checking instead of being skipped silently.

## Setup

You need an n8n account (Cloud or self-hosted, a recent version: the file was exported from n8n Cloud in November 2026). Everything runs on **your** n8n account and your own Google and OpenAI accounts.

1. In n8n: **Workflows → Import from file** and pick `workflow.json`.
2. Create a Google Sheet with a tab `Invoices`. Put these headers in row 1:
   `File, Vendor, Invoice number, Invoice date, Due date, Currency, Subtotal, Tax, Total, Lines, Pages, Line items, Status, Check, Processed`
3. Connect your credentials in n8n (they are not part of the file):
   - `OpenAI Model`: an OpenAI API key (or any other chat model node).
   - `Save to Invoices Sheet`: Google Sheets OAuth2, then pick your sheet.
4. Click **Execute workflow** on `Run Demo With Sample Invoices` to test with the 8 made-up invoices.
5. Open `Upload Invoice PDF`, copy the production form URL and **Publish** the workflow.

## Adapt it

- **Where invoices come from:** replace the form with a Gmail trigger (PDF attachments), a Google Drive or OneDrive folder, or an email-to-workflow address.
- **Where they go:** Excel in OneDrive, Airtable, QuickBooks or Xero instead of Google Sheets. A second tab with one row per line item can be added.
- **Your suppliers:** add a list of known vendors and their VAT numbers to the check step, to flag an unknown supplier or changed bank details.
- **Scans:** add an OCR step (for example Google Document AI or Mistral OCR) on the "no text" branch.

## What this workflow does not do

- It does not read scanned PDFs out of the box. It lists them so nothing is missed. OCR is an add-on.
- It does not pay, approve or book invoices. It prepares a checked list for a person.
- It checks duplicates within one run. Checking against invoices already in the sheet is an extra lookup step.
- It does not give accounting or tax advice. VAT rules and booking stay with your accountant.
- Very long invoices are cut at 15,000 characters of text (about 10 pages) before they go to the AI.
