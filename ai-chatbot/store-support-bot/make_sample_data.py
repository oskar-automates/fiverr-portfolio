"""Write the made-up help documents of "Alderbrook Home & Garden", an online garden shop.

The shop does not exist. Web addresses use the reserved example.com domain, and there
are no phone numbers or real people in the documents. The six files use four formats
on purpose (PDF, Word, Markdown, HTML), because real clients send a mix.

Run:  python make_sample_data.py
"""

from __future__ import annotations

from pathlib import Path

from docbot.writers import write_document

COMPANY = "Alderbrook Home & Garden"
OUT_DIR = Path(__file__).resolve().parent / "sample_data" / "docs"
UPDATED = "1 October 2026"

SHIPPING = {
    "file": "shipping_and_delivery.pdf",
    "title": "Shipping and delivery",
    "updated": UPDATED,
    "sections": [
        ("Where we deliver", [
            "Alderbrook Home & Garden delivers to the Netherlands, Belgium, Luxembourg, Germany, France, Austria and Denmark. "
            "We do not deliver to Switzerland, Norway or the United Kingdom, and we do not ship to parcel lockers outside the Netherlands.",
            "Live plants, bulbs and seeds are shipped only to the Netherlands, Belgium, Luxembourg and Germany, because of plant health rules in the other countries. "
            "If your basket contains plants and your address is in another country, the checkout will tell you before you pay.",
            "We deliver to the Wadden Islands (Texel, Vlieland, Terschelling, Ameland, Schiermonnikoog) with one extra business day and no extra cost for normal parcels.",
        ]),
        ("Delivery times", [
            "Delivery times start when your order is dispatched, not when it is placed. Orders placed before 14:00 CET on a business day are dispatched the same day. "
            "Orders placed later, or at the weekend, are dispatched on the next business day.",
            {"table": [
                ["Country", "Standard delivery", "Express delivery"],
                ["Netherlands, Belgium", "2 to 4 business days", "Next business day"],
                ["Luxembourg, Germany", "3 to 5 business days", "Not available"],
                ["France, Austria, Denmark", "4 to 6 business days", "Not available"],
            ]},
            "Express delivery is only available in the Netherlands and Belgium, for orders placed before 14:00 CET from Monday to Thursday. "
            "An express order placed on Friday is delivered on Monday.",
            "During the spring peak (from mid-March to the end of May) standard delivery can take up to 2 extra business days. "
            "We show the expected delivery date at checkout, and it already includes the peak delay.",
        ]),
        ("Shipping costs", [
            "Standard delivery costs 4.95 EUR per order. Standard delivery is free for orders of 75 EUR or more after discounts. "
            "Express delivery costs 9.95 EUR and is never free.",
            "Bulky items such as garden sheds, greenhouses, lounge sets and anything over 30 kg are delivered by our two-person team. "
            "Two-person delivery costs a flat 39 EUR per order, no matter how many bulky items you order, and is not covered by the free delivery threshold.",
            "Collecting your order at the Alderbrook Garden Centre in Utrecht is always free (see Click and collect).",
        ]),
        ("Bulky items and two-person delivery", [
            "For two-person delivery we contact you by e-mail 2 business days before the delivery to agree a 4-hour time slot. "
            "The team carries the item to any room on the ground floor or to your garden if there is a path at least 90 cm wide. "
            "They do not carry items up stairs and do not assemble them.",
            "If nobody is at home during the agreed slot, the team leaves a note and we book a new slot. A second missed slot costs 39 EUR.",
            "Assembly of garden sheds and greenhouses can be booked separately from 149 EUR, in the Netherlands only. Ask customer service for a quote.",
        ]),
        ("Plants in the post", [
            "Plants travel in a ventilated box with a moisture pack and are shipped from Monday to Wednesday only, so they never wait in a depot over the weekend. "
            "An order with plants placed on Thursday is dispatched on the following Monday.",
            "Unpack your plants on the day they arrive, water them within 24 hours and keep them out of direct sun for 2 days. "
            "The Plant Promise in our FAQ explains what happens if a plant does not survive.",
        ]),
        ("Tracking your parcel", [
            "When your order leaves the warehouse you receive an e-mail with a tracking link from the carrier. This normally happens within 24 hours of dispatch. "
            "You can also see the status of every order under My account > Orders.",
            "If the tracking has not changed for 3 business days, contact customer service and we will ask the carrier to investigate.",
        ]),
        ("Missed deliveries", [
            "If you are not at home, the carrier tries once more on the next business day. After the second attempt the parcel goes to a nearby parcel point and is kept there for 7 days. "
            "Parcels that are not collected within 7 days come back to us, and we refund the order minus the shipping costs.",
        ]),
        ("Damaged or missing parcels", [
            "Check your parcel when it arrives. If the box is clearly damaged you may refuse it, and we send a replacement at no cost.",
            "If you find damage after opening the box, report it within 48 hours of delivery with photos of the item and the packaging through the form at alderbrook.example.com/help/damage. "
            "We then send a replacement or refund the item, whichever you prefer.",
            "If the tracking says delivered but you have no parcel, check with your neighbours first and then contact us within 5 days. We open an investigation with the carrier and reply within 3 business days.",
        ]),
        ("Click and collect", [
            "You can collect your order free of charge at the Alderbrook Garden Centre, Utrecht. Choose Click and collect at checkout. "
            "Orders are ready within 2 hours during opening hours and we send you an e-mail when yours is ready.",
            "We keep collect orders for 7 days. Bring the order number; you do not need to print the e-mail.",
        ]),
    ],
}

