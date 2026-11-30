import csv
import json
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import load_workbook

import main
from main import Fetcher, ScrapeError, parse_availability, parse_price
from make_sample_data import generate

HERE = Path(__file__).resolve().parents[1]
SITE = "https://shop.test/"


def make_cfg(tmp_path: Path, **changes) -> dict:
    raw = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    raw.update(output_dir=str(tmp_path / "output"), **changes)
    path = tmp_path / "config.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    return main.load_config(path)


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    root = tmp_path_factory.mktemp("site")
    books = generate(root)
    return root, books


def offline(cfg: dict, root: Path) -> Fetcher:
    cfg["start_url"] = main.SAMPLE_URL + "index.html"
    return Fetcher(cfg, local_root=root)


class Response:
    def __init__(self, status: int, content: bytes = b"", headers: dict | None = None) -> None:
        self.status_code, self.content, self.headers = status, content, headers or {}


class FakeSession:
    """Serves the sample shop under https://shop.test/ like a real web server would."""

    def __init__(self, root: Path, robots: str | None = None, special: dict | None = None) -> None:
        self.root, self.robots, self.special = root, robots, special or {}
        self.calls: list[str] = []

    def get(self, url, timeout=None):
        self.calls.append(url)
        if url in self.special:
            answer = self.special[url]
            return answer.pop(0) if isinstance(answer, list) else answer
        if url == SITE + "robots.txt":
            return Response(200, self.robots.encode()) if self.robots is not None else Response(404)
        path = self.root / url[len(SITE):]
        if not path.is_file():
            return Response(404)
        return Response(200, path.read_bytes(), {"Content-Type": "text/html"})  # no charset, like many servers


class Clock:
    def __init__(self) -> None:
        self.now, self.sleeps = 0.0, []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(round(seconds, 3))
        self.now += seconds

    def __call__(self) -> float:
        return self.now


def live(cfg: dict, session: FakeSession, clock: Clock | None = None) -> Fetcher:
    cfg["start_url"] = SITE + "index.html"
    clock = clock or Clock()
    return Fetcher(cfg, session=session, sleep=clock.sleep, clock=clock)


def quiet(*_):
    pass


# ---------------------------------------------------------------- full run on the sample shop

@pytest.fixture(scope="module")
def sample_run(site, tmp_path_factory):
    root, books = site
    tmp_path = tmp_path_factory.mktemp("run")
    cfg = make_cfg(tmp_path)
    result = main.run(cfg, fetcher=offline(cfg, root), log=quiet)
    return result, books, tmp_path / "output"


def test_sample_every_product_matches_the_shop(sample_run):
    result, books, _ = sample_run
    by_title = {p.title: p for p in result["products"]}
    assert len(result["products"]) == len(books) == 75
    for book in books:
        p = by_title[book["title"]]
        assert p.category == book["category"]
        assert p.price == Decimal(f"{book['price']:.2f}") and p.currency == "GBP"
        assert p.in_stock == (book["stock"] > 0) and p.stock_count == book["stock"]
        assert p.rating == book["rating"]
        assert p.upc == book["upc"]
        assert p.description == (book["description"] or None)
        assert p.image_url == main.SAMPLE_URL + book["image"]
        assert p.url == f"{main.SAMPLE_URL}catalogue/{book['slug']}/index.html"
        assert p.checks == []


def test_sample_duplicate_listing_removed_and_pages_followed(sample_run):
    result, _, _ = sample_run
    assert result["duplicates"] == 1
    assert result["listing_pages"] == 7  # 6 categories, Mystery has a second page
    assert sum(1 for p in result["products"] if p.category == "Mystery") == 28


def test_sample_outputs(sample_run):
    result, _, out_dir = sample_run
    wb = load_workbook(out_dir / main.EXCEL_NAME)
    assert wb.sheetnames == ["Products", "By category", "Data quality"]
    ws = wb["Products"]
    assert [c.value for c in ws[1]] == main.COLUMNS and ws.max_row == 76
    assert ws.cell(row=2, column=main.COLUMNS.index("Product URL") + 1).hyperlink is not None
    quality = {r[0].value: r[2].value for r in wb["Data quality"].iter_rows(min_row=2, max_row=12)}
    assert quality["Description"] == 2 and quality["UPC"] == 0

    with (out_dir / main.SHOPIFY_NAME).open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert list(rows[0]) == main.SHOPIFY_COLUMNS and len(rows) == 75
    assert len({r["Handle"] for r in rows}) == 75
    assert all(r["Status"] == "draft" and r["Published"] == "FALSE" for r in rows)
    assert all(Decimal(r["Variant Price"]) > 0 for r in rows)
    with (out_dir / main.CSV_NAME).open(encoding="utf-8-sig") as f:
        assert len(list(csv.DictReader(f))) == 75
    assert "Duplicate listings removed | 1" in (out_dir / main.REPORT_NAME).read_text(encoding="utf-8")


def test_without_product_pages(site, tmp_path):
    root, _ = site
    cfg = make_cfg(tmp_path, details=False)
    result = main.scrape(cfg, offline(cfg, root), log=quiet)
    p = result["products"][0]
    assert result["fetch"]["requests"] == 8  # home page + 7 category pages, no product pages
    assert p.title and p.price and p.in_stock is not None and p.upc is None and p.stock_count is None


