"""Command line used by every demo's main.py.

    python main.py build              read the documents and build or update the index
    python main.py build --rebuild    read every document again
    python main.py ask "question"     answer one question in the terminal
    python main.py chat               ask questions in a loop (empty line to stop)
    python main.py serve              start the web API, widget and demo page
    python main.py eval               check the bot against eval_questions.json
    python main.py telegram-webhook --url https://...   connect the Telegram bot
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .bot import ANSWERED, Bot
from .config import ConfigError, load_config
from .index import build_index
from .llm import load_dotenv


def _print_answer(answer, as_json: bool = False):
    if as_json:
        print(json.dumps(answer.to_dict(), ensure_ascii=False, indent=2))
        return
    print(answer.text)
    if answer.status == ANSWERED:
        print()
        for i, s in enumerate(answer.sources, start=1):
            print(f"  [{i}] {s.label}  ({s.file})")
    elif answer.handoff_url:
        print(f"  -> {answer.handoff_label}: {answer.handoff_url}")
    extra = f"{answer.mode}, {answer.latency_ms} ms"
    if answer.cost_usd:
        extra += f", ${answer.cost_usd:.4f}"
    print(f"\n({answer.status}; {extra})")


def write_index_report(cfg: dict, report, path: Path):
    lines = [
        f"# Index report: {cfg['bot_name']}",
        "",
        report.summary(),
        "",
        "| File | Status |",
        "|---|---|",
    ]
    for label, items in (("new", report.new), ("changed", report.changed),
                         ("unchanged", report.unchanged), ("removed", report.removed)):
        for f in items:
            lines.append(f"| `{f}` | {label} |")
    for f, reason in report.problems:
        lines.append(f"| `{f}` | skipped: {reason} |")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def append_update_log(report, path: Path) -> Path:
    """One line per build, so you can see when which document changed."""
    from datetime import datetime

    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# Knowledge base update log\n\n| When | New | Changed | Removed | Skipped | Total |\n"
                        "|---|---|---|---|---|---|\n", encoding="utf-8")

    def names(items):
        return ", ".join(f"`{f}`" for f in items) or "-"

    row = (f"| {datetime.now():%Y-%m-%d %H:%M} | {names(report.new)} | {names(report.changed)} | "
           f"{names(report.removed)} | {names([f for f, _ in report.problems])} | "
           f"{report.files} files, {report.chunks} passages |\n")
    with path.open("a", encoding="utf-8") as f:
        f.write(row)
    return path


def print_eval(summary) -> None:
    for r in summary.results:
        mark = "PASS" if r.passed else "FAIL"
        line = f"{mark}  {r.id:<4} {r.status:<9} {r.question}"
        print(line + (f"  <- {r.note}" if r.note else ""))
    a, x = summary.answer_cases, summary.refuse_cases
    print()
    print(f"Right source:   {summary.source_hits}/{a}")
    print(f"Facts found:    {summary.fact_hits}/{a}")
    print(f"Refused right:  {summary.refusals_correct}/{x}")
    print(f"Passed:         {summary.passed}/{summary.total} ({summary.mode} mode, "
          f"median {summary.median_latency_ms} ms, ${summary.total_cost_usd:.4f} in total)")


def _run_eval(cfg: dict, args) -> int:
    from dataclasses import asdict

    from .evaluate import load_cases, run_local, run_remote

    name, cases = load_cases(args.questions)
    if args.url:
        summary = run_remote(args.url, cases, name)
    else:
        summary = run_local(Bot.from_config(cfg), cases, name)
    print_eval(summary)
    if args.json:
        Path(args.json).write_text(json.dumps(asdict(summary), ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Saved {args.json}")
    return 0


def main(demo_dir: Path | str, argv: list[str] | None = None) -> int:
    demo_dir = Path(demo_dir)
    parser = argparse.ArgumentParser(prog="main.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", default=str(demo_dir / "config.json"), help="settings file (default: config.json)")
    sub = parser.add_subparsers(dest="command")
    b = sub.add_parser("build", help="read the documents and build or update the index")
    b.add_argument("--rebuild", action="store_true", help="read every document again")
    a = sub.add_parser("ask", help="answer one question")
    a.add_argument("question")
    a.add_argument("--json", action="store_true", help="print the full answer as JSON")
    sub.add_parser("chat", help="ask questions in a loop")
    s = sub.add_parser("serve", help="start the web API and widget")
    s.add_argument("--host", default=None)
    s.add_argument("--port", type=int, default=None)
    e = sub.add_parser("eval", help="check the bot against test questions with known answers")
    e.add_argument("--questions", default=str(demo_dir / "eval_questions.json"))
    e.add_argument("--url", default=None, help="ask a deployed bot instead of the local one")
    e.add_argument("--json", default=None, help="also save the full results to this JSON file")
    t = sub.add_parser("telegram-webhook", help="point the Telegram bot at this server")
    t.add_argument("--url", required=True, help="public address of the server, e.g. https://my-bot.onrender.com")
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 0

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    load_dotenv(demo_dir)
    try:
        cfg = load_config(args.config)
        if args.command == "build":
            _, report = build_index(Path(cfg["docs_dir"]), Path(cfg["index_dir"]),
                                    rebuild=args.rebuild, max_words=cfg["chunk_words"])
            print(report.summary())
            for f, reason in report.problems:
                print(f"  Skipped {f}: {reason}")
            out = Path(cfg["index_dir"]).parent / "index_report.md"
            write_index_report(cfg, report, out)
            log_path = append_update_log(report, out.parent / "update_log.md")
            print(f"Saved {out}")
            print(f"Saved {log_path}")
            return 0

        if args.command == "eval":
            return _run_eval(cfg, args)

        bot = Bot.from_config(cfg)
        if args.command == "ask":
            _print_answer(bot.answer(args.question), args.json)
        elif args.command == "chat":
            print(f"{cfg['bot_name']} ({bot.mode} mode). Empty line to stop.\n")
            while True:
                try:
                    q = input("> ").strip()
                except EOFError:
                    break
                if not q:
                    break
                _print_answer(bot.answer(q))
                print()
        elif args.command == "serve":
            from .server import create_app, run
            from .telegram import TelegramChannel

            telegram = TelegramChannel.from_env(bot) if cfg["telegram"].get("enabled") else None
            app = create_app(bot, web_dir=demo_dir / "web", telegram=telegram)
            print(f"{cfg['bot_name']}: {bot.mode} mode, {len(bot.index.chunks)} passages, "
                  f"Telegram {'on' if telegram else 'off'}")
            run(app, args.host, args.port)
        elif args.command == "telegram-webhook":
            from .telegram import TelegramChannel

            channel = TelegramChannel.from_env(bot)
            if channel is None:
                print("Error: set TELEGRAM_BOT_TOKEN and TELEGRAM_WEBHOOK_SECRET first (in .env or on the server).")
                return 1
            print(json.dumps(channel.set_webhook(args.url)))
        return 0
    except (ConfigError, FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