RETURNS = {
    "file": "returns_and_refunds.pdf",
    "title": "Returns and refunds",
    "updated": UPDATED,
    "sections": [
        ("Return window", [
            "You can return most items within 30 days of delivery, without giving a reason. "
            "The item must be unused, complete and in its original packaging. For orders delivered in several parcels, the 30 days start when the last parcel arrives.",
            "This right of return is in addition to your warranty. A faulty item is handled under the warranty terms, even after the 30 days.",
        ]),
        ("Items that cannot be returned", [
            "For hygiene, safety or because they are made for you, the following items cannot be returned unless they arrive damaged or faulty:",
            [
                "live plants, bulbs and cut flowers",
                "seeds and fertiliser once the packet has been opened",
                "made-to-measure items, such as fence panels cut to your size and custom cushion covers",
                "gift cards",
                "items from the Last Chance outlet, which are marked as final sale",
            ],
            "Live plants are covered by our Plant Promise instead (see the FAQ).",
        ]),
        ("How to return an item", [
            "Start your return in the returns portal at alderbrook.example.com/returns with your order number and the e-mail address you ordered with. "
            "Choose the items and the reason, and the portal gives you a prepaid label to print or a QR code to show at the parcel point.",
            "Pack the item in its original packaging, put the return slip in the box and drop it off within 14 days of registering the return. "
            "Keep the drop-off receipt until you receive your refund.",
        ]),
        ("Return shipping costs", [
            "Returns from the Netherlands and Belgium are free. For returns from Luxembourg, Germany, France, Austria and Denmark we deduct 6.95 EUR from the refund for the return label.",
            "Bulky items are collected from your home by our two-person team. A collection costs 39 EUR, which we deduct from the refund. "
            "If the item is faulty or we sent the wrong item, returns and collections are always free.",
        ]),
        ("Refunds", [
            "We refund you within 5 business days after the return reaches our warehouse and has been checked. You receive an e-mail when the refund has been sent.",
            "The refund goes back to the payment method you used. Card and PayPal refunds can take another 3 to 5 days to show on your statement, depending on your bank. "
            "Orders paid with a gift card are refunded as a new gift card. Klarna orders are refunded to Klarna, which updates or cancels your invoice.",
            "If you return the whole order within 30 days, we also refund the original standard shipping cost. Express and two-person delivery costs are not refunded unless the item was faulty.",
            "If a returned item shows signs of use or is not complete, we may refund part of the price, up to the amount the item has lost in value. We always e-mail photos and the reason.",
        ]),
        ("Exchanges", [
            "We do not do direct exchanges. To get a different size or colour, return the item for a refund and place a new order. "
            "This is the fastest way, because the new order is sent straight away and does not wait for the return.",
        ]),
        ("Wrong or faulty items", [
            "If we sent the wrong item or the item does not work, report it within 48 hours of delivery through the returns portal and choose Wrong item or Faulty item. "
            "We send a free return label and ship a replacement as soon as the parcel is on its way back. For faults found later, use the warranty claim form.",
        ]),
        ("Returns of business orders", [
            "Orders placed with a business account have a return window of 14 days instead of 30 days. Return shipping is charged at cost. "
            "Faulty items are always replaced or refunded free of charge.",
        ]),
    ],
}

