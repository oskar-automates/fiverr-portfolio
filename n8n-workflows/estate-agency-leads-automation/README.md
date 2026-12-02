# Estate Agency Leads Automation

Property enquiries arrive from two places: portal links (Zoopla, Rightmove and others) and a general agency inbox. Someone reads each one, works out what the person wants, checks which listing it is about, writes a reply and notes it in a spreadsheet. Busy listings and hot leads wait in the same pile as everything else.
This n8n workflow **takes both channels through one flow**: it understands the request with AI, identifies the source portal, measures demand per listing, matches listings to general enquiries, writes a personal reply **as a Gmail draft** and flags hot leads for the agent. Nothing is ever sent to a customer automatically.

All data in this demo is made up. Fill the sheet with your own sample listings, and e-mails use `example.com`.

## How it works

```
Listing form ─┐
              ├─ Normalise enquiry ─ Understand request (AI) ─ Specific listing?
General form ─┘                                                 │
                                    yes ┌───────────────────────┴──────────────────────┐ no
              2A. Listing enquiries     │                                              │   2B. General enquiries
              Detect source portal                                                      Route by intent (buy / rent / viewing / other)
              Log source to sheet                                                        Get listings
              Count enquiries for listing                                                Match and score (best 3)
              Analyse demand (Low / Medium / High)
              Get listing details
              Sort by priority
              Prepare reply brief
                          └───────────────┬──────────────────────────────────────────────┘
              3. Reply and log (shared)   │
              Lead brief ─ Draft reply (AI) ─ Save draft for agent ─ Log to CRM ─ Hot lead? ─ Alert agent
```

- **One AI step for both channels.** "Understand request" pulls intent, budget, district, bedrooms and urgency out of free text, in a fixed answer format.
- **Specific listing?** decides the path: with a listing link it goes to 2A, without one to 2B.
- **2A, listing enquiries.** The portal is read from the link, every enquiry is logged in `Enquiry_Log`, the enquiries for that listing are counted and the demand is rated: Low (1), Medium (2), High (3 or more). A high-demand listing or an urgent viewing request gets priority, and the reply suggests an open viewing.
- **2B, general enquiries.** The enquiry is routed by intent and scored against the listings (budget, district, bedrooms). The best 3 go into the reply, with sample viewing slots.
- **Rules in code, not in the AI:** demand level, priority, scoring and "hot lead" are decided by plain code. A lead is hot when the budget covers a matching listing and the urgency is not low, when demand for a listing is High, or for an urgent viewing request. The AI only writes the reply and reads the message.
- **A person stays in control:** the reply is a Gmail draft. The hot-lead alert is also only a draft.

## Setup

1. In n8n: **Workflows → Import from file** and pick `workflow.json`.
2. Connect your own credentials: an OpenAI model (both `AI model` nodes), Google Sheets and Gmail. They are never part of the file.
3. Create a Google Sheet with three tabs and these headers, then put its ID in the four Google Sheets nodes (it is `YOUR_SHEET_ID` in the file):
   - `Listings`: `id`, `title`, `type` (`sale` or `rent`), `district`, `price`, `bedrooms`, `size_m2`, `available_from`
   - `Enquiry_Log`: `received_at`, `source`, `listing_ref`, `name`, `email`, `message`, `listing_url`, `enquiry_type`
   - `Leads_CRM`: `created_at`, `name`, `email`, `intent`, `budget`, `district`, `bedrooms`, `urgency`, `hot_lead`, `top_offers`, `status`, `channel`, `source`, `listing_ref`, `priority`
4. In `Alert agent`, replace `agent@example.com` with the agent's address.
5. Open a form (**Execute workflow**, then the test URL of either form), send a test enquiry and check the sheet and the Gmail drafts.

The listing link must end with the listing `id` from the `Listings` tab (for example `https://www.zoopla.co.uk/for-sale/details/L1`).

## Status

The workflow is built and imported cleanly, but **no end-to-end test run is recorded here yet**. Add the before and after results and screenshots after the first run.
Tests to run: a Zoopla link for a listing that already has two enquiries (expected High demand, priority, hot lead), a rent listing with one enquiry (Low, Standard), and a general enquiry such as "Hi, I'm looking to buy a 2 bedroom flat in Riverside, budget around 450000, need to move within a month" (three matches, hot lead).

## Rules

- All data is made up. No client data, credentials, API keys or sheet IDs are stored in this repository.
- The workflow runs on the client's own n8n account and API keys. Nothing is hosted for the client.
