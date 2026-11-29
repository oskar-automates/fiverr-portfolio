"""Generate two messy, made-up customer lists for the csv-clean-merge demo.

All people, e-mails and phone numbers are fictional:
- e-mail domains are reserved example domains (example.com/.org/.net),
- US numbers use the 555-01XX range reserved for fiction,
- UK numbers use Ofcom's drama ranges (020 7946 0XXX, 0161 496 0XXX, 07700 900XXX ...).

Run:  python make_sample_data.py
"""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

SEED = 42
OUT_DIR = Path(__file__).resolve().parent / "sample_data"

FIRST_NAMES = [
    "James", "Mary", "John", "Patricia", "Robert", "Jennifer", "Michael", "Linda",
    "William", "Elizabeth", "David", "Barbara", "Richard", "Susan", "Joseph", "Jessica",
    "Thomas", "Sarah", "Charles", "Karen", "Daniel", "Emily", "Matthew", "Olivia",
    "Anthony", "Sophie", "Mark", "Charlotte", "Steven", "Amelia", "Paul", "Grace",
    "Andrew", "Chloe", "Joshua", "Hannah", "Oliver", "Lucy", "Harry", "Ella",
]
LAST_NAMES = [
    "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller", "Davis",
    "Wilson", "Anderson", "Taylor", "Thomas", "Moore", "Jackson", "Martin", "Lee",
    "Thompson", "White", "Harris", "Clark", "Lewis", "Walker", "Hall", "Young",
    "King", "Wright", "Evans", "Roberts", "Turner", "Cooper", "Hughes", "Edwards",
    "O'Brien", "Smith-Jones", "Ward", "Morgan", "Bennett", "Price", "Carter", "Murphy",
]
DOMAINS = ["example.com", "example.org", "example.net", "mail.example.com"]

US_AREAS = {"212": "New York", "415": "San Francisco", "312": "Chicago",
            "617": "Boston", "206": "Seattle", "512": "Austin"}
# (national number prefix without the leading 0, city or None for mobiles)
UK_AREAS = [("207946", "London"), ("161496", "Manchester"), ("113496", "Leeds"),
            ("117496", "Bristol"), ("121496", "Birmingham"), ("7700900", None)]
UK_CITIES = ["London", "Manchester", "Leeds", "Bristol", "Birmingham", "Glasgow"]


class Generator:
    def __init__(self, seed: int = SEED) -> None:
        self.rng = random.Random(seed)
        self.used_emails: set[str] = set()
        self.used_phones: set[str] = set()

    # ---------- clean "truth" for one person ----------
    def person(self) -> dict:
        rng = self.rng
        first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
        base = f"{first}.{last}".lower().replace("'", "")
        email, n = f"{base}@{rng.choice(DOMAINS)}", 1
        while email in self.used_emails:
            n += 1
            email = f"{base}{n}@{rng.choice(DOMAINS)}"
        self.used_emails.add(email)

        country = "US" if rng.random() < 0.7 else "UK"
        while True:
            if country == "US":
                area = rng.choice(list(US_AREAS))
                nsn = f"{area}5550{rng.randint(100, 199)}"
                city = US_AREAS[area]
            else:
                prefix, city = rng.choice(UK_AREAS)
                nsn = prefix + f"{rng.randint(0, 999):03d}" if len(prefix) == 7 else prefix + f"{rng.randint(0, 999):04d}"
                city = city or rng.choice(UK_CITIES)
            if nsn not in self.used_phones:
                self.used_phones.add(nsn)
                break

        signup = date(2024, 1, 1) + timedelta(days=rng.randint(0, 1034))
        return {"email": email, "first": first, "last": last, "country": country,
                "nsn": nsn, "signup": signup, "city": city}

    # ---------- ways to make a value messy ----------
    def case(self, s: str) -> str:
        return self.rng.choices([s, s.lower(), s.upper()], weights=[60, 25, 15])[0]

    def spaces(self, s: str) -> str:
        r = self.rng.random()
        if r < 0.15:
            return "  " + s
        if r < 0.30:
            return s + "   "
        return s

    def email(self, e: str) -> str:
        r = self.rng.random()
        if r < 0.2:
            e = e.upper()
        elif r < 0.45:
            local, dom = e.split("@")
            e = f"{local.title()}@{dom}"
        return self.spaces(e)

    def phone(self, p: dict) -> str:
        n = p["nsn"]
        if p["country"] == "US":
            fmt = self.rng.choice([
                f"({n[:3]}) {n[3:6]}-{n[6:]}", f"{n[:3]}.{n[3:6]}.{n[6:]}", n,
                f"+1 {n[:3]} {n[3:6]} {n[6:]}", f"{n[:3]}-{n[3:6]}-{n[6:]}", f"1-{n[:3]}-{n[3:6]}-{n[6:]}",
            ])
        else:
            if n.startswith("2"):
                local = f"{n[:2]} {n[2:6]} {n[6:]}"
            elif n.startswith("7"):
                local = f"{n[:4]} {n[4:]}"
            else:
                local = f"{n[:3]} {n[3:6]} {n[6:]}"
            fmt = self.rng.choice([f"+44 {local}", f"0{local}", f"0{n}", f"+44 (0){local}", f"0044 {local}"])
        return self.spaces(fmt)

    def date_us(self, d: date):
        return self.rng.choice([
            d.isoformat(), d.strftime("%m/%d/%Y"), f"{d.month}/{d.day}/{d.year}", d.strftime("%b ") + f"{d.day}, {d.year}",
        ])

    def date_uk(self, d: date):
        if self.rng.random() < 0.4:
            return datetime(d.year, d.month, d.day)  # a real Excel date cell
        return self.rng.choice([
            d.strftime("%d/%m/%Y"), f"{d.day}.{d.month}.{d.year}", d.isoformat(), f"{d.day} " + d.strftime("%b %Y"),
        ])

    def maybe_drop(self, value, p: float):
        return "" if self.rng.random() < p else value


