"""Generate a small made-up online bookshop (static HTML) for the product-catalog-scraper demo.

The pages use the same structure as books.toscrape.com, the public practice site made for
learning web scraping, so the scraper can be tried and tested without internet:
- a home page with a list of 6 categories,
- category pages with 20 products per page and a "next" link (Mystery has 2 pages),
- one page per product with price, stock, rating, UPC, description and image.

Things a real catalogue has, built in on purpose:
- one book is listed in two categories (the scraper must not count it twice),
- 3 books are out of stock and 2 have no description.

All titles, descriptions and codes are invented.

Run:  python make_sample_data.py
"""

from __future__ import annotations

import html
import random
import re
import shutil
from pathlib import Path

SEED = 42
OUT_DIR = Path(__file__).resolve().parent / "sample_site"
PER_PAGE = 20
RATINGS = ["One", "Two", "Three", "Four", "Five"]
CATEGORIES = [("Travel", 12), ("Mystery", 28), ("Science", 9), ("Poetry", 10), ("Cookery", 8), ("History", 8)]

WORDS = {
    "Travel": (["Roads", "Islands", "Trains", "Coastlines", "Valleys", "Harbours", "Mountains", "Deserts"],
               ["Across", "Beyond", "Along", "Through", "Around"], ["the North", "Old Europe", "the Andes",
                                                                     "the Silk Road", "Lake Country", "the Fjords"]),
    "Mystery": (["Silent", "Hollow", "Crimson", "Last", "Hidden", "Broken", "Midnight", "Seventh", "Missing", "Quiet"],
                ["Key", "Lantern", "Witness", "Letter", "Harbour", "Garden", "Clock", "Bridge", "Ledger", "Orchard"],
                ["Affair", "Case", "Secret", "Riddle"]),
    "Science": (["Tiny", "Restless", "Invisible", "Patient", "Electric"],
                ["Atoms", "Forests", "Oceans", "Microbes", "Stars", "Rivers"], ["and How They Work", "Explained",
                                                                                "for Curious Minds"]),
    "Poetry": (["Small", "Late", "Blue", "Paper", "Winter", "Salt"],
               ["Hours", "Birds", "Lamps", "Tides", "Rooms"], ["", "and Other Poems"]),
    "Cookery": (["One-Pan", "Weeknight", "Slow", "Market", "Garden"],
                ["Suppers", "Breads", "Soups", "Bakes", "Salads"], ["for Everyone", "at Home", ""]),
    "History": (["The Long", "A Short", "The Forgotten", "The Great"],
                ["Winter", "Voyage", "Harvest", "Exhibition", "Canal"], ["of 1851", "of the Mill Towns", ""]),
}


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def make_title(rng: random.Random, category: str, used: set[str]) -> str:
    a, b, c = WORDS[category]
    while True:
        if category == "Mystery":
            title = f"The {rng.choice(a)} {rng.choice(b)} {rng.choice(c)}"
        elif category == "Travel":
            title = f"{rng.choice(a)} {rng.choice(b[:3])} {rng.choice(c)}" if rng.random() < .5 \
                else f"{rng.choice(b)} {rng.choice(c)} by {rng.choice(['Bike', 'Rail', 'Boat', 'Foot'])}"
        else:
            title = " ".join(p for p in (rng.choice(a), rng.choice(b), rng.choice(c)) if p)
        if title not in used:
            used.add(title)
            return title


def make_books(rng: random.Random) -> list[dict]:
    books, used, book_id = [], set(), 100
    for category, count in CATEGORIES:
        for _ in range(count):
            book_id += 1
            title = make_title(rng, category, used)
            books.append({
                "id": book_id, "title": title, "category": category, "slug": f"{slugify(title)}_{book_id}",
                "price": round(rng.uniform(9.5, 59.99), 2), "rating": rng.randint(1, 5),
                "stock": rng.randint(1, 22), "upc": "".join(rng.choice("0123456789abcdef") for _ in range(16)),
                "image": f"media/cache/{rng.randint(10, 99)}/{rng.randint(10, 99)}/"
                         f"{''.join(rng.choice('0123456789abcdef') for _ in range(32))}.jpg",
                "description": f"{title} is an invented book for a web scraping demo. "
                               f"{rng.choice(['A gentle', 'A gripping', 'A practical', 'A warm', 'A sharp'])} "
                               f"read about {category.lower()}, with {rng.randint(8, 30)} short chapters.",
            })
    for book in rng.sample(books, 3):
        book["stock"] = 0
    for book in rng.sample([b for b in books if b["stock"]], 2):
        book["description"] = ""
    return books


# ---------------------------------------------------------------- HTML

def page(title: str, depth: int, body: str, categories: list[tuple[str, str]]) -> str:
    up = "../" * depth
    links = "\n".join(f'                <li><a href="{up}{href}">{html.escape(name)}</a></li>' for name, href in categories)
    return f"""<!DOCTYPE html>
<html lang="en-us">
<head>
    <meta charset="utf-8">
    <title>{html.escape(title)} | Sample Book Shop</title>
</head>
<body>
<header class="header"><div class="page_inner"><a href="{up}index.html">Sample Book Shop</a></div></header>
<div class="container-fluid page"><div class="page_inner">
    <div class="row">
        <aside class="sidebar col-sm-4 col-md-3">
            <div class="side_categories">
                <ul class="nav nav-list">
                    <li><a href="{up}catalogue/category/books_1/index.html">Books</a>
                        <ul>
{links}
                        </ul>
                    </li>
                </ul>
            </div>
        </aside>
        <div class="col-sm-8 col-md-9">
{body}
        </div>
    </div>
</div></div>
</body>
</html>
"""


