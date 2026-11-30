"""The bot: question in, answer with sources out (or a clear "I don't know")."""

from __future__ import annotations

import logging
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .index import Hit, Index, build_index
from .llm import Completion, LLMError, make_llm
from .textproc import LANGUAGE_NAMES, guess_language, split_sentences, tokenize

log = logging.getLogger("docbot")

ANSWERED, NO_ANSWER, HANDOFF, ERROR = "answered", "no_answer", "handoff", "error"

MESSAGES = {
    "no_answer": {
        "en": "I couldn't find this in our documents, so I won't guess. A person from our team can help.",
        "pl": "Nie znalazłem tego w naszych dokumentach, więc nie będę zgadywać. Pomoże Ci ktoś z naszego zespołu.",
        "de": "Dazu habe ich in unseren Unterlagen nichts gefunden, deshalb rate ich nicht. Unser Team hilft Ihnen gern weiter.",
    },
    "handoff": {
        "en": "This needs a person rather than a document, so I'll pass you to our team.",
        "pl": "To pytanie wymaga człowieka, a nie dokumentu, więc przekażę Cię do naszego zespołu.",
        "de": "Diese Frage sollte ein Mensch beantworten, deshalb leite ich Sie an unser Team weiter.",
    },
    "error": {
        "en": "Sorry, I can't answer right now. Please try again in a minute.",
        "pl": "Przepraszam, nie mogę teraz odpowiedzieć. Spróbuj ponownie za minutę.",
        "de": "Entschuldigung, ich kann gerade nicht antworten. Bitte versuchen Sie es gleich noch einmal.",
    },
}

SYSTEM_PROMPT = """You answer questions from {audience} of {company}. You work only from the numbered sources in each message, which are passages from {company}'s own documents.

Rules:
- Use only facts stated in the sources. Never add prices, dates, deadlines, policies or contact details that are not in them, even if they seem likely.
- Put a citation such as [1] or [2][3] after each sentence that uses a source.
- If the sources do not contain the answer, reply with exactly: NO_ANSWER
- If the question asks for legal, medical, tax or investment advice, or asks you to make an exception to a policy, reply with exactly: HANDOFF
- Keep names, amounts, time limits and form names exactly as the sources write them.
- Answer in at most {max_words} words: plain sentences or a short list, no headings, no greeting, no closing offer."""

TRANSLATE_PROMPT = ("Translate the user's question into {language} for a search over company documents. "
                    "Keep names, numbers and product names as they are. Reply with the translated question only.")


@dataclass
class Source:
    label: str
    title: str
    file: str
    page: int | None
    heading: str
    snippet: str


@dataclass
class Answer:
    question: str
    status: str
    text: str
    language: str = "en"
    sources: list[Source] = field(default_factory=list)
    mode: str = "offline"
    model: str = ""
    latency_ms: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    handoff_url: str = ""
    handoff_label: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _source(hit: Hit) -> Source:
    c = hit.chunk
    snippet = c.text if len(c.text) <= 280 else c.text[:277].rsplit(" ", 1)[0] + "..."
    return Source(c.source_label(), c.title, c.file, c.page, c.heading, snippet)


