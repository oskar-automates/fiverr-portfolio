# ai-lead-qualifier

Leads come in through a website form, and someone reads each one, decides whether it is worth a call, copies it into a spreadsheet and writes a reply. Hot leads wait in the same pile as spam.
This n8n workflow **scores every new lead with AI in seconds**, saves it to Google Sheets with the reason, writes a personal reply draft and **emails sales at once when a lead is hot**.

All data in this demo is made up. The people and companies do not exist and e-mails use `example.com` or `-demo` domains.

## Before / After

**Before:** 5 form submissions (made up, built into the workflow as demo data):

| Name | Company | Budget | Timeline | Message (short) |
|---|---|---|---|---|
| Anna Keller | NorthPeak Outdoor (11-50) | $5,000 - $20,000 | This month | Shopify orders are copied into a Google Sheet by hand, wants it automated before Christmas |
| Tom Briggs | (not given) | Under $1,000 | Just researching | "hi, just looking what AI can do. maybe later" |
| Laura Mendes | Bright Dental Clinic (11-50) | $1,000 - $5,000 | In 1-3 months | Website booking requests to calendar + confirmation email, planning for Q1 |
| Mark Olsen | Fjord Logistics (200+) | Over $20,000 | This month | 400 PDF invoices a month into the ERP, decision this month, operations director |
| Free Crypto | Promo | Under $1,000 | This month | "Earn 500% returns now!!! Click our link to invest" |

**After:** sheet `Leads`, one row per lead (some columns left out). Real output of a test run on 30.11.2026 (gpt-5-mini, about 30 seconds for all 5). Scores move by a few points between runs; the tiers stay the same.

| Name | Score | Tier | Service needed | Alert to sales |
|---|---:|---|---|---|
| Anna Keller | 88 | hot | Shopify order automation & warehouse notification workflow | yes |
| Tom Briggs | 12 | cold | Introductory AI consultation | no |
| Laura Mendes | 65 | warm | Website booking form → calendar + confirmation emails | no |
| Mark Olsen | 100 | hot | Automated invoice extraction + ERP integration with human review | yes |
| Free Crypto | 0 | spam | N/A (no reply draft) | no |

The reply draft the AI wrote for Anna in an earlier run (it is saved in the sheet and in the alert, never sent automatically):

> Hi Anna — thanks, that's a clear use case and totally doable: automating Shopify orders into your Google Sheet and sending automated warehouse notifications before the Christmas rush. We'll need a quick look at typical order volume and a sample of your current sheet plus how you email the warehouse today. Can we book a 15-minute call this week to review those details and confirm who signs off on the work?

## Screenshots

The workflow in n8n: form or demo data → AI score → Google Sheets, and an email alert for hot leads.

![Workflow in n8n](screenshots/workflow.png)

Sheet `Leads` after the demo run: score, tier, reason and reply draft for each lead.

![Leads sheet](screenshots/leads-sheet.png)

## How it works

| Step | Node | What it does |
|---|---|---|
| 1 | `Lead Form` | n8n form: name, work email, company, company size, budget, timeline, message. You can also send your own form here through a webhook. |
| 1 (demo) | `Run Demo With Sample Leads` → `Sample Leads (made-up data)` | Click to run the 5 leads above without filling in the form. |
| 2 | `Normalize Lead` | Trims and lower-cases fields, adds a lead ID, time and source. |
| 3 | `AI Lead Scorer` | AI agent with a fixed answer format (score 0-100, tier, reason, service needed, next step, reply subject and draft). |
| 4 | `Save Lead to Google Sheets` | Adds one row per lead to the tab `Leads`. |
| 5 | `Is Hot Lead?` → `Alert Sales About Hot Lead` | Hot leads (70+) send an email to the sales inbox with the lead, the reason and the reply draft. |

### Scoring rules

The score is set by a rubric in the system message of `AI Lead Scorer`, so it can be changed without touching the rest:

- **Fit (0-40):** a clear business process to automate, a real company, a work email.
- **Budget (0-30):** Over $20,000 = 30, $5,000-$20,000 = 25, $1,000-$5,000 = 15, Under $1,000 = 5.
- **Urgency (0-20):** This month = 20, In 1-3 months = 10, Just researching = 2.
- **Authority (0-10):** the person says they decide or own the budget.
- **Tiers:** hot = 70+, warm = 40-69, cold = below 40, spam = scams and promotions (score 0, no reply draft).

The AI never promises prices or dates in the reply draft, and a person always decides what is sent.

## Setup

You need an n8n account (Cloud or self-hosted, a recent version: the file was exported from n8n Cloud in November 2026). Everything runs on **your** n8n account and your own Google and OpenAI accounts.

1. In n8n: **Workflows → Import from file** and pick `workflow.json`.
2. Create a Google Sheet with a tab `Leads`. Put these headers in row 1:
   `Lead ID, Received, Name, Email, Company, Budget, Timeline, Message, Score, Tier, Why, Service needed, Next step, Reply subject, Reply draft, Source`
3. Connect your credentials in n8n (they are not part of the file):
   - `OpenAI Model`: an OpenAI API key (or any other chat model node, see below).
   - `Save Lead to Google Sheets`: Google Sheets OAuth2, then pick your sheet.
   - `Alert Sales About Hot Lead`: Gmail OAuth2, and change `sales@example.com` to your sales inbox.
4. Click **Execute workflow** on `Run Demo With Sample Leads` to test with the 5 made-up leads.
5. Open `Lead Form`, copy the production form URL (or embed it on your site) and **Publish** the workflow.

To use your own form (Typeform, Webflow, WordPress), replace `Lead Form` with a Webhook node and keep the same field names.

## Adapt it

- **Your ideal customer:** edit the rubric and the two examples in the system message of `AI Lead Scorer`.
- **Other model:** swap `OpenAI Model` for Anthropic, Gemini, Mistral or a local Ollama model. The output format stays the same.
- **Other tools:** the alert can go to Slack or Teams instead of Gmail, and the lead to HubSpot, Pipedrive or Airtable instead of Google Sheets.

## What this workflow does not do

- It does not send anything to the lead. Reply drafts are for a person to review and send.
- It does not look the lead up on the internet (enrichment). That can be added as an extra step.
- If Google Sheets or Gmail fails, the run continues and the error is visible in the n8n execution log, so one broken step does not lose the other leads.
- AI scores are a first sort, not a final decision. Borderline leads (around 40 and 70) are worth a quick look.
