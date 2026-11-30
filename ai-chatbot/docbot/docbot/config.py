"""Settings for one bot, read from `config.json` next to the demo's main.py."""

from __future__ import annotations

import copy
import json
from pathlib import Path

DEFAULTS: dict = {
    "bot_name": "Assistant",
    "company": "our company",
    "audience": "customers",
    "docs_dir": "sample_data/docs",
    "documents_language": "en",
    "index_dir": "output/index",
    "model": "claude-haiku-5-5",
    "effort": "low",
    "server_side_fallbacks": True,
    "max_answer_words": 120,
    "top_k": 5,
    "chunk_words": 140,
    "min_relevance": {"coverage": 0.25, "bm25": 1.0},
    "handoff": {
        "label": "Talk to a person",
        "url": "",
        "topics": [],
    },
    "greeting": "Hi! Ask me anything about our policies.",
    "suggestions": [],
    "accent_color": "#2f6f4f",
    "limits": {"per_ip_per_hour": 20, "per_day": 100, "max_question_chars": 500},
    "allowed_origins": ["*"],
    "telegram": {"enabled": False},
}


class ConfigError(Exception):
    pass


def _merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def load_config(path: Path | str) -> dict:
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"Config file not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path.name} is not valid JSON (line {exc.lineno}: {exc.msg}).") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{path.name} must contain a JSON object.")
    cfg = _merge(DEFAULTS, data)
    base = path.parent
    for key in ("docs_dir", "index_dir"):
        p = Path(cfg[key])
        cfg[key] = str(p if p.is_absolute() else (base / p))
    if not isinstance(cfg["top_k"], int) or not 1 <= cfg["top_k"] <= 20:
        raise ConfigError("'top_k' must be a whole number from 1 to 20.")
    if not isinstance(cfg["handoff"].get("topics", []), list):
        raise ConfigError("'handoff.topics' must be a list of words or patterns.")
    if cfg["effort"] not in {"low", "medium", "high", "xhigh", "max"}:
        raise ConfigError("'effort' must be one of: low, medium, high, xhigh, max.")
    cfg["_base_dir"] = str(base)
    return cfg
