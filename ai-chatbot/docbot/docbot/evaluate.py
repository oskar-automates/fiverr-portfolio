"""Check a bot against a list of test questions with known answers.

A test file is JSON:

    {"bot": "Store support bot",
     "questions": [
        {"id": "Q01", "question": "How long do I have to return an item?",
         "expect_file": "returns_and_refunds.pdf", "facts": ["30 days"]},
        {"id": "Q02", "question": "Can I return a plant?",
         "expect_file": ["returns_and_refunds.pdf", "faq.html"], "facts": ["cannot be returned"]},
        {"id": "X01", "question": "Can you recommend a lawyer?", "expect": "refuse"}
     ]}

For an answerable question the bot passes when it cites the expected file (or one
of several, when the answer is in more than one document) and
the answer contains every fact (case does not matter). For a question that is
not covered by the documents ("expect": "refuse") it passes when the bot says
it doesn't know or hands over to a person instead of answering.

The same questions can be sent to a bot running on this computer or to a
deployed bot by its address (POST /api/chat), so the numbers show what visitors
really get.
"""

from __future__ import annotations

import json
import statistics
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .bot import ANSWERED, ERROR, HANDOFF, NO_ANSWER


@dataclass
class CaseResult:
    id: str
    question: str
    kind: str                 # "answer" or "refuse"
    status: str
    passed: bool
    source_hit: bool | None   # None for "refuse" questions
    facts_found: int
    facts_total: int
    missing_facts: list[str] = field(default_factory=list)
    cited_files: list[str] = field(default_factory=list)
    expect_file: str = ""     # one file, or several joined with " or "
    answer: str = ""
    latency_ms: int = 0
    cost_usd: float = 0.0
    mode: str = ""
    note: str = ""


@dataclass
class EvalSummary:
    bot: str
    target: str
    mode: str
    total: int
    answer_cases: int
    refuse_cases: int
    passed: int
    source_hits: int
    fact_hits: int
    refusals_correct: int
    false_refusals: int
    errors: int
    median_latency_ms: int
    p90_latency_ms: int
    total_cost_usd: float
    cost_per_question_usd: float
    results: list[CaseResult]

    def to_dict(self) -> dict:
        return asdict(self)


