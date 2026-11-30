# AI chatbot on your documents (RAG)

Chatbots that answer questions from a company's own documents: shop policies for customers, the staff handbook for employees. Every answer says which document, page and section it comes from, and the bot says "I don't know" instead of guessing.
Each demo runs on made-up documents, works without an API key (offline mode) and has its own README with step-by-step instructions for Windows and Mac.

## Demos

| Demo | What it does | Before → After | Package |
|---|---|---|---|
| [store-support-bot](store-support-bot/) | Customer support for an online shop: a chat widget on the website (one line of code), answers with sources, refuses what the documents don't cover, a button to customer service. | 6 help documents (PDF, Word, Markdown, HTML) → widget on the shop page; right document for 19 of 20 test questions, 5 of 5 refusals | Basic, Standard |
| [company-handbook-assistant](company-handbook-assistant/) | Staff assistant for the company handbook: answers in English, Polish or German, sends personal questions to HR, updates only changed documents with a log, works on the intranet and in Telegram. | 6 handbook documents + a January update → right document for 20 of 20, update reads 2 files instead of 7 | Premium |
| [rag-quality-report](rag-quality-report/) | Tests any of the bots with questions whose answers are known and writes a report: right source, facts found, refusals, answer time, cost, and what to fix. | 2 bots × 25 test questions → `quality_report.md` + `quality_report.xlsx` with green / yellow cells | all (delivered with every bot) |

The numbers above are for offline mode, which quotes the best matching sentences. With an Anthropic API key, Claude writes each answer from the 5 best passages, with citations.

## How the engine works

All three demos use one small engine, [`docbot/`](docbot/). A client's bot is the same engine with their documents and their `config.json`.

1. **Reading:** PDF (with page numbers and headings found by font size), Word (headings and tables), Markdown, text and HTML. Scanned or password-protected files are listed with the reason, never skipped silently.
2. **Passages:** about 140 words each, never across a heading, so a source reads `Returns and refunds, p. 1, Return shipping costs`.
3. **Search:** exact words (BM25) and meaning (vectors computed locally, no extra service or key) at the same time, merged into one ranking.
4. **Relevance gate:** if no passage covers enough of the question, the bot says it doesn't know, before any API call. Subjects in `handoff.topics` (legal questions, salary, harassment ...) always go to a person.
5. **Answer:** Claude (Anthropic API, the client's own key; Claude Haiku 5.5 by default, one line in `config.json` to change) gets the 5 best passages with strict rules: only these facts, cite every sentence, `NO_ANSWER` when the answer isn't there, amounts and deadlines exactly as written. The answer comes back in the language of the question.
6. **Channels:** a web API (`/api/chat`), a chat widget (`/widget.js`, Shadow DOM, no cookies) and a Telegram webhook, with a question limit per visitor and per day to protect the API budget.
7. **Updates:** a SHA-256 fingerprint per file, so only new or changed documents are read again.

## What every demo has

- `main.py` and `config.json`: bot name, documents folder, model, limits, handoff link and topics, all without changing code.
- `make_sample_data.py`: writes the made-up documents (same result every time).
- `eval_questions.json`: 25 test questions with the expected document and facts.
- `tests/`: `pytest` tests on the sample documents, plus 54 engine tests in `docbot/tests/` (all file formats, damaged files, empty folder, broken config, updates, API, question limits, Telegram with a mock, answers with a stand-in for Claude).
- `.env.example`: the API key goes in `.env` or the host's settings, never in the repository.
- `render.yaml`: a free web service on Render from the demo folder.
- A README with how to run it, how to use it on your own documents and what it does not do.

## Run any demo

You need **Python 3.10 or newer**. Then, inside the demo folder:

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (on Mac / Linux: source .venv/bin/activate)
pip install -r requirements.txt
python main.py build
python main.py serve            # open http://127.0.0.1:8000
```

In `rag-quality-report` it is just `python main.py`.
