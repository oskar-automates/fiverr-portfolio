# company-handbook-assistant

In a company of a few hundred people, HR and team leaders answer the same questions every week: how many leave days can I carry over, what is the hotel limit, what do I do if I lose my laptop. The answers are in the handbook, spread over PDFs, Word files and intranet pages, and the handbook changes a few times a year.
This assistant **answers staff questions from the handbook, with the source, in English, Polish or German**, sends personal questions (salary, contract, harassment) straight to HR, and **reads only the documents that changed** when the handbook is updated. It works on the intranet and, optionally, in Telegram.

All data in this folder is made up. Halvorsen Freight does not exist, its tools and web addresses use the reserved `example.com` domain, and there are no names of real people or personal data in the documents.

## Before / After

**Before:** 6 handbook documents in 4 formats in `sample_data/docs/` (about 3,300 words), plus a January update in `sample_data/january_update/`:

| File | Format | What is in it |
|---|---|---|
| `employee_handbook.pdf` | PDF, 2 pages | working hours, overtime, working from home, notice periods, pay dates, code of conduct |
| `leave_policy.docx` | Word | annual leave, carrying over, calling in sick, special leave table, parental leave |
| `travel_and_expenses.pdf` | PDF, 2 pages | hotel limits, daily allowance, mileage, claiming expenses, company card |
| `it_security.md` | Markdown | passwords, lost devices, phishing, VPN, AI tools |
| `warehouse_safety.html` | intranet page | safety shoes, forklifts, yard traffic, accidents and near misses |
| `onboarding_faq.md` | Markdown | first day, training budget, benefits, parking |

**After:** an employee asks on the intranet and gets the answer with its source:

```text
> python main.py ask "I lost my laptop on the train. What should I do?"
Report a lost or stolen laptop or phone to the IT service desk within 1 hour, also outside
office hours. The service desk can wipe the device remotely. [1]

  [1] IT and security rules, Lost or stolen devices  (it_security.md)
```

**Test results** on 25 questions with known answers (`eval_questions.json`: 20 the handbook answers, 3 that are off-topic and 2 personal questions that must go to HR):

| Check | Result |
|---|---|
| Cites the right document | **20 of 20** |
| Off-topic questions refused, personal questions sent to HR | **5 of 5** |
| The quoted text contains the exact fact | 19 of 20 |

These numbers are for **offline mode** (no API key), where the bot quotes the two best matching sentences. Answers in Polish and German need Claude (see below): in offline mode a question in Polish gets a clear "not found" reply in Polish.

## Screenshots

An answer on the intranet page, with the section of the leave policy it comes from:

![Answer with source on the intranet](screenshots/answer-with-source.png)

A personal question about salary: no answer from the handbook, a link to HR instead:

![Salary question sent to HR](screenshots/salary-question-to-hr.png)

## What you get

- **A chat widget for the intranet** (one `<script>` line) and the same answers in **Telegram**, for drivers and warehouse staff who don't sit at a computer.
- **Answers with sources:** document, page and section, so an employee can check the rule and HR can see where an answer came from.
- **English, Polish and German:** the question is translated for the search, the answer comes back in the language of the question, and the quoted rules (amounts, deadlines, form names) stay exact.
- **Personal questions go to a person:** questions about my salary, my contract, harassment, discrimination or dismissal never get an answer from the handbook. The list is in `config.json` → `handoff.topics`.
- **"I don't know" instead of guessing** for anything the handbook doesn't cover.
- **Easy updates with a log:** replace or add a file and run `python main.py build`. Only changed files are read again, and `output/update_log.md` records what changed and when.
- **A test set** of 25 questions to check the assistant after every handbook update (`python main.py eval`).

## How to update the knowledge base

The handbook changes: on 1 January the daily allowance goes up and a company car policy is added. Copy the two files from `sample_data/january_update/` into `sample_data/docs/` (the new travel policy replaces the old one) and run:

```text
> python main.py build
7 files (9 pages) -> 54 passages. Files: 1 new, 1 changed, 5 unchanged.
Saved ...\output\index_report.md
Saved ...\output\update_log.md
```

Only the two new files were read. The assistant now gives the new amount:

```text
> python main.py ask "How much is the daily allowance with an overnight stay?"
For a business trip of more than 8 hours you receive a daily allowance of 50 EUR for meals
and small costs. For a trip with an overnight stay the allowance is 65 EUR per day. [1]

  [1] Travel and expenses policy, p. 1, Daily allowance  (travel_and_expenses.pdf)
```

