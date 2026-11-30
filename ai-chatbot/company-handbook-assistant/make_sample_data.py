"""Write the made-up staff handbook of "Halvorsen Freight", a logistics company.

The company, its tools and its web addresses do not exist (all addresses use the
reserved example.com domain). There are no names of real people and no personal data.

    python make_sample_data.py     writes sample_data/docs (version of 1 October 2026)
                                   and sample_data/january_update (two changed policies)

The January update is used to show how the knowledge base is updated: copy its files
into sample_data/docs and run `python main.py build`.
"""

from __future__ import annotations

import copy
from pathlib import Path

from docbot.writers import write_document

COMPANY = "Halvorsen Freight"
BASE = Path(__file__).resolve().parent / "sample_data"
OUT_DIR = BASE / "docs"
UPDATE_DIR = BASE / "january_update"
UPDATED = "1 October 2026"

HANDBOOK = {
    "file": "employee_handbook.pdf",
    "title": "Employee handbook",
    "updated": UPDATED,
    "sections": [
        ("About this handbook", [
            "This handbook applies to all employees of Halvorsen Freight in the Netherlands, Belgium and Germany: office staff, drivers and warehouse staff. "
            "Local employment contracts and collective agreements take priority where they give you more rights.",
            "Questions about a rule in this handbook go to your manager first. Questions about your own contract, salary or a personal situation go to HR through the Halvorsen People portal.",
        ]),
        ("Working hours", [
            "A full-time week in the office is 38 hours. Office staff choose their own start and end times, as long as they are available during the core hours from 10:00 to 15:00, Monday to Friday.",
            "Warehouse staff work in shifts of 8 hours including a paid break of 30 minutes. The shift schedule is published in the planning app at least 3 weeks ahead.",
            "Driving and rest times of drivers follow the EU tachograph rules, which always take priority over this handbook.",
        ]),
        ("Overtime", [
            "Overtime must be agreed with your manager before you work it. Office staff take overtime back as time off within 3 months. "
            "Warehouse staff and drivers are paid for overtime at 125% on weekdays and 150% on Sundays and public holidays.",
        ]),
        ("Working from home", [
            "Office staff can work from home up to 2 days a week, after agreement with their manager. Tuesdays and Thursdays are team days, when everyone works at the office.",
            "You receive a home office allowance of 2.50 EUR per day worked from home, paid with your salary. "
            "A one-off budget of 400 EUR is available for a desk chair and screen; order through the Halvorsen People portal.",
            "Working from another country than your contract country is allowed for at most 10 working days per year and must be approved by HR in advance, because of tax and insurance rules.",
        ]),
        ("Probation and notice periods", [
            "New employees have a probation period of 1 month for a contract of up to 2 years and 2 months for a permanent contract.",
            "After probation, the notice period for employees is 1 month. Halvorsen Freight observes the notice period required by law, which depends on how long you have worked for the company.",
        ]),
        ("Pay and payslips", [
            "Salaries are paid on the 25th of every month. If the 25th falls on a weekend, salary is paid on the Friday before.",
            "Payslips are available in the Halvorsen People portal from the 23rd. Holiday allowance of 8% of the gross annual salary is paid in May.",
            "Changes to your bank account or address must be entered in the portal before the 10th to be included in that month's payroll.",
        ]),
        ("Code of conduct", [
            "Treat colleagues, customers and drivers of other companies with respect. Harassment, discrimination and bullying are not accepted in any form.",
            "You may not accept gifts or invitations worth more than 50 EUR from customers or suppliers. Report any gift above that amount to your manager.",
            "Do not post photos taken inside the warehouse, the yard or customer premises on social media.",
        ]),
        ("Reporting concerns", [
            "If you experience or see harassment, discrimination or fraud, you can talk to your manager, to HR or to one of the two confidential advisers. "
            "You can also report anonymously through the speak-up line at speakup.example.com. Reports are handled confidentially and nobody is punished for reporting in good faith.",
        ]),
    ],
}