WARRANTY = {
    "file": "warranty_and_repairs.docx",
    "title": "Warranty and repairs",
    "updated": UPDATED,
    "sections": [
        ("Warranty periods", [
            "All products sold by Alderbrook Home & Garden have a warranty of at least 2 years from the date of delivery. "
            "Some product groups have a longer warranty:",
            {"table": [
                ["Product group", "Warranty"],
                ["Garden furniture frames (wood, aluminium, steel)", "3 years"],
                ["Cushions, covers and parasols", "1 year for fading and seams, 2 years for other faults"],
                ["Alderbrook Pro power tools", "5 years when registered within 30 days of purchase, otherwise 2 years"],
                ["Batteries and chargers", "2 years"],
                ["Garden sheds and greenhouses (structure)", "10 years against rot and rust-through"],
                ["Everything else", "2 years"],
            ]},
            "The warranty belongs to the product, so it also covers a gift recipient or a new owner who has the order number.",
        ]),
        ("Registering Alderbrook Pro tools", [
            "To get 5 years of warranty on an Alderbrook Pro power tool, register it within 30 days of purchase at alderbrook.example.com/register. "
            "You need the serial number on the label under the battery slot and your order number. Registration is free and takes about two minutes.",
            "If you do not register the tool, the standard 2-year warranty applies.",
        ]),
        ("What the warranty covers", [
            "The warranty covers faults in materials and manufacturing that appear during normal use: for example a motor that stops working, a weld that breaks or a hinge that fails.",
        ]),
        ("What the warranty does not cover", [
            [
                "normal wear and tear, such as worn mower blades, faded colours after the first year and scratches",
                "damage from misuse, accidents, wrong assembly or repairs by someone else",
                "frost damage to terracotta and glazed pots left outside below 0 °C",
                "rust on untreated steel that has not been oiled as described in the product care guide",
                "grey colour of untreated wood, which is a natural process",
                "damage caused by storms, floods or falling trees",
            ],
        ]),
        ("How to make a warranty claim", [
            "Fill in the warranty form at alderbrook.example.com/warranty. Add your order number, a short description of the fault and at least one photo or a short video. "
            "For power tools, add the serial number.",
            "We reply to every claim within 5 business days. If we need to see the product, we send a free label or arrange a collection for bulky items.",
            "Do not send a product back before we have replied to your claim, because parcels without a claim number cannot be matched to your order.",
        ]),
        ("Repair, replacement or refund", [
            "We decide together with you whether the product is repaired, replaced or refunded. Our first choice is a repair, because it is the most sustainable. "
            "Repairs normally take 10 to 15 business days.",
            "If a repair is not possible or would take longer than 30 days, you get a replacement of the same or a similar product. If no replacement is available, we refund the price you paid.",
            "A repaired or replacement product does not start a new warranty period. The remaining warranty of the original product continues.",
        ]),
        ("Spare parts", [
            "Spare parts for Alderbrook Pro tools and Alderbrook furniture (for example blades, wheels, glides and cushions) are sold for at least 7 years after a product leaves our range. "
            "Search for the product name plus spare parts in the shop, or ask customer service.",
        ]),
    ],
}

