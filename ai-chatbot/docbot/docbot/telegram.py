"""Telegram channel: the same bot answers in a Telegram chat.

Set-up (done once, see the demo README):
1. Create a bot with @BotFather and put its token in TELEGRAM_BOT_TOKEN.
2. Choose a long random TELEGRAM_WEBHOOK_SECRET.
3. Run `python main.py telegram-webhook --url https://your-app.onrender.com`.
Telegram then sends every message to /telegram/webhook/<secret>.
"""

from __future__ import annotations

import hmac
import logging
import os

import httpx

from .bot import ANSWERED, Answer, Bot

log = logging.getLogger("docbot")
API = "https://api.telegram.org"


def format_answer(answer: Answer) -> str:
    """Telegram has no widget, so the sources go under the answer as a short list."""
    lines = [answer.text]
    if answer.status == ANSWERED and answer.sources:
        lines.append("")
        lines.append("Sources:")
        for i, s in enumerate(answer.sources, start=1):
            lines.append(f"[{i}] {s.label}")
    elif answer.handoff_url:
        lines.append("")
        lines.append(f"{answer.handoff_label}: {answer.handoff_url}")
    return "\n".join(lines)


class TelegramChannel:
    def __init__(self, bot: Bot, token: str, secret: str, http: httpx.Client | None = None,
                 max_chars: int = 500):
        if not token or not secret:
            raise ValueError("TELEGRAM_BOT_TOKEN and TELEGRAM_WEBHOOK_SECRET must both be set.")
        self.bot = bot
        self.token = token
        self.secret = secret
        self.http = http or httpx.Client(timeout=15)
        self.max_chars = max_chars

    @classmethod
    def from_env(cls, bot: Bot, http: httpx.Client | None = None) -> "TelegramChannel | None":
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
        secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "")
        if not token:
            return None
        return cls(bot, token, secret, http, bot.cfg["limits"]["max_question_chars"])

    def check_secret(self, path_secret: str, header_secret: str) -> bool:
        ok_path = hmac.compare_digest(path_secret, self.secret)
        ok_header = not header_secret or hmac.compare_digest(header_secret, self.secret)
        return ok_path and ok_header

    def send(self, chat_id: int, text: str):
        try:
            r = self.http.post(f"{API}/bot{self.token}/sendMessage",
                               json={"chat_id": chat_id, "text": text[:4000], "disable_web_page_preview": True})
            if r.status_code != 200:
                log.warning("Telegram sendMessage failed: %s", r.status_code)
        except httpx.HTTPError as exc:
            log.warning("Telegram sendMessage failed: %s", exc.__class__.__name__)

    def handle_update(self, update: dict, limited_reason: str | None = None) -> str | None:
        message = update.get("message") or {}
        chat_id = message.get("chat", {}).get("id")
        text = (message.get("text") or "").strip()
        if chat_id is None:
            return None
        if not text:
            reply = "Please send your question as text."
        elif text.startswith("/start") or text.startswith("/help"):
            reply = f"{self.bot.cfg['greeting']}\n\nJust type your question."
        elif limited_reason:
            reply = limited_reason
        elif len(text) > self.max_chars:
            reply = f"Please keep the question under {self.max_chars} characters."
        else:
            reply = format_answer(self.bot.answer(text))
        self.send(chat_id, reply)
        return reply

    def set_webhook(self, base_url: str) -> dict:
        url = base_url.rstrip("/") + f"/telegram/webhook/{self.secret}"
        r = self.http.post(f"{API}/bot{self.token}/setWebhook",
                           json={"url": url, "secret_token": self.secret, "allowed_updates": ["message"]})
        return r.json()