`output/update_log.md` keeps one line per update:

| When | New | Changed | Removed | Skipped | Total |
|---|---|---|---|---|---|
| 2026-11-30 02:13 | 6 files | - | - | - | 6 files, 48 passages |
| 2026-11-30 02:13 | `company_car_policy.md` | `travel_and_expenses.pdf` | - | - | 7 files, 54 passages |

Rules for the documents folder:

- **Replace** a document by saving the new version under the same file name. Delete the old file when the name changes, otherwise both versions are used.
- **Delete** a file to remove it; the next `build` drops its passages.
- `python main.py build --rebuild` reads every file again (after changing `chunk_words` in `config.json`, for example).
- On a hosted server, the build runs at every deploy, so pushing the new files is enough.

## How to run it

You need **Python 3.10 or newer** ([python.org/downloads](https://www.python.org/downloads/)). On Windows, tick "Add Python to PATH" during installation.

### Windows (PowerShell)

```powershell
cd path\to\ai-chatbot\company-handbook-assistant
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python make_sample_data.py   # optional: recreates the sample documents
python main.py build
python main.py serve
```

### Mac / Linux (Terminal)

```bash
cd path/to/ai-chatbot/company-handbook-assistant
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
6 files (8 pages) -> 48 passages. Files: 6 new.
Saved ...\output\index_report.md
Saved ...\output\update_log.md
Halvorsen Help: offline mode, 48 passages, Telegram off
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
```

### Turn on Claude (needed for Polish and German)

1. Create an API key at [console.anthropic.com](https://console.anthropic.com) and set a monthly spending limit there.
2. Copy `.env.example` to `.env` and paste the key after `ANTHROPIC_API_KEY=`. The `.env` file is never uploaded anywhere.
3. Run `python main.py serve` again. The first line now says `claude mode`.

The default model is Claude Haiku 5.5 (`"model"` in `config.json`), where a question costs well under 0.1 cent. A question in another language than the documents costs two short calls (translation and answer) instead of one. Every answer reports its tokens and cost.

### Turn on Telegram

1. In Telegram, open **@BotFather**, send `/newbot` and follow the steps. You get a token.
2. Put the token in `.env` as `TELEGRAM_BOT_TOKEN=...` and choose a long random `TELEGRAM_WEBHOOK_SECRET=...` (letters and numbers only).
3. Telegram can only reach a server with a public `https://` address, so put the assistant online first (`render.yaml` sets it up on Render; add the same two values in the service's Environment settings).
4. Connect the bot once: `python main.py telegram-webhook --url https://your-assistant.onrender.com`

From then on every message to the bot is answered with the same rules and limits as the widget. `/start` shows the greeting.

## Use it on your own handbook

1. Put your files (PDF, DOCX, MD, TXT, HTML) in a folder and set `docs_dir` in `config.json`. If the handbook is not in English, set `documents_language` (`"pl"`, `"de"`, ...).
2. Change `bot_name`, `company`, `audience`, `greeting`, `suggestions` and `accent_color`.
3. Set `handoff.url` to your HR request page and review `handoff.topics`: these are patterns, so `\\bmy (salary|contract)\\b` matches "my salary" and "my contract".
4. Run `python main.py build`, then `python main.py serve`.
5. An internal assistant should not be open to the internet: set `allowed_origins` to your intranet address, and host it inside your network or behind your company sign-in.
6. Write 20 real questions from your staff in `eval_questions.json` and run `python main.py eval` after each update.

## Tests

```bash
pytest
```

The tests check that `make_sample_data.py` produces the committed documents, that the 25 test questions meet the bar, that the January update reads only the 2 changed files, gives the new amounts and is logged, that a deleted document is no longer used, that Polish and German questions are translated for the search and answered in their own language (with a stand-in for Claude, so no key is needed), that personal questions in all three languages go to HR, and a full Telegram conversation through the webhook with the Telegram API replaced by a mock.

## What this assistant does not do

- It does not know anything about a specific employee: no leave balance, salary or contract details. Those questions go to HR.
- It does not give legal advice on employment law. It quotes the company's own rules.
- It does not store conversations. In Telegram, messages pass through Telegram's servers; for confidential topics use HR directly, as the assistant says.
- It does not remember earlier questions in the conversation.
- It does not read scanned documents without a text layer (that needs OCR first).
- Hosting, the API key and the Telegram bot are on your own accounts.
