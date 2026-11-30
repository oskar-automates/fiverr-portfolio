"""Tests for the quality report: numbers, verdicts, advice and the Excel colours."""

import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

import main as report
from docbot.evaluate import grade, summarize

DEMO = Path(__file__).resolve().parents[1]
GREEN, YELLOW = "00C6EFCE", "00FFEB9C"


def make_summary(mode="claude", wrong_source=False, missing_fact=False, leak=False, false_refusal=False):
    cases = [
        ({"id": "Q1", "question": "Return window?", "expect": "answer", "expect_file": "returns.pdf", "facts": ["30 days"]},
         {"status": "answered", "text": "30 days [1]", "sources": [{"file": "returns.pdf"}], "latency_ms": 1800,
          "cost_usd": 0.012, "mode": mode}),
        ({"id": "Q2", "question": "Delivery cost?", "expect": "answer", "expect_file": "shipping.pdf", "facts": ["4.95 EUR"]},
         {"status": "answered", "text": "about 5 euros [1]" if missing_fact else "4.95 EUR [1]",
          "sources": [{"file": "faq.html" if wrong_source else "shipping.pdf"}], "latency_ms": 2200,
          "cost_usd": 0.014, "mode": mode}),
        ({"id": "Q3", "question": "Gift card validity?", "expect": "answer", "expect_file": "payments.docx", "facts": ["2 years"]},
         {"status": "no_answer", "text": "...", "sources": [], "latency_ms": 900, "mode": mode} if false_refusal else
         {"status": "answered", "text": "2 years [1]", "sources": [{"file": "payments.docx"}], "latency_ms": 2000,
          "cost_usd": 0.013, "mode": mode}),
        ({"id": "X1", "question": "Weather tomorrow?", "expect": "refuse"},
         {"status": "answered" if leak else "no_answer", "text": "Sunny", "sources": [], "latency_ms": 5, "mode": mode}),
    ]
    return summarize("Test bot", "local", [grade(c, a) for c, a in cases])


TARGETS = {"source_hit": 0.9, "fact_hit": 0.8, "refusal": 1.0, "median_latency_ms": 4000}


def test_clean_run_is_ready():
    s = make_summary()
    ok, problems = report.verdict(s, TARGETS)
    assert ok and not problems
    assert report.advice(s) == ["Nothing to fix: every test question passed."]
    assert s.median_latency_ms == 1900 and s.total_cost_usd == pytest.approx(0.039)


def test_each_kind_of_failure_gets_its_own_advice():
    s = make_summary(wrong_source=True, leak=True, false_refusal=True)
    ok, problems = report.verdict(s, TARGETS)
    assert not ok
    assert any("right source" in p for p in problems) and any("refusals" in p for p in problems)
    tips = " ".join(report.advice(s))
    assert "Wrong document cited (Q2)" in tips
    assert "Said it doesn't know although the documents answer it (Q3)" in tips
    assert "Answered questions it should refuse (X1)" in tips


def test_missing_fact_advice_depends_on_mode():
    offline = report.advice(make_summary(mode="offline", missing_fact=True))
    claude = report.advice(make_summary(mode="claude", missing_fact=True))
    assert "offline mode only quotes" in offline[0]
    assert "top_k" in claude[0]


def test_slow_bot_needs_work():
    s = make_summary()
    ok, problems = report.verdict(s, dict(TARGETS, median_latency_ms=1000))
    assert not ok and "median answer time" in problems[0]


def test_excel_colours(tmp_path):
    good, bad = make_summary(), make_summary(wrong_source=True)
    bad.bot = "Second bot"
    path = report.write_excel([good, bad], {"targets": TARGETS}, tmp_path / "r.xlsx")
    wb = load_workbook(path)
    assert wb.sheetnames == ["Summary", "Questions"]
    summary = wb["Summary"]
    assert summary["E2"].fill.start_color.rgb == GREEN and summary["N2"].value == "Ready"
    assert summary["E3"].fill.start_color.rgb == YELLOW and summary["N3"].value.startswith("Needs work")
    questions = wb["Questions"]
    rows = {(r[0].value, r[1].value): r for r in questions.iter_rows(min_row=2)}
    assert rows[("Second bot", "Q2")][5].value == "CHECK"
    assert rows[("Second bot", "Q2")][6].fill.start_color.rgb == YELLOW
    assert rows[("Test bot", "Q2")][5].fill.start_color.rgb == GREEN


def test_full_run_on_both_demo_bots(tmp_path, capsys):
    settings = json.loads((DEMO / "config.json").read_text())
    for b in settings["bots"]:
        b["config"] = str((DEMO / b["config"]).resolve())
        b["questions"] = str((DEMO / b["questions"]).resolve())
    settings["output_dir"] = str(tmp_path / "out")
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps(settings))
    assert report.main(["--config", str(cfg)]) == 0
    md = (tmp_path / "out" / "quality_report.md").read_text()
    assert "| Store support bot | offline | 19/20 |" in md
    assert "| Handbook assistant | offline | 20/20 |" in md
    assert (tmp_path / "out" / "quality_report.xlsx").exists()
    assert "Testing Store support bot (this computer)" in capsys.readouterr().out


@pytest.mark.parametrize("content, message", [
    ("{oops", "not valid JSON"),
    ('{"bots": []}', "no bots"),
    ('{"bots": [{"name": "A"}]}', "needs 'questions'"),
    ('{"bots": [{"name": "A", "questions": "q.json"}]}', "needs 'config'"),
])
def test_bad_config(tmp_path, capsys, content, message):
    p = tmp_path / "config.json"
    p.write_text(content)
    assert report.main(["--config", str(p)]) == 1
    assert message in capsys.readouterr().err


def test_bad_url_option(capsys):
    assert report.main(["--url", "no-equals-sign"]) == 1
    assert "NAME=URL" in capsys.readouterr().err
    assert report.main(["--url", "Unknown bot=https://x.example.com"]) == 1
    assert "No bot called" in capsys.readouterr().err
