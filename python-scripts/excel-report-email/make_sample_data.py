"""Generate a made-up raw sales export for the excel-report-email demo.

The file looks like a typical export from a shop or CRM: one row per order line,
dates with a time, discounts written as "10%", a few cancelled or refunded orders
and some region names typed in the wrong case.

All products, orders and amounts are fictional.

Run:  python make_sample_data.py
"""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

SEED = 42
OUT_DIR = Path(__file__).resolve().parent / "sample_data"
FILE_NAME = "sales_export.csv"

FIRST_WEEK = date(2026, 10, 5)  # a Monday; 8 full weeks up to Sunday 2026-11-29
ORDERS_PER_WEEK = [114, 118, 122, 124, 126, 130, 124, 142]  # 1000 rows in total

REGIONS = ["North", "South", "East", "West"]
# region weights per week: West drops in the last week, so the report has a red number to show
REGION_WEIGHTS = [28, 24, 26, 22]
REGION_WEIGHTS_LAST_WEEK = [31, 27, 29, 13]

# product -> (category, unit price in USD, max units per order)
PRODUCTS = {
    "Standing Desk": ("Furniture", 499.00, 2),
    "Ergonomic Chair": ("Furniture", 249.00, 3),
    "Monitor Arm": ("Furniture", 89.00, 4),
    "Desk Lamp": ("Furniture", 39.00, 6),
    "Mechanical Keyboard": ("Accessories", 119.00, 4),
    "Wireless Mouse": ("Accessories", 29.00, 8),
    "USB-C Hub": ("Accessories", 49.00, 6),
    "Laptop Stand": ("Accessories", 59.00, 5),
    "Noise-Cancelling Headset": ("Accessories", 179.00, 3),
    "Office Setup Service": ("Services", 150.00, 1),
    "Cloud Backup (1 year)": ("Services", 99.00, 5),
    "Extended Warranty": ("Services", 79.00, 3),
}
PRODUCT_WEIGHTS = [6, 8, 9, 10, 9, 14, 11, 9, 7, 4, 7, 6]

DISCOUNTS = ["", "5%", "10%", "15%", "20%"]
DISCOUNT_WEIGHTS = [62, 14, 14, 7, 3]
STATUSES = ["Completed", "Cancelled", "Refunded"]
STATUS_WEIGHTS = [96, 2.5, 1.5]


def messy_region(rng: random.Random, region: str) -> str:
    r = rng.random()
    if r < 0.02:
        return region.lower()
    if r < 0.03:
        return region.upper()
    if r < 0.05:
        return region + " "
    return region


def generate(out_dir: Path = OUT_DIR, seed: int = SEED) -> Path:
    rng = random.Random(seed)
    rows = []
    for week, count in enumerate(ORDERS_PER_WEEK):
        weights = REGION_WEIGHTS_LAST_WEEK if week == len(ORDERS_PER_WEEK) - 1 else REGION_WEIGHTS
        monday = datetime.combine(FIRST_WEEK + timedelta(weeks=week), datetime.min.time())
        for _ in range(count):
            when = monday + timedelta(days=rng.randint(0, 6), hours=rng.randint(7, 21), minutes=rng.randint(0, 59))
            product = rng.choices(list(PRODUCTS), weights=PRODUCT_WEIGHTS)[0]
            category, price, max_units = PRODUCTS[product]
            rows.append({
                "Order Date": when,
                "Region": messy_region(rng, rng.choices(REGIONS, weights=weights)[0]),
                "Product": product,
                "Category": category,
                "Units": rng.randint(1, max_units),
                "Unit Price": f"{price:.2f}",
                "Discount": rng.choices(DISCOUNTS, weights=DISCOUNT_WEIGHTS)[0],
                "Status": rng.choices(STATUSES, weights=STATUS_WEIGHTS)[0],
            })

    rows.sort(key=lambda r: r["Order Date"])
    for i, row in enumerate(rows, start=10001):
        row["Order ID"] = f"SO-{i}"
        row["Order Date"] = row["Order Date"].strftime("%Y-%m-%d %H:%M")
    columns = ["Order ID", "Order Date", "Region", "Product", "Category", "Units", "Unit Price", "Discount", "Status"]

    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / FILE_NAME
    pd.DataFrame(rows, columns=columns).to_csv(path, index=False, encoding="utf-8")
    return path


if __name__ == "__main__":
    path = generate()
    print(f"Created {path.relative_to(Path.cwd()) if path.is_relative_to(Path.cwd()) else path}")
