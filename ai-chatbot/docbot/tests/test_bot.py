import json

import pytest

from docbot.bot import ANSWERED, ERROR, HANDOFF, NO_ANSWER, Bot
from docbot.config import ConfigError, load_config
from docbot.llm import LLMError


@pytest.fixture
def offline_bot(cfg):
    return Bot.from_config(cfg, llm=None)


# ---------------------------------------------------------------- config

def test_config_defaults_and_paths(cfg, tmp_path):
    assert cfg["model"] == "claude-haiku-5-5"
    assert cfg["top_k"] == 5
    assert cfg["docs_dir"] == str(tmp_path / "docs")
    assert cfg["limits"]["per_ip_per_hour"] == 3


@pytest.mark.parametrize("content, message", [
    ("{not json", "not valid JSON"),
    ("[1, 2]", "JSON object"),
    ('{"top_k": 0}', "top_k"),
    ('{"effort": "turbo"}', "effort"),
    ('{"handoff": {"topics": "lawyer"}}', "handoff.topics"),
])
def test_bad_config_gives_clear_message(tmp_path, content, message):
    p = tmp_path / "config.json"
    p.write_text(content)
    with pytest.raises(ConfigError, match=message):
        load_config(p)


def test_missing_config(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "config.json")


# ---------------------------------------------------------------- offline mode

def test_offline_answer_quotes_the_document(offline_bot):
    a = offline_bot.answer("How long is the warranty on garden furniture?")
    assert a.status == ANSWERED and a.mode == "offline"
    assert "2 years" in a.text and a.text.endswith("[1]")
    assert a.sources[0].file == "warranty.pdf"
    assert a.sources[0].page == 1
    assert a.cost_usd == 0


def test_out_of_scope_question_is_refused(offline_bot):
    a = offline_bot.answer("Who won the football world cup?")
    assert a.status == NO_ANSWER
    assert a.sources == []
    assert a.handoff_url == "https://example.com/contact"


def test_handoff_topic_skips_the_search(offline_bot):
    a = offline_bot.answer("Can I sue you over a late refund?")
    assert a.status == HANDOFF
    assert a.handoff_label == "Contact us"


def test_refusal_in_the_question_language(offline_bot):
    a = offline_bot.answer("Czy mogę pozwać sklep do sądu przez prawnika? Kto wygrał mundial?")
    assert a.language == "pl"
    assert "Nie znalazłem" in a.text


def test_missing_index_is_built_on_start(cfg):
    bot = Bot.from_config(cfg, llm=None)
    assert len(bot.index.chunks) > 0
    with pytest.raises(FileNotFoundError):
        cfg2 = dict(cfg, index_dir=cfg["index_dir"] + "_other")
        Bot.from_config(cfg2, llm=None, build_if_missing=False)


# ---------------------------------------------------------------- with a (fake) model

def test_citations_are_renumbered_to_match_the_sources(cfg, fake_llm):
    llm = fake_llm(["Refunds take 5 business days [3]. Unused items can go back within 30 days [1][1]."])
    bot = Bot.from_config(cfg, llm=llm)
    a = bot.answer("When do I get a refund for a return?")
    assert a.status == ANSWERED and a.mode == "claude"
    assert a.text == "Refunds take 5 business days [1]. Unused items can go back within 30 days [2]."
    assert len(a.sources) == 2
    system, user = llm.calls[0]
    assert "Example Shop" in system and "NO_ANSWER" in system
    assert "[1]" in user and "Question: When do I get a refund" in user
    assert a.input_tokens == 1000 and a.cost_usd == pytest.approx((1000 * 4 + 100 * 20) / 1e6)


def test_citation_numbers_outside_the_sources_are_dropped(cfg, fake_llm):
    bot = Bot.from_config(cfg, llm=fake_llm(["Express takes 1 business day [9]."]))
    a = bot.answer("How fast is express delivery?")
    assert a.status == ANSWERED
    assert "[9]" not in a.text
    assert len(a.sources) == 1  # falls back to the best passage


def test_model_says_no_answer(cfg, fake_llm):
    bot = Bot.from_config(cfg, llm=fake_llm(["NO_ANSWER"]))
    a = bot.answer("Is express delivery available on Sundays?")
    assert a.status == NO_ANSWER and a.sources == []


def test_model_asks_for_a_person(cfg, fake_llm):
    bot = Bot.from_config(cfg, llm=fake_llm(["HANDOFF"]))
    a = bot.answer("Can you make an exception and refund after 60 days?")
    assert a.status == HANDOFF


def test_refusal_stop_reason_becomes_handoff(cfg, fake_llm):
    bot = Bot.from_config(cfg, llm=fake_llm(["..."], stop_reason="refusal"))
    assert bot.answer("How long is the warranty?").status == HANDOFF


def test_non_english_question_is_translated_for_search(cfg, fake_llm):
    llm = fake_llm(["How long is the warranty on garden furniture?", "Meble ogrodowe mają 2 lata gwarancji [1]."])
    bot = Bot.from_config(cfg, llm=llm)
    a = bot.answer("Jak długa jest gwarancja na meble ogrodowe?")
    assert a.language == "pl" and a.status == ANSWERED
    assert a.sources[0].file == "warranty.pdf"
    assert "Answer in Polish." in llm.calls[1][1]
    assert len(llm.calls) == 2


def test_api_problem_gives_friendly_error(cfg):
    class Down:
        def complete(self, *a, **k):
            raise LLMError("The AI provider cannot be reached (network).")

    a = Bot.from_config(cfg, llm=Down()).answer("How long is the warranty?")
    assert a.status == ERROR
    assert "try again" in a.text
    assert a.handoff_url


def test_answer_serializes_to_json(offline_bot):
    d = offline_bot.answer("Do you accept PayPal?").to_dict()
    json.dumps(d)
    assert d["sources"][0]["file"] == "payments.docx"


def test_default_model_is_haiku_without_server_side_fallback(cfg):
    from docbot.llm import PRICES, ClaudeLLM

    llm = ClaudeLLM(cfg["model"], cfg["effort"], cfg["server_side_fallbacks"], api_key="test-key-not-used")
    assert llm.model == "claude-haiku-5-5"
    assert llm.fallbacks is False  # the refusal fallback is only offered on larger models
    assert cfg["model"] in PRICES
