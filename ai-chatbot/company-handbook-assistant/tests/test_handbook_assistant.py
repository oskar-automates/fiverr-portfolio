"""Tests for the handbook assistant: updates, languages and Telegram (no network, no API key)."""

import json
import shutil
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from docbot import ANSWERED, HANDOFF, NO_ANSWER, Bot, load_config
from docbot.cli import main as cli_main
from docbot.evaluate import load_cases, run_local
from docbot.llm import Completion
from docbot.loaders import list_documents, load_file
from docbot.server import create_app
from docbot.telegram import TelegramChannel

import make_sample_data

DEMO = Path(__file__).resolve().parents[1]
DOCS = DEMO / "sample_data" / "docs"
UPDATE = DEMO / "sample_data" / "january_update"


class StandInModel:
    """Plays Claude's part: canned replies, and it records what it was asked."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def complete(self, system, user, max_tokens=4000):
        self.calls.append((system, user))
        return Completion(self.replies.pop(0), "end_turn", 900, 80, "claude-opus-5-5")


@pytest.fixture
def workdir(tmp_path):
    """A copy of the demo's config and documents, so tests can change them."""
    shutil.copytree(DOCS, tmp_path / "sample_data" / "docs")
    shutil.copytree(UPDATE, tmp_path / "sample_data" / "january_update")
    shutil.copy(DEMO / "config.json", tmp_path / "config.json")
    return tmp_path


@pytest.fixture
def cfg(workdir):
    return load_config(workdir / "config.json")


def test_sample_documents_are_up_to_date(tmp_path, monkeypatch):
    monkeypatch.setattr(make_sample_data, "OUT_DIR", tmp_path / "docs")
    monkeypatch.setattr(make_sample_data, "UPDATE_DIR", tmp_path / "update")
    monkeypatch.setattr(make_sample_data, "BASE", tmp_path)
    make_sample_data.main()
    for committed, fresh_dir in ((DOCS, tmp_path / "docs"), (UPDATE, tmp_path / "update")):
        for path in list_documents(committed):
            old, _ = load_file(path, path.name)
            new, _ = load_file(fresh_dir / path.name, path.name)
            assert [(s.heading, s.text) for s in old] == [(s.heading, s.text) for s in new], path.name


def test_eval_set_meets_the_bar(cfg):
    name, cases = load_cases(DEMO / "eval_questions.json")
    s = run_local(Bot.from_config(cfg, llm=None), cases, name)
    assert s.source_hits >= 18
    assert s.refusals_correct == 5


# ---------------------------------------------------------------- updating the knowledge base

def test_january_update_changes_only_two_files(workdir, cfg, capsys):
    assert cli_main(workdir, ["--config", str(workdir / "config.json"), "build"]) == 0
    before = Bot.from_config(cfg, llm=None).answer("How much is the daily allowance with an overnight stay?")
    assert "60 EUR" in before.text

    for f in UPDATE.iterdir():
        shutil.copy(f, workdir / "sample_data" / "docs" / f.name)
    capsys.readouterr()
    assert cli_main(workdir, ["--config", str(workdir / "config.json"), "build"]) == 0
    out = capsys.readouterr().out
    assert "1 new, 1 changed" in out and "5 unchanged" in out

    after = Bot.from_config(cfg, llm=None)
    a = after.answer("How much is the daily allowance with an overnight stay?")
    assert "65 EUR" in a.text and "60 EUR" not in a.text
    car = after.answer("What is the monthly lease budget for a company car?")
    assert car.sources[0].file == "company_car_policy.md" and "650 EUR" in car.text

    log = (workdir / "output" / "update_log.md").read_text()
    rows = [line for line in log.splitlines() if line.startswith("| 20")]
    assert len(rows) == 2
    assert "`company_car_policy.md`" in rows[1] and "`travel_and_expenses.pdf`" in rows[1]


def test_removed_document_is_no_longer_used(workdir, cfg):
    Bot.from_config(cfg, llm=None)
    (workdir / "sample_data" / "docs" / "warehouse_safety.html").unlink()
    cli_main(workdir, ["--config", str(workdir / "config.json"), "build"])
    a = Bot.from_config(cfg, llm=None).answer("What is the speed limit on the yard?")
    assert all(s.file != "warehouse_safety.html" for s in a.sources)


# ---------------------------------------------------------------- languages

def test_polish_question_is_answered_in_polish(cfg):
    model = StandInModel(
        "How many unused leave days can I carry over to next year?",
        "Możesz przenieść do 5 dni niewykorzystanego urlopu; trzeba je wykorzystać do 31 marca [1].",
    )
    a = Bot.from_config(cfg, llm=model).answer("Ile dni urlopu mogę przenieść na następny rok?")
    assert a.language == "pl" and a.status == ANSWERED
    assert a.sources[0].file == "leave_policy.docx"
    assert "into English" in model.calls[0][0]
    assert model.calls[1][1].endswith("Answer in Polish.")
    assert "Question: Ile dni urlopu" in model.calls[1][1]


def test_german_question_is_answered_in_german(cfg):
    model = StandInModel(
        "What is the hotel limit per night in Munich?",
        "In München gilt eine Obergrenze von 180 EUR pro Nacht [1].",
    )
    a = Bot.from_config(cfg, llm=model).answer("Wie hoch ist das Hotellimit pro Nacht in München?")
    assert a.language == "de" and a.status == ANSWERED
    assert a.sources[0].file == "travel_and_expenses.pdf"
    assert model.calls[1][1].endswith("Answer in German.")


def test_without_a_model_other_languages_get_a_clear_reply(cfg):
    a = Bot.from_config(cfg, llm=None).answer("Ile dni urlopu mogę przenieść na następny rok?")
    assert a.status == NO_ANSWER and a.text.startswith("Nie znalazłem")


def test_personal_questions_go_to_hr_in_any_language(cfg):
    bot = Bot.from_config(cfg, llm=None)
    for q, lang in [("Is my salary correct this month?", "en"),
                    ("Czy moje wynagrodzenie jest za niskie?", "pl"),
                    ("Kann ich meinen Vertrag ändern?", "de")]:
        a = bot.answer(q)
        assert a.status == HANDOFF and a.language == lang, q
        assert a.handoff_url.endswith("/hr-request")


# ---------------------------------------------------------------- Telegram

def test_telegram_conversation(cfg):
    sent = []

    def telegram_api(request: httpx.Request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"ok": True})

    bot = Bot.from_config(cfg, llm=None)
    channel = TelegramChannel(bot, "123:TEST", "webhook-secret",
                              http=httpx.Client(transport=httpx.MockTransport(telegram_api)))
    client = TestClient(create_app(bot, telegram=channel))
    headers = {"X-Telegram-Bot-Api-Secret-Token": "webhook-secret"}

    def say(text):
        update = {"update_id": 1, "message": {"message_id": 1, "chat": {"id": 555}, "text": text}}
        assert client.post("/telegram/webhook/webhook-secret", json=update, headers=headers).status_code == 200
        return sent[-1]["text"]

    assert "Halvorsen handbook" in say("/start")
    reply = say("What is the speed limit on the yard?")
    assert "10 km/h" in reply and "Sources:" in reply and "Warehouse and yard safety" in reply
    assert "people.halvorsen.example.com" in say("I want to discuss my salary")
    assert all(m["chat_id"] == 555 for m in sent)


def test_intranet_page(cfg):
    client = TestClient(create_app(Bot.from_config(cfg, llm=None), web_dir=DEMO / "web"))
    assert '<script src="/widget.js" defer></script>' in client.get("/").text
    assert client.get("/api/config").json()["accent_color"] == "#1f4e79"
