"""Measure how well document chatbots answer, before and after going live.

Every bot in config.json gets its test questions (questions with a known source
document and known facts, plus questions it must refuse). The result is one report:

    output/quality_report.md     summary, failures with the reason, what to fix
    output/quality_report.xlsx   Summary and Questions sheets, green / yellow cells

    python main.py                         test the bots on this computer
    python main.py --url "Store support bot=https://my-bot.onrender.com"
                                           test a deployed bot through its API instead
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from docbot import Bot, load_config
from docbot.evaluate import EvalSummary, load_cases, run_local, run_remote
from docbot.llm import load_dotenv

HERE = Path(__file__).resolve().parent
GREEN, YELLOW, GREY = "C6EFCE", "FFEB9C", "F2F2F2"


class ReportError(Exception):
    pass


# ---------------------------------------------------------------- running the tests

def load_settings(path: Path) -> dict:
    if not path.exists():
        raise ReportError(f"Config file not found: {path}")
    try:
        settings = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ReportError(f"{path.name} is not valid JSON (line {exc.lineno}: {exc.msg}).") from exc
    bots = settings.get("bots") or []
    if not bots:
        raise ReportError(f"{path.name} has no bots to test.")
    for b in bots:
        for key in ("name", "questions"):
            if not b.get(key):
                raise ReportError(f"Every bot in {path.name} needs '{key}'.")
        if not b.get("config") and not b.get("url"):
            raise ReportError(f"Bot '{b['name']}' needs 'config' (test locally) or 'url' (test a deployed bot).")
    settings.setdefault("targets", {})
    settings["_base"] = path.parent
    return settings


def run_bot(entry: dict, base: Path, pause: float) -> EvalSummary:
    name, cases = load_cases(base / entry["questions"])
    if entry.get("url"):
        return run_remote(entry["url"], cases, entry["name"], pause_seconds=pause)
    config_path = base / entry["config"]
    load_dotenv(config_path.parent)
    cfg = load_config(config_path)
    return run_local(Bot.from_config(cfg), cases, entry["name"])


# ---------------------------------------------------------------- judging the numbers

def rates(s: EvalSummary) -> dict:
    a = s.answer_cases or 1
    x = s.refuse_cases or 1
    return {
        "source_hit": s.source_hits / a,
        "fact_hit": s.fact_hits / a,
        "refusal": s.refusals_correct / x,
        "false_refusals": s.false_refusals,
        "median_latency_ms": s.median_latency_ms,
    }


def verdict(s: EvalSummary, targets: dict) -> tuple[bool, list[str]]:
    r = rates(s)
    problems = []
    if r["source_hit"] < targets.get("source_hit", 0.9):
        problems.append(f"right source {r['source_hit']:.0%} (target {targets.get('source_hit', 0.9):.0%})")
    if r["fact_hit"] < targets.get("fact_hit", 0.8):
        problems.append(f"facts found {r['fact_hit']:.0%} (target {targets.get('fact_hit', 0.8):.0%})")
    if r["refusal"] < targets.get("refusal", 1.0):
        problems.append(f"refusals {r['refusal']:.0%} (target {targets.get('refusal', 1.0):.0%})")
    if s.errors:
        problems.append(f"{s.errors} errors")
    limit = targets.get("median_latency_ms")
    if limit and r["median_latency_ms"] > limit:
        problems.append(f"median answer time {r['median_latency_ms']} ms (target {limit} ms)")
    return not problems, problems


def advice(s: EvalSummary) -> list[str]:
    """Turn the failures into concrete next steps."""
    tips = []
    wrong_source = [r for r in s.results if r.kind == "answer" and r.status == "answered" and not r.source_hit]
    missing = [r for r in s.results if r.kind == "answer" and r.source_hit and r.missing_facts]
    false_refusals = [r for r in s.results if r.kind == "answer" and r.status in ("no_answer", "handoff")]
    leaks = [r for r in s.results if r.kind == "refuse" and not r.passed]
    if wrong_source:
        ids = ", ".join(r.id for r in wrong_source)
        tips.append(f"Wrong document cited ({ids}): the question uses other words than the document. "
                    "Add the customer's wording to the document (an FAQ line is enough) or give the section a clearer heading.")
    if missing:
        ids = ", ".join(r.id for r in missing)
        if s.mode == "offline":
            tips.append(f"Right document, fact missing ({ids}): offline mode only quotes two sentences. "
                        "With Claude the answer is written from the 5 best passages.")
        else:
            tips.append(f"Right document, fact missing ({ids}): check that the fact is written plainly in one section, "
                        "or raise 'top_k' so more passages reach the model.")
    if false_refusals:
        ids = ", ".join(r.id for r in false_refusals)
        tips.append(f"Said it doesn't know although the documents answer it ({ids}): lower 'min_relevance.coverage' "
                    "a little (for example 0.25 -> 0.2) and run the test again.")
    if leaks:
        ids = ", ".join(r.id for r in leaks)
        tips.append(f"Answered questions it should refuse ({ids}): raise 'min_relevance.coverage', or add the subject "
                    "to 'handoff.topics' if a person must always answer it.")
    if s.errors:
        tips.append("Errors: check the API key, the address of the bot and its question limit (HTTP 429 means the limit was reached).")
    return tips or ["Nothing to fix: every test question passed."]


# ---------------------------------------------------------------- writing the report

def write_markdown(summaries: list[EvalSummary], settings: dict, path: Path) -> Path:
    targets = settings["targets"]
    when = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [f"# {settings.get('report_title', 'Chatbot answer quality report')}", "",
             f"Run on {when}. Each bot got its own test questions: questions the documents answer "
             "(with the document and facts the answer must contain) and questions it must refuse or pass to a person.", "",
             "| Bot | Mode | Right source | Facts found | Refused right | False \"don't know\" | Median time | Cost per question | Verdict |",
             "|---|---|---|---|---|---|---|---|---|"]
    for s in summaries:
        ok, problems = verdict(s, targets)
        lines.append(
            f"| {s.bot} | {s.mode} | {s.source_hits}/{s.answer_cases} | {s.fact_hits}/{s.answer_cases} | "
            f"{s.refusals_correct}/{s.refuse_cases} | {s.false_refusals} | {s.median_latency_ms} ms | "
            f"${s.cost_per_question_usd:.4f} | {'**ready**' if ok else '**needs work:** ' + '; '.join(problems)} |")
    lines += ["", f"Targets: right source {targets.get('source_hit', 0.9):.0%}, facts found {targets.get('fact_hit', 0.8):.0%}, "
              f"refusals {targets.get('refusal', 1.0):.0%}"
              + (f", median answer time under {targets['median_latency_ms']} ms" if targets.get("median_latency_ms") else "") + "."]
    if any(s.mode == "offline" for s in summaries):
        lines += ["", "*Offline mode* means no API key was set: the bot quotes the two best matching sentences instead of "
                  "writing an answer, so \"facts found\" is lower than with Claude. Source and refusal checks work the same way."]

    for s in summaries:
        lines += ["", f"## {s.bot}", "", f"Tested: {'this computer' if s.target == 'local' else s.target}, {s.total} questions, "
                  f"{s.passed} passed. Total cost ${s.total_cost_usd:.4f}, 90% of answers within {s.p90_latency_ms} ms.", ""]
        failed = [r for r in s.results if not r.passed]
        if failed:
            lines += ["| ID | Question | Status | What went wrong |", "|---|---|---|---|"]
            lines += [f"| {r.id} | {r.question} | {r.status} | {r.note} |" for r in failed]
        else:
            lines.append("All questions passed.")
        lines += ["", "What to do:", ""] + [f"- {t}" for t in advice(s)]
    lines += ["", "Full answers for every question are in `quality_report.xlsx`, sheet `Questions`."]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_excel(summaries: list[EvalSummary], settings: dict, path: Path) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    fill = {c: PatternFill("solid", start_color=c, end_color=c) for c in (GREEN, YELLOW, GREY)}
    bold = Font(bold=True)
    wrap = Alignment(wrap_text=True, vertical="top")
    targets = settings["targets"]
    wb = Workbook()

    ws = wb.active
    ws.title = "Summary"
    head = ["Bot", "Mode", "Questions", "Passed", "Right source", "Facts found", "Refused right",
            "False don't know", "Errors", "Median ms", "P90 ms", "Cost per question (USD)", "Total cost (USD)", "Verdict"]
    ws.append(head)
    for s in summaries:
        r = rates(s)
        ok, problems = verdict(s, targets)
        ws.append([s.bot, s.mode, s.total, s.passed, r["source_hit"], r["fact_hit"], r["refusal"],
                   s.false_refusals, s.errors, s.median_latency_ms, s.p90_latency_ms,
                   s.cost_per_question_usd, s.total_cost_usd, "Ready" if ok else "Needs work: " + "; ".join(problems)])
        row = ws.max_row
        for col, key, target in ((5, "source_hit", targets.get("source_hit", 0.9)),
                                 (6, "fact_hit", targets.get("fact_hit", 0.8)),
                                 (7, "refusal", targets.get("refusal", 1.0))):
            c = ws.cell(row, col)
            c.number_format = "0%"
            c.fill = fill[GREEN if r[key] >= target else YELLOW]
        ws.cell(row, 8).fill = fill[GREEN if s.false_refusals == 0 else YELLOW]
        ws.cell(row, 9).fill = fill[GREEN if s.errors == 0 else YELLOW]
        ws.cell(row, 12).number_format = ws.cell(row, 13).number_format = "0.0000"
        ws.cell(row, 14).fill = fill[GREEN if ok else YELLOW]
        ws.cell(row, 14).alignment = wrap

    ws = wb.create_sheet("Questions")
    head = ["Bot", "ID", "Question", "Expected", "Status", "Pass", "Right source", "Facts found",
            "Missing facts", "Cited files", "Answer", "Note", "ms", "Cost (USD)"]
    ws.append(head)
    for s in summaries:
        for r in s.results:
            expected = r.expect_file if r.kind == "answer" else "refuse / hand over"
            source = "" if r.source_hit is None else ("yes" if r.source_hit else "no")
            facts = f"{r.facts_found}/{r.facts_total}" if r.kind == "answer" else ""
            ws.append([s.bot, r.id, r.question, expected, r.status, "PASS" if r.passed else "CHECK", source, facts,
                       ", ".join(r.missing_facts), ", ".join(dict.fromkeys(r.cited_files)), r.answer, r.note,
                       r.latency_ms, r.cost_usd])
            row = ws.max_row
            ws.cell(row, 6).fill = fill[GREEN if r.passed else YELLOW]
            if r.source_hit is not None:
                ws.cell(row, 7).fill = fill[GREEN if r.source_hit else YELLOW]
                ws.cell(row, 8).fill = fill[GREEN if not r.missing_facts else YELLOW]
            for col in (3, 11, 12):
                ws.cell(row, col).alignment = wrap
            ws.cell(row, 14).number_format = "0.0000"

    for sheet, widths in ((wb["Summary"], [22, 9, 10, 8, 13, 12, 13, 15, 8, 10, 9, 20, 16, 50]),
                          (wb["Questions"], [20, 6, 45, 26, 10, 7, 12, 11, 18, 26, 70, 40, 8, 11])):
        for i, w in enumerate(widths, start=1):
            sheet.column_dimensions[get_column_letter(i)].width = w
        for c in sheet[1]:
            c.font = bold
            c.fill = fill[GREY]
            c.alignment = Alignment(wrap_text=True, vertical="center")
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
    wb.save(path)
    return path


# ---------------------------------------------------------------- command line

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", default=str(HERE / "config.json"))
    parser.add_argument("--url", action="append", default=[], metavar="NAME=URL",
                        help="test the bot with this name at a deployed address (can be repeated)")
    parser.add_argument("--only", default=None, help="test only the bot with this name")
    args = parser.parse_args(argv)
    try:
        settings = load_settings(Path(args.config))
        base = settings["_base"]
        bots = settings["bots"]
        for item in args.url:
            if "=" not in item:
                raise ReportError(f"--url needs NAME=URL, got '{item}'.")
            name, url = item.split("=", 1)
            match = [b for b in bots if b["name"] == name.strip()]
            if not match:
                raise ReportError(f"No bot called '{name.strip()}' in {Path(args.config).name}.")
            match[0]["url"] = url.strip()
        if args.only:
            bots = [b for b in bots if b["name"] == args.only]
            if not bots:
                raise ReportError(f"No bot called '{args.only}'.")
        out_dir = base / settings.get("output_dir", "output")
        out_dir.mkdir(parents=True, exist_ok=True)

        summaries = []
        for b in bots:
            where = b["url"] or "this computer"
            print(f"Testing {b['name']} ({where}) ...")
            s = run_bot(b, base, settings.get("pause_seconds_between_remote_questions", 1))
            ok, problems = verdict(s, settings["targets"])
            print(f"  {s.passed}/{s.total} passed, right source {s.source_hits}/{s.answer_cases}, "
                  f"refused right {s.refusals_correct}/{s.refuse_cases}, {s.mode} mode: "
                  + ("ready" if ok else "needs work (" + "; ".join(problems) + ")"))
            summaries.append(s)
        md = write_markdown(summaries, settings, out_dir / "quality_report.md")
        xlsx = write_excel(summaries, settings, out_dir / "quality_report.xlsx")
        print(f"Saved {md}")
        print(f"Saved {xlsx}")
        return 0
    except (ReportError, ValueError, FileNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except PermissionError:
        print("Error: close quality_report.xlsx in Excel and run again.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
