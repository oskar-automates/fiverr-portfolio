# n8n workflows

AI automations built in n8n that take over a repetitive job from start to finish: read the input, let AI do the part that needs judgement, check the result with fixed rules and put it where the team works (Google Sheets, Gmail).
Each demo is one exported workflow (`workflow.json`) that can be imported into any n8n account, with a README that shows the result before and after, how it works and how to set it up.

## Demos

| Demo | What it does | Before → After | Package |
|---|---|---|---|
| [ai-lead-qualifier](ai-lead-qualifier/) | Scores every new form lead 0-100 with AI (hot / warm / cold / spam), saves it to Google Sheets with the reason and a reply draft, and emails sales when a lead is hot. | 5 form leads → sheet `Leads`: 2 hot (88, 100), 1 warm, 1 cold, 1 spam, 2 alerts | Standard |
| [ai-inbox-triage](ai-inbox-triage/) | Sorts every new email by category and priority, pulls out order or invoice number, amount and due date, logs it to Google Sheets and saves a reply draft in Gmail. | 6 unread emails → sheet `Inbox log`: 2 urgent complaints, 1 sales lead, 1 invoice, 1 spam, 1 newsletter, 3 reply drafts | Standard |
| [invoice-pdf-to-sheets](invoice-pdf-to-sheets/) | Reads PDF invoices with AI into Google Sheets, then checks lines, totals, dates and duplicates with code and marks anything doubtful. | 8 PDF invoices from 5 suppliers → sheet `Invoices`: 5 OK, 3 to check (wrong total, duplicate, scan) | Standard |
| [estate-agency-leads-automation](estate-agency-leads-automation/) | Takes portal and general property enquiries through one flow: AI reads the request, the source portal and demand per listing are worked out, a personal reply is saved as a Gmail draft, the lead is logged to Google Sheets and hot leads are flagged for the agent. | Built; test run results to be added | Standard |

All results in the READMEs come from real test runs of these workflows on 30.11.2026 with `gpt-5-mini`.

## What every workflow has

(The estate agency automation starts from two forms instead of a `Run Demo` button.)

- **Two ways to start:** the real trigger (form or Gmail) and a `Run Demo` button with made-up data built in, so it can be tried in one click as soon as the AI model and the sheet are connected, without a real form, inbox or invoice.
- **AI with a fixed answer format** (structured output), so the next steps always get the same fields.
- **Rules in code where it matters:** totals, duplicates and "send or not" are decided by plain code, not by the AI.
- **A person stays in control:** nothing is sent to a customer automatically. Replies are drafts.
- **Errors are handled:** a broken PDF, a failed alert or a failed draft shows up in the n8n execution log without stopping the rest of the batch, and an email is marked read only after it is logged.
- **Sticky notes and grouped steps** on the canvas, so the workflow explains itself when it is opened.

## Import a workflow

1. In n8n: **Workflows → Import from file** and pick the `workflow.json` of a demo.
2. Connect your own credentials (OpenAI, Google Sheets, Gmail). They are never part of the file.
3. Create the Google Sheet with the headers listed in the demo's README.
4. Click **Execute workflow** on the `Run Demo` trigger, check the sheet, then **Publish**.

## Rules

- All data is made up. People, companies and shops do not exist; e-mails use `example.com` or `-demo` domains.
- The workflows run on the client's own n8n account and API keys. Nothing is hosted for the client.
- No credentials, API keys or sheet IDs are stored in this repository.