LEAVE = {
    "file": "leave_policy.docx",
    "title": "Leave policy",
    "updated": UPDATED,
    "sections": [
        ("Annual leave", [
            "Full-time employees have 26 days of paid annual leave per calendar year. Part-time employees get leave in proportion to their hours.",
            "Employees aged 50 or older get 1 extra day, and employees aged 60 or older get 2 extra days.",
            "Request leave in the Halvorsen People portal. For leave of more than 3 days in a row, request it at least 2 weeks ahead. Your manager approves or declines within 5 working days.",
            "Warehouse staff can take at most 2 weeks in a row between 1 November and 31 December, our busiest period.",
        ]),
        ("Carrying leave over", [
            "You can carry over up to 5 days of unused annual leave to the next year. Carried-over days must be taken before 31 March, after which they expire.",
            "Leave that could not be taken because of long-term illness does not expire under this rule; HR agrees a plan with you.",
        ]),
        ("Calling in sick", [
            "If you are ill, call your manager before 9:00 on the first day, or before the start of your shift. A message in Teams is not enough: please call.",
            "Also register the sick day in the Halvorsen People portal on the same day. Tell us when you expect to be back, not what illness you have; you never have to share a diagnosis.",
            "From the 4th day of illness you need a sick note from a doctor. When you are ill for longer than 2 weeks, the company doctor contacts you.",
        ]),
        ("Medical appointments", [
            "Plan appointments with a doctor, dentist or physiotherapist outside working hours when you can. If that is not possible, up to 2 hours per appointment are paid. "
            "Register the time in the portal as Medical appointment.",
        ]),
        ("Special leave", [
            "You get paid special leave for these events:",
            {"table": [
                ["Event", "Paid leave"],
                ["Your own wedding or registered partnership", "2 days"],
                ["Moving house (at most once a year)", "1 day"],
                ["Death of a partner, child or parent", "5 days"],
                ["Death of a brother, sister or grandparent", "2 days"],
                ["Birth of your child (partner)", "5 days, plus partner leave by law"],
            ]},
            "Register special leave in the portal under Special leave and choose the event.",
        ]),
        ("Parental leave", [
            "Parents can take parental leave until their child is 8 years old. Halvorsen Freight follows the national rules of your contract country for the length and pay of parental leave.",
            "Request parental leave at least 2 months before it starts, through HR. HR explains the options for your situation.",
        ]),
        ("Public holidays", [
            "Public holidays follow the country of your contract. If you have to work on a public holiday, you get a day off in return within 3 months, or 150% pay for warehouse staff and drivers.",
        ]),
    ],
}

TRAVEL = {
    "file": "travel_and_expenses.pdf",
    "title": "Travel and expenses policy",
    "updated": UPDATED,
    "sections": [
        ("Before you travel", [
            "Business trips need approval from your manager before you book. Book trains, flights and hotels through the travel desk in the Spendline app, so that the company pays directly.",
            "For trips shorter than 500 km one way, take the train. Flights are only allowed for longer trips, always in economy class.",
        ]),
        ("Hotels", [
            "The hotel limit is 140 EUR per night including breakfast. In Amsterdam, Brussels, Paris, Munich and Hamburg the limit is 180 EUR per night.",
            "If no hotel is available under the limit, the travel desk can approve a higher price. Write the reason in the booking.",
        ]),
        ("Daily allowance", [
            "For a business trip of more than 8 hours you receive a daily allowance of 45 EUR for meals and small costs. "
            "For a trip with an overnight stay the allowance is 60 EUR per day. You do not need receipts for the daily allowance.",
            "If a meal is paid by the company or a customer, the daily allowance is reduced by 15 EUR for that meal.",
        ]),
        ("Using your own car", [
            "If your manager agrees that you use your own car, you receive 0.23 EUR per kilometre. Parking costs and tolls are reimbursed with a receipt. Fines are never reimbursed.",
            "Driving to your normal place of work is commuting, not a business trip, and is paid through the commuting allowance.",
        ]),
        ("Commuting allowance", [
            "Employees who live more than 10 km from their place of work receive a commuting allowance of 0.21 EUR per kilometre one way, for the days they travel to work. "
            "Employees who travel by public transport can choose a free public transport card instead.",
        ]),
        ("Claiming expenses", [
            "Submit your expenses in the Spendline app within 30 days after the cost was made, with a photo of every receipt. Claims submitted later than 60 days are not paid.",
            "Approved expenses are paid with the next salary if they are approved before the 15th of the month.",
            "Expenses above 1,000 EUR in one claim also need approval from the finance department.",
        ]),
        ("Company credit card", [
            "Employees who travel more than 6 times a year can request a company credit card through their manager. The card is for business costs only. "
            "Private costs paid with the card by mistake must be reported within 5 working days and are deducted from salary.",
            "A lost or stolen card must be blocked straight away in the Spendline app and reported to finance.",
        ]),
        ("Gifts and entertainment", [
            "Business lunches or dinners with customers can be claimed up to 75 EUR per person, including drinks. Write the names of the companies, not of the people, in the claim.",
        ]),
    ],
}