PAYMENTS = {
    "file": "payments_and_orders.docx",
    "title": "Payments and orders",
    "updated": UPDATED,
    "sections": [
        ("Payment methods", [
            "You can pay with iDEAL, Bancontact, Visa, Mastercard, American Express, PayPal, Klarna and Alderbrook gift cards. "
            "The methods you see at checkout depend on your country.",
            "With Klarna you can pay within 30 days after delivery at no extra cost. Klarna decides whether this option is available to you.",
            "Business customers with a business account can also pay by bank transfer for orders over 500 EUR. We ship these orders when the payment has arrived.",
            "We do not accept cash on delivery, cheques or payment in instalments through Alderbrook.",
        ]),
        ("When you are charged", [
            "Card payments are reserved when you order and charged when the order is dispatched. iDEAL, Bancontact and PayPal payments are taken immediately. "
            "If part of your order cannot be delivered, we refund that part within 5 business days.",
        ]),
        ("Order confirmation and invoices", [
            "You receive an order confirmation e-mail within 15 minutes of ordering. If it does not arrive, check your spam folder and then your orders under My account.",
            "Every order comes with a VAT invoice, which you can download as a PDF under My account > Orders. For a company invoice, enter the company name and VAT number at checkout. "
            "We cannot change the name on an invoice after it has been issued.",
        ]),
        ("Changing or cancelling an order", [
            "You can change or cancel an order yourself within 1 hour of placing it, as long as the status is not yet Packed. Go to My account > Orders and choose Change or Cancel.",
            "After 1 hour, or once the order has been packed, we cannot stop it. You can then refuse the parcel or return it within 30 days as described in the returns policy.",
            "Orders for made-to-measure items cannot be cancelled once production has started, which is shown as In production in your account.",
        ]),
        ("Discount codes", [
            "You can use one discount code per order. Discount codes cannot be combined with each other or used on items that are already reduced, gift cards or delivery costs.",
            "Enter the code in the basket before you pay. A code cannot be added to an order that has already been placed.",
            "If you return items from an order that used a discount code, the refund is the price you actually paid for those items.",
        ]),
        ("Gift cards", [
            "Alderbrook gift cards are available from 10 EUR to 250 EUR, as an e-mail gift card or a printed card sent by post. "
            "Gift cards are valid for 2 years from the date of purchase and can be used in the online shop and at the garden centre in Utrecht.",
            "You can use up to 3 gift cards in one order and pay the rest with another payment method. Check your balance at alderbrook.example.com/giftcard.",
            "Gift cards cannot be exchanged for cash, and a lost gift card can only be replaced if you have the order number of the purchase.",
        ]),
        ("Prices and price changes", [
            "All prices include VAT. The price you pay is the price in your basket at the moment you order. "
            "We do not match prices of other shops, and we do not refund the difference if a product goes on sale after you bought it.",
        ]),
        ("Out of stock and back orders", [
            "Some items can be ordered when they are out of stock. The expected delivery week is shown on the product page. "
            "If the item is delayed by more than 2 weeks after that date, we e-mail you and you can cancel the item free of charge.",
        ]),
    ],
}

CARE = {
    "file": "product_care.md",
    "title": "Product care guide",
    "updated": UPDATED,
    "sections": [
        ("Teak and hardwood furniture", [
            "Teak and other hardwoods turn silver-grey outside within a few months. This is natural and does not affect the strength of the wood.",
            "To keep the warm colour, clean the furniture with Alderbrook teak cleaner and apply teak oil twice a year, in spring and at the end of summer. "
            "Let the oil soak in for 24 hours before you use the furniture again.",
            "Do not use a pressure washer on wood: it opens the grain and makes the surface rough.",
        ]),
        ("Aluminium and steel furniture", [
            "Wash aluminium furniture with mild soapy water and a soft cloth a few times a season. Do not use scouring pads or products with chlorine.",
            "Powder-coated steel can rust where the coating is scratched. Touch up scratches with the matching repair pen and oil untreated steel parts every 3 months.",
        ]),
        ("Cushions and parasols", [
            "Cushions can stay outside on dry days, but store them indoors or in a cushion box when it rains for longer and over the winter. "
            "Covers with a zip can be washed at 30 °C. Let them dry on the cushion so they keep their shape.",
            "Close the parasol when the wind is stronger than 4 Beaufort and always at night. Let the canopy dry completely before you put the cover on, to prevent mould.",
        ]),
        ("Pots and planters", [
            "Terracotta and glazed pots can crack when wet soil freezes. Before the first frost, empty them or move them to a frost-free place such as a shed or garage.",
            "Frost-proof pots are marked with a snowflake on the product page. Raise all pots on pot feet so water can drain away.",
        ]),
        ("Battery tools and lawn mowers", [
            "Store batteries and battery tools indoors at 10 to 25 °C. Do not leave them in a cold shed over the winter.",
            "For storage longer than 2 months, charge the battery to about 50% and check it every 3 months. Never store a battery fully empty.",
            "Clean the mower deck after every use with a brush. Sharpen or replace the blade at least once a season; replacement blades are sold as spare parts.",
        ]),
        ("Barbecues", [
            "Burn off a gas barbecue for 10 minutes on high after cooking and brush the grill while it is warm. Empty the fat tray regularly.",
            "Check the gas hose for cracks every spring. Replace the hose every 5 years, or sooner if it is damaged.",
        ]),
        ("Garden hoses and watering", [
            "Before the first frost, disconnect the hose, drain all water out and store it indoors. Water left in a hose or tap connector can freeze and split it.",
            "Turn off and drain outdoor taps from inside the house where possible.",
        ]),
        ("New plants", [
            "Water new plants within 24 hours of arrival and keep them out of full sun for 2 days. Plant them in the ground within 2 weeks.",
            "Water new shrubs and trees twice a week during their first summer, also when it has rained a little.",
        ]),
    ],
}

