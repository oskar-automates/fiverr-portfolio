# product-catalog-scraper

Shop owners and resellers often need a supplier's or competitor's public catalogue as a spreadsheet: every product with price, stock, description and image, or ready to import into their own store.
This script **collects a public product catalogue into Excel and CSV, and builds a Shopify product import file** from it. It visits every category, follows the "next" pages, opens each product page, removes products listed twice and tells you how complete every column is.

It is polite by design: it reads `robots.txt` first, waits between requests, and stops if the site refuses access. It does not log in and does not get around blocks or CAPTCHAs.

The default site is [books.toscrape.com](https://books.toscrape.com/), a public sandbox made for practising web scraping (1,000 books in 50 categories). For a demo without internet, `sample_site/` holds a small made-up bookshop with the same page structure. All titles, descriptions and codes in it are invented.

## Before / After

**Before:** a shop website. A category page lists 20 products at a time, each with a short title, a price and "In stock":

```text
Mystery                                     28 results.
[image]  ★★★☆☆   The Seventh Lantern Riddle      £27.07   In stock
[image]  ★☆☆☆☆   The Hollow Witness Case         £18.28   Out of stock
...                                            Page 1 of 2   [next]
```

The stock count, UPC, full description and the large image are only on each product's own page.

**After:** `output/products.xlsx`, sheet `Products` (one row per product, the title links to the product page)

| Title | Category | Price | Currency | In stock | Stock count | Rating | UPC | Description |
|---|---|---:|---|---|---:|---:|---|---|
| Across the Fjords by Boat | Travel | 21.86 | GBP | Yes | 4 | 2 | 2d1026706d7e805d | Across the Fjords by Boat is an invented book… |
| The Seventh Lantern Riddle | Mystery | 27.07 | GBP | Yes | 11 | 3 | 35adf9c1e2a8a3c0 | The Seventh Lantern Riddle is an invented book… |
| The Hollow Witness Case | Mystery | 18.28 | GBP | No | 0 | 1 | 0def91799e2786d3 | The Hollow Witness Case is an invented book… |

Plus `output/shopify_products.csv`, which Shopify accepts as is (Products → Import). Every product comes in as a **draft**, so nothing goes live until you check it:

```text
Handle,Title,Body (HTML),Vendor,Type,Tags,Published,...,Variant SKU,...,Variant Inventory Qty,...,Variant Price,...,Image Src,Image Alt Text,Status
across-the-fjords-by-boat,Across the Fjords by Boat,"<p>Across the Fjords by Boat is an invented book…</p>",...,FALSE,...,2d1026706d7e805d,...,4,...,21.86,...,https://…/46a32c3bb81e3c29b62179273c8eb5bb.jpg,Across the Fjords by Boat,draft
```

**Totals for the sample shop** (`python main.py --offline`): 6 categories, 7 category pages, 76 listings → **75 products** (1 book was listed in two categories and is kept once), 3 out of stock, description filled for 73 of 75, 0 rows to check, 83 requests.
See [`output/scrape_report.md`](output/scrape_report.md).

**On books.toscrape.com** (`python main.py`, live run on 30 Nov 2026): 50 categories, 80 category pages, **1,000 products**, 1,082 requests, 0 retries, 0 pages failed. Every column is 100% filled except Description (998 of 1,000: two books on the site have no description). With product pages and a 1-second pause between requests this takes about 20 minutes; with `--no-details` (category pages only) about 2 minutes.

## Screenshots

Live run on books.toscrape.com: 50 categories, 1,000 product pages, 0 failed.

![Live run in the terminal](screenshots/terminal-live-run.png)

Sheet `Products` (1,000 rows, the product URL is clickable):

![products.xlsx, sheet Products](screenshots/products-xlsx-live.png)

`shopify_products.csv` opened in Excel: every product is a `draft`, with SKU, stock, price and image.

![shopify_products.csv](screenshots/shopify-csv.png)

Sheet `Data quality`: how complete every column is, plus the facts of the run (requests, retries, pages that failed, robots.txt).

![products.xlsx, sheet Data quality](screenshots/data-quality-xlsx-live.png)

Sheet `By category`: products, stock and price range for each of the 50 categories.

![products.xlsx, sheet By category](screenshots/by-category-xlsx-live.png)

## What you get

`output/products.xlsx` with 3 sheets:

| Sheet | What is in it |
|---|---|
| `Products` | Title, category, price, currency, in stock, stock count, rating (1–5), UPC, description, image URL, product URL (clickable) and `Check`. Rows with a problem are yellow. |
| `By category` | Per category: number of products, how many are in stock, average, lowest and highest price, and average rating. |
| `Data quality` | For each column: how many rows are filled and how many are empty, plus the run facts (site, time, requests, retries, pages that failed, duplicates removed). |

Also in `output/`:

- `products.csv`: the same products for Google Sheets or any other tool (UTF-8, `£` shows correctly in Excel).
- `shopify_products.csv`: the Shopify product import file. One row per product, the UPC as SKU, the stock count as inventory, the image URL, status `draft`.
- `scrape_report.md`: the run facts, completeness per column, rows to check, pages that failed and warnings.

### Rules and checks

- **robots.txt first:** if the site's `robots.txt` does not allow a page, the script does not fetch it and stops with a clear message. A `Crawl-delay` in `robots.txt` is used if it is longer than `delay_seconds`.
- **One request at a time** with a pause between requests (`delay_seconds`, at least 0.5 s). The script names itself in the User-Agent.
- **Too busy (429) or server error (5xx):** it waits (using `Retry-After` when the site sends it) and tries again, up to `max_retries` times.
- **Refused (401 / 403):** it stops at once. It does not change identity, rotate proxies or solve CAPTCHAs.
- **A missing product page (404)** does not stop the run. The product keeps what the category page showed, and the row is marked `could not be loaded`.
- **Pagination:** follows the "next" link until the last page of each category.
- **Duplicates:** a product listed in two categories is kept once (matched by its product URL).
- **Checks on every row:** missing title, price or availability, a price of 0 or less, and broken characters in the title. Empty fields are counted per column in `Data quality`, so you see the real completeness, not just a row count.
- **Characters:** pages are read as UTF-8 first, so `£` never turns into `Â£`.
- **Limit:** above `limits.max_rows` (1,000, the Standard package) it still saves everything, but it prints a warning.

## How to run it

You need **Python 3.10 or newer** ([python.org/downloads](https://www.python.org/downloads/)). On Windows, tick "Add Python to PATH" during installation.

### Windows (PowerShell)

```powershell
cd path\to\product-catalog-scraper
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py --offline     # the sample shop, no internet needed
python main.py               # live: books.toscrape.com, about 20 minutes
```

### Mac / Linux (Terminal)

```bash
cd path/to/product-catalog-scraper
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py --offline     # the sample shop, no internet needed
python main.py               # live: books.toscrape.com, about 20 minutes
```

Expected output with `--offline`:

```text
Found 6 categories on sample-shop.example.com
  Travel: 13 listed
  Mystery: 28 listed
  Science: 9 listed
  Poetry: 10 listed
  Cookery: 8 listed
  History: 8 listed
Opening 75 product pages...
  25/75 product pages
  50/75 product pages
  75/75 product pages
Done: 75 products, 1 duplicate listing(s) removed, 0 row(s) to check, 0 page(s) failed.
Saved ...\output\products.xlsx
Saved ...\output\products.csv
Saved ...\output\shopify_products.csv
Saved ...\output\scrape_report.md
```

Other options:

| Option | What it does |
|---|---|
| `--max-products 50` | Stop after 50 products (a quick test run). |
| `--no-details` | Read only the category pages: title, price, in stock and rating, about 10× faster. |
| `--config other.json` | Use another config file, for example one per website. |

`python make_sample_data.py` recreates the sample shop in `sample_site/`. Press `Ctrl+C` to stop a live run (nothing is saved then).

## Use it on another website

Everything that depends on the website is in `config.json`:

1. `start_url`: the shop's home page or a category page.
2. `categories`: leave `[]` for all categories, or list names, for example `["Poetry", "Travel"]`.
3. `selectors`: CSS selectors for each field. The values for books.toscrape.com are a working example:

```json
"selectors": {
  "category_links": ".side_categories ul li ul li a",
  "product": "article.product_pod",
  "product_link": "h3 a",
  "title": "h3 a[title]",
  "price": ".price_color",
  "availability": ".availability",
  "rating": ".star-rating",
  "next_page": "li.next a",
  "detail_title": ".product_main h1",
  "detail_price": ".product_main .price_color",
  "detail_availability": ".product_main .availability",
  "detail_description": "#product_description + p",
  "detail_image": "#product_gallery img",
  "detail_category": ".breadcrumb li:nth-last-child(2) a",
  "detail_table_rows": "table.table tr"
}
```

To find a selector, right-click the price on the website → Inspect, and copy the class name.
4. `delay_seconds`: the pause between requests. Keep it at 1 second or more on real shops.
5. `shopify`: the vendor name and the import status (`draft` or `active`).
6. Run `python main.py --max-products 20` first and check `Data quality` before a full run.

If something is wrong, you get a one-line message such as `Error: robots.txt of example.com does not allow /catalogue/. The script stops here.` or `Error: Category not found: gardening. Categories on the site: Travel, Mystery, ...`. If the output file is open in Excel, close it first.

## Tests

```bash
pytest
```

The tests run the scraper on the sample shop and compare every product (title, category, price, stock, rating, UPC, description, image and URL) with the values it was made from. A fake web server covers `robots.txt` that disallows a path, `Crawl-delay`, the pause between requests, a 403 that stops the run, a 429 with `Retry-After`, a missing product page, a server that keeps failing, the `£` sign without a charset header, category filters, `--max-products`, `--no-details` and a broken config. No test needs the internet.

## What this script does not do

- It does not log in, solve CAPTCHAs, rotate proxies or get around any block. If a site refuses access, it stops.
- It collects **public product data only**: no customer data, reviews with names, e-mails or other personal data.
- You need the right to use the content you collect. Check the website's terms before using descriptions and images in your own store, and do not copy a whole shop you do not own or have permission for.
- It does not handle pages built entirely by JavaScript (infinite scroll, data loaded after the page opens). Those need a browser-based scraper, which is a separate add-on.
- It does not upload anything to Shopify. You import the CSV yourself, and the products arrive as drafts.
- It is sized for **up to 1,000 products** per run (the Standard package). Above that it still runs, but it prints a warning.
