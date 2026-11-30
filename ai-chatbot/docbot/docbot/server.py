"""Web API, chat widget and Telegram webhook in one small FastAPI app.

Endpoints
- GET  /              demo page (the demo folder's web/index.html), if present
- GET  /widget.js     the chat widget: one <script> tag on any website
- GET  /api/config    name, greeting and suggestions for the widget
- POST /api/chat      {"question": "..."} -> answer with sources
- GET  /health        for the hosting platform's health check
- POST /telegram/webhook/{secret}   Telegram updates (only if enabled)

Public links cost money per question, so every request goes through a limit per
visitor and a daily limit. Visitor addresses are kept in memory only, never written
to disk or logs.
"""

from __future__ import annotations

import hashlib
import logging
import os
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from pydantic import BaseModel

from .bot import Bot

log = logging.getLogger("docbot")
STATIC = Path(__file__).parent / "static"


class RateLimiter:
    def __init__(self, per_ip_per_hour: int, per_day: int, clock=time.time):
        self.per_ip = per_ip_per_hour
        self.per_day = per_day
        self.clock = clock
        self._hits: dict[str, deque] = defaultdict(deque)
        self._day = ""
        self._day_count = 0
        self._lock = threading.Lock()

    def check(self, visitor: str) -> str | None:
        """Return None if allowed, otherwise the reason."""
        now = self.clock()
        key = hashlib.sha256(visitor.encode()).hexdigest()[:16]
        day = time.strftime("%Y-%m-%d", time.gmtime(now))
        with self._lock:
            if day != self._day:
                self._day, self._day_count = day, 0
                self._hits.clear()
            if self._day_count >= self.per_day:
                return "The demo has reached its daily question limit. Please come back tomorrow."
            hits = self._hits[key]
            while hits and now - hits[0] > 3600:
                hits.popleft()
            if len(hits) >= self.per_ip:
                return "You have asked a lot of questions in the last hour. Please try again a bit later."
            hits.append(now)
            self._day_count += 1
            return None


class ChatRequest(BaseModel):
    question: str


def create_app(bot: Bot, web_dir: Path | None = None, telegram=None) -> FastAPI:
    cfg = bot.cfg
    limits = cfg["limits"]
    limiter = RateLimiter(limits["per_ip_per_hour"], limits["per_day"])
    app = FastAPI(title=cfg["bot_name"], docs_url=None, redoc_url=None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.get("allowed_origins", ["*"]),
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    app.state.bot = bot
    app.state.limiter = limiter

    def visitor_of(request: Request) -> str:
        forwarded = request.headers.get("x-forwarded-for", "")
        return forwarded.split(",")[0].strip() or (request.client.host if request.client else "unknown")

    @app.get("/health")
    def health():
        return {"status": "ok", "mode": bot.mode, "passages": len(bot.index.chunks)}

    @app.get("/api/config")
    def widget_config():
        return {
            "bot_name": cfg["bot_name"],
            "company": cfg["company"],
            "greeting": cfg["greeting"],
            "suggestions": cfg["suggestions"],
            "accent_color": cfg["accent_color"],
            "handoff_label": cfg["handoff"].get("label", "Talk to a person"),
            "handoff_url": cfg["handoff"].get("url", ""),
            "max_question_chars": limits["max_question_chars"],
        }

    @app.post("/api/chat")
    def chat(body: ChatRequest, request: Request):
        question = body.question.strip()
        if not question:
            raise HTTPException(422, "Please type a question.")
        if len(question) > limits["max_question_chars"]:
            raise HTTPException(422, f"Please keep the question under {limits['max_question_chars']} characters.")
        reason = limiter.check(visitor_of(request))
        if reason:
            return JSONResponse({"status": "limited", "text": reason, "sources": []}, status_code=429)
        answer = bot.answer(question)
        log.info("chat status=%s mode=%s ms=%s sources=%s", answer.status, answer.mode,
                 answer.latency_ms, len(answer.sources))
        return answer.to_dict()

    @app.get("/widget.js")
    def widget_js():
        return FileResponse(STATIC / "widget.js", media_type="application/javascript",
                            headers={"Cache-Control": "public, max-age=300"})

    if web_dir is not None and (Path(web_dir) / "index.html").exists():
        page = Path(web_dir) / "index.html"

        @app.get("/", response_class=HTMLResponse)
        def demo_page():
            return HTMLResponse(page.read_text(encoding="utf-8"))

        @app.get("/static/{name}")
        def web_static(name: str):
            path = (Path(web_dir) / name).resolve()
            if path.parent != Path(web_dir).resolve() or not path.is_file():
                raise HTTPException(404)
            return FileResponse(path)

    if telegram is not None:
        @app.post("/telegram/webhook/{secret}")
        async def telegram_webhook(secret: str, request: Request):
            if not telegram.check_secret(secret, request.headers.get("x-telegram-bot-api-secret-token", "")):
                raise HTTPException(403)
            update = await request.json()
            chat_id = (update.get("message") or {}).get("chat", {}).get("id")
            reason = limiter.check(f"tg:{chat_id}") if chat_id is not None else None
            telegram.handle_update(update, limited_reason=reason)
            return Response(status_code=200)

    return app


def run(app: FastAPI, host: str | None = None, port: int | None = None):
    import uvicorn

    host = host or os.environ.get("HOST", "127.0.0.1")
    port = port or int(os.environ.get("PORT", "8000"))
    uvicorn.run(app, host=host, port=port, log_level="info")