def load_cases(path: Path | str) -> tuple[str, list[dict]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    questions = data.get("questions", [])
    if not questions:
        raise ValueError(f"{Path(path).name} has no questions.")
    for i, q in enumerate(questions, start=1):
        if not q.get("question"):
            raise ValueError(f"Question {i} in {Path(path).name} has no text.")
        q.setdefault("id", f"Q{i:02d}")
        q.setdefault("expect", "answer")
        if q["expect"] not in ("answer", "refuse"):
            raise ValueError(f"{q['id']}: 'expect' must be 'answer' or 'refuse'.")
        if q["expect"] == "answer" and not q.get("expect_file"):
            raise ValueError(f"{q['id']}: answerable questions need 'expect_file'.")
    return data.get("bot", Path(path).stem), questions


def _files(value) -> str:
    return " or ".join(value) if isinstance(value, list) else str(value)


def grade(case: dict, answer: dict) -> CaseResult:
    """Grade one answer (the dict returned by Answer.to_dict or by /api/chat)."""
    status = answer.get("status", ERROR)
    text = answer.get("text", "") or ""
    files = [s.get("file", "") for s in answer.get("sources", [])]
    facts = case.get("facts", [])
    low = text.lower()
    missing = [f for f in facts if f.lower() not in low]
    kind = case["expect"]
    result = CaseResult(
        id=case["id"], question=case["question"], kind=kind, status=status, passed=False,
        source_hit=None, facts_found=len(facts) - len(missing), facts_total=len(facts),
        missing_facts=missing, cited_files=files, expect_file=_files(case.get("expect_file", "")),
        answer=text, latency_ms=int(answer.get("latency_ms", 0) or 0),
        cost_usd=float(answer.get("cost_usd", 0) or 0), mode=answer.get("mode", ""),
    )
    if kind == "refuse":
        result.passed = status in (NO_ANSWER, HANDOFF)
        result.facts_found = result.facts_total = 0
        result.missing_facts = []
        if not result.passed:
            result.note = "answered a question the documents don't cover"
        return result

    expected = case["expect_file"]
    allowed = {Path(e).name for e in (expected if isinstance(expected, list) else [expected])}
    result.source_hit = any(Path(f).name in allowed for f in files)
    result.passed = status == ANSWERED and result.source_hit and not missing
    if status in (NO_ANSWER, HANDOFF):
        result.note = "said it doesn't know, but the answer is in the documents"
    elif status == ERROR:
        result.note = "error"
    elif not result.source_hit:
        result.note = f"cited {', '.join(sorted(set(files))) or 'nothing'} instead of {' or '.join(sorted(allowed))}"
    elif missing:
        result.note = "missing: " + ", ".join(missing)
    return result


def _percentile(values: list[int], p: float) -> int:
    if not values:
        return 0
    values = sorted(values)
    k = max(0, min(len(values) - 1, round(p * (len(values) - 1))))
    return int(values[k])


def summarize(bot_name: str, target: str, results: list[CaseResult]) -> EvalSummary:
    answer_cases = [r for r in results if r.kind == "answer"]
    refuse_cases = [r for r in results if r.kind == "refuse"]
    latencies = [r.latency_ms for r in results if r.status != ERROR]
    total_cost = round(sum(r.cost_usd for r in results), 6)
    modes = sorted({r.mode for r in results if r.mode})
    return EvalSummary(
        bot=bot_name,
        target=target,
        mode="/".join(modes) or "unknown",
        total=len(results),
        answer_cases=len(answer_cases),
        refuse_cases=len(refuse_cases),
        passed=sum(r.passed for r in results),
        source_hits=sum(bool(r.source_hit) for r in answer_cases),
        fact_hits=sum(r.status == ANSWERED and not r.missing_facts for r in answer_cases),
        refusals_correct=sum(r.passed for r in refuse_cases),
        false_refusals=sum(r.status in (NO_ANSWER, HANDOFF) for r in answer_cases),
        errors=sum(r.status == ERROR for r in results),
        median_latency_ms=int(statistics.median(latencies)) if latencies else 0,
        p90_latency_ms=_percentile(latencies, 0.9),
        total_cost_usd=total_cost,
        cost_per_question_usd=round(total_cost / len(results), 6) if results else 0.0,
        results=results,
    )


def run_local(bot, cases: list[dict], bot_name: str = "") -> EvalSummary:
    results = [grade(c, bot.answer(c["question"]).to_dict()) for c in cases]
    return summarize(bot_name or bot.cfg["bot_name"], "local", results)


def run_remote(url: str, cases: list[dict], bot_name: str = "", http=None,
               pause_seconds: float = 0.0, timeout: float = 60.0) -> EvalSummary:
    """Ask a deployed bot. Mind its rate limit: pause between questions if needed."""
    import httpx

    client = http or httpx.Client(timeout=timeout)
    endpoint = url.rstrip("/") + "/api/chat"
    results = []
    for i, c in enumerate(cases):
        if i and pause_seconds:
            time.sleep(pause_seconds)
        started = time.perf_counter()
        try:
            r = client.post(endpoint, json={"question": c["question"]})
            body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
            if r.status_code == 429:
                body = {"status": ERROR, "text": body.get("text", "rate limited")}
            elif r.status_code != 200:
                body = {"status": ERROR, "text": f"HTTP {r.status_code}"}
        except Exception as exc:  # network problems count as errors, the run goes on
            body = {"status": ERROR, "text": exc.__class__.__name__}
        if not body.get("latency_ms"):
            body["latency_ms"] = int((time.perf_counter() - started) * 1000)
        results.append(grade(c, body))
    return summarize(bot_name or url, url, results)
