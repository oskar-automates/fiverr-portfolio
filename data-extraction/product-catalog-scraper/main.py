"""product-catalog-scraper: collect a public product catalogue into Excel, CSV and a Shopify import file.

What it does:
  1. checks robots.txt first and stops if the site does not allow it,
  2. visits every category and follows the "next" pages, one request at a time with a pause
     between requests (delay_seconds),
  3. optionally opens each product page for stock count, UPC, description and image,
  4. removes products listed twice, checks every row and counts empty fields,
  5. writes output/products.xlsx, output/products.csv, output/shopify_products.csv and
     output/scrape_report.md.

The default site is books.toscrape.com, a public sandbox made for practising web scraping.

Run:  python main.py                    (live: the site in config.json)
      python main.py --offline          (the sample shop in sample_site/, no internet needed)
      python main.py --max-products 50  (stop after 50 products)
      python main.py --no-details       (category pages only: faster, fewer fields)
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse
from urllib.robotparser import RobotFileParser

HERE = Path(__file__).resolve().parent
SAMPLE_SITE = HERE / "sample_site"
SAMPLE_URL = "https://sample-shop.example.com/"  # offline mode: pages under this address are read from sample_site/
EXCEL_NAME = "products.xlsx"
CSV_NAME = "products.csv"
SHOPIFY_NAME = "shopify_products.csv"
REPORT_NAME = "scrape_report.md"

RATINGS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
SYMBOLS = {"£": "GBP", "$": "USD", "€": "EUR"}
COLUMNS = ["Title", "Category", "Price", "Currency", "In stock", "Stock count", "Rating", "UPC", "Description",
           "Image URL", "Product URL", "Check"]
SHOPIFY_COLUMNS = ["Handle", "Title", "Body (HTML)", "Vendor", "Type", "Tags", "Published", "Option1 Name",
                   "Option1 Value", "Variant SKU", "Variant Inventory Tracker", "Variant Inventory Qty",
                   "Variant Inventory Policy", "Variant Fulfillment Service", "Variant Price",
                   "Variant Requires Shipping", "Variant Taxable", "Image Src", "Image Alt Text", "Status"]
SELECTOR_KEYS = ["category_links", "product", "product_link", "title", "price", "availability", "rating",
                 "next_page", "detail_title", "detail_price", "detail_availability", "detail_description",
                 "detail_image", "detail_category", "detail_table_rows"]


class ScrapeError(Exception):
    """A problem that stops the run (blocked, robots.txt, broken config...). Shown without a traceback."""


@dataclass
class Product:
    url: str
    title: str | None = None
    category: str | None = None
    price: Decimal | None = None
    currency: str | None = None
    in_stock: bool | None = None
    stock_count: int | None = None
    rating: int | None = None
    upc: str | None = None
    description: str | None = None
    image_url: str | None = None
    checks: list[str] = field(default_factory=list)

    def row(self) -> list:
        stock = None if self.in_stock is None else ("Yes" if self.in_stock else "No")
        return [self.title, self.category, self.price, self.currency, stock, self.stock_count, self.rating,
                self.upc, self.description, self.image_url, self.url, "; ".join(self.checks)]


# ---------------------------------------------------------------- config

def load_config(path: str | Path) -> dict:
    path = Path(path).resolve()
    if not path.exists():
        raise ScrapeError(f"Config file not found: {path}")
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ScrapeError(f"{path.name} is not valid JSON (line {e.lineno}): {e.msg}") from None
    if not cfg.get("start_url"):
        raise ScrapeError(f"{path.name} needs 'start_url' (the page with the category list).")
    missing = [k for k in SELECTOR_KEYS if not (cfg.get("selectors") or {}).get(k)]
    if missing:
        raise ScrapeError(f"'selectors' in {path.name} is missing: {', '.join(missing)}.")
    delay = cfg.setdefault("delay_seconds", 1.0)
    if not isinstance(delay, (int, float)) or delay < 0.5:
        raise ScrapeError("'delay_seconds' must be 0.5 or more. A pause between requests keeps the load on "
                          "the site low.")
    cfg.setdefault("categories", [])
    cfg.setdefault("details", True)
    cfg.setdefault("max_products", 0)
    cfg.setdefault("timeout_seconds", 20)
    cfg.setdefault("max_retries", 3)
    cfg.setdefault("user_agent", "product-catalog-scraper/1.0")
    cfg.setdefault("currency", "USD")
    cfg.setdefault("shopify", {})
    cfg.setdefault("limits", {"max_rows": 1000})
    cfg["output_dir"] = (path.parent / cfg.get("output_dir", "output")).resolve()
    return cfg


# ---------------------------------------------------------------- fetching pages politely

class Fetcher:
    """Gets pages one at a time: checks robots.txt, waits between requests, retries short outages,
    and stops at once if the site blocks us. With `local_root`, pages under SAMPLE_URL are read from that
    folder instead (the offline sample shop): no internet, no waiting."""

    def __init__(self, cfg: dict, session=None, sleep=time.sleep, clock=time.monotonic,
                 local_root: Path | None = None) -> None:
        self.cfg = cfg
        self.local_root = local_root
        self.delay = 0.0 if local_root else float(cfg["delay_seconds"])
        self.sleep, self.clock = sleep, clock
        self.session = session
        self.robots: dict[str, RobotFileParser | None] = {}
        self.last_request: float | None = None
        self.stats = {"requests": 0, "retries": 0, "errors": [], "robots": "not checked (offline)"}

    def _session(self):
        if self.session is None:
            import requests

            self.session = requests.Session()
            self.session.headers["User-Agent"] = self.cfg["user_agent"]
        return self.session

    def _wait_turn(self) -> None:
        if self.last_request is not None:
            wait = self.delay - (self.clock() - self.last_request)
            if wait > 0:
                self.sleep(wait)
        self.last_request = self.clock()

    def _allowed(self, url: str) -> bool:
        parts = urlparse(url)
        site = f"{parts.scheme}://{parts.netloc}"
        if site not in self.robots:
            robots_url = site + "/robots.txt"
            self._wait_turn()
            self.stats["requests"] += 1
            try:
                resp = self._session().get(robots_url, timeout=self.cfg["timeout_seconds"])
            except Exception as e:
                raise ScrapeError(f"Cannot reach {site} ({type(e).__name__}). Check the address and your "
                                  f"internet connection.") from None
            if resp.status_code >= 500:
                raise ScrapeError(f"{robots_url} answered {resp.status_code}. The site may be down; try later.")
            if resp.status_code == 200:
                parser = RobotFileParser(robots_url)
                parser.parse(decode(resp).splitlines())
                self.robots[site] = parser
                crawl_delay = parser.crawl_delay(self.cfg["user_agent"])
                if crawl_delay and float(crawl_delay) > self.delay:
                    self.delay = float(crawl_delay)
                self.stats["robots"] = f"{robots_url} read, followed (pause {self.delay:g} s between requests)"
            else:
                self.robots[site] = None  # no robots.txt: nothing is disallowed
                self.stats["robots"] = f"{robots_url} not found ({resp.status_code}): no rules to follow"
        parser = self.robots[site]
        return parser is None or parser.can_fetch(self.cfg["user_agent"], url)

    def get(self, url: str) -> str | None:
        """The page as text, or None if it does not exist (404). Raises ScrapeError when blocked."""
        if self.local_root is not None and url.startswith(SAMPLE_URL):
            path = self.local_root / unquote(url[len(SAMPLE_URL):].split("#")[0].split("?")[0])
            self.stats["requests"] += 1
            if not path.exists():
                self.stats["errors"].append(f"not found: {url}")
                return None
            return path.read_text(encoding="utf-8")

        if not self._allowed(url):
            raise ScrapeError(f"robots.txt of {urlparse(url).netloc} does not allow {urlparse(url).path}. "
                              f"Stopping: this script only collects pages the site allows.")
        for attempt in range(self.cfg["max_retries"] + 1):
            self._wait_turn()
            self.stats["requests"] += 1
            try:
                resp = self._session().get(url, timeout=self.cfg["timeout_seconds"])
            except Exception as e:  # timeouts and dropped connections: try again
                problem = type(e).__name__
                retry_after = None
            else:
                if resp.status_code == 200:
                    return decode(resp)
                if resp.status_code in (401, 403):
                    raise ScrapeError(f"{urlparse(url).netloc} refused access ({resp.status_code}) to {url}. "
                                      f"This script does not get around logins or blocks. Stopping.")
                if resp.status_code in (404, 410):
                    self.stats["errors"].append(f"not found ({resp.status_code}): {url}")
                    return None
                if resp.status_code != 429 and resp.status_code < 500:
                    self.stats["errors"].append(f"HTTP {resp.status_code}: {url}")
                    return None
                problem = f"HTTP {resp.status_code}"
                retry_after = resp.headers.get("Retry-After")
            if attempt == self.cfg["max_retries"]:
                break
            self.stats["retries"] += 1
            wait = float(retry_after) if retry_after and str(retry_after).isdigit() else self.delay * 2 ** (attempt + 1)
            self.sleep(min(wait, 120))
        self.stats["errors"].append(f"gave up after {self.cfg['max_retries'] + 1} tries ({problem}): {url}")
        return None


def decode(resp) -> str:
    """Page text with the right characters. Many servers do not say which encoding they use; then the
    usual default (Latin-1) turns '£' into 'Â£'. We try UTF-8 first."""
    match = re.search(r"charset=([\w-]+)", resp.headers.get("Content-Type", ""), re.I)
    if match:
        return resp.content.decode(match.group(1), errors="replace")
    try:
        return resp.content.decode("utf-8")
    except UnicodeDecodeError:
        return resp.content.decode("cp1252", errors="replace")


# ---------------------------------------------------------------- reading values

def clean(text: str | None) -> str | None:
    if text is None:
        return None
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


def parse_price(text: str | None, default_currency: str) -> tuple[Decimal | None, str | None]:
    if not text:
        return None, None
    currency = next((code for symbol, code in SYMBOLS.items() if symbol in text), default_currency)
    match = re.search(r"\d[\d,]*(?:\.\d+)?", text)
    if not match:
        return None, currency
    try:
        return Decimal(match.group().replace(",", "")), currency
    except InvalidOperation:
        return None, currency


def parse_availability(text: str | None) -> tuple[bool | None, int | None]:
    """'In stock (22 available)' -> (True, 22), 'In stock' -> (True, None), 'Out of stock' -> (False, 0)."""
    text = clean(text)
    if not text:
        return None, None
    if re.search(r"out of stock|sold out|unavailable", text, re.I):
        return False, 0
    count = re.search(r"(\d+)\s+available", text)
    if re.search(r"in stock|available", text, re.I):
        return True, int(count.group(1)) if count else None
    return None, None


def parse_rating(element) -> int | None:
    if element is None:
        return None
    for css in element.get("class", []):
        if css.lower() in RATINGS:
            return RATINGS[css.lower()]
    return None


def soup_of(page_html: str):
    from bs4 import BeautifulSoup

    return BeautifulSoup(page_html, "html.parser")


# ---------------------------------------------------------------- crawling

def find_categories(home_html: str, base_url: str, cfg: dict) -> list[tuple[str, str]]:
    soup = soup_of(home_html)
    links = [(clean(a.get_text()), urljoin(base_url, a["href"])) for a in soup.select(cfg["selectors"]["category_links"])
             if a.get("href")]
    if not links:
        return [("", base_url)]  # no category menu: treat the start page itself as the product list
    wanted = [c.strip().lower() for c in cfg["categories"]]
    if not wanted:
        return links
    chosen = [(name, url) for name, url in links if name.lower() in wanted]
    unknown = set(wanted) - {name.lower() for name, _ in chosen}
    if unknown:
        names = ", ".join(name for name, _ in links)
        raise ScrapeError(f"Category not found: {', '.join(sorted(unknown))}. Categories on the site: {names}.")
    return chosen


def read_listing(page_html: str, page_url: str, category: str, cfg: dict) -> tuple[list[Product], str | None]:
    sel = cfg["selectors"]
    soup = soup_of(page_html)
    products = []
    for pod in soup.select(sel["product"]):
        link = pod.select_one(sel["product_link"])
        if link is None or not link.get("href"):
            continue
        title_el = pod.select_one(sel["title"])
        title = clean(title_el.get("title") or title_el.get_text()) if title_el else None
        price, currency = parse_price(clean(_text(pod.select_one(sel["price"]))), cfg["currency"])
        in_stock, count = parse_availability(_text(pod.select_one(sel["availability"])))
        products.append(Product(url=urljoin(page_url, link["href"]), title=title, category=category or None,
                                price=price, currency=currency, in_stock=in_stock, stock_count=count,
                                rating=parse_rating(pod.select_one(sel["rating"]))))
    nxt = soup.select_one(sel["next_page"])
    return products, urljoin(page_url, nxt["href"]) if nxt is not None and nxt.get("href") else None


def _text(element) -> str | None:
    return element.get_text(" ") if element is not None else None


def read_details(product: Product, page_html: str, cfg: dict) -> None:
    sel = cfg["selectors"]
    soup = soup_of(page_html)
    product.title = clean(_text(soup.select_one(sel["detail_title"]))) or product.title
    price, currency = parse_price(clean(_text(soup.select_one(sel["detail_price"]))), cfg["currency"])
    if price is not None:
        product.price, product.currency = price, currency
    in_stock, count = parse_availability(_text(soup.select_one(sel["detail_availability"])))
    if in_stock is not None:
        product.in_stock, product.stock_count = in_stock, count
    product.category = clean(_text(soup.select_one(sel["detail_category"]))) or product.category
    product.description = clean(_text(soup.select_one(sel["detail_description"])))
    image = soup.select_one(sel["detail_image"])
    if image is not None and image.get("src"):
        product.image_url = urljoin(product.url, image["src"])
    for row in soup.select(sel["detail_table_rows"]):
        th, td = row.find("th"), row.find("td")
        if th is not None and td is not None and clean(th.get_text()).upper() in ("UPC", "SKU"):
            product.upc = clean(td.get_text())
    main_rating = soup.select_one(".product_main .star-rating")
    product.rating = parse_rating(main_rating) or product.rating


def scrape(cfg: dict, fetcher: Fetcher, log=print) -> dict:
    start = cfg["start_url"]
    home = fetcher.get(start)
    if home is None:
        raise ScrapeError(f"Start page not found: {start}. Check 'start_url' in config.json.")
    categories = find_categories(home, start, cfg)
    log(f"Found {len(categories)} categories on {urlparse(start).netloc}")

    limit = int(cfg.get("max_products") or 0)
    products: dict[str, Product] = {}
    duplicates, listing_pages = 0, 0
    for name, url in categories:
        seen_pages, listed = set(), 0
        while url and url not in seen_pages and not (limit and len(products) >= limit):
            seen_pages.add(url)
            page_html = fetcher.get(url)
            if page_html is None:
                break
            listing_pages += 1
            found, url = read_listing(page_html, url, name, cfg)
            listed += len(found)
            for product in found:
                if product.url in products:
                    duplicates += 1
                    continue
                if limit and len(products) >= limit:
                    break
                products[product.url] = product
        log(f"  {name or 'products'}: {listed} listed")

    items = list(products.values())
    if cfg["details"]:
        minutes = f" (about {len(items) * fetcher.delay / 60:.0f} min, {fetcher.delay:g} s between requests)" \
            if fetcher.delay else ""
        log(f"Opening {len(items)} product pages{minutes}...")
        for n, product in enumerate(items, start=1):
            page_html = fetcher.get(product.url)
            if page_html is None:
                product.checks.append("product page could not be loaded; listing values kept")
            else:
                read_details(product, page_html, cfg)
            if n % 25 == 0 or n == len(items):
                log(f"  {n}/{len(items)} product pages")

    for product in items:
        if not product.title:
            product.checks.append("title not found")
        if product.price is None:
            product.checks.append("price not found")
        elif product.price <= 0:
            product.checks.append(f"price is {product.price}")
        if product.in_stock is None:
            product.checks.append("availability not found")
        if product.title and "Â" in product.title:
            product.checks.append("broken characters in the title")

    warnings = []
    max_rows = cfg["limits"].get("max_rows")
    if max_rows and len(items) > max_rows:
        warnings.append(f"{len(items)} products exceeds the package limit of {max_rows} rows.")
    return {"products": items, "duplicates": duplicates, "categories": categories, "listing_pages": listing_pages,
            "warnings": warnings, "fetch": fetcher.stats, "delay": fetcher.delay}


# ---------------------------------------------------------------- output

def completeness(products: list[Product]) -> list[list]:
    rows = []
    for i, name in enumerate(COLUMNS[:-1]):
        filled = sum(1 for p in products if p.row()[i] not in (None, ""))
        rows.append([name, filled, len(products) - filled, round(100 * filled / len(products), 1) if products else 0])
    return rows


def category_summary(products: list[Product]) -> list[list]:
    groups: dict[str, list[Product]] = {}
    for p in products:
        groups.setdefault(p.category or "(none)", []).append(p)
    rows = []
    for name, items in sorted(groups.items()):
        prices = [p.price for p in items if p.price is not None]
        ratings = [p.rating for p in items if p.rating is not None]
        rows.append([name, len(items), sum(1 for p in items if p.in_stock),
                     round(sum(prices) / len(prices), 2) if prices else None, min(prices, default=None),
                     max(prices, default=None), round(sum(ratings) / len(ratings), 1) if ratings else None])
    return rows


def shopify_rows(products: list[Product], cfg: dict) -> list[list]:
    rows, handles = [], set()
    for p in products:
        if not p.title or p.price is None:
            continue
        handle = re.sub(r"[^a-z0-9]+", "-", p.title.lower()).strip("-")
        base, n = handle, 1
        while handle in handles:
            n += 1
            handle = f"{base}-{n}"
        handles.add(handle)
        body = f"<p>{html.escape(p.description)}</p>" if p.description else ""
        rows.append([handle, p.title, body, cfg["shopify"].get("vendor", ""), p.category or "", p.category or "",
                     "FALSE", "Title", "Default Title", p.upc or "", "shopify", p.stock_count or 0, "deny", "manual",
                     f"{p.price:.2f}", "TRUE", "TRUE", p.image_url or "", p.title,
                     cfg["shopify"].get("status", "draft")])
    return rows


def write_csv(path: Path, headers: list[str], rows: list[list]) -> None:
    try:
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(headers)
            writer.writerows([["" if v is None else v for v in row] for row in rows])
    except PermissionError:
        raise ScrapeError(f"Cannot write {path.name}. Is it open in Excel? Close it and run again.") from None


def write_excel(path: Path, result: dict) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    header_font, header_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="2F5597")
    check_fill = PatternFill("solid", fgColor="FFF2CC")

    def sheet(ws, headers, rows, widths=None, formats=None, extra=()):
        ws.append(headers)
        for cell in ws[1]:
            cell.font, cell.fill = header_font, header_fill
        for row in rows:
            ws.append([float(v) if isinstance(v, Decimal) else v for v in row])
        for col, name in enumerate(headers, start=1):
            values = [str(r[col - 1]) for r in rows if r[col - 1] is not None]
            values += [str(e[col - 1]) for e in extra if len(e) >= col and col == 1]
            longest = max([len(name) + 2] + [len(v) for v in values])  # +2 leaves room for the filter button
            ws.column_dimensions[get_column_letter(col)].width = min((widths or {}).get(name, longest + 2), 50)
            for r in range(2, len(rows) + 2):
                if name in (formats or {}):
                    ws.cell(row=r, column=col).number_format = formats[name]
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions

    products = result["products"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Products"
    sheet(ws, COLUMNS, [p.row() for p in products], {"Description": 60, "Image URL": 30, "Product URL": 30})
    url_col, price_col = COLUMNS.index("Product URL") + 1, COLUMNS.index("Price") + 1
    for r, p in enumerate(products, start=2):
        ws.cell(row=r, column=url_col).hyperlink = p.url
        ws.cell(row=r, column=url_col).font = Font(color="0563C1", underline="single")
        ws.cell(row=r, column=price_col).number_format = "#,##0.00"
        if p.checks:
            ws.cell(row=r, column=len(COLUMNS)).fill = check_fill

    money = "#,##0.00"
    sheet(wb.create_sheet("By category"), ["Category", "Products", "In stock", "Average price", "Lowest price",
                                           "Highest price", "Average rating"], category_summary(products),
          formats={"Average price": money, "Lowest price": money, "Highest price": money, "Average rating": "0.0"})
    ws3 = wb.create_sheet("Data quality")
    facts = run_facts(result)
    sheet(ws3, ["Column", "Filled", "Empty", "% complete"], completeness(products), formats={"% complete": "0.0"},
          extra=facts)
    ws3.append([])
    for label, value in facts:
        ws3.append([label, value])
        ws3.cell(row=ws3.max_row, column=1).font = Font(bold=True)
    try:
        wb.save(path)
    except PermissionError:
        raise ScrapeError(f"Cannot write {path.name}. Is it open in Excel? Close it and run again.") from None


def run_facts(result: dict) -> list[tuple[str, object]]:
    fetch = result["fetch"]
    return [("Source", result["source"]), ("Scraped at (UTC)", result["scraped_at"]),
            ("Categories", len(result["categories"])), ("Category pages read", result["listing_pages"]),
            ("Requests", fetch["requests"]), ("Retries", fetch["retries"]),
            ("Pages that failed", len(fetch["errors"])), ("Duplicate listings removed", result["duplicates"]),
            ("Products", len(result["products"])), ("robots.txt", fetch["robots"]),
            ("Pause between requests (s)", result["delay"])]


def write_report(path: Path, result: dict) -> None:
    products = result["products"]
    lines = ["# Scrape report", "", "| | |", "|---|---|"]
    lines += [f"| {label} | {value} |" for label, value in run_facts(result)]
    lines += ["", "## Completeness", "", "| Column | Filled | Empty | % complete |", "|---|---:|---:|---:|"]
    lines += [f"| {c} | {f} | {e} | {pct} |" for c, f, e, pct in completeness(products)]
    flagged = [p for p in products if p.checks]
    lines += ["", "## Rows to check", ""]
    lines += [f"- {p.title or p.url}: {'; '.join(p.checks)}" for p in flagged] or ["None."]
    lines += ["", "## Pages that failed", ""] + ([f"- {e}" for e in result["fetch"]["errors"]] or ["None."])
    lines += ["", "## Warnings", ""] + ([f"- {w}" for w in result["warnings"]] or ["None."])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def save(result: dict, cfg: dict) -> Path:
    out_dir: Path = cfg["output_dir"]
    out_dir.mkdir(parents=True, exist_ok=True)
    products = result["products"]
    write_excel(out_dir / EXCEL_NAME, result)
    write_csv(out_dir / CSV_NAME, COLUMNS, [p.row() for p in products])
    write_csv(out_dir / SHOPIFY_NAME, SHOPIFY_COLUMNS, shopify_rows(products, cfg))
    write_report(out_dir / REPORT_NAME, result)
    return out_dir


def run(cfg: dict, fetcher: Fetcher | None = None, log=print, offline: bool = False) -> dict:
    fetcher = fetcher or Fetcher(cfg, local_root=SAMPLE_SITE if offline else None)
    result = scrape(cfg, fetcher, log)
    result["source"] = cfg["start_url"]
    result["scraped_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    result["output_dir"] = save(result, cfg)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collect a public product catalogue into Excel, CSV and Shopify CSV.")
    parser.add_argument("--config", default=str(HERE / "config.json"), help="path to config.json")
    parser.add_argument("--offline", action="store_true", help="use the sample shop in sample_site/ (no internet)")
    parser.add_argument("--max-products", type=int, help="stop after this many products")
    parser.add_argument("--no-details", action="store_true", help="skip product pages (faster, fewer fields)")
    args = parser.parse_args(argv)
    try:
        cfg = load_config(args.config)
        if args.offline:
            if not (SAMPLE_SITE / "index.html").exists():
                raise ScrapeError("sample_site/ not found. Run python make_sample_data.py first.")
            cfg["start_url"] = SAMPLE_URL + "index.html"
            cfg["shopify"]["vendor"] = "Sample Book Shop"
        if args.max_products is not None:
            cfg["max_products"] = args.max_products
        if args.no_details:
            cfg["details"] = False
        result = run(cfg, offline=args.offline)
    except ScrapeError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Stopped by you. Nothing was saved.", file=sys.stderr)
        return 1

    for warning in result["warnings"]:
        print(f"Warning: {warning}", file=sys.stderr)
    products = result["products"]
    print(f"Done: {len(products)} products, {result['duplicates']} duplicate listing(s) removed, "
          f"{sum(1 for p in products if p.checks)} row(s) to check, {len(result['fetch']['errors'])} page(s) failed.")
    for name in (EXCEL_NAME, CSV_NAME, SHOPIFY_NAME, REPORT_NAME):
        print(f"Saved {result['output_dir'] / name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