IT_SECURITY = {
    "file": "it_security.md",
    "title": "IT and security rules",
    "updated": UPDATED,
    "sections": [
        ("Passwords and sign-in", [
            "Use a password of at least 14 characters for your Halvorsen account. A sentence of four or more words is easier to remember than a complex short password.",
            "Multi-factor authentication with the Authenticator app is required for e-mail, the Halvorsen People portal and Spendline. Never approve a sign-in request you did not start.",
            "Never share your password, also not with IT staff. IT will never ask for it.",
        ]),
        ("Laptops and phones", [
            "Lock your screen (Windows key + L) whenever you leave your laptop. Laptops lock automatically after 5 minutes.",
            "Do not install software yourself. Request software through the IT service desk at servicedesk.example.com; most requests are handled within 2 working days.",
            "USB sticks are blocked on company laptops. Use OneDrive or Teams to share files.",
        ]),
        ("Lost or stolen devices", [
            "Report a lost or stolen laptop or phone to the IT service desk within 1 hour, also outside office hours. The service desk can wipe the device remotely.",
            "Outside office hours, use the emergency number on the back of your employee badge. Also report theft to the police and add the police report number to the ticket.",
        ]),
        ("Phishing and suspicious e-mails", [
            "Report suspicious e-mails with the Report phishing button in Outlook. Do not click links or open attachments in an e-mail you do not trust.",
            "If you clicked a link or entered your password by mistake, call the IT service desk right away. Reporting fast is what matters; nobody gets into trouble for a mistake reported quickly.",
        ]),
        ("Working outside the office", [
            "Use the company VPN on any network that is not the office network, including at home. Do not use public computers for company work.",
            "Customer data, such as delivery addresses and shipment details, may only be stored in the transport system and the company OneDrive, never on a private device or private e-mail.",
        ]),
        ("AI tools", [
            "You may use the company's approved AI assistant for drafting texts and summaries. Do not paste customer data, personal data or contract prices into public AI tools.",
        ]),
    ],
}

SAFETY = {
    "file": "warehouse_safety.html",
    "title": "Warehouse and yard safety",
    "updated": UPDATED,
    "sections": [
        ("Personal protective equipment", [
            "In the warehouse and on the yard everyone wears safety shoes of class S3 and a high-visibility vest, also visitors and office staff who walk through.",
            "Safety shoes are provided by the company: one pair per year, or sooner if they are damaged. Order them through your team leader.",
            "Wear cut-resistant gloves when you open boxes with a knife and hearing protection in the sorting hall.",
        ]),
        ("Forklifts and reach trucks", [
            "Only employees with a valid Halvorsen forklift certificate may drive a forklift or reach truck. The certificate is valid for 5 years; the refresher course is planned by your team leader.",
            "Check the forklift at the start of every shift with the checklist on the truck. Report defects straight away and do not drive a truck with a defect.",
        ]),
        ("Traffic on the yard", [
            "The speed limit on the yard is 10 km/h for all vehicles. Pedestrians use the green walkways and never walk behind a reversing truck.",
            "Drivers of other companies stay in their cab or in the drivers' room, unless a Halvorsen employee guides them.",
        ]),
        ("Accidents and near misses", [
            "Report every accident, injury or near miss within 24 hours with the incident form in the planning app, also when nobody was hurt. Near misses help us prevent accidents.",
            "In case of a serious injury, call the emergency number 112 first and then the shift leader.",
        ]),
        ("First aid and emergencies", [
            "Every shift has at least two trained first aiders, shown on the board at the entrance of the canteen. First aid kits and the defibrillator (AED) hang next to the main exit of each hall.",
            "When the fire alarm sounds, stop the machines, leave through the nearest emergency exit and go to the assembly point at the car park entrance. Do not use the lifts.",
        ]),
        ("Lifting and dangerous goods", [
            "Lift alone up to 23 kg. Use a lifting aid or ask a colleague for anything heavier.",
            "Dangerous goods (ADR) may only be handled by employees with ADR training. Leaking or damaged ADR packages: keep away, close off the area and call the shift leader.",
        ]),
    ],
}