def product_pod(book: dict) -> str:
    title = html.escape(book["title"])
    short = title if len(title) <= 28 else title[:25] + "..."
    stock = '<i class="icon-ok"></i> In stock' if book["stock"] else '<i class="icon-remove"></i> Out of stock'
    css = "instock" if book["stock"] else "outofstock"
    return f"""            <li class="col-xs-6 col-sm-4 col-md-3 col-lg-3">
                <article class="product_pod">
                    <div class="image_container"><a href="../../../{book['slug']}/index.html"><img src="../../../../{book['image']}" alt="{title}" class="thumbnail"></a></div>
                    <p class="star-rating {RATINGS[book['rating'] - 1]}"><i class="icon-star"></i></p>
                    <h3><a href="../../../{book['slug']}/index.html" title="{title}">{short}</a></h3>
                    <div class="product_price">
                        <p class="price_color">£{book['price']:.2f}</p>
                        <p class="{css} availability">{stock}</p>
                    </div>
                </article>
            </li>"""


def category_pages(name: str, href: str, books: list[dict], categories) -> dict[str, str]:
    chunks = [books[i:i + PER_PAGE] for i in range(0, len(books), PER_PAGE)]
    pages = {}
    for n, chunk in enumerate(chunks, start=1):
        pager = f'<li class="current">Page {n} of {len(chunks)}</li>'
        if n > 1:
            pager = f'<li class="previous"><a href="{"index.html" if n == 2 else f"page-{n - 1}.html"}">previous</a></li>' + pager
        if n < len(chunks):
            pager += f'<li class="next"><a href="page-{n + 1}.html">next</a></li>'
        body = f"""            <div class="page-header action"><h1>{html.escape(name)}</h1></div>
            <form class="form-horizontal"><strong>{len(books)}</strong> results.</form>
            <section><ol class="row">
{chr(10).join(product_pod(b) for b in chunk)}
            </ol>
            <div><ul class="pager">{pager}</ul></div></section>"""
        file = href if n == 1 else href.replace("index.html", f"page-{n}.html")
        pages[file] = page(name, 4, body, categories)
    return pages


def product_page(book: dict, categories, cat_href: str) -> str:
    title = html.escape(book["title"])
    stock = f"In stock ({book['stock']} available)" if book["stock"] else "Out of stock"
    css = "instock" if book["stock"] else "outofstock"
    description = (f'<div id="product_description" class="sub-header"><h2>Product Description</h2></div>\n'
                   f'            <p>{html.escape(book["description"])}</p>') if book["description"] else ""
    body = f"""            <ul class="breadcrumb">
                <li><a href="../../index.html">Home</a></li>
                <li><a href="../category/books_1/index.html">Books</a></li>
                <li><a href="../{cat_href.removeprefix('catalogue/')}">{html.escape(book['category'])}</a></li>
                <li class="active">{title}</li>
            </ul>
            <article class="product_page">
            <div class="row">
                <div class="col-sm-6"><div id="product_gallery"><div class="thumbnail"><div class="item active"><img src="../../{book['image']}" alt="{title}"></div></div></div></div>
                <div class="col-sm-6 product_main">
                    <h1>{title}</h1>
                    <p class="price_color">£{book['price']:.2f}</p>
                    <p class="{css} availability"><i class="icon-ok"></i> {stock}</p>
                    <p class="star-rating {RATINGS[book['rating'] - 1]}"><i class="icon-star"></i></p>
                </div>
            </div>
            {description}
            <div class="sub-header"><h2>Product Information</h2></div>
            <table class="table table-striped">
                <tr><th>UPC</th><td>{book['upc']}</td></tr>
                <tr><th>Product Type</th><td>Books</td></tr>
                <tr><th>Price (excl. tax)</th><td>£{book['price']:.2f}</td></tr>
                <tr><th>Price (incl. tax)</th><td>£{book['price']:.2f}</td></tr>
                <tr><th>Tax</th><td>£0.00</td></tr>
                <tr><th>Availability</th><td>{stock}</td></tr>
                <tr><th>Number of reviews</th><td>0</td></tr>
            </table>
            </article>"""
    return page(book["title"], 2, body, categories)


def generate(out_dir: Path = OUT_DIR, seed: int = SEED) -> list[dict]:
    """Write the sample shop and return the books in it (used by the tests)."""
    rng = random.Random(seed)
    books = make_books(rng)
    categories = [(name, f"catalogue/category/books/{slugify(name)}_{i}/index.html")
                  for i, (name, _) in enumerate(CATEGORIES, start=2)]
    files = {"index.html": page("All products", 0, """            <div class="page-header action"><h1>All products</h1></div>
            <p>Welcome to the Sample Book Shop. Choose a category on the left.</p>""", categories)}
    hrefs = dict(categories)
    for name, href in categories:
        listed = [b for b in books if b["category"] == name]
        if name == "Travel":  # one Mystery title is also listed under Travel
            listed.append(next(b for b in books if b["category"] == "Mystery"))
        files.update(category_pages(name, href, listed, categories))
    for book in books:
        files[f"catalogue/{book['slug']}/index.html"] = product_page(book, categories, hrefs[book["category"]])

    if out_dir.exists():
        shutil.rmtree(out_dir)
    for rel, content in files.items():
        path = out_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return books


if __name__ == "__main__":
    books = generate()
    print(f"Created a sample shop with {len(books)} books in {OUT_DIR}")
