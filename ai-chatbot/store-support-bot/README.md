# store-support-bot

An online shop gets the same questions every day: how much is delivery, how long can I return this, is the warranty 2 or 3 years. The answers are already written down, in a returns PDF, a Word file from the warranty team and an FAQ page, but customers don't read them and support staff look them up again and again.
This bot **answers those questions from the shop's own documents, shows where each answer comes from, and says "I don't know" instead of guessing** when the documents don't cover the question. It sits on any website as one line of code.

All data in this folder is made up. Alderbrook Home & Garden does not exist, web addresses use the reserved `example.com` domain, and there are no people or phone numbers in the documents.

## Before / After

**Before:** 6 help documents in 4 formats in `sample_data/docs/` (about 3,300 words, 8 pages):

| File | Format | What is in it |
|---|---|---|
| `shipping_and_delivery.pdf` | PDF, 2 pages | countries, delivery times table, costs, bulky items, missed and damaged parcels, click and collect |
| `returns_and_refunds.pdf` | PDF, 2 pages | 30-day window, items that can't be returned, return costs, refund timing, business orders |
| `warranty_and_repairs.docx` | Word | warranty periods table (2, 3, 5, 10 years), registration, what is not covered, claims |
| `payments_and_orders.docx` | Word | payment methods, cancelling, discount codes, gift cards, invoices |
| `product_care.md` | Markdown | teak oil, batteries in winter, pots and frost, hoses |
| `faq.html` | HTML page | opening hours, Plant Promise, Green Points, account questions |

A customer asks *"How many years of warranty do garden furniture frames have?"*. Today someone opens the Word file and scrolls to the table.

**After:** the bot answers in the chat widget, with the source:

```text
> python main.py ask "Can I use two discount codes on one order?"
You can use one discount code per order. Discount codes cannot be combined with each other
or used on items that are already reduced, gift cards or delivery costs. [1]

  [1] Payments and orders, Discount codes  (payments_and_orders.docx)
```

```text
> python main.py ask "What will the weather be like in Utrecht tomorrow?"
I couldn't find this in our documents, so I won't guess. A person from our team can help.
  -> Contact customer service: https://alderbrook.example.com/contact
```

