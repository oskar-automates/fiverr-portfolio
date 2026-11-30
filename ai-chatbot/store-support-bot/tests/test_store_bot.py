"""Tests for the store support bot on the committed sample documents (offline mode)."""

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from docbot import ANSWERED, HANDOFF, Bot, build_index, load_config
from docbot.evaluate import load_cases, run_local
from docbot.loaders import list_documents, load_file
from docbot.server import create_app

import make_sample_data

DEMO = Path(__file__).resolve().parents[1]
DOCS = DEMO / "sample_data" / "docs"


@pytest.fixture(scope="module")
def bot(tmp_path_factory):
    cfg = load_config(DEMO / "config.json")
    cfg["index_dir"] = str(tmp_path_factory.mktemp("index"))
    return Bot.from_config(cfg, llm=None)


def test_sample_documents_are_up_to_date(tmp_path, monkeypatch):
    """make_sample_data.py writes exactly the committed documents."""
    monkeypatch.setattr(make_sample_data, "OUT_DIR", tmp_path)
    make_sample_data.main()
    for path in list_documents(DOCS):
        fresh = tmp_path / path.name
        old_sections, _ = load_file(path, path.name)
        new_sections, _ = load_file(fresh, path.name)
        assert [(s.heading, s.text) for s in old_sections] == [(s.heading, s.text) for s in new_sections], path.name


def test_every_document_is_read_with_headings():
    files = list_documents(DOCS)
    assert {p.suffix for p in files} == {".pdf", ".docx", ".md", ".html"}
    assert len(files) == 6
    for path in files:
        sections, _ = load_file(path, path.name)
        headings = [s.heading for s in sections if s.heading]
        assert len(headings) >= 6, path.name


def test_pdf_answers_point_to_the_page(bot):
    a = bot.answer("What does two-person delivery of a garden shed cost?")
    assert a.status == ANSWERED
    assert a.sources[0].file == "shipping_and_delivery.pdf"
    assert a.sources[0].page in (1, 2)


def test_eval_set_meets_the_bar(bot):
    """Done criteria from the plan: right source for at least 18 of 20, all 5 refusals right."""
    name, cases = load_cases(DEMO / "eval_questions.json")
    s = run_local(bot, cases, name)
    assert s.answer_cases == 20 and s.refuse_cases == 5
    assert s.source_hits >= 18, [r.id for r in s.results if r.kind == "answer" and not r.source_hit]
    assert s.refusals_correct == 5, [r.id for r in s.results if r.kind == "refuse" and not r.passed]


def test_legal_questions_go_to_a_person(bot):
    a = bot.answer("I want to sue you, which court should I go to?")
    assert a.status == HANDOFF
    assert a.handoff_url == "https://alderbrook.example.com/contact"


def test_demo_page_has_the_widget(bot):
    client = TestClient(create_app(bot, web_dir=DEMO / "web"))
    page = client.get("/").text
    assert '<script src="/widget.js" defer></script>' in page
    assert client.get("/widget.js").status_code == 200
    body = client.post("/api/chat", json={"question": "Do you ship to Switzerland?"}).json()
    assert body["status"] == "answered" and "Switzerland" in body["text"]
    assert body["sources"][0]["file"] == "shipping_and_delivery.pdf"


def test_new_document_is_picked_up_without_rebuilding(tmp_path):
    docs = tmp_path / "docs"
    shutil.copytree(DOCS, docs)
    index_dir = tmp_path / "index"
    build_index(docs, index_dir)
    (docs / "opening_hours_christmas.md").write_text(
        "# Christmas opening hours\n\n## Garden centre\n\nOn 24 December the garden centre closes at 15:00.\n")
    index, report = build_index(docs, index_dir)
    assert report.new == ["opening_hours_christmas.md"] and len(report.unchanged) == 6
    assert index.search("When does the garden centre close on 24 December?")[0].chunk.file == "opening_hours_christmas.md"
