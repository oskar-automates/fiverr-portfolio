# fiverr-portfolio

Demo projects for my Fiverr gigs: AI automation, chatbots, Python scripts and data extraction.
Each folder holds one demo that matches one gig. Every demo has its own README with what it does, how to run it, and sample input and output.

All demos use sample or public data only. No client data is stored in this repository.

## Demos

### 1. n8n workflows (`n8n-workflows/`)

Four AI automations in n8n, each with the exported workflow JSON and a setup guide:
an AI lead qualifier (form → score → Google Sheets → alert for hot leads), an AI inbox triage (Gmail → category, priority, fields → Google Sheets → reply drafts),
invoice PDFs to Google Sheets with total and duplicate checks, and an estate agency leads automation (portal and general enquiries → source, demand and matching → reply drafts → CRM sheet). See [`n8n-workflows/README.md`](n8n-workflows/README.md).

### 2. AI chatbot (`ai-chatbot/`)

Chatbots that answer questions from a company's own documents (PDF, Word, Markdown, web pages), with the source of every answer and "I don't know" instead of guessing:
a customer support bot with a website widget, a staff handbook assistant (English, Polish, German, Telegram, updates with a log) and a quality report that tests a bot on questions with known answers.
See [`ai-chatbot/README.md`](ai-chatbot/README.md).

### 3. Python scripts (`python-scripts/`)

Small Python automation scripts with before/after examples, such as cleaning and merging Excel/CSV files, renaming and organizing files, and generating reports.
Each script comes with `requirements.txt` and sample files.

### 4. Data extraction (`data-extraction/`)

Scripts that extract structured data from PDFs and public websites into clean Excel and CSV, with checks on the result:
PDF invoices to Excel with total checks, PDF bank statements to Excel with balance reconciliation, and a product catalogue scraper with a Shopify import file.
Only publicly available data is scraped. See [`data-extraction/README.md`](data-extraction/README.md).

## Status

All four folders have working demos: 3 tested n8n workflows (a 4th, the estate agency automation, is built and waiting for its first test run), 3 chatbot demos, 3 Python scripts and 3 data extraction scripts.
