# fiverr-portfolio

Demo projects for my Fiverr gigs: AI automation, chatbots, Python scripts and data extraction.
Each folder holds one demo that matches one gig. Every demo has its own README with what it does, how to run it, and sample input and output.

All demos use sample or public data only. No client data is stored in this repository.

## Demos

### 1. n8n workflows (`n8n-workflows/`)

An n8n automation that connects common business apps, for example new form leads go to a Google Sheet, get enriched with AI, and trigger a Slack or email notification.
Includes the exported workflow JSON, a setup guide and screenshots of the running flow.

### 2. AI chatbot (`ai-chatbot/`)

A RAG chatbot that answers questions from your own documents (PDF, DOCX, website pages).
It shows document ingestion, vector search and answers that cite their source, with a simple chat interface.

### 3. Python scripts (`python-scripts/`)

Small Python automation scripts with before/after examples, such as cleaning and merging Excel/CSV files, renaming and organizing files, and generating reports.
Each script comes with `requirements.txt` and sample files.

### 4. Data extraction (`data-extraction/`)

Scripts that extract structured data from PDFs and public websites into clean Excel and CSV, with checks on the result:
PDF invoices to Excel with total checks, PDF bank statements to Excel with balance reconciliation, and a product catalogue scraper with a Shopify import file.
Only publicly available data is scraped. See [`data-extraction/README.md`](data-extraction/README.md).

## Status

Demos are being added folder by folder. Empty folders are placeholders for upcoming demos.
