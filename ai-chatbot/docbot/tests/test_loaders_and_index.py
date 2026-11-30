from pathlib import Path

import pytest

from docbot.index import Index, build_index, chunk_sections
from docbot.loaders import DocumentError, Section, list_documents, load_file
from docbot.textproc import guess_language, stem, tokenize


# ---------------------------------------------------------------- reading files

def test_markdown_sections_keep_headings(docs):
    sections, pages = load_file(docs / "returns.md", "returns.md")
    assert [s.heading for s in sections] == ["Return window", "Refund timing"]
    assert sections[0].title == "Returns policy"
    assert "30 days" in sections[0].text
    assert pages == 1


def test_html_sections(docs):
    sections, _ = load_file(docs / "shipping.html", "shipping.html")
    assert sections[0].title == "Shipping guide"
    assert {s.heading for s in sections} == {"Delivery times", "Shipping costs"}
    assert any("4.90 EUR" in s.text for s in sections)


def test_pdf_headings_and_pages(docs):
    sections, pages = load_file(docs / "warranty.pdf", "warranty.pdf")
    assert pages == 2
    assert sections[0].title == "Warranty terms"
    by_heading = {s.heading: s for s in sections}
    assert by_heading["Warranty length"].page == 1
    assert "2 years" in by_heading["Warranty length"].text
    assert by_heading["How to make a claim"].page == 2


def test_docx_headings_and_tables(docs):
    sections, _ = load_file(docs / "payments.docx", "payments.docx")
    assert sections[0].title == "Payment options"
    text = " ".join(s.text for s in sections)
    assert "PayPal" in text
    assert "Bank transfer" in text and "No fee" in text


def test_damaged_and_unsupported_files(tmp_path):
    bad = tmp_path / "broken.pdf"
    bad.write_bytes(b"%PDF-1.4 this is not really a pdf")
    with pytest.raises(DocumentError):
        load_file(bad, "broken.pdf")
    other = tmp_path / "sheet.xlsx"
    other.write_bytes(b"PK")
    with pytest.raises(DocumentError, match="not supported"):
        load_file(other, "sheet.xlsx")


def test_list_documents_skips_temp_and_hidden_files(docs):
    (docs / "~$payments.docx").write_bytes(b"lock")
    (docs / ".DS_Store").write_bytes(b"x")
    names = [p.name for p in list_documents(docs)]
    assert names == ["payments.docx", "returns.md", "shipping.html", "warranty.pdf"]


# ---------------------------------------------------------------- text and chunks

def test_tokenize_and_stem():
    assert stem("refunds") == "refund" and stem("refunded") == "refund"
    assert "the" not in tokenize("What is the refund policy?")
    assert tokenize("Café") == ["cafe"]


def test_guess_language():
    assert guess_language("How many days of leave do I get?") == "en"
    assert guess_language("Ile dni urlopu mi przysługuje?") == "pl"
    assert guess_language("Wie viele Urlaubstage habe ich?") == "de"


def test_chunks_never_cross_headings_and_overlap():
    long_text = " ".join(f"Sentence number {i} has some words in it." for i in range(60))
    sections = [Section("a.md", "A", "First", long_text), Section("a.md", "A", "Second", "Short text.")]
    chunks = chunk_sections(sections, max_words=60, overlap_words=10)
    assert {c.heading for c in chunks} == {"First", "Second"}
    first = [c for c in chunks if c.heading == "First"]
    assert len(first) > 1
    assert all(len(c.text.split()) <= 70 for c in first)
    # consecutive passages share at least one sentence
    assert first[0].text.split(". ")[-1] in first[1].text


def test_source_label():
    c = chunk_sections([Section("w.pdf", "Warranty terms", "Warranty length", "Two years.", 1)])[0]
    assert c.source_label() == "Warranty terms, p. 1, Warranty length"


# ---------------------------------------------------------------- search

def test_search_finds_the_right_file(docs, tmp_path):
    index, report = build_index(docs, tmp_path / "idx")
    assert report.files == 4 and not report.problems
    cases = {
        "How long is the warranty on garden furniture?": "warranty.pdf",
        "When do I get my money back?": "returns.md",
        "How much does delivery cost?": "shipping.html",
        "Do you take PayPal?": "payments.docx",
    }
    for question, expected in cases.items():
        assert index.search(question, k=3)[0].chunk.file == expected, question


def test_search_with_no_matching_words_returns_nothing(docs, tmp_path):
    index, _ = build_index(docs, tmp_path / "idx")
    assert index.search("zebra quantum") == []


def test_save_and_load_roundtrip(docs, tmp_path):
    index, _ = build_index(docs, tmp_path / "idx")
    loaded, manifest = Index.load(tmp_path / "idx")
    assert len(loaded.chunks) == len(index.chunks)
    assert set(manifest) == {"payments.docx", "returns.md", "shipping.html", "warranty.pdf"}
    q = "express delivery"
    assert loaded.search(q)[0].chunk.id == index.search(q)[0].chunk.id


# ---------------------------------------------------------------- incremental updates

def test_update_only_reads_changed_files(docs, tmp_path):
    idx = tmp_path / "idx"
    build_index(docs, idx)
    (docs / "returns.md").write_text("# Returns policy\n\n## Return window\n\nYou can return items within 45 days.\n")
    (docs / "shipping.html").unlink()
    (docs / "faq.md").write_text("# FAQ\n\n## Opening hours\n\nThe shop is open 9:00-17:00.\n")
    index, report = build_index(docs, idx)
    assert report.changed == ["returns.md"]
    assert report.new == ["faq.md"]
    assert report.removed == ["shipping.html"]
    assert sorted(report.unchanged) == ["payments.docx", "warranty.pdf"]
    assert "45 days" in index.search("return window days")[0].chunk.text
    assert all(c.file != "shipping.html" for c in index.chunks)


def test_damaged_file_is_skipped_and_reported(docs, tmp_path):
    (docs / "broken.pdf").write_bytes(b"%PDF-1.4 nothing here")
    index, report = build_index(docs, tmp_path / "idx")
    assert [f for f, _ in report.problems] == ["broken.pdf"]
    assert report.files == 4 and index.chunks


def test_empty_or_missing_folder(tmp_path):
    with pytest.raises(FileNotFoundError, match="Folder not found"):
        build_index(tmp_path / "nope", tmp_path / "idx")
    (tmp_path / "empty").mkdir()
    with pytest.raises(FileNotFoundError, match="No documents"):
        build_index(tmp_path / "empty", tmp_path / "idx")


def test_old_index_version_asks_for_rebuild(docs, tmp_path):
    idx = tmp_path / "idx"
    build_index(docs, idx)
    p = idx / "chunks.json"
    p.write_text(p.read_text().replace('"version": 2', '"version": 1'))
    with pytest.raises(FileNotFoundError, match="--rebuild"):
        Index.load(idx)
    _, report = build_index(docs, idx, rebuild=True)
    assert len(report.new) == 4