class Bot:
    def __init__(self, cfg: dict, index: Index, llm=None):
        self.cfg = cfg
        self.index = index
        self.llm = llm
        topics = cfg.get("handoff", {}).get("topics", [])
        self._handoff_re = re.compile("|".join(f"(?:{t})" for t in topics), re.I) if topics else None

    # ---------------------------------------------------------------- set-up

    @classmethod
    def from_config(cls, cfg: dict, llm="auto", build_if_missing: bool = True) -> "Bot":
        index_dir = Path(cfg["index_dir"])
        try:
            index, _ = Index.load(index_dir)
        except FileNotFoundError:
            if not build_if_missing:
                raise
            index, _ = build_index(Path(cfg["docs_dir"]), index_dir, max_words=cfg["chunk_words"])
        if llm == "auto":
            llm = make_llm(cfg)
        return cls(cfg, index, llm)

    @property
    def mode(self) -> str:
        return "claude" if self.llm is not None else "offline"

    # ---------------------------------------------------------------- answering

    def _message(self, kind: str, lang: str) -> str:
        return MESSAGES[kind].get(lang, MESSAGES[kind]["en"])

    def _finish(self, answer: Answer, started: float, completions: list[Completion]) -> Answer:
        answer.latency_ms = int((time.perf_counter() - started) * 1000)
        answer.mode = self.mode
        for c in completions:
            answer.input_tokens += c.input_tokens
            answer.output_tokens += c.output_tokens
            answer.cost_usd += c.cost_usd()
            answer.model = c.model
        answer.cost_usd = round(answer.cost_usd, 6)
        if answer.status in (NO_ANSWER, HANDOFF, ERROR):
            answer.handoff_url = self.cfg["handoff"].get("url", "")
            answer.handoff_label = self.cfg["handoff"].get("label", "Talk to a person")
        return answer

    def relevant(self, hits: list[Hit]) -> bool:
        if not hits:
            return False
        """A cheap first filter before any API call: is any passage about this question?

        Claude still answers NO_ANSWER when the passages don't contain the answer; this
        only stops questions that share one or two words with the documents.
        """
        limits = self.cfg["min_relevance"]
        return (max(h.coverage for h in hits) >= limits.get("coverage", 0.25)
                and max(h.bm25 for h in hits) >= limits.get("bm25", 1.0))

    def answer(self, question: str) -> Answer:
        started = time.perf_counter()
        question = " ".join(question.split())
        lang = guess_language(question)
        completions: list[Completion] = []
        result = Answer(question=question, status=NO_ANSWER, text="", language=lang)

        if self._handoff_re and self._handoff_re.search(question):
            result.status, result.text = HANDOFF, self._message("handoff", lang)
            return self._finish(result, started, completions)

        try:
            search_query = question
            if lang != self.cfg.get("documents_language", "en") and self.llm is not None:
                docs_lang = LANGUAGE_NAMES.get(self.cfg.get("documents_language", "en"), "English")
                t = self.llm.complete(TRANSLATE_PROMPT.format(language=docs_lang), question, max_tokens=1000)
                completions.append(t)
                if t.text:
                    search_query = t.text
            hits = self.index.search(search_query, k=self.cfg["top_k"])

            if not self.relevant(hits):
                result.status, result.text = NO_ANSWER, self._message("no_answer", lang)
                return self._finish(result, started, completions)

            if self.llm is None:
                self._answer_offline(result, question, search_query, hits)
            else:
                completions.append(self._answer_with_claude(result, question, hits, lang))
        except LLMError as exc:
            log.warning("LLM error: %s", exc)
            result.status, result.text, result.sources = ERROR, self._message("error", lang), []
        return self._finish(result, started, completions)

    def _answer_with_claude(self, result: Answer, question: str, hits: list[Hit], lang: str) -> Completion:
        cfg = self.cfg
        system = SYSTEM_PROMPT.format(
            audience=cfg["audience"], company=cfg["company"], max_words=cfg["max_answer_words"]
        )
        blocks = [f"[{i}] {h.chunk.source_label()}\n{h.chunk.text}" for i, h in enumerate(hits, start=1)]
        language = LANGUAGE_NAMES.get(lang, "the language of the question")
        user = "Sources:\n\n" + "\n\n".join(blocks) + f"\n\nQuestion: {question}\n\nAnswer in {language}."
        completion = self.llm.complete(system, user)
        text = completion.text.strip()

        if completion.stop_reason == "refusal" or text.startswith("HANDOFF"):
            result.status, result.text = HANDOFF, self._message("handoff", lang)
            return completion
        if not text or text.startswith("NO_ANSWER"):
            result.status, result.text = NO_ANSWER, self._message("no_answer", lang)
            return completion

        # Renumber citations so the answer shows [1], [2] ... matching the list of sources.
        order: list[int] = []
        for m in re.finditer(r"\[(\d+)\]", text):
            n = int(m.group(1))
            if 1 <= n <= len(hits) and n not in order:
                order.append(n)
        mapping = {old: new for new, old in enumerate(order, start=1)}
        text = re.sub(r"\[(\d+)\]", lambda m: f"[{mapping[int(m.group(1))]}]" if int(m.group(1)) in mapping else "", text)
        text = re.sub(r"(\[\d+\])(?:\1)+", r"\1", text)
        result.status, result.text = ANSWERED, text
        result.sources = [_source(hits[n - 1]) for n in order] or [_source(hits[0])]
        return completion

    def _answer_offline(self, result: Answer, question: str, search_query: str, hits: list[Hit]):
        """No API key: quote the two sentences of the best passage that match the question best."""
        q = set(tokenize(search_query))
        idf = self.index.idf
        best = hits[0]
        sentences = split_sentences(best.chunk.text)
        scores = [sum(idf.get(w, 0) for w in q & set(tokenize(s))) for s in sentences]
        keep = sorted(sorted(range(len(sentences)), key=lambda i: -scores[i])[:2])
        text = " ".join(sentences[i] for i in keep) if sentences else best.chunk.text
        result.status, result.text = ANSWERED, f"{text} [1]"
        result.sources = [_source(best)]