ONBOARDING = {
    "file": "onboarding_faq.md",
    "title": "New starter FAQ",
    "updated": UPDATED,
    "sections": [
        ("What happens on my first day?", [
            "Office staff start at 9:00 at the reception of the head office in Rotterdam, warehouse staff at the start of their first shift at the gate of their warehouse. "
            "You receive your badge, laptop or phone and a safety introduction of 1 hour.",
        ]),
        ("When do I get my laptop and accounts?", [
            "Your laptop and accounts are ready on your first day. Sign in with the temporary password from the welcome e-mail and set up multi-factor authentication straight away.",
        ]),
        ("Who is my buddy?", [
            "Every new starter has a buddy from their team for the first 3 months: a colleague who answers practical questions. Your manager introduces you on day one.",
        ]),
        ("Is there a training budget?", [
            "Every employee has a personal training budget of 1,000 EUR per year for courses that are useful for their work. Unused budget does not carry over to the next year. "
            "Request training in the Halvorsen People portal; your manager approves.",
        ]),
        ("What benefits are there?", [
            "Halvorsen Freight offers a pension scheme from the first day of work, a bike plan (buy a bike or e-bike through your gross salary, up to 2,000 EUR once every 3 years), "
            "a 10% discount at the gym chain FitWay and free fruit and coffee at every location.",
        ]),
        ("Where can I park?", [
            "Employees park for free at all locations. At the head office in Rotterdam, use the P2 car park; the P1 car park is for visitors.",
        ]),
        ("Who do I ask about my contract?", [
            "For questions about your contract, salary or personal situation, contact HR through the Halvorsen People portal. Your manager can help with questions about your work and planning.",
        ]),
    ],
}

DOCUMENTS = [HANDBOOK, LEAVE, TRAVEL, IT_SECURITY, SAFETY, ONBOARDING]


def january_update() -> list[dict]:
    """1 January 2027: higher daily allowance and a new company car policy."""
    travel = copy.deepcopy(TRAVEL)
    travel["updated"] = "1 January 2027"
    for i, (heading, blocks) in enumerate(travel["sections"]):
        if heading == "Daily allowance":
            travel["sections"][i] = (heading, [
                "For a business trip of more than 8 hours you receive a daily allowance of 50 EUR for meals and small costs. "
                "For a trip with an overnight stay the allowance is 65 EUR per day. You do not need receipts for the daily allowance.",
                "If a meal is paid by the company or a customer, the daily allowance is reduced by 15 EUR for that meal.",
            ])
    car = {
        "file": "company_car_policy.md",
        "title": "Company car policy",
        "updated": "1 January 2027",
        "sections": [
            ("Who gets a company car", [
                "Sales managers, account managers and regional operations managers can choose a company car. Other employees can apply if they drive more than 25,000 business kilometres a year.",
            ]),
            ("Choosing a car", [
                "Company cars are fully electric. The lease budget is 650 EUR per month including insurance, maintenance and charging. A car above the budget can be chosen if you pay the difference from your net salary.",
            ]),
            ("Charging", [
                "The company installs a charging point at your home and pays for charging at home, at the office and at public charging points with the charge card.",
            ]),
            ("Private use", [
                "Private use is allowed in the country of your contract and on holiday in the EU. The tax for private use is deducted from your salary every month.",
            ]),
            ("Damage and fines", [
                "Report damage within 24 hours to the lease company through its app. The own risk is 300 EUR per damage caused by you. Traffic fines are always paid by the driver.",
            ]),
        ],
    }
    return [travel, car]


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    UPDATE_DIR.mkdir(parents=True, exist_ok=True)
    for doc in DOCUMENTS:
        path = write_document(doc, OUT_DIR, COMPANY)
        print(f"Wrote {path.relative_to(BASE.parent)}")
    for doc in january_update():
        path = write_document(doc, UPDATE_DIR, COMPANY)
        print(f"Wrote {path.relative_to(BASE.parent)}")


if __name__ == "__main__":
    main()