def test_max_products_and_category_filter(site, tmp_path):
    root, _ = site
    cfg = make_cfg(tmp_path, max_products=10, details=False)
    assert len(main.scrape(cfg, offline(cfg, root), log=quiet)["products"]) == 10
    cfg = make_cfg(tmp_path, categories=["poetry"], details=False)
    products = main.scrape(cfg, offline(cfg, root), log=quiet)["products"]
    assert len(products) == 10 and {p.category for p in products} == {"Poetry"}
    cfg = make_cfg(tmp_path, categories=["Gardening"])
    with pytest.raises(ScrapeError, match="Category not found: gardening. Categories on the site: Travel"):
        main.scrape(cfg, offline(cfg, root), log=quiet)


# ---------------------------------------------------------------- polite fetching (fake web server)

def test_live_run_waits_between_requests_and_decodes_pound_sign(site, tmp_path):
    root, _ = site
    cfg = make_cfg(tmp_path, categories=["Poetry"])
    clock = Clock()
    session = FakeSession(root)
    result = main.scrape(cfg, live(cfg, session, clock), log=quiet)
    assert len(result["products"]) == 10
    assert session.calls[0] == SITE + "robots.txt"
    assert len(clock.sleeps) == len(session.calls) - 1 and all(s == 1.0 for s in clock.sleeps)
    assert all("Â" not in p.title for p in result["products"])
    assert all(p.currency == "GBP" for p in result["products"])
    assert "not found (404)" in result["fetch"]["robots"]


def test_robots_txt_is_respected(site, tmp_path):
    root, _ = site
    cfg = make_cfg(tmp_path)
    session = FakeSession(root, robots="User-agent: *\nDisallow: /catalogue/\n")
    with pytest.raises(ScrapeError, match="robots.txt of shop.test does not allow /catalogue/"):
        main.scrape(cfg, live(cfg, session), log=quiet)
    assert not any("/catalogue/" in url for url in session.calls)


def test_crawl_delay_from_robots_is_used(site, tmp_path):
    root, _ = site
    cfg = make_cfg(tmp_path, categories=["Poetry"], details=False)
    clock = Clock()
    session = FakeSession(root, robots="User-agent: *\nCrawl-delay: 5\n")
    main.scrape(cfg, live(cfg, session, clock), log=quiet)
    assert clock.sleeps and all(s == 5.0 for s in clock.sleeps)


def test_blocked_site_stops_at_once(site, tmp_path):
    root, _ = site
    cfg = make_cfg(tmp_path)
    session = FakeSession(root, special={SITE + "index.html": Response(403)})
    with pytest.raises(ScrapeError, match="refused access \\(403\\).*does not get around"):
        main.scrape(cfg, live(cfg, session), log=quiet)


def test_too_many_requests_waits_and_retries(site, tmp_path):
    root, _ = site
    cfg = make_cfg(tmp_path, categories=["Poetry"], details=False)
    home = (root / "index.html").read_bytes()
    session = FakeSession(root, special={SITE + "index.html": [Response(429, headers={"Retry-After": "7"}),
                                                               Response(200, home)]})
    clock = Clock()
    result = main.scrape(cfg, live(cfg, session, clock), log=quiet)
    assert 7.0 in clock.sleeps and result["fetch"]["retries"] == 1 and len(result["products"]) == 10


def test_missing_product_page_does_not_stop_the_run(site, tmp_path):
    root, books = site
    cfg = make_cfg(tmp_path, categories=["Poetry"])
    poetry = next(b for b in books if b["category"] == "Poetry")
    gone = f"{SITE}catalogue/{poetry['slug']}/index.html"
    session = FakeSession(root, special={gone: Response(404)})
    result = main.scrape(cfg, live(cfg, session), log=quiet)
    broken = next(p for p in result["products"] if p.url == gone)
    assert "could not be loaded" in broken.checks[0] and broken.price is not None
    assert result["fetch"]["errors"] == [f"not found (404): {gone}"]


def test_gives_up_after_retries(site, tmp_path):
    root, _ = site
    cfg = make_cfg(tmp_path, max_retries=2)
    session = FakeSession(root, special={SITE + "index.html": [Response(503)] * 3})
    with pytest.raises(ScrapeError, match="Start page not found"):
        main.scrape(cfg, live(cfg, session), log=quiet)


# ---------------------------------------------------------------- values and config

@pytest.mark.parametrize("text, expected", [
    ("In stock (22 available)", (True, 22)), ("In stock", (True, None)), ("Out of stock", (False, 0)),
    ("  Sold out ", (False, 0)), ("", (None, None)),
])
def test_parse_availability(text, expected):
    assert parse_availability(text) == expected


def test_parse_price():
    assert parse_price("£51.77", "USD") == (Decimal("51.77"), "GBP")
    assert parse_price("$1,299.00", "GBP") == (Decimal("1299.00"), "USD")
    assert parse_price("12.50", "EUR") == (Decimal("12.50"), "EUR")
    assert parse_price("free", "GBP") == (None, "GBP")


def test_config_errors(tmp_path):
    with pytest.raises(ScrapeError, match="'delay_seconds' must be 0.5 or more"):
        make_cfg(tmp_path, delay_seconds=0)
    with pytest.raises(ScrapeError, match="'selectors'.*missing: next_page"):
        raw = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
        del raw["selectors"]["next_page"]
        make_cfg(tmp_path, selectors=raw["selectors"])


def test_main_prints_one_line_error(tmp_path, capsys):
    assert main.main(["--config", str(tmp_path / "missing.json")]) == 1
    err = capsys.readouterr().err
    assert err.startswith("Error: Config file not found") and "Traceback" not in err