FAQ = {
    "file": "faq.html",
    "title": "Frequently asked questions",
    "updated": UPDATED,
    "sections": [
        ("When can I reach customer service?", [
            "Our customer service team answers e-mails and chat from Monday to Friday, 9:00 to 17:30 CET, and on Saturday from 10:00 to 14:00 CET. "
            "We reply to every e-mail within 1 business day. Use the contact form at alderbrook.example.com/contact.",
        ]),
        ("What is the Plant Promise?", [
            "Live plants cannot be returned, but they are covered by our Plant Promise: if a plant from Alderbrook dies within 60 days of delivery, we replace it free of charge or refund it. "
            "Send a photo of the plant and your order number through the contact form. You do not need to send the plant back.",
            "The Plant Promise does not cover cut flowers or plants that have been left unplanted for more than 2 weeks.",
        ]),
        ("How do Green Points work?", [
            "With a free Alderbrook account you collect Green Points: 1 point for every euro you spend online or at the garden centre. "
            "100 Green Points are worth a 5 EUR discount, which you can use on your next order.",
            "Points are added 30 days after delivery, when the return window has closed. Points expire if you have not ordered for 2 years.",
        ]),
        ("Do I need an account to order?", [
            "No. You can order as a guest. With an account you can track orders, download invoices, collect Green Points and start returns faster.",
        ]),
        ("Can I send an order as a gift?", [
            "Yes. Enter the recipient's address as the delivery address and tick This is a gift at checkout. We then leave the prices off the packing slip. "
            "We do not offer gift wrapping.",
        ]),
        ("Do you have a physical shop?", [
            "Yes, the Alderbrook Garden Centre in Utrecht. It is open from Monday to Saturday, 9:00 to 18:00, and on Sunday from 11:00 to 17:00. "
            "Most products in the online shop are also in the garden centre, and you can collect online orders there for free.",
        ]),
        ("Do you offer a discount for large orders?", [
            "Business customers and garden designers can apply for a business account with volume prices from an order value of 1,000 EUR per year. Apply through the contact form.",
        ]),
        ("How do I unsubscribe from the newsletter?", [
            "Click Unsubscribe at the bottom of any newsletter, or switch it off under My account > Preferences. It takes effect immediately.",
        ]),
        ("How do I delete my account?", [
            "Send a request through the contact form from the e-mail address of the account. We delete the account and your personal data within 30 days, "
            "except invoices, which we must keep for 7 years by law.",
        ]),
    ],
}

DOCUMENTS = [SHIPPING, RETURNS, WARRANTY, PAYMENTS, CARE, FAQ]


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for doc in DOCUMENTS:
        path = write_document(doc, OUT_DIR, COMPANY)
        print(f"Wrote {path.relative_to(OUT_DIR.parent.parent)}")


if __name__ == "__main__":
    main()