def shop_row(g: Generator, p: dict, drop: float = 0.05) -> dict:
    return {
        "Email": g.email(p["email"]),
        "First Name": g.spaces(g.case(p["first"])),
        "Last Name": g.spaces(g.case(p["last"])),
        "Phone": g.maybe_drop(g.phone(p), drop),
        "Signup Date": g.maybe_drop(g.date_us(p["signup"]), drop / 2),
        "City": g.maybe_drop(g.case(p["city"]), drop),
        "Orders": g.rng.randint(1, 12),
    }


def newsletter_row(g: Generator, p: dict, drop: float = 0.05) -> dict:
    return {
        "E-mail": g.email(p["email"]),
        "name": g.spaces(g.case(p["first"])),
        "surname": g.spaces(g.case(p["last"])),
        "tel. ": g.maybe_drop(g.phone(p), drop),
        "Date joined": g.maybe_drop(g.date_uk(p["signup"]), drop / 2) or None,
        "town": g.maybe_drop(g.case(p["city"]), drop),
        "Subscribed": g.rng.choice(["Yes", "Yes", "Yes", "No"]),
    }


def insert_empty_rows(g: Generator, rows: list[dict], count: int, blank="") -> None:
    columns = list(rows[0])
    for _ in range(count):
        rows.insert(g.rng.randint(1, len(rows) - 1), {c: blank for c in columns})


def generate(out_dir: Path = OUT_DIR, seed: int = SEED) -> tuple[Path, Path]:
    g = Generator(seed)
    rng = g.rng

    # --- shop export (US store, month-first dates): 275 people + 15 repeats + 5 broken + 5 empty = 300
    shop_people = [g.person() for _ in range(275)]
    shop = [shop_row(g, p) for p in shop_people]
    shop += [shop_row(g, p, drop=0.3) for p in rng.sample(shop_people, 15)]
    broken = [g.person() for _ in range(5)]
    bad = [shop_row(g, p, drop=0) for p in broken]
    bad[0]["Email"] = bad[0]["Email"].strip().replace("@", " at ")
    bad[1]["Email"] = bad[1]["Email"].strip().split("@")[0] + "@"
    bad[2]["Email"] = ""
    bad[3]["Phone"] = "555-12"
    bad[4]["Signup Date"] = "13/45/2026"
    shop += bad
    rng.shuffle(shop)
    insert_empty_rows(g, shop, 5)

    # --- newsletter export (UK tool, day-first dates): 135 new + 45 from shop + 12 repeats + 3 broken + 5 empty = 200
    news_people = [g.person() for _ in range(135)]
    news = [newsletter_row(g, p) for p in news_people]
    news += [newsletter_row(g, p, drop=0.3) for p in rng.sample(shop_people, 45)]
    news += [newsletter_row(g, p, drop=0.3) for p in rng.sample(news_people, 12)]
    broken = [g.person() for _ in range(3)]
    bad = [newsletter_row(g, p, drop=0) for p in broken]
    bad[0]["E-mail"] = bad[0]["E-mail"].strip().split("@")[0] + "@example"  # no top-level domain
    bad[1]["E-mail"] = None
    bad[2]["tel. "] = "12345"
    news += bad
    rng.shuffle(news)
    insert_empty_rows(g, news, 5, blank=None)

    out_dir.mkdir(parents=True, exist_ok=True)
    shop_path = out_dir / "customers_shop.csv"
    news_path = out_dir / "customers_newsletter.xlsx"
    pd.DataFrame(shop).to_csv(shop_path, index=False, encoding="utf-8")
    pd.DataFrame(news).to_excel(news_path, index=False, sheet_name="Subscribers")
    return shop_path, news_path


if __name__ == "__main__":
    for path in generate():
        print(f"Created {path.relative_to(Path.cwd()) if path.is_relative_to(Path.cwd()) else path}")
