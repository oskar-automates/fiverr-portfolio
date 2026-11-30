# ai-inbox-triage

A shared inbox mixes complaints, sales leads, supplier invoices, newsletters and spam. Someone opens every email to decide what it is, copies order numbers and amounts into a sheet and writes the replies from scratch. Urgent emails get lost between newsletters.
This n8n workflow **reads every new email with AI**, sorts it by category and priority, pulls out the order or invoice number, amount and due date, **logs it to Google Sheets** and **saves a reply draft in Gmail** for the emails that need an answer. Nothing is sent automatically.

All data in this demo is made up. The shop "Clay & Co" and the senders do not exist, and e-mails use `example.com` or `-demo` domains.

## Before / After

**Before:** 6 unread emails in the inbox of a small online shop that sells handmade ceramics (made up, built into the workflow as demo data):

| From | Subject |
|---|---|
| Jane Doe | Order #4471 arrived damaged |
| Peter Lang | Quote request: 40 custom mugs with logo |
| Accounts (cloudhost) | Invoice INV-2026-1187 due 15 Dec |
| SEO Wizard | Get #1 on Google in 7 days!!! |
| Maria Rossi | Re: return label |
| Newsletter (supplier) | November product update |

**After:** sheet `Inbox log`, one row per email (some columns left out). Real output of a test run on 30.11.2026 (gpt-5-mini, 35 seconds for all 6):

| From | Category | Priority | Extracted | Reply draft |
|---|---|---|---|---|
| Jane Doe | complaint | urgent | order `#4471` | yes |
| Peter Lang | sales_lead | normal | company `langbau-demo.de` | yes |
| Accounts (cloudhost) | invoice | normal | `INV-2026-1187`, `249.00 USD`, due `2026-12-15` | no |
| SEO Wizard | spam | low | | no |
| Maria Rossi | complaint | urgent | order `4398` | yes |
| Newsletter (supplier) | newsletter | low | | no |

Maria's email is the third request with a dispute threat, so the AI marks it **urgent** even though the subject only says "Re: return label".

The reply draft for Jane, saved in Gmail as a draft in the same thread:

> Hi Jane — I'm very sorry your teapot arrived with a broken lid and a crushed box. Please send photos of the damaged item and packaging, and confirm whether you would prefer a replacement or a refund. Also confirm the delivery address. We will check stock and available shipping options and confirm how quickly we can get this resolved to try to meet your Saturday timeframe. Thank you for letting us know. The Clay & Co team

## Screenshots

The workflow in n8n: new unread email → AI triage → Google Sheets, mark as read, and a Gmail draft for emails that need a reply.

_Coming soon: `screenshots/workflow.png` (Workflow in n8n)._

Sheet `Inbox log` after the demo run.

_Coming soon: `screenshots/inbox-log-sheet.png` (Inbox log sheet)._

## How it works

| Step | Node | What it does |
|---|---|---|
| 1 | `New Unread Email` | Gmail trigger, checks every minute for unread emails in the inbox (promotions and social tabs left out). |
| 1 (demo) | `Run Demo With Sample Emails` → `Sample Emails (made-up data)` | Click to run the 6 emails above without connecting Gmail. |
| 2 | `Normalize Email` | Sender, address, subject, body (first 4,000 characters) and date in one shape. |
| 3 | `AI Email Triage` | AI agent with a fixed answer format: category, priority, summary, company, order or invoice number, amount, due date, needs reply, reply draft, reason. |
| 4 | `Log to Google Sheets` | One row per email in the tab `Inbox log`. |
| 5 | `Real Gmail Message?` → `Mark Email as Read` | Only after the row is saved, so an email is never marked read without being logged. |
| 6 | `Draft a Reply?` → `Save Reply as Gmail Draft` | Leads, support and complaints get a reply draft in the same Gmail thread, for a person to check and send. |

### Rules

- **Categories:** sales_lead, support, complaint, invoice, newsletter, spam, other.
- **Priority:** urgent = a deadline within 3 days, a dispute threat or a big sales opportunity; low = newsletters, spam, FYI; everything else normal.
- **Extraction:** only what is written in the email. A number or date that is not there stays empty instead of being guessed.
- **Summary and reason** are always in English, so the log stays readable whatever language the email is in.
- **Reply drafts** are written in the sender's language and signed with the shop's name. They never promise refunds, prices or delivery dates, and never mention AI.

## Setup

You need an n8n account (Cloud or self-hosted, a recent version: the file was exported from n8n Cloud in November 2026). Everything runs on **your** n8n account and your own Google and OpenAI accounts.

1. In n8n: **Workflows → Import from file** and pick `workflow.json`.
2. Create a Google Sheet with a tab `Inbox log`. Put these headers in row 1:
   `Message ID, Received, From, Subject, Category, Priority, Summary, Company, Order or invoice no, Amount, Due date, Needs reply, Reply draft, Why, Source`
3. Connect your credentials in n8n (they are not part of the file):
   - `New Unread Email`, `Mark Email as Read`, `Save Reply as Gmail Draft`: Gmail OAuth2.
   - `Log to Google Sheets`: Google Sheets OAuth2, then pick your sheet.
   - `OpenAI Model`: an OpenAI API key (or any other chat model node).
4. Click **Execute workflow** on `Run Demo With Sample Emails` to test with the 6 made-up emails. Demo emails are logged, but no draft is created and nothing is marked read.
5. **Publish** the workflow to start watching the inbox.

## Adapt it

- **Your business:** change the shop description, the categories and the signature in the system message of `AI Email Triage`.
- **Labels instead of a sheet:** add a Gmail "Add label" step per category, or forward invoices to your accounting inbox.
- **Alerts:** send urgent emails to Slack or Teams.
- **Other model:** swap `OpenAI Model` for Anthropic, Gemini, Mistral or a local Ollama model.

## What this workflow does not do

- It never sends an email. Replies are saved as Gmail drafts.
- It does not delete, archive or move emails. It only marks an email read after it is logged.
- It reads the email text, not attachments. Reading PDF attachments is the [invoice-pdf-to-sheets](../invoice-pdf-to-sheets/) demo.
- It handles up to 10 new emails per check. For a busy inbox, the check interval and batch size can be raised.
- AI sorting is a first pass. The `Why` column shows the reason, so a wrong category is easy to spot and fix in the prompt.