**Test results** on 25 questions with known answers (`eval_questions.json`: 20 that the documents answer, 5 that they don't):

| Check | Result |
|---|---|
| Cites the right document | **19 of 20** |
| Refuses or passes to a person when the documents don't cover it | **5 of 5** |
| The quoted text contains the exact fact (amount, time limit) | 15 of 20 |

These numbers are for **offline mode** (no API key): the bot then quotes the two best matching sentences of the best passage. That is why 5 answers miss the fact: for example, it quotes the right section about bulky items, but not the sentence with `39 EUR`. With an Anthropic API key, Claude reads the 5 best passages and writes the answer itself, with citations; run `python main.py eval` with the key set to get the numbers, cost and speed for your own documents.

## Screenshots

The chat widget on the demo shop page, opened by the round button in the corner:

![Widget on the demo shop page](screenshots/widget-on-shop-page.png)

An answer with its source. Click the source to see the passage it came from:

![Answer with source](screenshots/answer-with-source.png)

A question the documents don't cover: no guessing, a button to customer service instead:

![Refusal with handoff button](screenshots/refusal-and-handoff.png)

## What you get

- **A chat widget** for any website: one `<script>` line, works on WordPress, Shopify, Webflow or plain HTML. No cookies, no tracking, and it can't clash with the site's own styles.
- **Answers with sources:** every answer says which document, page and section it comes from, and the passage opens with one click.
- **"I don't know" instead of guessing:** a question that the documents don't cover gets a fixed reply and a button to a person. Questions about legal matters (lawyers, court, chargebacks) always go to a person.
- **PDF, Word, Markdown, text and HTML** in one folder. Headings are kept, so a source reads `Returns and refunds, p. 1, Return shipping costs`, not `chunk 17`.
- **Easy updates:** add or replace a file and run `python main.py build`. Only changed files are read again.
- **Limits that protect your budget:** 30 questions per visitor per hour and 100 per day in this demo, questions up to 500 characters.
- **A test set:** 25 questions with the expected document and facts, so you can check the bot after every change (`python main.py eval`).
- `output/index_report.md`: which files were read, how many pages and passages, and which files were skipped and why.

### How it answers

1. The question is searched in the documents in two ways at once: **by exact words** (product names, `Klarna`, `30 days`) and **by meaning** (`money back` finds `refund`). The two rankings are merged.
2. If no passage covers enough of the question, the bot stops here and says it doesn't know. This costs nothing.
3. Otherwise **Claude** (Anthropic) gets the 5 best passages with strict rules: use only these passages, cite each sentence, reply `NO_ANSWER` if the answer isn't there, keep amounts and time limits exactly as written.
4. The citations are numbered to match the list of sources under the answer.

## How to run it

You need **Python 3.10 or newer** ([python.org/downloads](https://www.python.org/downloads/)). On Windows, tick "Add Python to PATH" during installation.

### Windows (PowerShell)

```powershell
cd path\to\ai-chatbot\store-support-bot
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python make_sample_data.py   # optional: recreates the sample documents
python main.py build
python main.py serve
```

### Mac / Linux (Terminal)

```bash
cd path/to/ai-chatbot/store-support-bot
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python make_sample_data.py   # optional: recreates the sample documents
python main.py build
python main.py serve
```

Open **http://127.0.0.1:8000** and click the round button in the bottom right corner.

Expected output:

```text
6 files (8 pages) -> 57 passages. Files: 6 new.
Saved ...\output\index_report.md
Alderbrook Assistant: offline mode, 57 passages, Telegram off
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
```

Other commands:

```bash
python main.py ask "How long is a gift card valid?"   # one question in the terminal
python main.py chat                                  # questions in a loop
python main.py eval                                  # run the 25 test questions
```

### Turn on Claude

Without a key the bot works in offline mode (quotes sentences). For written answers:

1. Create an API key at [console.anthropic.com](https://console.anthropic.com) and set a monthly spending limit there.
2. Copy `.env.example` to `.env` and paste the key after `ANTHROPIC_API_KEY=`. The `.env` file is never uploaded anywhere.
3. Run `python main.py serve` again. The first line now says `claude mode`.

The model is set in `config.json`. The default is Claude Haiku 5.5 (`"model": "claude-haiku-5-5"`), the fastest and cheapest model: a typical question costs well under 0.1 cent. For long or complicated documents, switch to `claude-sonnet-5-5` or `claude-opus-5-5` (about 1 to 2 cents per question). Every answer reports its tokens and cost, and `python main.py eval` adds them up, so you see what a question costs on your own documents before going live.

## Use it on your own documents

1. Put your files (PDF, DOCX, MD, TXT, HTML) in a folder and set `docs_dir` in `config.json` to that folder. Sub-folders are read too.
2. Change `bot_name`, `company`, `greeting`, `suggestions` and `accent_color`.
3. Set `handoff.url` to your contact page, and `handoff.topics` to the subjects that must always go to a person.
4. Run `python main.py build`, then `python main.py serve`.
5. Put the widget on your site: `<script src="https://YOUR-BOT-ADDRESS/widget.js" defer></script>`. To only allow your own site, set `allowed_origins` to `["https://www.your-shop.com"]`.
6. Replace the questions in `eval_questions.json` with 20 real questions from your customers and run `python main.py eval`.

```json
"handoff": {
  "label": "Contact customer service",
  "url": "https://alderbrook.example.com/contact",
  "topics": ["\\blawyers?\\b", "\\bsue\\b", "\\bcourt\\b", "legal advice", "chargeback"]
},
"limits": {"per_ip_per_hour": 30, "per_day": 100, "max_question_chars": 500}
```

Scanned PDFs (images without a text layer) and password-protected files are skipped and listed in `output/index_report.md` with the reason. If something is wrong, you get a one-line message such as `Error: No documents in C:\...\docs. Supported: PDF, DOCX, MD, TXT, HTML.`

### Put it online

`render.yaml` sets up a free web service on [Render](https://render.com) from this folder. Add `ANTHROPIC_API_KEY` in the service's Environment settings, not in a file. The same app runs on any host that can run Python (Railway, Fly.io, a VPS, Docker). The free Render plan sleeps after 15 minutes without visitors, so the first question after a break takes about a minute.

## Tests

```bash
pytest
```

The tests check that all 6 documents are read with their headings, that `make_sample_data.py` produces exactly the committed documents, that the 25 test questions meet the bar (right document for at least 18 of 20, all 5 refusals right), that legal questions go to a person, that the demo page serves the widget and the chat API, and that a new document is picked up without reading the others again. The engine itself has 54 more tests in [`../docbot/tests`](../docbot/tests).

## What this bot does not do

- It does not know anything that isn't in your documents: no order status, stock levels or prices from your shop system. Those need a connection to that system, which is a separate add-on.
- It does not remember earlier questions in the conversation. Every question is answered on its own.
- It does not give legal, tax or medical advice. Those questions go to a person.
- It does not store conversations or personal data. Visitor addresses are kept in memory only, to apply the question limit.
- It does not read scanned documents without a text layer (that needs OCR first).
- Hosting and the API key are on your own accounts, so you keep control of the data and the costs.
