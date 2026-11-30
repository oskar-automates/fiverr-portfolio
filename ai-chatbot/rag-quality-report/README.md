# rag-quality-report

A document chatbot that looks good in a demo can still cite the wrong policy, leave out the one number the customer needed, or happily answer questions it knows nothing about. Most teams only find out when a customer complains.
This script **tests a chatbot with questions whose answers are known**, before it goes live and after every document update, and writes **one report in Markdown and Excel**: which questions failed, why, and what to change.

All data in this folder is made up. The two bots it tests are the other demos in this folder, built on made-up companies.

## Before / After

**Before:** a bot and a list of test questions. Each question says which document must be cited and which facts the answer must contain, or that the bot must refuse it:

```json
{"id": "Q20", "question": "What does delivery of a garden shed cost?",
 "expect_file": "shipping_and_delivery.pdf", "facts": ["39 EUR"]},
{"id": "X02", "question": "What will the weather be like in Utrecht tomorrow?", "expect": "refuse"}
```

**After:** `output/quality_report.md` and `output/quality_report.xlsx`. The real result for the two demo bots (25 questions each, offline mode):

| Bot | Mode | Right source | Facts found | Refused right | False "don't know" | Verdict |
|---|---|---|---|---|---|---|
| Store support bot | offline | 19/20 | 15/20 | 5/5 | 0 | **needs work:** facts found 75% (target 80%) |
| Handbook assistant | offline | 20/20 | 19/20 | 5/5 | 0 | **ready** |

For each failed question the report says what went wrong and what to do:

| ID | Question | What went wrong |
|---|---|---|
| Q04 | When will I get my money back after sending something back? | cited faq.html instead of returns_and_refunds.pdf |
| Q20 | What does delivery of a garden shed cost? | missing: 39 EUR |

> - Wrong document cited (Q04): the question uses other words than the document. Add the customer's wording to the document (an FAQ line is enough) or give the section a clearer heading.
> - Right document, fact missing (Q01, Q09, Q15, Q20): offline mode only quotes two sentences. With Claude the answer is written from the 5 best passages.

See [`output/quality_report.md`](output/quality_report.md) for the full report.

The demo bots run in **offline mode** here because no API key is set: they quote sentences instead of writing answers, so there is no cost and the answer time is close to 0 ms. Run the report with a key, or against a deployed bot with `--url`, to get the real answer quality, answer time and cost per question.

## Screenshots

Sheet `Summary`: one row per bot, green when the target is met, yellow when it is not.

![quality_report.xlsx, sheet Summary](screenshots/summary-xlsx.png)

Sheet `Questions`: every question with the full answer, the cited files and what is missing.

![quality_report.xlsx, sheet Questions](screenshots/questions-xlsx.png)

## What you get

`output/quality_report.xlsx` with 2 sheets:

| Sheet | What is in it |
|---|---|
| `Summary` | per bot: questions passed, right source %, facts found %, refusals %, false "don't know", errors, median and 90th percentile answer time, cost per question and in total, verdict |
| `Questions` | per question: expected document, status, PASS / CHECK, right source, facts found and missing, cited files, the full answer, the reason it failed, time and cost |

`output/quality_report.md`: the same summary, the failed questions per bot and the advice, ready to paste into an e-mail or a ticket.

### What is measured

- **Right source:** the answer cites the document the question is about (or one of several, when the answer is in more than one).
- **Facts found:** every fact in `facts` appears in the answer, exactly (`39 EUR`, `14:00`, `S3`). Letter case does not matter.
- **Refused right:** a question the documents don't cover gets "I don't know" or is passed to a person.
- **False "don't know":** the bot refused a question that the documents do answer. Too many means the bot is too strict.
- **Answer time and cost:** from each answer (local) or measured on the API call (`--url`).

The targets are in `config.json` → `targets` (by default: 90% right source, 80% facts found, 100% refusals, median answer under 4 seconds).

## How to run it

You need **Python 3.10 or newer** ([python.org/downloads](https://www.python.org/downloads/)). On Windows, tick "Add Python to PATH" during installation.

### Windows (PowerShell)

```powershell
cd path\to\ai-chatbot\rag-quality-report
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

### Mac / Linux (Terminal)

```bash
cd path/to/ai-chatbot/rag-quality-report
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

Expected output:

```text
Testing Store support bot (this computer) ...
  20/25 passed, right source 19/20, refused right 5/5, offline mode: needs work (facts found 75% (target 80%))
Testing Handbook assistant (this computer) ...
  24/25 passed, right source 20/20, refused right 5/5, offline mode: ready
Saved ...\output\quality_report.md
Saved ...\output\quality_report.xlsx
```

The bots use the API key from their own `.env` file, if there is one, and the report then shows Claude's answers, time and cost.

### Test a deployed bot

```bash
python main.py --url "Store support bot=https://alderbrook-support-bot.onrender.com"
python main.py --only "Handbook assistant"
```

With `--url` the questions go through the bot's public API (`POST /api/chat`), exactly like a visitor's. They count towards the bot's question limit (25 questions fit in the demo bots' limit of 30 per hour), and every question costs what a visitor's question costs: with Claude Haiku 5.5 (the default in the demo bots) well under 0.1 cent each, so a full run of 25 questions costs about 1 cent. With Claude Opus 5.5 it is about 1 to 2 cents per question, roughly 0.25 to 0.50 USD per run.

## Use it on your own chatbot

1. Write 20 to 30 real questions from your customers or staff in a JSON file, in the format above. For each one, note the document that answers it and 1 or 2 facts the answer must contain. Add 5 questions that the bot must not answer.
2. Add your bot to `config.json` → `bots`: `config` for a docbot bot on this computer, or `url` for any deployed bot with the same `/api/chat` API.
3. Run `python main.py` before going live, and again after every document update or settings change, and compare the reports.

```json
{
  "name": "Store support bot",
  "config": "../store-support-bot/config.json",
  "questions": "../store-support-bot/eval_questions.json",
  "url": ""
}
```

If something is wrong, you get a one-line message such as `Error: Bot 'Shop' needs 'config' (test locally) or 'url' (test a deployed bot).` If the Excel file is open, close it first.

## Tests

```bash
pytest
```

The tests check the verdicts and the advice for each kind of failure (wrong document, missing fact in offline and Claude mode, false "don't know", answering what it should refuse, slow answers), the green and yellow cells in Excel, a full run on both demo bots, and the error messages for a broken config and a wrong `--url`.

## What this script does not do

- It does not judge the style of an answer, only whether it cites the right document, contains the facts and refuses what it should. Read a sample of the answers in the `Questions` sheet yourself.
- It does not write the test questions for you. The best questions come from real customer e-mails and chats.
- It does not change the bot. It tells you what to change.
- It does not test the chat widget's look on your website, only the answers.
