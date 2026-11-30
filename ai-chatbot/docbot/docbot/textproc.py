"""Text helpers: tokenizing, light stemming, sentence splitting and language guess.

Kept dependency-free on purpose, so the engine installs in seconds and runs on a
free hosting plan with 512 MB of memory.
"""

from __future__ import annotations

import re
import unicodedata

_WORD = re.compile(r"[a-z0-9]+(?:[.'][a-z0-9]+)*")

STOPWORDS = frozenset(
    """
    a about above after again against all am an and any are aren't as at be because been
    before being below between both but by can can't cannot could couldn't did didn't do does
    doesn't doing don't down during each few for from further had hadn't has hasn't have
    haven't having he her here hers herself him himself his how i if in into is isn't it it's
    its itself just let's me more most mustn't my myself no nor not of off on once only or
    other ought our ours ourselves out over own same shan't she should shouldn't so some such
    than that that's the their theirs them themselves then there there's these they this those
    through to too under until up very was wasn't we were weren't what what's when where which
    while who whom why will with won't would wouldn't you your yours yourself yourselves
    also please get got need want know tell like may might must shall us one ok hi hello thanks
    many much often still really just
    """.replace("'", "").split()
)

# A few very common words per language. Enough to tell a question in Polish or
# German from one in English; not a general language detector.
_LANG_HINTS = {
    "pl": {"jak", "czy", "jest", "się", "nie", "co", "na", "do", "ile", "mogę", "gdzie", "kiedy",
           "dla", "jaki", "jaka", "jakie", "moje", "mój", "przez", "po", "dni", "urlop", "pracy"},
    "de": {"wie", "ist", "ich", "der", "die", "das", "und", "nicht", "kann", "wann", "wo", "mein",
           "für", "mit", "viele", "tage", "urlaub", "einen", "eine", "muss", "darf", "bei"},
    "es": {"cómo", "como", "qué", "que", "es", "puedo", "los", "las", "una", "para", "cuándo",
           "dónde", "mi", "días", "el"},
    "fr": {"comment", "est", "je", "les", "des", "une", "pour", "quand", "où", "puis", "mon",
           "jours", "le", "la", "combien"},
}
_EN_HINTS = {"how", "what", "is", "can", "do", "the", "my", "when", "where", "does", "i", "a",
             "many", "much", "which", "are", "to", "for", "of"}

_SUFFIXES = ("ational", "ization", "fulness", "ousness", "iveness", "ments", "ment", "ness",
             "ings", "ing", "edly", "ies", "ied", "ed", "es", "ly", "s")


def normalize(text: str) -> str:
    """Lowercase and strip accents (é -> e) so 'Café' and 'cafe' match."""
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def stem(word: str) -> str:
    """Very light suffix stripping: 'refunds', 'refunded', 'refunding' -> 'refund'."""
    if len(word) == 4 and word.endswith(("ies", "ied")):
        return word[:3]  # dies, died -> die
    if len(word) <= 4 or word.isdigit():
        return word
    for suffix in _SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            word = word[: -len(suffix)]
            if suffix == "ies" or suffix == "ied":
                word += "y"
            break
    return word


def tokenize(text: str, keep_stopwords: bool = False) -> list[str]:
    words = _WORD.findall(normalize(text))
    out = []
    for w in words:
        w = w.replace("'", "")
        if not keep_stopwords and w in STOPWORDS:
            continue
        out.append(stem(w))
    return out


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])", text.strip())
    return [p.strip() for p in parts if p.strip()]


def guess_language(text: str) -> str:
    """Return 'en', 'pl', 'de', 'es' or 'fr'. Defaults to 'en' when unsure."""
    raw = text.lower()
    if re.search(r"[ąćęłńśźż]", raw):
        return "pl"
    if re.search(r"[äöüß]", raw):
        return "de"
    words = set(re.findall(r"[^\W\d_]+", raw))
    scores = {lang: len(words & hints) for lang, hints in _LANG_HINTS.items()}
    best = max(scores, key=scores.get)
    if scores[best] > len(words & _EN_HINTS) and scores[best] >= 1:
        return best
    return "en"


LANGUAGE_NAMES = {"en": "English", "pl": "Polish", "de": "German", "es": "Spanish", "fr": "French"}
