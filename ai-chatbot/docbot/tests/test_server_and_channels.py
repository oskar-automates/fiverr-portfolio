import json

import httpx
import pytest
from fastapi.testclient import TestClient

from docbot.bot import Bot
from docbot.evaluate import grade, load_cases, run_local, run_remote
from docbot.server import RateLimiter, create_app
from docbot.telegram import TelegramChannel


@pytest.fixture
def bot(cfg):
    return Bot.from_config(cfg, llm=None)


@pytest.fixture
def client(bot, tmp_path):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<html><body>Demo shop</body></html>")
    (web / "logo.svg").write_text("<svg/>")
    return TestClient(create_app(bot, web_dir=web))


# ---------------------------------------------------------------- web API

def test_health_and_config(client):
    assert client.get("/health").json()["status"] == "ok"
    c = client.get("/api/config").json()
    assert c["bot_name"] == "Test bot"
    assert c["suggestions"] == ["How long is the warranty?"]
    assert c["max_question_chars"] == 200


def test_chat_returns_answer_with_sources(client):
    r = client.post("/api/chat", json={"question": "Do you accept PayPal?"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "answered"
    assert body["sources"][0]["file"] == "payments.docx"


def test_chat_rejects_empty_and_long_questions(client):
    assert client.post("/api/chat", json={"question": "   "}).status_code == 422
    assert client.post("/api/chat", json={"question": "x" * 201}).status_code == 422


def test_rate_limit_per_visitor(client):
    headers = {"x-forwarded-for": "203.0.113.7"}
    codes = [client.post("/api/chat", json={"question": "PayPal?"}, headers=headers).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    other = client.post("/api/chat", json={"question": "PayPal?"}, headers={"x-forwarded-for": "198.51.100.2"})
    assert other.status_code == 200


def test_rate_limiter_daily_cap_and_reset():
    now = [1_800_000_000.0]
    rl = RateLimiter(per_ip_per_hour=2, per_day=3, clock=lambda: now[0])
    assert rl.check("a") is None and rl.check("a") is None
    assert "hour" in rl.check("a")
    now[0] += 3601
    assert rl.check("a") is None
    assert "daily" in rl.check("b")
    now[0] += 86400
    assert rl.check("b") is None


def test_widget_and_demo_page(client):
    js = client.get("/widget.js")
    assert js.status_code == 200 and "attachShadow" in js.text
    assert "Demo shop" in client.get("/").text
    assert client.get("/static/logo.svg").status_code == 200
    assert client.get("/static/..%2Fconfig.json").status_code == 404


def test_cors_allows_embedding(client):
    r = client.options("/api/chat", headers={"Origin": "https://shop.example.com",
                                             "Access-Control-Request-Method": "POST"})
    assert r.headers.get("access-control-allow-origin") in ("*", "https://shop.example.com")


# ---------------------------------------------------------------- Telegram

class TelegramMock:
    def __init__(self):
        self.sent = []

    def __call__(self, request: httpx.Request):
        self.sent.append((request.url.path, json.loads(request.content)))
        return httpx.Response(200, json={"ok": True, "result": True})


@pytest.fixture
def telegram(bot):
    mock = TelegramMock()
    http = httpx.Client(transport=httpx.MockTransport(mock))
    return TelegramChannel(bot, "123:TEST", "s3cret-path", http=http), mock


def update(text, chat_id=42):
    return {"update_id": 1, "message": {"message_id": 7, "chat": {"id": chat_id}, "text": text}}


def test_telegram_answers_with_sources(telegram):
    channel, mock = telegram
    reply = channel.handle_update(update("How long is the warranty on garden furniture?"))
    assert "2 years" in reply and "Sources:" in reply and "Warranty terms" in reply
    path, body = mock.sent[-1]
    assert path == "/bot123:TEST/sendMessage" and body["chat_id"] == 42


def test_telegram_start_and_refusal(telegram):
    channel, _ = telegram
    assert "Just type your question" in channel.handle_update(update("/start"))
    refused = channel.handle_update(update("Who won the football world cup?"))
    assert "https://example.com/contact" in refused


def test_telegram_webhook_checks_secret(bot, telegram):
    channel, mock = telegram
    c = TestClient(create_app(bot, telegram=channel))
    assert c.post("/telegram/webhook/wrong", json=update("hi")).status_code == 403
    bad_header = {"X-Telegram-Bot-Api-Secret-Token": "nope"}
    assert c.post("/telegram/webhook/s3cret-path", json=update("hi"), headers=bad_header).status_code == 403
    ok_header = {"X-Telegram-Bot-Api-Secret-Token": "s3cret-path"}
    assert c.post("/telegram/webhook/s3cret-path", json=update("Do you take PayPal?"), headers=ok_header).status_code == 200
    assert "PayPal" in mock.sent[-1][1]["text"]


def test_telegram_set_webhook(telegram):
    channel, mock = telegram
    channel.set_webhook("https://bot.example.com/")
    path, body = mock.sent[-1]
    assert path.endswith("/setWebhook")
    assert body["url"] == "https://bot.example.com/telegram/webhook/s3cret-path"
    assert body["secret_token"] == "s3cret-path"


def test_telegram_needs_token_and_secret(bot):
    with pytest.raises(ValueError):
        TelegramChannel(bot, "123:TEST", "")


# ---------------------------------------------------------------- evaluation

@pytest.fixture
def cases_file(tmp_path):
    data = {"bot": "Test bot", "questions": [
        {"id": "Q1", "question": "How long is the warranty on garden furniture?",
         "expect_file": "warranty.pdf", "facts": ["2 years"]},
        {"id": "Q2", "question": "Do you accept PayPal?", "expect_file": "payments.docx", "facts": ["PayPal"]},
        {"id": "X1", "question": "Who won the football world cup?", "expect": "refuse"},
    ]}
    p = tmp_path / "questions.json"
    p.write_text(json.dumps(data))
    return p


def test_eval_local(bot, cases_file):
    name, cases = load_cases(cases_file)
    s = run_local(bot, cases, name)
    assert (s.total, s.passed, s.source_hits, s.refusals_correct) == (3, 3, 2, 1)
    assert s.mode == "offline" and s.errors == 0


def test_eval_remote_against_the_api(bot, cases_file):
    app_client = TestClient(create_app(bot))
    _, cases = load_cases(cases_file)
    s = run_remote("http://testserver", cases, "Test bot", http=app_client)
    assert s.passed == 3 and s.target == "http://testserver"


def test_grade_explains_failures():
    case = {"id": "Q", "question": "?", "expect": "answer", "expect_file": "a.pdf", "facts": ["30 days"]}
    wrong_file = grade(case, {"status": "answered", "text": "30 days [1]", "sources": [{"file": "b.md"}]})
    assert not wrong_file.passed and "instead of a.pdf" in wrong_file.note
    missing = grade(case, {"status": "answered", "text": "a month [1]", "sources": [{"file": "a.pdf"}]})
    assert missing.source_hit and not missing.passed and missing.missing_facts == ["30 days"]
    refused = grade(case, {"status": "no_answer", "text": "...", "sources": []})
    assert "doesn't know" in refused.note
    bad = grade({"id": "X", "question": "?", "expect": "refuse"}, {"status": "answered", "text": "x", "sources": []})
    assert not bad.passed


def test_eval_file_checks(tmp_path):
    p = tmp_path / "q.json"
    p.write_text(json.dumps({"questions": [{"question": "Where?"}]}))
    with pytest.raises(ValueError, match="expect_file"):
        load_cases(p)
